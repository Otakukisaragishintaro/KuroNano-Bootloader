#!/usr/bin/env python3
"""Wire the Nordic SDFU adapter into the existing Adafruit USB Serial DFU path."""
from pathlib import Path

def replace_once(path: str, old: str, new: str) -> None:
    p = Path(path)
    source = p.read_text(encoding="utf-8")
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{path}: expected one patch anchor, found {count}")
    p.write_text(source.replace(old, new, 1), encoding="utf-8")

replace_once(
    "CMakeLists.txt",
    '''  src/dfu_init.c
  src/flash_nrf5x.c''',
    '''  src/dfu_init.c
  firmware/nordic_init_parser.c
  firmware/nordic_sdfu_wire.c
  firmware/nordic_sdfu_object.c
  firmware/nordic_sdfu_adapter.c
  firmware/nordic_sdfu_usb_callback.c
  src/flash_nrf5x.c'''
)
replace_once(
    "CMakeLists.txt",
    '''target_include_directories(bootloader PUBLIC
  src
  src/boards''',
    '''target_include_directories(bootloader PUBLIC
  src
  firmware
  src/boards'''
)
replace_once(
    "lib/sdk11/components/libraries/bootloader_dfu/dfu_transport_serial.c",
    '''#include "boards.h"''',
    '''#include "boards.h"
#include "nordic_sdfu_adapter.h"'''
)
replace_once(
    "lib/sdk11/components/libraries/bootloader_dfu/dfu_transport_serial.c",
    '''    err_code = hci_transport_evt_handler_reg(rpc_transport_event_handler);
    APP_ERROR_CHECK(err_code);

    return NRF_SUCCESS;''',
    '''    err_code = hci_transport_evt_handler_reg(rpc_transport_event_handler);
    APP_ERROR_CHECK(err_code);

    /* Share the existing USB CDC SLIP decoder; raw frames are intercepted
     * only after an unambiguous Protocol Version or Set PRN opener. */
    err_code = hci_transport_raw_rx_handler_reg(kuro_nordic_sdfu_rx);
    APP_ERROR_CHECK(err_code);
    err_code = hci_transport_raw_tx_done_handler_reg(kuro_nordic_sdfu_tx_done);
    APP_ERROR_CHECK(err_code);
    err_code = hci_transport_raw_tx_available_handler_reg(kuro_nordic_sdfu_tx_available);
    APP_ERROR_CHECK(err_code);

    return NRF_SUCCESS;'''
)
replace_once(
    "lib/sdk11/components/libraries/bootloader_dfu/dfu_transport_serial.c",
    '''uint32_t dfu_transport_serial_close(void)
{
    // Remove all buffered packets.''',
    '''uint32_t dfu_transport_serial_close(void)
{
    kuro_nordic_sdfu_close();

    // Remove all buffered packets.'''
)
replace_once(
    "lib/sdk11/components/libraries/bootloader_dfu/dfu.h",
    '''/* Direct Nordic SDFU state transition after its INIT metadata has been prevalidated. */
uint32_t dfu_nordic_init_complete(void);
uint32_t dfu_data_pkt_handle(dfu_update_packet_t * p_packet);''',
    '''/* Direct data-object write bridge for Nordic USB SDFU. */
uint32_t dfu_nordic_data_write(uint32_t offset, uint32_t * p_data, uint32_t data_length);

uint32_t dfu_data_pkt_handle(dfu_update_packet_t * p_packet);'''
)
replace_once(
    "lib/sdk11/components/libraries/bootloader_dfu/dfu_single_bank.c",
    '''/* Nordic INIT metadata is parsed and validated by the adapter rather than
 * copied into Adafruit's legacy 128-byte INIT packet buffer. The start handler
 * prepares the staging area and leaves the DFU state at RDY; complete the
 * equivalent legacy transition here before accepting DATA objects. */
uint32_t dfu_nordic_init_complete(void)
{
    if (m_dfu_state != DFU_STATE_RDY)
        return NRF_ERROR_INVALID_STATE;

    if (IMAGE_WRITE_IN_PROGRESS())
        return NRF_ERROR_INVALID_STATE;

    m_data_received = 0;
    m_dfu_state = DFU_STATE_RX_DATA_PKT;
    return NRF_SUCCESS;
}

uint32_t dfu_data_pkt_handle(dfu_update_packet_t * p_packet)
{''',
    '''/* Nordic SDFU data writes are already framed and bounded by the Nordic
 * Object layer. Keep the Adafruit page-cache and image state/validator, but
 * bypass the legacy packet handler's non-final NRF_ERROR_INVALID_LENGTH
 * return convention and its unrelated packet callback machinery. */
uint32_t dfu_nordic_data_write(uint32_t offset, uint32_t * p_data, uint32_t data_length)
{
    uint32_t err_code;

    if ((p_data == NULL) || (data_length == 0u) ||
        ((data_length & 3u) != 0u) ||
        (((uintptr_t)p_data & 3u) != 0u) ||
        (offset != m_data_received))
        return NRF_ERROR_INVALID_PARAM;

    if (m_dfu_state != DFU_STATE_RX_DATA_PKT)
        return NRF_ERROR_INVALID_STATE;

    if ((m_data_received > m_image_size) ||
        (data_length > (m_image_size - m_data_received)))
        return NRF_ERROR_DATA_SIZE;

    /* Keep the same peer-activity timeout and data-completion callback
     * semantics as dfu_data_pkt_handle(). The callback is part of the legacy
     * bank module contract even though Nordic SDFU does not wait on it. */
    err_code = dfu_timer_restart();
    if (err_code != NRF_SUCCESS)
        return err_code;

    flash_nrf5x_write(DFU_BANK_0_REGION_START + m_data_received,
                      p_data, data_length, false);
    pstorage_callback_handler(mp_storage_handle_active, PSTORAGE_STORE_OP_CODE,
                               NRF_SUCCESS, (uint8_t *)p_data, data_length);
    m_data_received += data_length;
    return NRF_SUCCESS;
}

uint32_t dfu_data_pkt_handle(dfu_update_packet_t * p_packet)
{'''
)
print("Integrated Nordic SDFU with the existing serial transport and shared SLIP layer.")
