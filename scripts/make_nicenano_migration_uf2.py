#!/usr/bin/env python3
"""Create a one-time UF2 for migrating stock nice!nano bootloaders to KuroNano.

The stock Adafruit updater validates the incoming image's CFG_BOOTLOADER_BOARD_ID
against the currently running USB VID/PID. This package keeps the KuroNano
firmware descriptors (1915:521F) but changes only that metadata field to the
stock nice!nano ID (239A:00B3), allowing the original bootloader to accept the
first migration. Do not use this package for later KuroNano-to-KuroNano updates.
"""
from pathlib import Path
import struct
import sys

UF2_BLOCK_SIZE = 512
UF2_MAGIC_START0 = 0x0A324655
UF2_MAGIC_START1 = 0x9E5D5157
UF2_MAGIC_END = 0x0AB16F30
UF2_FLAG_FAMILY_ID = 0x00002000
UF2_FAMILY_BOOT_ID = 0xD663823C

CFG_BOOTLOADER_BOARD_ID = 208  # configkeys.h
BOARD_ID_ADDRESS = 0x000FD820
BOARD_ID_VALUE_ADDRESS = BOARD_ID_ADDRESS + 4
STOCK_NICENANO_ID = 0x239A00B3
KURONANO_ID = 0x1915521F


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit("usage: make_nicenano_migration_uf2.py input.uf2 output.uf2")

    source = Path(sys.argv[1]).read_bytes()
    if not source or len(source) % UF2_BLOCK_SIZE:
        raise SystemExit("Input is not a complete UF2 block stream")

    blocks = [bytearray(source[i:i + UF2_BLOCK_SIZE])
              for i in range(0, len(source), UF2_BLOCK_SIZE)]
    matches = []

    for index, block in enumerate(blocks):
        magic0, magic1, flags, target, payload_size, block_no, total, family = (
            struct.unpack_from("<8I", block, 0)
        )
        magic_end = struct.unpack_from("<I", block, 508)[0]
        if (magic0, magic1, magic_end) != (
            UF2_MAGIC_START0, UF2_MAGIC_START1, UF2_MAGIC_END
        ):
            raise SystemExit(f"Invalid UF2 magic in block {index}")
        if not (flags & UF2_FLAG_FAMILY_ID) or family != UF2_FAMILY_BOOT_ID:
            raise SystemExit(f"Unexpected UF2 family/flags in block {index}")
        if payload_size != 256 or block_no != index or total != len(blocks):
            raise SystemExit(f"Invalid UF2 block metadata in block {index}")

        if target <= BOARD_ID_ADDRESS and BOARD_ID_VALUE_ADDRESS + 4 <= target + payload_size:
            key_offset = 32 + (BOARD_ID_ADDRESS - target)
            value_offset = 32 + (BOARD_ID_VALUE_ADDRESS - target)
            key = struct.unpack_from("<I", block, key_offset)[0]
            value = struct.unpack_from("<I", block, value_offset)[0]
            if key == CFG_BOOTLOADER_BOARD_ID:
                matches.append((index, value_offset, value))

    if len(matches) != 1:
        raise SystemExit(f"Expected one bootloader board-ID record, found {len(matches)}")

    index, value_offset, old_value = matches[0]
    if old_value != KURONANO_ID:
        raise SystemExit(
            f"Input board ID is 0x{old_value:08X}, expected KuroNano 0x{KURONANO_ID:08X}"
        )

    struct.pack_into("<I", blocks[index], value_offset, STOCK_NICENANO_ID)
    output = b"".join(blocks)
    Path(sys.argv[2]).write_bytes(output)

    # Verify the only changed bytes are the four-byte compatibility field.
    changed = [i for i, (a, b) in enumerate(zip(source, output)) if a != b]
    expected = index * UF2_BLOCK_SIZE + value_offset
    if changed != list(range(expected, expected + 4)):
        raise SystemExit("Unexpected UF2 changes outside the compatibility field")

    verify = struct.unpack_from("<I", blocks[index], value_offset)[0]
    if verify != STOCK_NICENANO_ID:
        raise SystemExit("Migration board-ID verification failed")

    print(
        f"Created one-time nice!nano migration UF2: block {index}, "
        f"board ID 0x{KURONANO_ID:08X} -> 0x{verify:08X}; "
        "firmware USB descriptors remain 1915:521F."
    )


if __name__ == "__main__":
    main()
