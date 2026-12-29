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
    '''uint32_t dfu_data_pkt_handle(dfu_update_packet_t * p_packet);''',
    '''/* Complete the already-validated Nordic INIT object without feeding it
 * through the legacy protobuf init-packet parser. */
uint32_t dfu_nordic_init_complete(void);

/* Rewind the native byte counter when OpenDFU recreates an uncommitted object. */
uint32_t dfu_nordic_data_rewind(uint32_t offset);

/* Nordic SDFU wrapper around the native Adafruit/Nordic data handler. */
uint32_t dfu_nordic_data_write(uint32_t offset, uint32_t * p_data, uint32_t data_length);

uint32_t dfu_data_pkt_handle(dfu_update_packet_t * p_packet);'''
)

replace_once(
    "lib/sdk11/components/libraries/bootloader_dfu/dfu_single_bank.c",
    '''uint32_t dfu_data_pkt_handle(dfu_update_packet_t * p_packet)
{''',
    '''/* The Nordic INIT object has already been parsed and validated by the
 * adapter. Mirror the state/timer transition made by the legacy
 * dfu_init_pkt_handle() + dfu_init_pkt_complete() path, without re-parsing
 * the legacy init packet buffer. */
uint32_t dfu_nordic_init_complete(void)
{
    uint32_t err_code;

    if (m_dfu_state != DFU_STATE_RDY)
        return NRF_ERROR_INVALID_STATE;

    if (IMAGE_WRITE_IN_PROGRESS())
        return NRF_ERROR_INVALID_STATE;

    err_code = dfu_timer_restart();
    VERIFY_SUCCESS(err_code);

    m_init_packet_length = 0;
    m_data_received = 0;
    m_dfu_state = DFU_STATE_RX_DATA_PKT;
    return NRF_SUCCESS;
}

/* OpenDFU may recreate an object after a failed PRN/explicit checksum.
 * Restore the native DFU byte counter to the last Execute-committed offset
 * before the adapter erases and rewrites that object's flash pages. */
uint32_t dfu_nordic_data_rewind(uint32_t offset)
{
    if (m_dfu_state != DFU_STATE_RX_DATA_PKT)
        return NRF_ERROR_INVALID_STATE;
    if (((offset & 3u) != 0u) || (offset > m_data_received) ||
        (offset > m_image_size))
        return NRF_ERROR_INVALID_PARAM;

    m_data_received = offset;
    return NRF_SUCCESS;
}

/* Route Nordic object writes through the native DFU data handler. Nordic
 * OpenDFU treats NRF_ERROR_INVALID_LENGTH as the normal result for a
 * non-final image packet; the object protocol itself reports WRITE success
 * unless the underlying native handler returns a real error. */
uint32_t dfu_nordic_data_write(uint32_t offset, uint32_t * p_data, uint32_t data_length)
{
    dfu_update_packet_t packet;
    uint32_t result;

    if ((p_data == NULL) || (data_length == 0u) ||
        ((data_length & 3u) != 0u) ||
        (offset != m_data_received))
        return NRF_ERROR_INVALID_PARAM;

    memset(&packet, 0, sizeof(packet));
    packet.packet_type = DATA_PACKET;
    packet.params.data_packet.p_data_packet = p_data;
    packet.params.data_packet.packet_length = data_length / sizeof(uint32_t);

    result = dfu_data_pkt_handle(&packet);
    /* The upstream serial transport deliberately ignores this return value
     * for DATA_PACKET because the legacy handler uses INVALID_LENGTH to mean
     * "more image bytes are expected". Preserve that exact behavior here. */
    return (result == NRF_ERROR_INVALID_LENGTH) ? NRF_SUCCESS : result;
}

uint32_t dfu_data_pkt_handle(dfu_update_packet_t * p_packet)
{'''
)
print("Integrated Nordic SDFU with the existing serial transport and shared SLIP layer.")
