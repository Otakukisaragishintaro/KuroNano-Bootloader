import tempfile
import unittest
from pathlib import Path

from intelhex import IntelHex
from scripts.prepare_uf2_hex import prepare_uf2_hex


class PrepareUf2HexTests(unittest.TestCase):
    def test_removes_only_unsupported_approtect_uicr_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "input.hex"
            output = Path(tmp) / "uf2-source.hex"

            image = IntelHex()
            image[0x00000000] = 0x12
            image[0x000F4000] = 0x34
            image[0x10001014] = 0x00
            image[0x10001018] = 0x00
            image[0x10001208] = 0x00
            image[0x10001209] = 0xFF
            image.write_hex_file(str(source), byte_count=16)

            prepare_uf2_hex(source, output)
            filtered = IntelHex(str(output))

            self.assertEqual(filtered[0x00000000], 0x12)
            self.assertEqual(filtered[0x000F4000], 0x34)
            self.assertEqual(filtered[0x10001014], 0x00)
            self.assertEqual(filtered[0x10001018], 0x00)
            self.assertNotIn(0x10001208, filtered)
            self.assertNotIn(0x10001209, filtered)


if __name__ == "__main__":
    unittest.main()
