#!/usr/bin/env python3
"""Keep the first UF2 transition from stock nice!nano compatible.

The stock nice!nano bootloader validates the incoming bootloaderConfig board ID
against its current USB VID/PID (0x239A:0x00B3). This customized bootloader
changes its runtime USB identity to 0x1915:0x521F for Nordic Programmer. The
transition UF2 must therefore carry the legacy board ID in its bootloader
config block, and the customized UF2 updater must accept both legacy and new
IDs for subsequent updates.
"""
from pathlib import Path

LEGACY_BOARD_ID = "((0x239A << 16) | 0x00B3)"
NEW_BOARD_ID = "((USB_DESC_VID << 16) | USB_DESC_UF2_PID)"

def replace_once(path: str, old: str, new: str) -> None:
    p = Path(path)
    source = p.read_text(encoding="utf-8")
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{path}: expected one patch anchor, found {count}")
    p.write_text(source.replace(old, new, 1), encoding="utf-8")

replace_once(
    "src/boards/nice_nano/pinconfig.c",
    "208, (USB_DESC_VID << 16) | USB_DESC_UF2_PID, // BOOTLOADER_BOARD_ID = USB VID+PID, used for verification when updating bootloader via uf2",
    "208, ((0x239A << 16) | 0x00B3),              // BOOTLOADER_BOARD_ID: allow first update from stock nice!nano"
)

replace_once(
    "src/usb/uf2/ghostfat.c",
    """              if ( value == ((USB_DESC_VID << 16) | USB_DESC_UF2_PID) )
              {""",
    """              if ( (value == ((USB_DESC_VID << 16) | USB_DESC_UF2_PID)) ||
                   (value == ((0x239A << 16) | 0x00B3)) )
              {"""
)

print("UF2 transition compatibility: stock nice!nano ID accepted for first install; new ID accepted for later updates.")
