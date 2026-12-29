#!/usr/bin/env python3
"""Apply the previously agreed kuro?nano identity to stock Adafruit nice!nano."""
from pathlib import Path

path = Path("src/boards/nice_nano/board.h")
source = path.read_text(encoding="utf-8")
replacements = {
    '#define BLEDIS_MODEL        "nice!nano"': '#define BLEDIS_MODEL        "kuro?nano"',
    '#define UF2_PRODUCT_NAME      "nice!nano"': '#define UF2_PRODUCT_NAME      "kuro?nano"',
    '#define UF2_VOLUME_LABEL      "NICENANO"': '#define UF2_VOLUME_LABEL      "KURONANO"',
    '#define USB_DESC_VID          0x239A': '#define USB_DESC_VID          0x239A',
    '#define USB_DESC_UF2_PID      0x00B3': '#define USB_DESC_UF2_PID      0x00B3',
    '#define USB_DESC_CDC_ONLY_PID 0x00B3': '#define USB_DESC_CDC_ONLY_PID 0x00B3',
}
for old, new in replacements.items():
    if source.count(old) != 1:
        raise SystemExit(f"Expected exactly one stock definition: {old}")
    source = source.replace(old, new, 1)

# Keep UF2_BOARD_ID unchanged for stock nice!nano update compatibility.
path.write_text(source, encoding="utf-8")
print("Set USB/BLE product name to kuro?nano, volume label to KURONANO, and USB VID:PID to stock nice!nano 239A:00B3.")
