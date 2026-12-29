#include "nordic_sdfu_adapter.h"
#include "nordic_init_parser.h"
#include "nordic_sdfu_object.h"
#include "nordic_sdfu_wire.h"

#include <string.h>
#include "dfu.h"
#include "dfu_init.h"
#include "dfu_types.h"
#include "app_scheduler.h"
#include "app_util_platform.h"
#include "hci_transport.h"
#include "hci_slip.h"
#include "tusb.h"
#include "nrf_error.h"
#include "nrf.h"
#include "bootloader_settings.h"
#include "flash_nrf5x.h"

#define SDFU_COMMAND_CAPACITY 512u
#define SDFU_DATA_OBJECT_SIZE 4096u
#define SDFU_SERIAL_MTU 508u
#define SDFU_WRITE_CAPACITY 512u
#define SDFU_RX_QUEUE_DEPTH 4u
#define SDFU_RX_PACKET_CAPACITY 512u
/* Match Adafruit's MBR-copy limit: BOOTLOADER_MBR_PARAMS_PAGE_ADDRESS - BOOTLOADER_REGION_START.
 * This includes both the 38 KiB executable and the 2 KiB bootloaderConfig page. */
#define SDFU_BOOTLOADER_LIMIT DFU_BL_IMAGE_MAX_SIZE

static kuro_sdfu_object_session_t m_session;
static volatile uint8_t m_session_active;
typedef struct
{
    uint16_t length;
    uint8_t packet[SDFU_RX_PACKET_CAPACITY];
} sdfu_rx_slot_t;
static sdfu_rx_slot_t m_rx_queue[SDFU_RX_QUEUE_DEPTH];
static volatile uint8_t m_rx_head;
static volatile uint8_t m_rx_tail;
static volatile uint8_t m_rx_count;
static volatile uint8_t m_rx_event_scheduled;
static volatile uint8_t m_rx_session_pending;
static uint8_t m_command[SDFU_COMMAND_CAPACITY];
static uint32_t m_command_size;
static uint32_t m_command_received;
static uint32_t m_command_committed_size;
static uint32_t m_command_committed_crc32;
static uint32_t m_total_image_size;
static uint32_t m_data_offset;
static uint32_t m_data_crc_state = 0xFFFFFFFFu;
/* Select reports live receive progress; keep Execute's rollback boundary separately. */
static uint32_t m_data_committed_offset;
static uint32_t m_data_committed_crc_state = 0xFFFFFFFFu;
static uint32_t m_write_buffer[SDFU_WRITE_CAPACITY / 4u] __attribute__((aligned(4)));
static uint8_t m_tx_buffer[24];
static uint8_t m_tx_length;
static uint8_t m_tx_pending;
static uint8_t m_tx_inflight;
static uint8_t m_update_started;
static uint8_t m_activation_pending;
static uint8_t m_reset_pending;
static uint8_t m_terminal_response_queued;
static uint8_t m_terminal_transfer_inflight;
static uint8_t m_last_write_result = KURO_SDFU_RESULT_OPERATION_FAILED;
static uint8_t m_last_create_result = KURO_SDFU_RESULT_OPERATION_FAILED;

static uint32_t crc32_update(uint32_t crc, const uint8_t *data, uint32_t length)
{
    uint32_t i;
    for (i = 0; i < length; ++i)
    {
        uint32_t bit;
        crc ^= data[i];
        for (bit = 0; bit < 8; ++bit)
            crc = (crc >> 1) ^ ((crc & 1u) ? 0xEDB88320u : 0u);
    }
    return crc;
}

static uint32_t crc32_value_for_state(uint32_t state)
{
    return state ^ 0xFFFFFFFFu;
}

static void tx_try(void)
{
    uint32_t result;

    /* hci_slip_write() may complete synchronously when TinyUSB's CDC FIFO has
     * room. Clear pending before handing the buffer to HCI/SLIP, otherwise
     * the TX_DONE callback re-enters tx_try() while the same packet still
     * appears pending and recursively transmits it. */
    if (!m_tx_pending || m_tx_inflight)
        return;

    m_tx_pending = 0;
    m_tx_inflight = 1;
    result = hci_transport_raw_tx(m_tx_buffer, m_tx_length);
    if (result != NRF_SUCCESS)
    {
        m_tx_inflight = 0;
        m_tx_pending = 1;
    }
}

static void tx_done(void)
{
    m_tx_inflight = 0;
    tx_try();
}

static void tx_queue(const uint8_t *data, uint32_t length)
{
    if ((data == NULL) || (length == 0) || (length > sizeof(m_tx_buffer)))
        return;
    memcpy(m_tx_buffer, data, length);
    m_tx_length = (uint8_t)length;
    m_tx_pending = 1;
    tx_try();
}

static bool backend_select(void *context, uint8_t type, kuro_sdfu_object_info_t *info)
{
    (void)context;
    if (info == NULL) return false;
    info->max_size = (type == KURO_SDFU_OBJECT_COMMAND) ?
                     SDFU_COMMAND_CAPACITY : SDFU_DATA_OBJECT_SIZE;
    info->remaining_size = 0u;
    if (type == KURO_SDFU_OBJECT_COMMAND)
    {
        info->offset = m_command_received;
        info->crc32 = crc32_value_for_state(
            crc32_update(0xFFFFFFFFu, m_command, m_command_received));
        info->committed_offset = m_command_committed_size;
        info->committed_crc32 = m_command_committed_crc32;
        if (m_command_received <= m_command_size)
            info->remaining_size = m_command_size - m_command_received;
    }
    else
    {
        info->offset = m_data_offset;
        info->crc32 = crc32_value_for_state(m_data_crc_state);
        info->committed_offset = m_data_committed_offset;
        info->committed_crc32 =
            crc32_value_for_state(m_data_committed_crc_state);
        if (m_update_started && m_data_offset <= m_total_image_size)
            info->remaining_size = m_total_image_size - m_data_offset;
    }
    return true;
}

static bool backend_create(void *context, uint8_t type, uint32_t size)
{
    uint32_t remaining;
    uint32_t page_size;
    uint32_t rewind_result;
    (void)context;
    m_last_create_result = KURO_SDFU_RESULT_OPERATION_FAILED;

    if (type == KURO_SDFU_OBJECT_COMMAND)
    {
        if ((size == 0u) || (size > sizeof(m_command)))
        {
            m_last_create_result = KURO_SDFU_RESULT_INVALID_PARAMETER;
            return false;
        }
        if (m_command_committed_size != 0u)
        {
            m_last_create_result = KURO_SDFU_RESULT_OPERATION_NOT_PERMITTED;
            return false;
        }
        m_command_size = size;
        m_command_received = 0;
        memset(m_command, 0, sizeof(m_command));
        return true;
    }

    if (type != KURO_SDFU_OBJECT_DATA)
    {
        m_last_create_result = KURO_SDFU_RESULT_UNSUPPORTED_TYPE;
        return false;
    }
    if (!m_update_started)
    {
        m_last_create_result = KURO_SDFU_RESULT_OPERATION_NOT_PERMITTED;
        return false;
    }
    if ((size == 0u) || (size > SDFU_DATA_OBJECT_SIZE))
    {
        m_last_create_result = KURO_SDFU_RESULT_INSUFFICIENT_RESOURCES;
        return false;
    }
    if (m_data_committed_offset > m_total_image_size)
    {
        m_last_create_result = KURO_SDFU_RESULT_OPERATION_FAILED;
        return false;
    }
    remaining = m_total_image_size - m_data_committed_offset;
    if (size > remaining)
    {
        m_last_create_result = KURO_SDFU_RESULT_INVALID_PARAMETER;
        return false;
    }
    page_size = NRF_FICR->CODEPAGESIZE;
    if (page_size == 0u)
    {
        m_last_create_result = KURO_SDFU_RESULT_OPERATION_FAILED;
        return false;
    }
    /* OpenDFU's last-committed offset is page aligned. Refuse to let
     * flash_nrf5x_erase() round an unexpected offset down and erase bytes
     * belonging to a previously committed DATA object. */
    if (((m_data_committed_offset % page_size) != 0u) ||
        (((size % page_size) != 0u) && (size != remaining)))
    {
        m_last_create_result = KURO_SDFU_RESULT_INVALID_PARAMETER;
        return false;
    }

    /* Create Object may be a retry after a failed checksum. Discard the
     * unexecuted tail, restore the committed CRC/offset, and erase only the
     * current object's pages before accepting replacement Write packets. */
    flash_nrf5x_flush(false);
    rewind_result = dfu_nordic_data_rewind(m_data_committed_offset);
    if (rewind_result != NRF_SUCCESS)
    {
        m_last_create_result = (rewind_result == NRF_ERROR_INVALID_STATE)
            ? KURO_SDFU_RESULT_OPERATION_NOT_PERMITTED
            : KURO_SDFU_RESULT_OPERATION_FAILED;
        return false;
    }
    flash_nrf5x_erase(DFU_BANK_0_REGION_START + m_data_committed_offset, size);
    m_data_offset = m_data_committed_offset;
    m_data_crc_state = m_data_committed_crc_state;
    return true;
}

static uint8_t backend_create_failure_result(void *context)
{
    (void)context;
    return m_last_create_result;
}

static bool backend_write(void *context, uint8_t type, uint32_t offset,
                          const uint8_t *data, size_t length)
{
    uint32_t dfu_result;
    (void)context;
    m_last_write_result = KURO_SDFU_RESULT_OPERATION_FAILED;

    if ((data == NULL) || (length == 0))
    {
        m_last_write_result = KURO_SDFU_RESULT_INVALID_PARAMETER;
        return false;
    }

    if (type == KURO_SDFU_OBJECT_COMMAND)
    {
        if ((offset != m_command_received) ||
            (m_command_received > m_command_size) ||
            (length > m_command_size - m_command_received))
        {
            m_last_write_result = KURO_SDFU_RESULT_INVALID_PARAMETER;
            return false;
        }
        memcpy(m_command + offset, data, length);
        m_command_received += (uint32_t)length;
        return true;
    }

    if ((type != KURO_SDFU_OBJECT_DATA) || !m_update_started)
    {
        m_last_write_result = KURO_SDFU_RESULT_OPERATION_NOT_PERMITTED;
        return false;
    }
    if (((length & 3u) != 0u) || ((offset & 3u) != 0u) ||
        (offset != m_data_offset) || (length > sizeof(m_write_buffer)) ||
        (m_data_offset > m_total_image_size) ||
        (length > (m_total_image_size - m_data_offset)))
    {
        m_last_write_result = KURO_SDFU_RESULT_INVALID_PARAMETER;
        return false;
    }

    memcpy(m_write_buffer, data, length);
    dfu_result = dfu_nordic_data_write(offset, m_write_buffer, (uint32_t)length);
    if (dfu_result != NRF_SUCCESS)
    {
        /* Keep Nordic result codes specific enough to diagnose the first
         * failing WRITE from the Programmer response. */
        if ((dfu_result == NRF_ERROR_INVALID_STATE) ||
            (dfu_result == NRF_ERROR_FORBIDDEN))
            m_last_write_result = KURO_SDFU_RESULT_OPERATION_NOT_PERMITTED;
        else if ((dfu_result == NRF_ERROR_INVALID_PARAM) ||
                 (dfu_result == NRF_ERROR_INVALID_ADDR) ||
                 (dfu_result == NRF_ERROR_INVALID_LENGTH) ||
                 (dfu_result == NRF_ERROR_DATA_SIZE))
            m_last_write_result = KURO_SDFU_RESULT_INVALID_PARAMETER;
        else
            m_last_write_result = KURO_SDFU_RESULT_OPERATION_FAILED;
        return false;
    }

    m_data_crc_state = crc32_update(m_data_crc_state, data, (uint32_t)length);
    m_data_offset += (uint32_t)length;
    m_last_write_result = KURO_SDFU_RESULT_SUCCESS;
    return true;
}

static uint8_t backend_write_failure_result(void *context)
{
    (void)context;
    return m_last_write_result;
}

static uint8_t start_from_command(void)
{
    kuro_nordic_init_t init;
    dfu_start_packet_t start;
    dfu_update_packet_t packet;
    uint32_t total;
    uint64_t total_wide;
    uint32_t result;

    if (!kuro_nordic_init_parse(m_command, m_command_received, &init))
        return KURO_SDFU_RESULT_INVALID_PARAMETER;

    total_wide = (uint64_t)init.sd_size + (uint64_t)init.bl_size +
                 (uint64_t)init.app_size;
    if ((total_wide == 0) || (total_wide > UINT32_MAX) ||
        (total_wide > DFU_IMAGE_MAX_SIZE_FULL) ||
        (init.bl_size > SDFU_BOOTLOADER_LIMIT))
        return KURO_SDFU_RESULT_INVALID_PARAMETER;
    total = (uint32_t)total_wide;

    memset(&start, 0, sizeof(start));
    start.sd_image_size = init.sd_size;
    start.bl_image_size = init.bl_size;
    start.app_image_size = init.app_size;

    switch (init.type)
    {
        case KURO_FW_APPLICATION: start.dfu_update_mode = DFU_UPDATE_APP; break;
        case KURO_FW_SOFTDEVICE: start.dfu_update_mode = DFU_UPDATE_SD; break;
        case KURO_FW_BOOTLOADER: start.dfu_update_mode = DFU_UPDATE_BL; break;
        case KURO_FW_SOFTDEVICE_BOOTLOADER:
            start.dfu_update_mode = DFU_UPDATE_SD | DFU_UPDATE_BL;
            break;
        default: return KURO_SDFU_RESULT_UNSUPPORTED_TYPE;
    }

    result = dfu_init_nordic_prevalidate(init.hw_version, init.sd_req,
                                         init.sd_req_count, total, (uint8_t)init.type,
                                         init.has_fw_version, init.hash);
    if (result != NRF_SUCCESS)
        return KURO_SDFU_RESULT_OPERATION_NOT_PERMITTED;

    memset(&packet, 0, sizeof(packet));
    packet.packet_type = START_PACKET;
    packet.params.start_packet = &start;
    result = dfu_start_pkt_handle(&packet);
    if (result != NRF_SUCCESS)
    {
        dfu_init_nordic_reset();
        return KURO_SDFU_RESULT_OPERATION_FAILED;
    }

    /* The SHA-256 patch adds a Nordic-specific pending-INIT branch to
     * the native completion function. It consumes the prevalidated Nordic
     * metadata and performs the normal RDY -> RX_DATA_PKT transition. */
    result = dfu_init_pkt_complete();
    if (result != NRF_SUCCESS)
    {
        /* Do not reset before the Execute error response reaches the host. */
        m_reset_pending = 1;
        return KURO_SDFU_RESULT_OPERATION_FAILED;
    }

    m_total_image_size = total;
    m_data_offset = 0;
    m_data_crc_state = 0xFFFFFFFFu;
    m_data_committed_offset = 0;
    m_data_committed_crc_state = 0xFFFFFFFFu;
    m_update_started = 1;
    return KURO_SDFU_RESULT_SUCCESS;
}

static uint8_t backend_execute(void *context, uint8_t type, uint32_t size)
{
    (void)context;
    if (type == KURO_SDFU_OBJECT_COMMAND)
    {
        if ((size != m_command_size) || (m_command_received != m_command_size))
            return KURO_SDFU_RESULT_INVALID_PARAMETER;
        {
            uint8_t result = start_from_command();
            if (result == KURO_SDFU_RESULT_SUCCESS)
            {
                m_command_committed_size = m_command_received;
                m_command_committed_crc32 =
                    crc32_value_for_state(crc32_update(0xFFFFFFFFu,
                                                       m_command,
                                                       m_command_received));
            }
            return result;
        }
    }

    if ((type != KURO_SDFU_OBJECT_DATA) || !m_update_started)
        return KURO_SDFU_RESULT_OPERATION_NOT_PERMITTED;

    /* Nordic OpenDFU waits for pending flash writes before acknowledging
     * Execute. Adafruit's page-cache writer is synchronous but retains the
     * current page until it is flushed, so commit it at every object boundary. */
    flash_nrf5x_flush(false);

    if (m_data_offset == m_total_image_size)
    {
        if (dfu_image_validate() != NRF_SUCCESS)
        {
            /* Preserve the response long enough for the host to receive it;
             * reset after CDC TX completion. */
            m_reset_pending = 1;
            return KURO_SDFU_RESULT_OPERATION_FAILED;
        }

        /* Do not activate here. The Adafruit activation path marks the
         * bootloader complete, causing the main loop to reset. Defer it until
         * the Nordic Execute success response has physically left USB CDC. */
        m_activation_pending = 1;
    }

    /* Only Execute commits an object. A later Create after a failed checksum
     * must be able to roll back to this exact offset and CRC. */
    m_data_committed_offset = m_data_offset;
    m_data_committed_crc_state = m_data_crc_state;
    return KURO_SDFU_RESULT_SUCCESS;
}

static bool backend_hardware_version(void *context, uint8_t payload[20])
{
    (void)context;
    if (payload == NULL) return false;

    /* Match Nordic DfuTransportSerial.getHardwareVersion():
     * Part, Variant, ROM size, RAM size, then ROM page size. */
    kuro_sdfu_write_u32_le(payload, NRF_FICR->INFO.PART);
    kuro_sdfu_write_u32_le(payload + 4, NRF_FICR->INFO.VARIANT);
    kuro_sdfu_write_u32_le(payload + 8, NRF_FICR->INFO.FLASH * 1024u);
    kuro_sdfu_write_u32_le(payload + 12, NRF_FICR->INFO.RAM * 1024u);
    kuro_sdfu_write_u32_le(payload + 16, NRF_FICR->CODEPAGESIZE);
    return true;
}

static bool backend_firmware_version(void *context, uint8_t index, uint8_t payload[13])
{
    const bootloader_settings_t *settings = NULL;
    bool softdevice_present;
    uint8_t application_index;
    (void)context;
    if (payload == NULL) return false;

    memset(payload, 0, 13);
    payload[0] = 0xFFu; /* NRF_DFU_FIRMWARE_TYPE_UNKNOWN. */

    /* Nordic's SDFU image numbering is fixed:
     *   0 = Bootloader (always present)
     *   1 = SoftDevice (when present)
     *   2 = Application (when present with a SoftDevice)
     * The settings page has no version field, but the Adafruit build
     * exports MK_BOOTLOADER_VERSION (also stored in
     * BOOTLOADER_VERSION_REGISTER). Report it so Programmer compares the
     * Bootloader independently of the SoftDevice. */
    if (index == 0u)
    {
        payload[0] = 2u; /* NRF_DFU_FIRMWARE_TYPE_BOOTLOADER. */
#ifndef MK_BOOTLOADER_VERSION
#define MK_BOOTLOADER_VERSION 0u
#endif
        kuro_sdfu_write_u32_le(payload + 1, MK_BOOTLOADER_VERSION);
        kuro_sdfu_write_u32_le(payload + 5, BOOTLOADER_REGION_START);
        kuro_sdfu_write_u32_le(payload + 9, DFU_BL_IMAGE_MAX_SIZE);
        return true;
    }

    softdevice_present = is_sd_existed();
    application_index = softdevice_present ? 2u : 1u;

    if (softdevice_present && index == 1u)
    {
        payload[0] = 0u; /* NRF_DFU_FIRMWARE_TYPE_SOFTDEVICE. */
        kuro_sdfu_write_u32_le(payload + 1, SD_VERSION_GET(MBR_SIZE));
        kuro_sdfu_write_u32_le(payload + 5, MBR_SIZE);
        kuro_sdfu_write_u32_le(payload + 9, SD_SIZE_GET(MBR_SIZE));
        return true;
    }

    /* This legacy settings structure does not retain the bootloader version.
     * Nordic image 0 is therefore reported as UNKNOWN rather than mislabelled
     * as the application. The application is image 2 with an SD, otherwise 1. */
    if (index != application_index)
        return true;

    bootloader_util_settings_get(&settings);
    if ((settings != NULL) && (settings->bank_0 == BANK_VALID_APP) &&
        (settings->bank_0_size != 0u))
    {
        payload[0] = 1u; /* NRF_DFU_FIRMWARE_TYPE_APPLICATION. */
        kuro_sdfu_write_u32_le(payload + 1, 0u); /* Legacy settings omit app version. */
        kuro_sdfu_write_u32_le(payload + 5, DFU_BANK_0_REGION_START);
        kuro_sdfu_write_u32_le(payload + 9, settings->bank_0_size);
    }
    return true;
}

static bool backend_abort(void *context, uint8_t type)
{
    (void)context;
    (void)type;
    /* The upstream DFU API's reset path safely discards an incomplete update
     * and restarts in the bootloader. Abort is intentionally fire-and-forget. */
    if (m_update_started) dfu_reset();
    m_update_started = 0;
    m_activation_pending = 0;
    m_reset_pending = 0;
    m_terminal_response_queued = 0;
    m_terminal_transfer_inflight = 0;
    m_command_size = 0;
    m_command_received = 0;
    m_command_committed_size = 0;
    m_command_committed_crc32 = 0;
    m_total_image_size = 0;
    m_data_offset = 0;
    m_data_crc_state = 0xFFFFFFFFu;
    m_data_committed_offset = 0;
    m_data_committed_crc_state = 0xFFFFFFFFu;
    return true;
}

static void session_init(void)
{
    const kuro_sdfu_backend_t backend = {
        .select = backend_select,
        .create = backend_create,
        .create_failure_result = backend_create_failure_result,
        .write = backend_write,
        .write_failure_result = backend_write_failure_result,
        .execute = backend_execute,
        .abort = backend_abort,
        .get_hardware_version = backend_hardware_version,
        .get_firmware_version = backend_firmware_version,
        .context = NULL,
        .max_data_object_size = SDFU_DATA_OBJECT_SIZE,
        .serial_mtu = SDFU_SERIAL_MTU
    };
    kuro_sdfu_object_session_init(&m_session, &backend);
}

static void process_sdfu_packet(const uint8_t *packet, uint32_t length)
{
    uint8_t response[24];
    size_t response_length;
    bool transient_probe = false;
    bool set_prn = (packet != NULL) && (length == 3u) &&
                   (packet[0] == KURO_SDFU_OP_SET_PRN);

    if (set_prn)
    {
        /* Set PRN starts/restarts the host transport session. Reset only the
         * protocol bookkeeping; keep the backend's Execute-committed image
         * offset/CRC so OpenDFU can Select and resume without Abort. */
        session_init();
        m_session_active = 1;
    }
    else if (!m_session_active)
    {
        /* The USB callback only queues a frame after seeing a valid session
         * opener. Keep that decision across all frames queued behind it. */
        if (!m_rx_session_pending &&
            !kuro_sdfu_is_session_start(packet, length))
            return;
        session_init();
        transient_probe = true;
    }

    response_length = kuro_sdfu_object_process(&m_session, packet, length,
                                               response, sizeof(response));
    if (response_length != 0)
        tx_queue(response, (uint32_t)response_length);
    else
    {
        response_length = kuro_sdfu_object_take_prn_response(
            &m_session, response, sizeof(response));
        if (response_length != 0)
            tx_queue(response, (uint32_t)response_length);
    }

    if ((length == 1u) && (packet[0] == KURO_SDFU_OP_ABORT))
        m_session_active = 0;
    else if (transient_probe)
        memset(&m_session, 0, sizeof(m_session));
}

static void process_sdfu_rx_queue(void *p_event_data, uint16_t event_size)
{
    (void)p_event_data;
    (void)event_size;

    for (;;)
    {
        uint8_t nested;
        uint8_t slot;
        uint16_t length;

        app_util_critical_region_enter(&nested);
        if (m_rx_count == 0u)
        {
            m_rx_event_scheduled = 0;
            m_rx_session_pending = 0;
            app_util_critical_region_exit(nested);
            return;
        }
        slot = m_rx_head;
        length = m_rx_queue[slot].length;
        app_util_critical_region_exit(nested);

        /* Match Nordic OpenDFU: decode/queue in the transport callback, then
         * run DFU state changes, timer operations and flash writes from the
         * application scheduler context. */
        process_sdfu_packet(m_rx_queue[slot].packet, length);

        app_util_critical_region_enter(&nested);
        m_rx_head = (uint8_t)((m_rx_head + 1u) % SDFU_RX_QUEUE_DEPTH);
        --m_rx_count;
        app_util_critical_region_exit(nested);
    }
}

bool kuro_nordic_sdfu_rx(const uint8_t *packet, uint32_t length)
{
    uint8_t nested;
    uint8_t slot;
    bool opener;
    bool schedule = false;
    uint32_t err_code;

    if ((packet == NULL) || (length == 0u) ||
        (length > SDFU_RX_PACKET_CAPACITY))
        return false;

    opener = kuro_sdfu_is_session_start(packet, length);

    app_util_critical_region_enter(&nested);
    if (!m_session_active && !m_rx_session_pending && !opener)
    {
        app_util_critical_region_exit(nested);
        return false;
    }

    /* Four slots mirror the upstream serial transport's four-buffer queue.
     * On exhaustion, consume/drop the frame just as the upstream transport
     * drops a packet when its queue cannot allocate another element. */
    if (m_rx_count >= SDFU_RX_QUEUE_DEPTH)
    {
        app_util_critical_region_exit(nested);
        return true;
    }

    slot = m_rx_tail;
    memcpy(m_rx_queue[slot].packet, packet, length);
    m_rx_queue[slot].length = (uint16_t)length;
    m_rx_tail = (uint8_t)((m_rx_tail + 1u) % SDFU_RX_QUEUE_DEPTH);
    ++m_rx_count;

    if (opener)
        m_rx_session_pending = 1u;
    if (!m_rx_event_scheduled)
    {
        m_rx_event_scheduled = 1u;
        schedule = true;
    }
    app_util_critical_region_exit(nested);

    if (schedule)
    {
        err_code = app_sched_event_put(NULL, 0, process_sdfu_rx_queue);
        if (err_code != NRF_SUCCESS)
        {
            app_util_critical_region_enter(&nested);
            m_rx_head = m_rx_tail;
            m_rx_count = 0u;
            m_rx_event_scheduled = 0u;
            m_rx_session_pending = 0u;
            app_util_critical_region_exit(nested);
        }
    }
    return true;
}

void kuro_nordic_sdfu_tx_done(void)
{
    /* SLIP completion means the complete frame is in the CDC FIFO, not that
     * USB IN has started. TinyUSB only auto-flushes a full 64-byte FS packet,
     * while Nordic info/object replies are commonly shorter. Explicitly flush
     * every completed response or the host will wait forever on small replies. */
    if (m_activation_pending || m_reset_pending)
    {
        m_terminal_response_queued = 1;
        m_terminal_transfer_inflight = (tud_cdc_n_write_flush(0) != 0);
    }
    else
    {
        (void)tud_cdc_n_write_flush(0);
    }
    tx_done();
}

static void terminal_response_complete(void)
{
    m_terminal_response_queued = 0;
    m_terminal_transfer_inflight = 0;
    if (m_reset_pending)
    {
        m_reset_pending = 0;
        m_update_started = 0;
        dfu_reset();
        return;
    }
    if (m_activation_pending)
    {
        m_activation_pending = 0;
        if (dfu_image_activate() == NRF_SUCCESS)
            m_update_started = 0;
        else
        {
            m_update_started = 0;
            dfu_reset();
        }
    }
}

void kuro_nordic_sdfu_cdc_tx_complete(void)
{
    uint32_t flushed;
    if (m_terminal_response_queued)
    {
        if (m_terminal_transfer_inflight)
        {
            terminal_response_complete();
        }
        else
        {
            /* A previous CDC transfer may have been active when the response
             * was queued. Start the queued response now and wait for its own
             * completion. If nothing remains, the response was already part
             * of the completed transfer and it is safe to proceed. */
            flushed = tud_cdc_n_write_flush(0);
            if (flushed != 0)
                m_terminal_transfer_inflight = 1;
            else
                terminal_response_complete();
        }
    }

    /* hci_slip_write() can fill TinyUSB's CDC FIFO before a whole SLIP frame
     * is queued. Continue it after each USB IN completion; otherwise TX_DONE
     * never fires and the Nordic host waits forever for the response. */
    hci_slip_tx_continue();
}

void kuro_nordic_sdfu_tx_available(void)
{
    /* An HCI frame/ACK released the shared SLIP transmitter; retry any
     * queued Nordic response. This is not proof that the Nordic response
     * itself has completed, so activation must not happen here. */
    tx_try();
}

void kuro_nordic_sdfu_close(void)
{
    /* An interrupted flash transaction must not leave the single-bank DFU
     * backend stuck in RX_DATA_PKT. Reboot through its normal recovery path. */
    if (m_update_started)
        dfu_reset();

    /* A closed USB session must not leak object offsets, CRC state, or
     * update flags into the next CDC connection. */
    memset(&m_session, 0, sizeof(m_session));
    m_session_active = 0;
    {
        uint8_t nested;
        app_util_critical_region_enter(&nested);
        m_rx_head = m_rx_tail;
        m_rx_count = 0u;
        m_rx_session_pending = 0u;
        app_util_critical_region_exit(nested);
    }
    m_command_size = 0;
    m_command_received = 0;
    m_command_committed_size = 0;
    m_command_committed_crc32 = 0;
    m_total_image_size = 0;
    m_data_offset = 0;
    m_data_crc_state = 0xFFFFFFFFu;
    m_data_committed_offset = 0;
    m_data_committed_crc_state = 0xFFFFFFFFu;
    m_update_started = 0;
    m_tx_pending = 0;
    m_tx_inflight = 0;
    m_tx_length = 0;
    m_activation_pending = 0;
    m_reset_pending = 0;
    m_terminal_response_queued = 0;
    m_terminal_transfer_inflight = 0;
}
