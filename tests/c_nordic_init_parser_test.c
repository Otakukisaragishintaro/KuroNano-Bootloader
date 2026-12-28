#include "nordic_init_parser.h"
#include <assert.h>
#include <string.h>

int main(void)
{
    /* Unsigned Packet -> Command(INIT) -> InitCommand(Application).
       SHA256 hash is 32 zero bytes; hw_version=52; sd_req=0x0100. */
    static const uint8_t valid[] = {
        0x0A,0x3C, 0x08,0x01, 0x12,0x38,
        0x08,0x01, 0x10,0x34, 0x1A,0x03,0x80,0x02,0x01,
        0x20,0x00, 0x28,0x00, 0x30,0x00, 0x38,0x80,0x20,
        0x42,0x24, 0x08,0x03, 0x12,0x20,
        0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,
        0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0
    };
    kuro_nordic_init_t out;
    assert(kuro_nordic_init_parse(valid, sizeof(valid), &out));
    assert(out.type == KURO_FW_APPLICATION && out.app_size == 4096);
    assert(out.hw_version == 52 && out.sd_req_count == 2 && out.sd_req[0] == 256 && out.sd_req[1] == 1);
    assert(out.hash_type == 3 && out.hash_length == 32);
    assert(!kuro_nordic_init_parse(valid, sizeof(valid)-1, &out));
    return 0;
}
