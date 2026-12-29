#!/usr/bin/env python3
"""Prepare a HEX input for Adafruit's UF2 bootloader updater.

The complete Nordic HEX retains UICR.APPROTECT at 0x10001208. Adafruit
0.11.0's UF2 bootloader-update path accepts only the UICR block beginning at
0x10001000 (used to validate BOOT_START and MBR_PARAMS_PAGE). A separate UF2
block at 0x10001200 is rejected as an unsupported target address. Remove that
UICR page only from the UF2 source; never modify the distributable full HEX.
"""
from __future__ import annotations

import sys
from pathlib import Path
from intelhex import IntelHex

APPROTECT_UICR_START = 0x10001200
APPROTECT_UICR_END = 0x10001300
BOOT_UICR_BOOT_START = 0x10001014
BOOT_UICR_MBR_PARAMS = 0x10001018
APPROTECT_UICR_ADDRESS = 0x10001208


def prepare_uf2_hex(input_path: str | Path, output_path: str | Path) -> None:
    image = IntelHex(str(input_path))

    # Refuse to create an unprotected UF2 source from an unexpected HEX.
    if image[APPROTECT_UICR_ADDRESS] != 0x00:
        raise ValueError("full HEX does not contain the required APPROTECT=0x00 setting")

    # Keep the bootloader/MBR UICR block required by Adafruit's updater.
    for required in (BOOT_UICR_BOOT_START, BOOT_UICR_MBR_PARAMS):
        if required not in image:
            raise ValueError(f"required bootloader UICR address 0x{required:08X} is missing")

    # APPROTECT is retained in the full HEX but is not a supported UF2 target.
    for address in list(image.addresses()):
        if APPROTECT_UICR_START <= address < APPROTECT_UICR_END:
            del image[address]

    if any(APPROTECT_UICR_START <= address < APPROTECT_UICR_END
           for address in image.addresses()):
        raise RuntimeError("APPROTECT UICR data remains in UF2 source")

    image.write_hex_file(str(output_path), byte_count=16)


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("usage: prepare_uf2_hex.py INPUT.hex OUTPUT-uf2-source.hex")
    prepare_uf2_hex(sys.argv[1], sys.argv[2])
    print("Prepared UF2 HEX: retained bootloader UICR; excluded unsupported APPROTECT UICR page.")


if __name__ == "__main__":
    main()
