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

# The upstream checkout is pinned to tag 0.11.0, so its git-describe version
# remains 0.11.0 even for this customized 1.0.0 firmware. The device reports
# MK_BOOTLOADER_VERSION through Nordic SDFU firmware-info index 0; keep that
# reported version aligned with this repository's VERSION file so Programmer
# can distinguish the customized bootloader from the stock 0.11.0 image.
replace_once(
    "CMakeLists.txt",
    '''math(EXPR MK_BOOTLOADER_VERSION "((\${RELEASE_VERSION_MAJOR} << 16) | (\${RELEASE_VERSION_MINOR} << 8) | \${RELEASE_VERSION_PATCH})")''',
    '''set(MK_BOOTLOADER_VERSION 65536) # kuro?nano 1.0.0 (0x00010000)'''
)
print("Integrated Nordic SDFU and set the reported Bootloader version to kuro?nano 1.0.0.")
