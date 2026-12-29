#include "nordic_init_parser.h"

#include <string.h>

typedef struct { const uint8_t *p; size_t n; size_t at; } reader_t;

static bool read_varint(reader_t *r, uint32_t *value)
{
    uint32_t v = 0;
    unsigned shift = 0;
    for (unsigned i = 0; i < 5; ++i) {
        if (r->at >= r->n) return false;
        uint8_t b = r->p[r->at++];
        if (shift == 28 && (b & 0xF0u)) return false;
        v |= (uint32_t)(b & 0x7Fu) << shift;
        if (!(b & 0x80u)) { *value = v; return true; }
        shift += 7;
    }
    return false;
}

static bool read_bytes(reader_t *r, const uint8_t **p, size_t *n)
{
    uint32_t len;
    if (!read_varint(r, &len) || (size_t)len > r->n - r->at) return false;
    *p = r->p + r->at;
    *n = len;
    r->at += len;
    return true;
}

static bool skip_field(reader_t *r, uint8_t wire)
{
    uint32_t v;
    const uint8_t *p;
    size_t n;
    switch (wire) {
    case 0: return read_varint(r, &v);
    case 1:
        if (r->n - r->at < 8) return false;
        r->at += 8; return true;
    case 2: return read_bytes(r, &p, &n);
    case 5:
        if (r->n - r->at < 4) return false;
        r->at += 4; return true;
    default: return false;
    }
}

static bool next_tag(reader_t *r, uint32_t *field, uint8_t *wire)
{
    uint32_t tag;
    if (!read_varint(r, &tag) || tag == 0 || (tag >> 3) == 0) return false;
    *field = tag >> 3;
    *wire = (uint8_t)(tag & 7u);
    return *wire == 0 || *wire == 1 || *wire == 2 || *wire == 5;
}

static bool parse_hash(const uint8_t *p, size_t n, kuro_nordic_init_t *o)
{
    reader_t r = {p, n, 0};
    bool have_type = false, have_hash = false;
    while (r.at < r.n) {
        uint32_t f, v; uint8_t w; const uint8_t *b; size_t len;
        if (!next_tag(&r, &f, &w)) return false;
        if (f == 1) {
            if (w != 0 || have_type || !read_varint(&r, &v) || v > 255) return false;
            o->hash_type = (uint8_t)v; have_type = true;
        } else if (f == 2) {
            if (w != 2 || have_hash || !read_bytes(&r, &b, &len) ||
                len != KURO_NORDIC_SHA256_SIZE) return false;
            memcpy(o->hash, b, len); o->hash_length = (uint8_t)len; have_hash = true;
        } else if (!skip_field(&r, w)) return false;
    }
    return have_type && have_hash && o->hash_type == 3;
}

static bool parse_boot_validation(const uint8_t *p, size_t n, uint8_t *type)
{
    reader_t r = {p, n, 0};
    bool have_type = false, have_bytes = false;
    uint32_t parsed_type = 0;
    while (r.at < r.n) {
        uint32_t f, v; uint8_t w; const uint8_t *b; size_t len;
        if (!next_tag(&r, &f, &w)) return false;
        if (f == 1) {
            if (w != 0 || have_type || !read_varint(&r, &v) || v > 3) return false;
            parsed_type = v;
            have_type = true;
        } else if (f == 2) {
            if (w != 2 || have_bytes || !read_bytes(&r, &b, &len)) return false;
            /* Nordic SDK 15.3 requires the bytes field even for
             * NO_VALIDATION and generated CRC; both encode an empty value.
             * SHA256/ECDSA boot-validation payloads are not implemented by
             * this backend and must not be silently accepted. */
            if (len != 0) return false;
            have_bytes = true;
        } else if (!skip_field(&r, w)) return false;
    }
    /* Accept Nordic's NO_VALIDATION and generated-CRC modes. The adapter
       independently verifies the SHA-256 hash of the complete image.
       SHA256-per-component and ECDSA boot validation need separate support. */
    if (!have_type || !have_bytes || parsed_type > 1) return false;
    *type = (uint8_t)parsed_type;
    return true;
}

static bool parse_init(const uint8_t *p, size_t n, kuro_nordic_init_t *o)
{
    reader_t r = {p, n, 0};
    uint16_t seen = 0;
    while (r.at < r.n) {
        uint32_t f, v; uint8_t w; const uint8_t *b; size_t len;
        if (!next_tag(&r, &f, &w)) return false;
        if (f == 3 && w == 2) {
            reader_t packed;
            if (!read_bytes(&r, &b, &len)) return false;
            packed = (reader_t){b, len, 0};
            while (packed.at < packed.n) {
                if (o->sd_req_count >= KURO_NORDIC_MAX_SD_REQ ||
                    !read_varint(&packed, &v)) return false;
                o->sd_req[o->sd_req_count++] = v;
            }
        } else if (f == 3 && w == 0) {
            if (o->sd_req_count >= KURO_NORDIC_MAX_SD_REQ ||
                !read_varint(&r, &v)) return false;
            o->sd_req[o->sd_req_count++] = v;
        } else if (f == 3) {
            return false;
        } else if (f == 8) {
            if (w != 2 || (seen & (1u << 7)) || !read_bytes(&r, &b, &len) ||
                !parse_hash(b, len, o)) return false;
            seen |= (1u << 7);
        } else if (f == 10) {
            if (w != 2 || o->boot_validation_count >= KURO_NORDIC_MAX_BOOT_VALIDATION ||
                !read_bytes(&r, &b, &len) ||
                !parse_boot_validation(b, len,
                    &o->boot_validation_type[o->boot_validation_count])) return false;
            ++o->boot_validation_count;
        } else if (f == 1 || f == 2 || f == 4 || (f >= 5 && f <= 7) || f == 9) {
            uint16_t bit = (uint16_t)(1u << (f - 1));
            if (w != 0 || (seen & bit) || !read_varint(&r, &v)) return false;
            seen |= bit;
            switch (f) {
            case 1: o->fw_version = v; o->has_fw_version = true; break;
            case 2: o->hw_version = v; break;
            case 4: if (v > KURO_FW_SOFTDEVICE_BOOTLOADER) return false; o->type = (kuro_nordic_fw_type_t)v; break;
            case 5: o->sd_size = v; break;
            case 6: o->bl_size = v; break;
            case 7: o->app_size = v; break;
            case 9: if (v > 1) return false; o->is_debug = (v != 0); break;
            }
        } else if (!skip_field(&r, w)) return false;
    }
    /* Nordic SDK requires hw_version, type and hash. fw_version is
       optional for Application/SoftDevice updates when version downgrade
       prevention is disabled, but remains mandatory for BL-containing
       packages. sd_req is retained as metadata and is not used as a write
       gate by this OpenDFU-compatible recovery path. */
    if ((seen & 0x8Au) != 0x8Au) return false;
    if ((o->type == KURO_FW_BOOTLOADER ||
         o->type == KURO_FW_SOFTDEVICE_BOOTLOADER) && !(seen & 0x01u))
        return false;
    uint8_t expected_boot_validation_count;
    switch (o->type) {
    case KURO_FW_APPLICATION:
        if (!(o->app_size > 0 && o->sd_size == 0 && o->bl_size == 0))
            return false;
        expected_boot_validation_count = 1;
        break;
    case KURO_FW_SOFTDEVICE:
        if (!(o->sd_size > 0 && o->bl_size == 0 && o->app_size == 0))
            return false;
        expected_boot_validation_count = 1;
        break;
    case KURO_FW_BOOTLOADER:
        if (!(o->bl_size > 0 && o->sd_size == 0 && o->app_size == 0))
            return false;
        expected_boot_validation_count = 1;
        break;
    case KURO_FW_SOFTDEVICE_BOOTLOADER:
        if (!(o->sd_size > 0 && o->bl_size > 0 && o->app_size == 0))
            return false;
        expected_boot_validation_count = 2;
        break;
    default:
        return false;
    }

    /*
     * BootValidation is a repeated optional field in Nordic SDK 15.3.
     * The official post-validation code defaults missing entries to CRC,
     * including a missing second entry in an SD+BL package. Permit zero
     * through the component count; reject excess entries in the loop above.
     */
    return o->boot_validation_count <= expected_boot_validation_count;
}

static bool parse_command(const uint8_t *p, size_t n, kuro_nordic_init_t *o)
{
    reader_t r = {p, n, 0};
    bool have_opcode = false, have_init = false;
    while (r.at < r.n) {
        uint32_t f, v; uint8_t w; const uint8_t *b; size_t len;
        if (!next_tag(&r, &f, &w)) return false;
        if (f == 1) {
            if (w != 0 || have_opcode || !read_varint(&r, &v) || v != 1) return false;
            have_opcode = true;
        } else if (f == 2) {
            if (w != 2 || have_init || !read_bytes(&r, &b, &len) ||
                !parse_init(b, len, o)) return false;
            have_init = true;
        } else if (!skip_field(&r, w)) return false;
    }
    return have_opcode && have_init;
}

bool kuro_nordic_init_parse(const uint8_t *data, size_t length,
                            kuro_nordic_init_t *out)
{
    reader_t r;
    bool have_command = false, have_signed = false;
    if (!data || !out || length == 0 || length > 512) return false;
    memset(out, 0, sizeof(*out));
    r = (reader_t){data, length, 0};
    while (r.at < r.n) {
        uint32_t f; uint8_t w; const uint8_t *b; size_t len;
        if (!next_tag(&r, &f, &w)) return false;
        if (f == 1) {
            if (w != 2 || have_command || have_signed || !read_bytes(&r, &b, &len) ||
                !parse_command(b, len, out)) return false;
            have_command = true;
        } else if (f == 2) {
            reader_t s;
            bool hc = false, ht = false, hs = false;
            if (w != 2 || have_command || have_signed || !read_bytes(&r, &b, &len)) return false;
            s = (reader_t){b, len, 0};
            while (s.at < s.n) {
                uint32_t sf, sv; uint8_t sw; const uint8_t *sb; size_t sl;
                if (!next_tag(&s, &sf, &sw)) return false;
                if (sf == 1) {
                    if (sw != 2 || hc || !read_bytes(&s, &sb, &sl) ||
                        !parse_command(sb, sl, out)) return false;
                    hc = true;
                } else if (sf == 2) {
                    if (sw != 0 || ht || !read_varint(&s, &sv) || sv > 1) return false;
                    ht = true;
                } else if (sf == 3) {
                    if (sw != 2 || hs || !read_bytes(&s, &sb, &sl) || sl > 80) return false;
                    hs = true;
                } else if (!skip_field(&s, sw)) return false;
            }
            if (!hc || !ht || !hs) return false;
            have_signed = true;
        } else if (!skip_field(&r, w)) return false;
    }
    return have_command || have_signed;
}
