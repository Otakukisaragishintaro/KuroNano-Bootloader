#include "nordic_init_parser.h"

#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

/* Regression coverage for Nordic SDK Open DFU's legacy INIT schema. */

static const uint8_t valid_application[] = {
    0x0A,0x42, 0x08,0x01, 0x12,0x3E,
    0x08,0x01, 0x10,0x34, 0x1A,0x03,0x80,0x02,0x01,
    0x20,0x00, 0x28,0x00, 0x30,0x00, 0x38,0x80,0x20,
    0x42,0x24, 0x08,0x03, 0x12,0x20,
    0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
    0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
    0x52,0x04, 0x08,0x01, 0x12,0x00
};

static size_t put_varint(uint8_t *out, size_t at, uint32_t value)
{
    do {
        uint8_t byte = (uint8_t)(value & 0x7Fu);
        value >>= 7;
        if (value) byte |= 0x80u;
        out[at++] = byte;
    } while (value);
    return at;
}

static size_t put_var_field(uint8_t *out, size_t at, uint32_t field,
                            uint32_t value)
{
    at = put_varint(out, at, (field << 3) | 0u);
    return put_varint(out, at, value);
}

static size_t put_bytes_field(uint8_t *out, size_t at, uint32_t field,
                              const uint8_t *data, size_t length)
{
    at = put_varint(out, at, (field << 3) | 2u);
    at = put_varint(out, at, (uint32_t)length);
    if (length) memcpy(out + at, data, length);
    return at + length;
}

/* Build a valid Nordic Packet without sd_req. OpenDFU must still accept
 * Application, SoftDevice, Bootloader and combined SD+BL independently. */
static size_t build_component_packet(uint8_t *out, uint8_t type,
                                      uint32_t hw_version,
                                      uint32_t fw_version,
                                      bool include_fw_version,
                                      bool include_sd_req,
                                      uint8_t boot_validation_count)
{
    uint8_t init[128], command[160], hash[40], digest[32] = {0}, validation[8];
    size_t h = 0, v = 0, n = 0, c = 0, o = 0;
    uint32_t sd_size = (type == 1u || type == 3u) ? 4u : 0u;
    uint32_t bl_size = (type == 2u || type == 3u) ? 4u : 0u;
    uint32_t app_size = (type == 0u) ? 4u : 0u;

    h = put_var_field(hash, h, 1u, 3u); /* SHA-256 */
    h = put_bytes_field(hash, h, 2u, digest, sizeof(digest));

    v = put_var_field(validation, v, 1u, 1u); /* generated CRC */
    v = put_bytes_field(validation, v, 2u, NULL, 0u);

    if (include_fw_version)
        n = put_var_field(init, n, 1u, fw_version);
    n = put_var_field(init, n, 2u, hw_version);
    if (include_sd_req)
        n = put_var_field(init, n, 3u, 0u); /* Programmer's no-SD app target. */
    n = put_var_field(init, n, 4u, type);
    if (sd_size) n = put_var_field(init, n, 5u, sd_size);
    if (bl_size) n = put_var_field(init, n, 6u, bl_size);
    if (app_size) n = put_var_field(init, n, 7u, app_size);
    n = put_bytes_field(init, n, 8u, hash, h);
    n = put_var_field(init, n, 9u, 1u); /* Programmer default isDebug=true. */
    if (boot_validation_count > 0u)
        n = put_bytes_field(init, n, 10u, validation, v);
    if (boot_validation_count > 1u)
        n = put_bytes_field(init, n, 10u, validation, v);

    c = put_var_field(command, c, 1u, 1u); /* INIT command */
    c = put_bytes_field(command, c, 2u, init, n);
    o = put_bytes_field(out, o, 1u, command, c); /* Packet.command */
    return o;
}

int main(void)
{
    kuro_nordic_init_t out;
    uint8_t mutated[sizeof(valid_application)];

    assert(kuro_nordic_init_parse(valid_application,
                                  sizeof(valid_application), &out));
    assert(out.type == KURO_FW_APPLICATION && out.app_size == 4096);
    assert(out.has_fw_version);
    assert(out.hw_version == 52);
    assert(out.sd_req_count == 2 && out.sd_req[0] == 256 && out.sd_req[1] == 1);
    assert(out.hash_type == 3 && out.hash_length == KURO_NORDIC_SHA256_SIZE);
    assert(out.boot_validation_count == 1);
    assert(out.boot_validation_type[0] == 1);

    /* A package targeting another SoftDevice must still parse in OpenDFU;
       the installed SoftDevice is not a component-selection gate. */
    memcpy(mutated, valid_application, sizeof(mutated));
    mutated[14] = 0x7F; /* Replace one requested SoftDevice FWID. */
    assert(kuro_nordic_init_parse(mutated, sizeof(mutated), &out));
    assert(out.sd_req_count == 2 && out.sd_req[1] == 127);

    /* OpenDFU accepts every supported component type without sd_req. */
    for (uint8_t type = KURO_FW_APPLICATION;
         type <= KURO_FW_SOFTDEVICE_BOOTLOADER; ++type) {
        uint8_t packet[256];
        size_t packet_length = build_component_packet(packet, type, 52u, 1u, true, false, (type == 3u ? 2u : 1u));
        assert(kuro_nordic_init_parse(packet, packet_length, &out));
        assert(out.type == (kuro_nordic_fw_type_t)type);
        assert(out.sd_req_count == 0);
        assert(out.boot_validation_count == (type == KURO_FW_SOFTDEVICE_BOOTLOADER ? 2 : 1));
    }

    /*
     * BootValidation is optional in Nordic SDK 15.3. The same four firmware
     * component layouts must parse without explicit entries; post-validation
     * supplies the default CRC checks.
     */
    for (uint8_t type = KURO_FW_APPLICATION;
         type <= KURO_FW_SOFTDEVICE_BOOTLOADER; ++type) {
        uint8_t packet[256];
        size_t packet_length = build_component_packet(packet, type, 52u, 1u, true, false, 0u);
        assert(kuro_nordic_init_parse(packet, packet_length, &out));
        assert(out.type == (kuro_nordic_fw_type_t)type);
        assert(out.boot_validation_count == 0);
    }

    /* Nordic SDK permits missing fw_version for Application and
       SoftDevice when downgrade prevention is disabled. BL updates retain
       the official requirement for an explicit version. */
    for (uint8_t type = KURO_FW_APPLICATION;
         type <= KURO_FW_SOFTDEVICE; ++type) {
        uint8_t packet[256];
        size_t packet_length = build_component_packet(packet, type, 52u, 1u, false, false, 0u);
        assert(kuro_nordic_init_parse(packet, packet_length, &out));
        assert(out.fw_version == 0u);
        assert(!out.has_fw_version);
    }
    {
        uint8_t packet[256];
        size_t packet_length = build_component_packet(packet, KURO_FW_BOOTLOADER,
                                                       52u, 1u, false, false, 0u);
        assert(!kuro_nordic_init_parse(packet, packet_length, &out));
    }

    /* A combined SD+BL package may provide one BootValidation record;
       Nordic defaults the missing second record to generated CRC. */
    {
        uint8_t packet[256];
        size_t packet_length = build_component_packet(
            packet, KURO_FW_SOFTDEVICE_BOOTLOADER, 52u, 1u, true, false, 1u);
        assert(kuro_nordic_init_parse(packet, packet_length, &out));
        assert(out.boot_validation_count == 1u);
    }

    /* Match the current pc-nrfconnect-programmer application INIT shape:
       fw_version=0xFFFFFFFF, hw_version=52, sd_req=[0], SHA256, isDebug=true,
       and no BootValidation field (the current shared schema omits it). */
    {
        uint8_t packet[256];
        size_t packet_length = build_component_packet(
            packet, KURO_FW_APPLICATION, 52u, 0xFFFFFFFFu, true, true, 0u);
        assert(kuro_nordic_init_parse(packet, packet_length, &out));
        assert(out.type == KURO_FW_APPLICATION);
        assert(out.fw_version == 0xFFFFFFFFu);
        assert(out.has_fw_version);
        assert(out.hw_version == 52u);
        assert(out.sd_req_count == 1u && out.sd_req[0] == 0u);
        assert(out.is_debug);
        assert(out.boot_validation_count == 0u);
    }

    /* pc-nrfutil defaults hw_version to 0xFFFFFFFF, meaning any hardware.
       The parser must preserve that value for the target-specific prevalidator. */
    {
        uint8_t packet[256];
        size_t packet_length = build_component_packet(packet, KURO_FW_APPLICATION,
                                                       0xFFFFFFFFu, 1u, true, false, 1u);
        assert(kuro_nordic_init_parse(packet, packet_length, &out));
        assert(out.hw_version == 0xFFFFFFFFu);
    }

    /* Every strict prefix is truncated and must be rejected. */
    for (size_t n = 0; n < sizeof(valid_application); ++n) {
        assert(!kuro_nordic_init_parse(valid_application, n, &out));
    }

    assert(!kuro_nordic_init_parse(NULL, sizeof(valid_application), &out));
    assert(!kuro_nordic_init_parse(valid_application, sizeof(valid_application), NULL));
    assert(!kuro_nordic_init_parse(valid_application, 513, &out));

    /* Protobuf field zero is never valid. */
    memcpy(mutated, valid_application, sizeof(mutated));
    mutated[0] = 0x00;
    assert(!kuro_nordic_init_parse(mutated, sizeof(mutated), &out));

    /* An unsupported hash algorithm must not be accepted. */
    memcpy(mutated, valid_application, sizeof(mutated));
    mutated[26] = 0x08;
    mutated[27] = 0x02;
    assert(!kuro_nordic_init_parse(mutated, sizeof(mutated), &out));

    /* An overlong/overflowing 32-bit varint must be rejected. */
    {
        static const uint8_t overflow_varint[] = {
            0x0A,0x07, 0x08,0x01, 0x12,0x03, 0x08,0xFF,0xFF
        };
        assert(!kuro_nordic_init_parse(overflow_varint,
                                       sizeof(overflow_varint), &out));
    }

    /* Reject boot-validation modes the Adafruit backend cannot preserve. */
    memcpy(mutated, valid_application, sizeof(mutated));
    mutated[65] = 3; /* ECDSA boot validation */
    assert(!kuro_nordic_init_parse(mutated, sizeof(mutated), &out));

    memcpy(mutated, valid_application, sizeof(mutated));
    mutated[65] = 0; /* NO_VALIDATION is a valid Nordic enum value. */
    assert(kuro_nordic_init_parse(mutated, sizeof(mutated), &out));
    assert(out.boot_validation_type[0] == 0);

    memcpy(mutated, valid_application, sizeof(mutated));
    mutated[65] = 2; /* SHA256 boot validation is not implemented here. */
    assert(!kuro_nordic_init_parse(mutated, sizeof(mutated), &out));

    /* Deterministic malformed-input smoke test. */
    for (unsigned seed = 0; seed < 256; ++seed) {
        memcpy(mutated, valid_application, sizeof(mutated));
        mutated[seed % sizeof(mutated)] ^= (uint8_t)(seed | 1u);
        (void)kuro_nordic_init_parse(mutated, sizeof(mutated), &out);
    }

    return 0;
}
