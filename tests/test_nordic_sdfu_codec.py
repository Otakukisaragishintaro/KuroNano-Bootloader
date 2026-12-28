import unittest

from nordic_sdfu_codec import (
    ProtocolError, crc32, decode_u32_le, make_response, parse_request,
    parse_response, slip_decode, slip_encode,
)


class SlipTests(unittest.TestCase):
    def test_round_trip_reserved_bytes(self):
        payload = bytes((0x01, 0xC0, 0xDB, 0x02, 0xFF))
        self.assertEqual(slip_decode(slip_encode(payload)), payload)

    def test_rejects_invalid_escape(self):
        with self.assertRaises(ProtocolError):
            slip_decode(bytes((0xC0, 0xDB, 0x01, 0xC0)))

    def test_rejects_unterminated_escape(self):
        with self.assertRaises(ProtocolError):
            slip_decode(bytes((0xC0, 0x01, 0xDB, 0xC0)))

    def test_enforces_receive_bound(self):
        with self.assertRaises(ProtocolError):
            slip_decode(slip_encode(b"abcd"), max_size=3)


class CommandTests(unittest.TestCase):
    def test_create_object(self):
        opcode, payload = parse_request(bytes((0x01, 0x02, 0x00, 0x10, 0x00, 0x00)))
        self.assertEqual(opcode, 0x01)
        self.assertEqual(decode_u32_le(payload[1:]), 0x1000)

    def test_write_accepts_nonempty_payload(self):
        self.assertEqual(parse_request(bytes((0x08, 0xAA, 0xBB))), (0x08, b"\xAA\xBB"))

    def test_rejects_bad_fixed_length(self):
        with self.assertRaises(ProtocolError):
            parse_request(bytes((0x02, 0x01)))

    def test_rejects_unknown_opcode(self):
        with self.assertRaises(ProtocolError):
            parse_request(bytes((0x05,)))


class ResponseTests(unittest.TestCase):
    def test_response_round_trip(self):
        packet = make_response(0x06, 0x01, b"\x00\x10\x00\x00")
        self.assertEqual(parse_response(packet), (0x06, 0x01, b"\x00\x10\x00\x00"))

    def test_crc32_standard_vector(self):
        self.assertEqual(crc32(b"123456789"), 0xCBF43926)


if __name__ == "__main__":
    unittest.main()
