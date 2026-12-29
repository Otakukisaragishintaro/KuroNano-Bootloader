#ifndef KURO_NORDIC_SDFU_WIRE_H
#define KURO_NORDIC_SDFU_WIRE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define KURO_SDFU_RESPONSE_PREFIX 0x60u
#define KURO_SDFU_RESULT_SUCCESS  0x01u
#define KURO_SDFU_RESULT_OP_CODE_NOT_SUPPORTED 0x02u
#define KURO_SDFU_RESULT_INVALID_PARAMETER 0x03u
#define KURO_SDFU_RESULT_INSUFFICIENT_RESOURCES 0x04u
#define KURO_SDFU_RESULT_INVALID_OBJECT 0x05u
#define KURO_SDFU_RESULT_UNSUPPORTED_TYPE 0x07u
#define KURO_SDFU_RESULT_OPERATION_NOT_PERMITTED 0x08u
#define KURO_SDFU_RESULT_OPERATION_FAILED 0x0Au
#define KURO_SDFU_RESULT_EXT_ERROR 0x0Bu

typedef enum {
    KURO_SDFU_OP_PROTOCOL_VERSION = 0x00,
    KURO_SDFU_OP_CREATE_OBJECT = 0x01,
    KURO_SDFU_OP_SET_PRN = 0x02,
    KURO_SDFU_OP_CHECKSUM = 0x03,
    KURO_SDFU_OP_EXECUTE = 0x04,
    KURO_SDFU_OP_SELECT_OBJECT = 0x06,
    KURO_SDFU_OP_GET_SERIAL_MTU = 0x07,
    KURO_SDFU_OP_WRITE = 0x08,
    KURO_SDFU_OP_PING = 0x09,
    KURO_SDFU_OP_GET_HARDWARE_VERSION = 0x0A,
    KURO_SDFU_OP_GET_FIRMWARE_VERSION = 0x0B,
    KURO_SDFU_OP_ABORT = 0x0C
} kuro_sdfu_opcode_t;

typedef struct {
    uint8_t opcode;
    const uint8_t *payload;
    size_t payload_length;
} kuro_sdfu_request_t;

/* Validates the complete decoded Nordic Serial DFU request grammar.
 * Write payloads must be non-empty; object-specific alignment is checked later.
 */
/* Nordic Programmer may query protocol/hardware/firmware information before
 * configuring PRN. These short, fully-shaped requests cannot be HCI ACKs. */
bool kuro_sdfu_is_session_start(const uint8_t *packet, size_t length);

bool kuro_sdfu_request_parse(const uint8_t *packet, size_t length,
                             kuro_sdfu_request_t *request);

/* Builds a response packet (not SLIP encoded). Returns 0 for invalid args
 * or insufficient output capacity; otherwise returns encoded byte count.
 */
size_t kuro_sdfu_response_build(uint8_t opcode, uint8_t result,
                                const uint8_t *payload, size_t payload_length,
                                uint8_t *output, size_t output_capacity);

uint16_t kuro_sdfu_read_u16_le(const uint8_t *p);
uint32_t kuro_sdfu_read_u32_le(const uint8_t *p);
void kuro_sdfu_write_u16_le(uint8_t *p, uint16_t value);
void kuro_sdfu_write_u32_le(uint8_t *p, uint32_t value);

#endif
