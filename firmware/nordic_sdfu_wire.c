#include "nordic_sdfu_wire.h"

#define RESPONSE_HEADER_SIZE 3u

bool kuro_sdfu_is_session_start(const uint8_t *packet, size_t length)
{
    if (packet == NULL) return false;
    return ((length == 1u) &&
            (packet[0] == KURO_SDFU_OP_PROTOCOL_VERSION ||
             packet[0] == KURO_SDFU_OP_GET_HARDWARE_VERSION ||
             packet[0] == KURO_SDFU_OP_GET_SERIAL_MTU)) ||
           ((length == 2u) &&
            (packet[0] == KURO_SDFU_OP_GET_FIRMWARE_VERSION ||
             packet[0] == KURO_SDFU_OP_PING)) ||
           ((length == 3u) && (packet[0] == KURO_SDFU_OP_SET_PRN));
}

bool kuro_sdfu_request_parse(const uint8_t *packet, size_t length,
                             kuro_sdfu_request_t *request)
{
    size_t expected = 0;
    if (packet == NULL || request == NULL || length == 0) return false;

    switch (packet[0]) {
    case KURO_SDFU_OP_PROTOCOL_VERSION:
    case KURO_SDFU_OP_GET_HARDWARE_VERSION:
    case KURO_SDFU_OP_CHECKSUM:
    case KURO_SDFU_OP_EXECUTE:
    case KURO_SDFU_OP_GET_SERIAL_MTU:
    case KURO_SDFU_OP_ABORT:
        expected = 1;
        break;
    case KURO_SDFU_OP_CREATE_OBJECT:
        expected = 6;
        break;
    case KURO_SDFU_OP_SET_PRN:
        expected = 3;
        break;
    case KURO_SDFU_OP_SELECT_OBJECT:
        expected = 2;
        break;
    case KURO_SDFU_OP_PING:
    case KURO_SDFU_OP_GET_FIRMWARE_VERSION:
        expected = 2;
        break;
    case KURO_SDFU_OP_WRITE:
        if (length < 2) return false;
        expected = length;
        break;
    default:
        return false;
    }

    if (length != expected) return false;
    if (packet[0] == KURO_SDFU_OP_CREATE_OBJECT &&
        (packet[1] != 1u && packet[1] != 2u)) return false;
    if (packet[0] == KURO_SDFU_OP_SELECT_OBJECT &&
        (packet[1] != 1u && packet[1] != 2u)) return false;

    request->opcode = packet[0];
    request->payload = packet + 1;
    request->payload_length = length - 1u;
    return true;
}

size_t kuro_sdfu_response_build(uint8_t opcode, uint8_t result,
                                const uint8_t *payload, size_t payload_length,
                                uint8_t *output, size_t output_capacity)
{
    if (output == NULL || (payload_length != 0 && payload == NULL) ||
        payload_length > (size_t)-1 - RESPONSE_HEADER_SIZE ||
        output_capacity < RESPONSE_HEADER_SIZE + payload_length) return 0;

    output[0] = KURO_SDFU_RESPONSE_PREFIX;
    output[1] = opcode;
    output[2] = result;
    for (size_t i = 0; i < payload_length; ++i) output[3u + i] = payload[i];
    return RESPONSE_HEADER_SIZE + payload_length;
}

uint16_t kuro_sdfu_read_u16_le(const uint8_t *p)
{
    return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}

uint32_t kuro_sdfu_read_u32_le(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

void kuro_sdfu_write_u16_le(uint8_t *p, uint16_t value)
{
    p[0] = (uint8_t)value;
    p[1] = (uint8_t)(value >> 8);
}

void kuro_sdfu_write_u32_le(uint8_t *p, uint32_t value)
{
    p[0] = (uint8_t)value;
    p[1] = (uint8_t)(value >> 8);
    p[2] = (uint8_t)(value >> 16);
    p[3] = (uint8_t)(value >> 24);
}
