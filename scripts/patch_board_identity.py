#!/usr/bin/env python3
"""Customize kuro?nano's product name and Programmer-compatible USB identity.

USB VID/PID, product/model name strings, and the UF2 virtual-disk volume
label are customized. USB interfaces, class/subclass/protocol descriptors,
endpoints, UF2 board ID, and UF2 family ID remain the upstream nice!nano values.
"""
from pathlib import Path

path = Path("src/boards/nice_nano/board.h")
source = path.read_text(encoding="utf-8")

replacements = {
    '#define BLEDIS_MODEL        "nice!nano"': '#define BLEDIS_MODEL        "kuro?nano"',
    '#define UF2_PRODUCT_NAME      "nice!nano"': '#define UF2_PRODUCT_NAME      "kuro?nano"',
    '#define UF2_VOLUME_LABEL      "NICENANO"': '#define UF2_VOLUME_LABEL      "KURONANO"',
    "#define USB_DESC_VID          0x239A": "#define USB_DESC_VID          0x1915",
    "#define USB_DESC_UF2_PID      0x00B3": "#define USB_DESC_UF2_PID      0x521F",
    "#define USB_DESC_CDC_ONLY_PID 0x00B3": "#define USB_DESC_CDC_ONLY_PID 0x521F",
}
for old, new in replacements.items():
    if old not in source:
        raise SystemExit(f"Expected upstream nice!nano definition not found: {old}")
    source = source.replace(old, new, 1)

path.write_text(source, encoding="utf-8")
print("Set kuro?nano names and Nordic Programmer USB VID/PID 0x1915:0x521F.")
print("Set UF2 virtual-disk volume label to KURONANO.")
print("Preserved USB interface descriptors, UF2 board ID, and UF2 family.")
