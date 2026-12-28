#!/usr/bin/env python3
"""Change only the user-visible USB/BLE product name; preserve board identity."""
from pathlib import Path

path = Path("src/boards/nice_nano/board.h")
source = path.read_text(encoding="utf-8")

replacements = {
    '#define BLEDIS_MODEL        "nice!nano"': '#define BLEDIS_MODEL        "kuro?nano"',
    '#define UF2_PRODUCT_NAME      "nice!nano"': '#define UF2_PRODUCT_NAME      "kuro?nano"',
}
for old, new in replacements.items():
    if old not in source:
        raise SystemExit(f"Expected identity definition not found: {old}")
    source = source.replace(old, new, 1)

# Intentionally keep UF2_VOLUME_LABEL and UF2_BOARD_ID unchanged.
# The board ID is part of UF2 compatibility/update matching; changing it can
# break seamless updates using the stock nice!nano bootloader.
path.write_text(source, encoding="utf-8")
print('Set USB UF2 product and BLE model name to "kuro?nano"; preserved UF2 board identity.')
