#!/usr/bin/env python3
"""Prepare a HEX source for Adafruit's UF2 bootloader updater.

Keep APPROTECT enabled in the distributable full HEX. The Adafruit 0.11.0
UF2 bootloader-update path accepts only the UICR block at 0x10001000, where
it validates BOOT_START and MBR_PARAMS_PAGE. It rejects a separate block at
0x10001200. The customized bootloader's first-boot routine programs
UICR.APPROTECT itself, so omit that page from UF2 only; do not weaken protection.
"""
from __future__ import annotations

import sys
from pathlib import Path
from intelhex import IntelHex

APPROTECT_UICR_START = 0x10001200
APPROTECT_UICR_END = 0x10001300
APPROTECT_UICR_WORD = 0x10001208
BOOT_UICR_BOOT_START = 0x10001014
BOOT_UICR_MBR_PARAMS = 0x10001018


def prepare_uf2_hex(input_path: str | Path, output_path: str | Path) -> None:
    image = IntelHex(str(input_path))

    # Require the protected full HEX as input. This prevents silently producing
    # an unprotected image if the finalization step regresses.
    if image[APPROTECT_UICR_WORD] != 0x00:
        raise ValueError("full HEX must retain UICR.APPROTECT=0x00")

    # Preserve and verify the exact UICR values required by Adafruit's updater.
    expected_uicr = {
        BOOT_UICR_BOOT_START: 0x000F4000,
        BOOT_UICR_MBR_PARAMS: 0x000FE000,
    }
    for address, expected in expected_uicr.items():
        actual = int.from_bytes(bytes(image[address + i] for i in range(4)), "little")
        if actual != expected:
            raise ValueError(
                f"UICR value at 0x{address:08X} is 0x{actual:08X}; "
                f"expected 0x{expected:08X}"
            )

    # UF2 updater will set APPROTECT during the new bootloader's first boot.
    for address in list(image.addresses()):
        if APPROTECT_UICR_START <= address < APPROTECT_UICR_END:
            del image[address]

    if any(APPROTECT_UICR_START <= address < APPROTECT_UICR_END
           for address in image.addresses()):
        raise RuntimeError("unsupported APPROTECT UICR page remains in UF2 source")

    image.write_hex_file(str(output_path), byte_count=16)


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("usage: prepare_uf2_hex.py INPUT.hex OUTPUT-uf2-source.hex")
    prepare_uf2_hex(sys.argv[1], sys.argv[2])
    print("Prepared UF2 source: retained required bootloader UICR; APPROTECT remains enforced at first boot.")


if __name__ == "__main__":
    main()
