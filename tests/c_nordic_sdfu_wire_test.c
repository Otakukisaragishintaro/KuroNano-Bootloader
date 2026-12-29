#include "nordic_sdfu_wire.h"

#include <assert.h>
#include <string.h>

int main(void)
{
    kuro_sdfu_request_t r;
    uint8_t response[24];
    const uint8_t set_prn[] = {0x02, 0x10, 0x00};
    const uint8_t create[] = {0x01, 0x02, 0x00, 0x10, 0x00, 0x00};
    const uint8_t select[] = {0x06, 0x01};
    const uint8_t write_ok[] = {0x08, 1, 2, 3, 4};
    const uint8_t write_unaligned[] = {0x08, 1, 2, 3};
    const uint8_t write_empty[] = {0x08};
    const uint8_t ping[] = {0x09, 0x7A};
    const uint8_t protocol_version[] = {0x00};
    const uint8_t get_hardware_version[] = {0x0A};
    const uint8_t get_mtu[] = {0x07};
    const uint8_t get_firmware_version[] = {0x0B, 0};

    assert(kuro_sdfu_is_session_start(protocol_version, sizeof(protocol_version)));
    assert(kuro_sdfu_is_session_start(set_prn, sizeof(set_prn)));
    assert(kuro_sdfu_is_session_start(get_hardware_version, sizeof(get_hardware_version)));
    assert(kuro_sdfu_is_session_start(get_mtu, sizeof(get_mtu)));
    assert(kuro_sdfu_is_session_start(get_firmware_version, sizeof(get_firmware_version)));
    assert(kuro_sdfu_is_session_start(ping, sizeof(ping)));
    assert(!kuro_sdfu_is_session_start((const uint8_t[]){0x00, 0x01}, 2));
    assert(!kuro_sdfu_is_session_start((const uint8_t[]){0x01, 0x00, 0x00}, 3));

    assert(kuro_sdfu_request_parse(protocol_version, sizeof(protocol_version), &r));
    assert(r.opcode == KURO_SDFU_OP_PROTOCOL_VERSION && r.payload_length == 0);
    assert(kuro_sdfu_request_parse(get_hardware_version, sizeof(get_hardware_version), &r));
    assert(r.opcode == KURO_SDFU_OP_GET_HARDWARE_VERSION);
    assert(kuro_sdfu_request_parse(get_mtu, sizeof(get_mtu), &r));
    assert(r.opcode == KURO_SDFU_OP_GET_SERIAL_MTU);
    assert(kuro_sdfu_request_parse(get_firmware_version, sizeof(get_firmware_version), &r));
    assert(r.opcode == KURO_SDFU_OP_GET_FIRMWARE_VERSION && r.payload[0] == 0);
    assert(kuro_sdfu_request_parse(set_prn, sizeof(set_prn), &r));
    assert(r.opcode == KURO_SDFU_OP_SET_PRN && r.payload_length == 2);
    assert(kuro_sdfu_read_u16_le(r.payload) == 16);
    assert(kuro_sdfu_request_parse(create, sizeof(create), &r));
    assert(r.opcode == KURO_SDFU_OP_CREATE_OBJECT);
    assert(kuro_sdfu_read_u32_le(r.payload + 1) == 4096);
    assert(kuro_sdfu_request_parse(select, sizeof(select), &r));
    assert(kuro_sdfu_request_parse(write_ok, sizeof(write_ok), &r));
    /* Wire grammar permits byte-sized command-object writes. The object
       layer applies 4-byte alignment only to firmware data objects. */
    assert(kuro_sdfu_request_parse(write_unaligned, sizeof(write_unaligned), &r));
    assert(r.payload_length == 3);
    assert(!kuro_sdfu_request_parse(write_empty, sizeof(write_empty), &r));
    assert(kuro_sdfu_request_parse(ping, sizeof(ping), &r));
    assert(!kuro_sdfu_request_parse((const uint8_t[]){0x02,0x01}, 2, &r));
    assert(kuro_sdfu_request_parse((const uint8_t[]){0x01,0x03,0,0,0,0}, 6, &r));
    assert(r.opcode == KURO_SDFU_OP_CREATE_OBJECT && r.payload[0] == 3);
    assert(kuro_sdfu_request_parse((const uint8_t[]){0x06,0x03}, 2, &r));
    assert(r.opcode == KURO_SDFU_OP_SELECT_OBJECT && r.payload[0] == 3);
    assert(!kuro_sdfu_request_parse((const uint8_t[]){0x08}, 1, &r));
    assert(!kuro_sdfu_request_parse(NULL, 1, &r));
    assert(!kuro_sdfu_request_parse(set_prn, sizeof(set_prn), NULL));

    assert(kuro_sdfu_response_build(0x07, 1, (const uint8_t[]){0x00,0x04},
                                   2, response, sizeof(response)) == 5);
    assert(memcmp(response, (const uint8_t[]){0x60,0x07,0x01,0x00,0x04}, 5) == 0);
    assert(kuro_sdfu_response_build(0x07, 1, NULL, 0, response, 2) == 0);
    assert(kuro_sdfu_response_build(0x07, 1, NULL, 1, response, sizeof(response)) == 0);

    kuro_sdfu_write_u32_le(response, 0x78563412u);
    assert(kuro_sdfu_read_u32_le(response) == 0x78563412u);
    return 0;
}
