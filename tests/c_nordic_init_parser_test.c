#include "nordic_init_parser.h"

#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <string.h>

static const uint8_t valid_application[] = {
    0x0A,0x42, 0x08,0x01, 0x12,0x3E,
    0x08,0x01, 0x10,0x34, 0x1A,0x03,0x80,0x02,0x01,
    0x20,0x00, 0x28,0x00, 0x30,0x00, 0x38,0x80,0x20,
    0x42,0x24, 0x08,0x03, 0x12,0x20,
    0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
    0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
    0x52,0x04, 0x08,0x01, 0x12,0x00
};

int main(void)
{
    kuro_nordic_init_t out;
    uint8_t mutated[sizeof(valid_application)];

    assert(kuro_nordic_init_parse(valid_application,
                                  sizeof(valid_application), &out));
    assert(out.type == KURO_FW_APPLICATION && out.app_size == 4096);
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
    mutated[24] = 0x08;
    mutated[25] = 0x02;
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
    mutated[65] = 0; /* no boot validation */
    assert(!kuro_nordic_init_parse(mutated, sizeof(mutated), &out));

    /* Deterministic malformed-input smoke test. */
    for (unsigned seed = 0; seed < 256; ++seed) {
        memcpy(mutated, valid_application, sizeof(mutated));
        mutated[seed % sizeof(mutated)] ^= (uint8_t)(seed | 1u);
        (void)kuro_nordic_init_parse(mutated, sizeof(mutated), &out);
    }

    return 0;
}
