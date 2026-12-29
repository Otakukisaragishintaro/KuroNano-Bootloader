import tempfile
import unittest
from pathlib import Path

from intelhex import IntelHex
from scripts.prepare_uf2_hex import prepare_uf2_hex


class PrepareUf2HexTests(unittest.TestCase):
    def make_hex(self, path, approtect=0x00):
        image = IntelHex()
        image[0x00000000] = 0x12
        image[0x000F4000] = 0x34
        for offset, value in enumerate(bytes.fromhex("00400f00")):
            image[0x10001014 + offset] = value
        for offset, value in enumerate(bytes.fromhex("00e00f00")):
            image[0x10001018 + offset] = value
        image[0x10001208] = approtect
        image.write_hex_file(str(path), byte_count=16)

    def test_filters_approtect_page_only_for_uf2_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "input.hex"
            output = Path(tmp) / "uf2-source.hex"
            self.make_hex(source)

            prepare_uf2_hex(source, output)
            full = IntelHex(str(source))
            filtered = IntelHex(str(output))

            self.assertEqual(full[0x10001208], 0x00)  # original HEX unchanged
            self.assertEqual(filtered[0x00000000], 0x12)
            self.assertEqual(filtered[0x000F4000], 0x34)
            self.assertEqual(bytes(filtered[0x10001014 + i] for i in range(4)), bytes.fromhex("00400f00"))
            self.assertEqual(bytes(filtered[0x10001018 + i] for i in range(4)), bytes.fromhex("00e00f00"))
            self.assertNotIn(0x10001208, filtered)

    def test_refuses_hex_without_approtect(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "input.hex"
            output = Path(tmp) / "uf2-source.hex"
            self.make_hex(source, approtect=0xFF)
            with self.assertRaisesRegex(ValueError, "APPROTECT=0x00"):
                prepare_uf2_hex(source, output)


if __name__ == "__main__":
    unittest.main()
