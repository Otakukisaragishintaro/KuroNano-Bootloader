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
     * only after the Nordic Serial DFU session's unambiguous Set PRN opener. */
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
# Notify the raw sender after either a raw frame or a completed HCI frame so
# a response deferred behind an already-active HCI transmission can proceed.
replace_once(
    "lib/sdk/components/libraries/hci/hci_transport.c",
    '''            else
            {
                tx_sm_event_handle(TX_EVENT_SLIP_TX_DONE);
            }
            break;''',
    '''            else
            {
                tx_sm_event_handle(TX_EVENT_SLIP_TX_DONE);
                if (m_raw_tx_done_handler != NULL)
                    m_raw_tx_done_handler();
            }
            break;'''
)
print("Integrated Nordic SDFU with the existing serial transport and shared SLIP layer.")
