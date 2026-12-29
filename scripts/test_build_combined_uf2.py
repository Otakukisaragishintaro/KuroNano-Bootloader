#!/usr/bin/env python3
import struct
import tempfile
import unittest
from pathlib import Path

from build_combined_uf2 import (
    APP_BOARD_ID, BOOT_FAMILY_ID, BOOTLOADER_START, BOOTLOADER_END,
    BOOTLOADER_STAGING_START, MAGIC0, MAGIC1, MAGIC_END, FLAG_FAMILYID,
    PAYLOAD_SIZE, UICR_BOOT_START, UF2Error, build_combined,
)


def make_block(target, family, number, total, data=None):
    block = bytearray(512)
    struct.pack_into("<8I", block, 0, MAGIC0, MAGIC1, FLAG_FAMILYID, target,
                     PAYLOAD_SIZE, number, total, family)
    if data:
        block[32:32 + len(data)] = data
    struct.pack_into("<I", block, 508, MAGIC_END)
    return bytes(block)


class CombinedUF2Tests(unittest.TestCase):
    def test_combines_and_renumbers_both_families(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            app = root / "app.uf2"
            bl = root / "bl.uf2"
            out = root / "full.uf2"
            app.write_bytes(make_block(0x26000, APP_BOARD_ID, 0, 1))
            uicr = bytearray(256)
            struct.pack_into("<II", uicr, 0x14, BOOTLOADER_START, BOOTLOADER_END)
            bl.write_bytes(
                make_block(0x00000000, BOOT_FAMILY_ID, 0, 3) +
                make_block(BOOTLOADER_START, BOOT_FAMILY_ID, 1, 3) +
                make_block(UICR_BOOT_START, BOOT_FAMILY_ID, 2, 3, uicr)
            )
            self.assertEqual(build_combined(app, bl, out), 4)
            raw = out.read_bytes()
            self.assertEqual(len(raw), 4 * 512)
            self.assertEqual([struct.unpack_from("<I", raw, i * 512 + 20)[0]
                              for i in range(4)], [0, 1, 2, 3])
            self.assertEqual([struct.unpack_from("<I", raw, i * 512 + 24)[0]
                              for i in range(4)], [4, 4, 4, 4])
            self.assertEqual([struct.unpack_from("<I", raw, i * 512 + 28)[0]
                              for i in range(4)],
                             [APP_BOARD_ID, BOOT_FAMILY_ID, BOOT_FAMILY_ID, BOOT_FAMILY_ID])

    def test_rejects_app_overlap_with_bootloader_staging(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            app = root / "app.uf2"
            bl = root / "bl.uf2"
            out = root / "full.uf2"
            app.write_bytes(make_block(BOOTLOADER_STAGING_START, APP_BOARD_ID, 0, 1))
            uicr = bytearray(256)
            struct.pack_into("<II", uicr, 0x14, BOOTLOADER_START, BOOTLOADER_END)
            bl.write_bytes(
                make_block(BOOTLOADER_START, BOOT_FAMILY_ID, 0, 2) +
                make_block(UICR_BOOT_START, BOOT_FAMILY_ID, 1, 2, uicr)
            )
            with self.assertRaises(UF2Error):
                build_combined(app, bl, out)

    def test_rejects_wrong_bootloader_uicr(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            app = root / "app.uf2"
            bl = root / "bl.uf2"
            app.write_bytes(make_block(0x26000, APP_BOARD_ID, 0, 1))
            uicr = bytearray(256)
            struct.pack_into("<II", uicr, 0x14, BOOTLOADER_START, BOOTLOADER_END - 0x1000)
            bl.write_bytes(
                make_block(BOOTLOADER_START, BOOT_FAMILY_ID, 0, 2) +
                make_block(UICR_BOOT_START, BOOT_FAMILY_ID, 1, 2, uicr)
            )
            with self.assertRaises(UF2Error):
                build_combined(app, bl, root / "full.uf2")


if __name__ == "__main__":
    unittest.main()
