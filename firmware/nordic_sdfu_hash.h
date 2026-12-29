#ifndef KURO_NORDIC_SDFU_HASH_H
#define KURO_NORDIC_SDFU_HASH_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define KURO_NORDIC_SDFU_SHA256_SIZE 32u

/*
 * pc-nrfconnect-programmer stores SHA-256 digests in reverse byte order.
 * TinyCrypt emits the conventional SHA-256 byte order. Compare using the
 * host's exact wire representation without copying or mutating either input.
 */
static inline bool kuro_nordic_sdfu_sha256_matches(
    const uint8_t digest[KURO_NORDIC_SDFU_SHA256_SIZE],
    const uint8_t expected[KURO_NORDIC_SDFU_SHA256_SIZE])
{
    for (size_t i = 0; i < KURO_NORDIC_SDFU_SHA256_SIZE; ++i) {
        if (digest[i] != expected[KURO_NORDIC_SDFU_SHA256_SIZE - 1u - i])
            return false;
    }
    return true;
}

#endif
