"""Host-side reference codec for Nordic serial DFU framing.

This module is a test oracle for the firmware port. It deliberately does not
implement flash writes or claim device compatibility.
"""
from __future__ import annotations

import struct
import zlib

SLIP_END = 0xC0
SLIP_ESC = 0xDB
SLIP_ESC_END = 0xDC
SLIP_ESC_ESC = 0xDD

REQUEST_LENGTHS = {
    0x01: 6,  # Create object: opcode, type, uint32 size
    0x02: 3,  # Set PRN: opcode, uint16 interval
    0x03: 1,  # Checksum
    0x04: 1,  # Execute
    0x06: 2,  # Select object: opcode, type
    0x07: 1,  # Get serial MTU
    0x0C: 1,  # Abort
}


class ProtocolError(ValueError):
    pass


def slip_encode(packet: bytes) -> bytes:
    if not packet:
        raise ProtocolError("empty packet")
    out = bytearray([SLIP_END])
    for byte in packet:
        if byte == SLIP_END:
            out.extend((SLIP_ESC, SLIP_ESC_END))
        elif byte == SLIP_ESC:
            out.extend((SLIP_ESC, SLIP_ESC_ESC))
        else:
            out.append(byte)
    out.append(SLIP_END)
    return bytes(out)


def slip_decode(frame: bytes, max_size: int = 1024) -> bytes:
    if len(frame) < 3 or frame[0] != SLIP_END or frame[-1] != SLIP_END:
        raise ProtocolError("invalid SLIP frame boundaries")
    out = bytearray()
    escaped = False
    for byte in frame[1:-1]:
        if escaped:
            if byte == SLIP_ESC_END:
                out.append(SLIP_END)
            elif byte == SLIP_ESC_ESC:
                out.append(SLIP_ESC)
            else:
                raise ProtocolError("invalid SLIP escape")
            escaped = False
        elif byte == SLIP_ESC:
            escaped = True
        elif byte == SLIP_END:
            raise ProtocolError("unexpected frame delimiter")
        else:
            out.append(byte)
        if len(out) > max_size:
            raise ProtocolError("SLIP frame exceeds receive limit")
    if escaped or not out:
        raise ProtocolError("truncated or empty SLIP frame")
    return bytes(out)


def parse_request(packet: bytes) -> tuple[int, bytes]:
    if not packet:
        raise ProtocolError("missing opcode")
    opcode = packet[0]
    if opcode == 0x08:  # Write: at least one payload byte
        if len(packet) < 2:
            raise ProtocolError("empty Write request")
    elif opcode in REQUEST_LENGTHS:
        if len(packet) != REQUEST_LENGTHS[opcode]:
            raise ProtocolError("invalid request length")
    else:
        raise ProtocolError("unsupported request opcode")
    return opcode, packet[1:]


def make_response(request_opcode: int, result: int, payload: bytes = b"") -> bytes:
    if not 0 <= request_opcode <= 0xFF or not 0 <= result <= 0xFF:
        raise ProtocolError("response field out of range")
    return bytes((0x60, request_opcode, result)) + payload


def parse_response(packet: bytes) -> tuple[int, int, bytes]:
    if len(packet) < 3 or packet[0] != 0x60:
        raise ProtocolError("invalid response header")
    return packet[1], packet[2], packet[3:]


def crc32(data: bytes, previous: int = 0) -> int:
    return zlib.crc32(data, previous) & 0xFFFFFFFF


def decode_u32_le(data: bytes) -> int:
    if len(data) != 4:
        raise ProtocolError("expected uint32")
    return struct.unpack("<I", data)[0]
