#!/usr/bin/env python3
"""Patch the upstream nice_nano board identity for kuro?nano and Nordic USB DFU."""
from pathlib import Path

path = Path("src/boards/nice_nano/board.h")
source = path.read_text(encoding="utf-8")

replacements = {
    '#define BLEDIS_MODEL        "nice!nano"': '#define BLEDIS_MODEL        "kuro?nano"',
    '#define UF2_PRODUCT_NAME      "nice!nano"': '#define UF2_PRODUCT_NAME      "kuro?nano"',
    # nRF Connect Programmer's nRF52840 USB SDFU device identity.
    # Keep the existing Nordic-compatible CDC/HCI-SLIP DFU transport.
    # No signed-image verification is enabled by this project.
    '#define USB_DESC_VID          0x239A': '#define USB_DESC_VID          0x1915',
    '#define USB_DESC_UF2_PID      0x00B3': '#define USB_DESC_UF2_PID      0x521F',
    '#define USB_DESC_CDC_ONLY_PID 0x00B3': '#define USB_DESC_CDC_ONLY_PID 0x521F',
}
for old, new in replacements.items():
    if old not in source:
        raise SystemExit(f"Expected board definition not found: {old}")
    source = source.replace(old, new, 1)

# Intentionally keep UF2_VOLUME_LABEL and UF2_BOARD_ID unchanged.
# The board ID is part of UF2 compatibility/update matching; changing it can
# break seamless updates using the stock nice!nano bootloader.
path.write_text(source, encoding="utf-8")
print(
    'Set product name to "kuro?nano" and Nordic DFU VID:PID to 1915:521F; '
    'preserved the nice!nano UF2 board identity.'
)
