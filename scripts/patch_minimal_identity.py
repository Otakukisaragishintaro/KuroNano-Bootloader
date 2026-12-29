#!/usr/bin/env python3
"""Minimal KuroNano identity patch for the stock Adafruit nice!nano bootloader."""
from pathlib import Path

path = Path("src/boards/nice_nano/board.h")
source = path.read_text(encoding="utf-8")

replacements = {
    '#define BLEDIS_MODEL        "nice!nano"': '#define BLEDIS_MODEL        "KuroNano PM"',
    '#define UF2_PRODUCT_NAME      "nice!nano"': '#define UF2_PRODUCT_NAME      "KuroNano PM"',
    '#define UF2_VOLUME_LABEL      "NICENANO"': '#define UF2_VOLUME_LABEL      "KURONANO"',
}
for old, new in replacements.items():
    if source.count(old) != 1:
        raise SystemExit(f"Expected exactly one stock definition: {old}")
    source = source.replace(old, new, 1)

# Intentionally retain stock nice!nano VID/PID, UF2_BOARD_ID and all board settings.
path.write_text(source, encoding="utf-8")
print("Minimal identity patch applied: KURONANO / KuroNano PM; stock USB and UF2 identity retained.")
