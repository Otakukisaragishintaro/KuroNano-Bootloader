#!/usr/bin/env python3
"""Fail the CI build if the nRF52840 bootloader exceeds its fixed FLASH region.

The Adafruit nice_nano linker script reserves 38 KiB for executable bootloader
FLASH (0xF4000..0xFD800). BOOTLOADER_CONFIG is a separate 2 KiB region and is
not part of this budget.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

FLASH_LIMIT = 0x9800  # 38 KiB, matching linker/nrf52840.ld


def main() -> int:
    if len(sys.argv) != 2:
        print(f"Usage: {Path(sys.argv[0]).name} <bootloader.elf>", file=sys.stderr)
        return 2

    elf = Path(sys.argv[1])
    if not elf.is_file():
        print(f"ELF not found: {elf}", file=sys.stderr)
        return 2

    result = subprocess.run(
        ["arm-none-eabi-nm", "-P", "--defined-only", str(elf)],
        check=True,
        capture_output=True,
        text=True,
    )

    symbols: dict[str, int] = {}
    for line in result.stdout.splitlines():
        fields = line.split()
        if len(fields) >= 3 and fields[0] in {
            "CodeFlashUsed", "DataInitFlashUsed", "TotalFlashUsed"
        }:
            try:
                symbols[fields[0]] = int(fields[2], 16)
            except ValueError:
                pass

    required = {"CodeFlashUsed", "DataInitFlashUsed", "TotalFlashUsed"}
    missing = required - symbols.keys()
    if missing:
        print(
            "Could not read linker FLASH accounting symbols: "
            + ", ".join(sorted(missing)),
            file=sys.stderr,
        )
        return 1

    code = symbols["CodeFlashUsed"]
    data = symbols["DataInitFlashUsed"]
    total = symbols["TotalFlashUsed"]
    print(f"Bootloader code: {code} bytes")
    print(f"Flash load data: {data} bytes")
    print(f"Total FLASH use: {total}/{FLASH_LIMIT} bytes ({total / FLASH_LIMIT:.1%})")

    if total > FLASH_LIMIT:
        print(
            f"ERROR: bootloader exceeds its fixed 38 KiB FLASH region by "
            f"{total - FLASH_LIMIT} bytes.",
            file=sys.stderr,
        )
        return 1

    print(f"Remaining FLASH budget: {FLASH_LIMIT - total} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
