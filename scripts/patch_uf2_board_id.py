#!/usr/bin/env python3
"""Create the post-migration UF2 variant from the stock-transition UF2.

The transition image advertises the legacy nice!nano board ID so an unmodified
stock bootloader accepts the first update. Once the Nordic-identity bootloader
is installed, subsequent UF2 updates must advertise its new board ID instead.
Only the bootloaderConfig board-ID value inside the UF2 payload is changed.
"""
from __future__ import annotations
import struct
import sys
from pathlib import Path

LEGACY_ID = 0x239A00B3
CURRENT_ID = 0x1915521F
BOOT_CONFIG_START = 0xFD800
BOOT_CONFIG_END = 0xFE000
BLOCK_SIZE = 512
HEADER_SIZE = 32

def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("usage: patch_uf2_board_id.py INPUT-transition.uf2 OUTPUT-current.uf2")
    src = Path(sys.argv[1]).read_bytes()
    if not src or len(src) % BLOCK_SIZE:
        raise SystemExit("input is not a complete 512-byte-block UF2")
    legacy = struct.pack("<I", LEGACY_ID)
    current = struct.pack("<I", CURRENT_ID)
    out = bytearray(src)
    patched = 0

    for pos in range(0, len(out), BLOCK_SIZE):
        block = out[pos:pos + BLOCK_SIZE]
        if (struct.unpack_from("<I", block, 0)[0] != 0x0A324655 or
            struct.unpack_from("<I", block, 4)[0] != 0x9E5D5157 or
            struct.unpack_from("<I", block, 508)[0] != 0x0AB16F30):
            raise SystemExit(f"invalid UF2 block at offset {pos}")
        address = struct.unpack_from("<I", block, 12)[0]
        payload_size = struct.unpack_from("<I", block, 16)[0]
        if payload_size > 476:
            raise SystemExit(f"invalid payload size in UF2 block at offset {pos}")
        if BOOT_CONFIG_START <= address < BOOT_CONFIG_END:
            start = pos + HEADER_SIZE
            end = start + payload_size
            payload = bytes(out[start:end])
            count = payload.count(legacy)
            if count:
                out[start:end] = payload.replace(legacy, current)
                patched += count

    if patched != 1:
        raise SystemExit(f"expected exactly one legacy board ID in bootloader config, patched {patched}")
    Path(sys.argv[2]).write_bytes(out)
    print("Created current-identity UF2: 0x1915521F (one bootloaderConfig entry updated)")

if __name__ == "__main__":
    main()
