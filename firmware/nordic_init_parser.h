#ifndef KURO_NORDIC_INIT_PARSER_H
#define KURO_NORDIC_INIT_PARSER_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define KURO_NORDIC_MAX_SD_REQ 16u
#define KURO_NORDIC_SHA256_SIZE 32u
#define KURO_NORDIC_MAX_BOOT_VALIDATION 2u
#define KURO_NORDIC_CRC32_SIZE 4u

typedef enum {
    KURO_FW_APPLICATION = 0,
    KURO_FW_SOFTDEVICE = 1,
    KURO_FW_BOOTLOADER = 2,
    KURO_FW_SOFTDEVICE_BOOTLOADER = 3
} kuro_nordic_fw_type_t;

typedef struct {
    uint32_t fw_version;
    uint32_t hw_version;
    uint32_t sd_req[KURO_NORDIC_MAX_SD_REQ];
    uint8_t sd_req_count;
    kuro_nordic_fw_type_t type;
    uint32_t sd_size;
    uint32_t bl_size;
    uint32_t app_size;
    uint8_t hash_type;
    uint8_t hash[KURO_NORDIC_SHA256_SIZE];
    uint8_t hash_length;
    bool is_debug;
    uint8_t boot_validation_count;
    uint8_t boot_validation_type[KURO_NORDIC_MAX_BOOT_VALIDATION];
    uint8_t boot_validation_crc32[KURO_NORDIC_MAX_BOOT_VALIDATION][KURO_NORDIC_CRC32_SIZE];
} kuro_nordic_init_t;

/* Parses an unsigned or signed Nordic Packet containing an INIT command.
 * Signature bytes are syntax-checked but deliberately not authenticated here.
 * Returns false for malformed protobuf, unsupported hash/type, or inconsistent
 * component sizes. This function performs no flash access.
 */
bool kuro_nordic_init_parse(const uint8_t *data, size_t length,
                            kuro_nordic_init_t *out);

#endif
