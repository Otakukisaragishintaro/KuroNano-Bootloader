#!/usr/bin/env python3
"""Patch only the user-visible kuro?nano product/model names.

USB VID/PID, USB interface descriptors, UF2 volume label, and UF2 board ID
remain exactly as defined by the upstream nice!nano v2 board configuration.
"""
from pathlib import Path

path = Path("src/boards/nice_nano/board.h")
source = path.read_text(encoding="utf-8")

replacements = {
    '#define BLEDIS_MODEL        "nice!nano"': '#define BLEDIS_MODEL        "kuro?nano"',
    '#define UF2_PRODUCT_NAME      "nice!nano"': '#define UF2_PRODUCT_NAME      "kuro?nano"',
}
for old, new in replacements.items():
    if old not in source:
        raise SystemExit(f"Expected board definition not found: {old}")
    source = source.replace(old, new, 1)

path.write_text(source, encoding="utf-8")
print("Set BLE model and UF2 product name to kuro?nano; preserved upstream USB and UF2 identity.")
