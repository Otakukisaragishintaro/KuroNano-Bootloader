#!/usr/bin/env python3
"""Build one Adafruit-compatible UF2 containing APP and Bootloader blocks.

The nRF52840 0.11.0 GhostFAT writer uses one WriteState for the whole transfer.
Therefore all blocks must share one numBlocks value and a unique, contiguous
blockNo sequence, even when their family IDs differ.
"""
from __future__ import annotations

import argparse
import struct
from pathlib import Path

MAGIC0 = 0x0A324655
MAGIC1 = 0x9E5D5157
MAGIC_END = 0x0AB16F30
FLAG_NOFLASH = 0x00000001
FLAG_FAMILYID = 0x00002000
APP_BOARD_ID = 0x239A00B3
APP_FAMILY_ID = 0xADA52840
BOOT_FAMILY_ID = 0xD663823C
BLOCK_SIZE = 512
PAYLOAD_SIZE = 256
MAX_BLOCKS = (1024 * 1024 // PAYLOAD_SIZE) + 100

# Adafruit nRF52 Bootloader 0.11.0, nRF52840 / S140 6.1.1.
MBR_SIZE = 0x00001000
BOOTLOADER_START = 0x000F4000
BOOTLOADER_END = 0x000FE000  # MBR params page, exclusive
APP_DATA_RESERVED = 10 * 0x1000
USER_FLASH_END = BOOTLOADER_START - APP_DATA_RESERVED
BOOTLOADER_IMAGE_MAX_SIZE = BOOTLOADER_END - BOOTLOADER_START
BOOTLOADER_STAGING_START = USER_FLASH_END - BOOTLOADER_IMAGE_MAX_SIZE
UICR_BOOT_START = 0x10001000


class UF2Error(ValueError):
    pass


def _read_package(path: Path, expected_family: int, label: str) -> list[bytearray]:
    raw = path.read_bytes()
    if not raw or len(raw) % BLOCK_SIZE:
        raise UF2Error(f"{label}: file size must be a non-zero multiple of 512 bytes")

    blocks = [bytearray(raw[i:i + BLOCK_SIZE]) for i in range(0, len(raw), BLOCK_SIZE)]
    declared = None
    seen_numbers: set[int] = set()
    seen_addresses: set[int] = set()

    for index, block in enumerate(blocks):
        magic0, magic1, flags, target, payload, block_no, num_blocks, family, end = (
            struct.unpack_from("<8I", block, 0) + (struct.unpack_from("<I", block, 508)[0],)
        )
        if (magic0, magic1, end) != (MAGIC0, MAGIC1, MAGIC_END):
            raise UF2Error(f"{label}: invalid UF2 magic in physical block {index}")
        if flags & FLAG_NOFLASH or not flags & FLAG_FAMILYID:
            raise UF2Error(f"{label}: block {index} is not a flashable family-ID UF2 block")
        if family != expected_family:
            raise UF2Error(
                f"{label}: block {index} family 0x{family:08X}, expected 0x{expected_family:08X}"
            )
        if payload != PAYLOAD_SIZE or target % PAYLOAD_SIZE:
            raise UF2Error(f"{label}: block {index} must have 256-byte aligned payload/address")
        if declared is None:
            declared = num_blocks
        if num_blocks != declared:
            raise UF2Error(f"{label}: inconsistent numBlocks metadata")
        if block_no >= num_blocks or block_no in seen_numbers:
            raise UF2Error(f"{label}: invalid or duplicate blockNo {block_no}")
        if target in seen_addresses:
            raise UF2Error(f"{label}: duplicate target address 0x{target:08X}")
        seen_numbers.add(block_no)
        seen_addresses.add(target)

    if declared != len(blocks) or seen_numbers != set(range(len(blocks))):
        raise UF2Error(
            f"{label}: expected a complete package with blockNo 0..{len(blocks)-1}; "
            f"header declares {declared}"
        )
    return blocks


def _validate_app(blocks: list[bytearray]) -> None:
    for block in blocks:
        target = struct.unpack_from("<I", block, 12)[0]
        end = target + PAYLOAD_SIZE
        # MBR blocks are accepted because the stock writer deliberately skips them.
        if end <= MBR_SIZE:
            continue
        if target < MBR_SIZE or end > BOOTLOADER_STAGING_START:
            raise UF2Error(
                f"APP block 0x{target:08X}..0x{end:08X} is outside the safe APP range "
                f"or overlaps Bootloader staging at 0x{BOOTLOADER_STAGING_START:08X}"
            )


def _validate_bootloader(blocks: list[bytearray]) -> None:
    has_uicr = False
    has_bootloader_flash = False
    for block in blocks:
        target = struct.unpack_from("<I", block, 12)[0]
        if target == UICR_BOOT_START:
            has_uicr = True
            boot_addr, mbr_addr = struct.unpack_from("<II", block, 32 + 0x14)
            if boot_addr != BOOTLOADER_START or mbr_addr != BOOTLOADER_END:
                raise UF2Error(
                    f"Bootloader UICR values must be 0x{BOOTLOADER_START:08X} "
                    f"and 0x{BOOTLOADER_END:08X}"
                )
        elif target + PAYLOAD_SIZE <= MBR_SIZE:
            # The official 0.11.0 Bootloader UF2 includes MBR blocks when
            # generated from a merged HEX. ghostfat.c accepts these blocks
            # but deliberately skips writing them (targetAddr < USER_FLASH_START).
            # Keep them in the package so blockNo/numBlocks accounting stays intact.
            continue
        elif BOOTLOADER_START <= target and target + PAYLOAD_SIZE <= BOOTLOADER_END:
            has_bootloader_flash = True
        else:
            raise UF2Error(f"Bootloader block has unsupported target 0x{target:08X}")
    if not has_uicr or not has_bootloader_flash:
        raise UF2Error("Bootloader package must contain both bootloader flash and its UICR block")


def build_combined(app_path: Path, boot_path: Path, output_path: Path) -> int:
    # Accept the generic nRF52840 app family as well as KuroNano's board-specific ID.
    try:
        app = _read_package(app_path, APP_BOARD_ID, "APP")
    except UF2Error as board_error:
        try:
            app = _read_package(app_path, APP_FAMILY_ID, "APP")
        except UF2Error:
            raise board_error
    boot = _read_package(boot_path, BOOT_FAMILY_ID, "Bootloader")

    _validate_app(app)
    _validate_bootloader(boot)

    total = len(app) + len(boot)
    if total >= MAX_BLOCKS:
        raise UF2Error(
            f"combined package has {total} blocks; firmware accepts fewer than {MAX_BLOCKS}"
        )

    # The firmware tracks all blocks in one writtenMask. Give each source package
    # one contiguous global blockNo range and one shared numBlocks value.
    combined = []
    for global_no, source in enumerate(app + boot):
        block = bytearray(source)
        struct.pack_into("<II", block, 20, global_no, total)
        combined.append(block)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(b"".join(combined))

    # Re-parse output to guard against metadata/layout regressions.
    raw = output_path.read_bytes()
    assert len(raw) == total * BLOCK_SIZE
    for i in range(total):
        block = raw[i * BLOCK_SIZE:(i + 1) * BLOCK_SIZE]
        assert struct.unpack_from("<I", block, 20)[0] == i
        assert struct.unpack_from("<I", block, 24)[0] == total
    return total


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("app", type=Path, help="APP-only UF2 (board ID 0x239A00B3 or nRF52840 0xADA52840)")
    parser.add_argument("bootloader", type=Path, help="Bootloader-only UF2 (family ID 0xD663823C)")
    parser.add_argument("-o", "--output", type=Path, default=Path("KuroNano_FULL.uf2"))
    args = parser.parse_args()
    try:
        count = build_combined(args.app, args.bootloader, args.output)
    except (OSError, UF2Error) as exc:
        parser.error(str(exc))
    print(f"Created {args.output}: {count} unified UF2 blocks (APP first, Bootloader second).")


if __name__ == "__main__":
    main()
