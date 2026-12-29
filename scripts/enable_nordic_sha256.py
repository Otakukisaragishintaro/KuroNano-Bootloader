#!/usr/bin/env python3
"""Enable only Nordic SDFU SHA-256 image-integrity support in Adafruit 0.11.0.

This deliberately does not enable SIGNED_FW and does not add ECC/signature
verification. The existing Adafruit legacy init-packet CRC16 path is retained.
Run from the root of the checked-out Adafruit_nRF52_Bootloader repository.
"""
from pathlib import Path

def replace_once(path: str, old: str, new: str) -> None:
    p = Path(path)
    source = p.read_text(encoding="utf-8")
    if source.count(old) != 1:
        raise SystemExit(f"{path}: expected exactly one patch anchor, found {source.count(old)}")
    p.write_text(source.replace(old, new, 1), encoding="utf-8")

# Link TinyCrypt SHA-256 and its small runtime helper, but not ECC.
replace_once(
    "CMakeLists.txt",
    'option(SIGNED_FW "Enable signed firmware verification" OFF)\n',
    'option(SIGNED_FW "Enable signed firmware verification" OFF)\n'
    'option(NORDIC_SDFU_SHA256 "Enable unsigned Nordic SDFU SHA-256 image validation" OFF)\n'
)
old = '''if (SIGNED_FW)
  target_sources(bootloader PUBLIC
    ${TCRYPT_DIR}/source/sha256.c
    ${TCRYPT_DIR}/source/ecc.c
    ${TCRYPT_DIR}/source/ecc_dsa.c
    ${TCRYPT_DIR}/source/utils.c
  )

  target_include_directories(bootloader PUBLIC
    ${TCRYPT_DIR}/include
  )
endif ()'''
new = '''if (SIGNED_FW)
  target_sources(bootloader PUBLIC
    ${TCRYPT_DIR}/source/sha256.c
    ${TCRYPT_DIR}/source/ecc.c
    ${TCRYPT_DIR}/source/ecc_dsa.c
    ${TCRYPT_DIR}/source/utils.c
  )

  target_include_directories(bootloader PUBLIC
    ${TCRYPT_DIR}/include
  )
elseif (NORDIC_SDFU_SHA256)
  target_sources(bootloader PUBLIC
    ${TCRYPT_DIR}/source/sha256.c
    ${TCRYPT_DIR}/source/utils.c
  )

  target_include_directories(bootloader PUBLIC
    ${TCRYPT_DIR}/include
  )
  target_compile_definitions(bootloader PUBLIC NORDIC_SDFU_SHA256)
endif ()'''
replace_once("CMakeLists.txt", old, new)

# Keep the legacy CRC16 path unchanged while adding a separate Nordic SHA-256 path.
replace_once(
    "src/dfu_init.c",
    '''#ifndef SIGNED_FW
#include "crc16.h"
#else
#include <tinycrypt/sha256.h>
#include <tinycrypt/ecc.h>
#include <tinycrypt/ecc_dsa.h> 
#include <tinycrypt/constants.h>
#endif''',
    '''#ifndef SIGNED_FW
#include "crc16.h"
#ifdef NORDIC_SDFU_SHA256
#include <tinycrypt/sha256.h>
#include <tinycrypt/constants.h>
#endif
#else
#include <tinycrypt/sha256.h>
#include <tinycrypt/ecc.h>
#include <tinycrypt/ecc_dsa.h>
#include <tinycrypt/constants.h>
#endif'''
)
replace_once(
    "src/dfu_init.c",
    '''static uint8_t m_extended_packet_length;                            //< Length of the extended data received with init packet. */''',
    '''static uint8_t m_extended_packet_length;                            //< Length of the extended data received with init packet. */

#ifdef NORDIC_SDFU_SHA256
static uint8_t m_nordic_expected_hash[TC_SHA256_DIGEST_SIZE];
static uint32_t m_nordic_expected_image_length;
static uint8_t m_nordic_init_pending;
static uint8_t m_nordic_hash_active;

uint32_t dfu_init_nordic_prevalidate(uint32_t hw_version,
                                     const uint32_t * sd_req,
                                     uint32_t sd_req_count,
                                     uint32_t image_length,
                                     const uint8_t * image_hash)
{
    uint32_t i;
    uint8_t sd_match = 0;

    if ((sd_req == NULL) || (image_hash == NULL) ||
        (sd_req_count == 0) || (sd_req_count > 16) || (image_length == 0))
    {
        return NRF_ERROR_INVALID_PARAM;
    }

    /* Nordic hardware version 52 identifies the nRF52840 family. */
    if (hw_version != 52u)
    {
        return NRF_ERROR_FORBIDDEN;
    }

    for (i = 0; i < sd_req_count; ++i)
    {
        if (sd_req[i] > 0xFFFFu)
        {
            return NRF_ERROR_INVALID_DATA;
        }

        if ((sd_req[i] == DFU_SOFTDEVICE_ANY) ||
            (sd_req[i] == SD_FWID_GET(MBR_SIZE)))
        {
            sd_match = 1;
        }
    }

    if (!sd_match)
    {
        return NRF_ERROR_INVALID_DATA;
    }

    memcpy(m_nordic_expected_hash, image_hash, sizeof(m_nordic_expected_hash));
    m_nordic_expected_image_length = image_length;
    m_nordic_init_pending = 1;
    m_nordic_hash_active = 1;
    return NRF_SUCCESS;
}

uint8_t dfu_init_nordic_pending(void)
{
    return m_nordic_init_pending;
}

void dfu_init_nordic_start_complete(void)
{
    m_nordic_init_pending = 0;
}

void dfu_init_nordic_reset(void)
{
    memset(m_nordic_expected_hash, 0, sizeof(m_nordic_expected_hash));
    m_nordic_expected_image_length = 0;
    m_nordic_init_pending = 0;
    m_nordic_hash_active = 0;
}
#endif'''
)

# A legacy init packet starts a fresh legacy validation context.
replace_once(
    "src/dfu_init.c",
    '''uint32_t dfu_init_prevalidate(uint8_t * p_init_data, uint32_t init_data_len, uint8_t image_type)
{
    uint32_t i = 0;''',
    '''uint32_t dfu_init_prevalidate(uint8_t * p_init_data, uint32_t init_data_len, uint8_t image_type)
{
#ifdef NORDIC_SDFU_SHA256
    dfu_init_nordic_reset();
#endif
    uint32_t i = 0;'''
)

# Route the final Nordic image validation through SHA-256; otherwise retain CRC16.
replace_once(
    "src/dfu_init.c",
    '''uint32_t dfu_init_postvalidate(uint8_t * p_image, uint32_t image_len)
{
#ifndef SIGNED_FW'''
    ,
    '''uint32_t dfu_init_postvalidate(uint8_t * p_image, uint32_t image_len)
{
#ifdef NORDIC_SDFU_SHA256
    if (m_nordic_hash_active)
    {
        struct tc_sha256_state_struct state = {0};
        uint8_t image_digest[TC_SHA256_DIGEST_SIZE];
        uint32_t result = NRF_ERROR_INVALID_DATA;

        if ((p_image != NULL) &&
            (image_len == m_nordic_expected_image_length) &&
            (tc_sha256_init(&state) == TC_CRYPTO_SUCCESS) &&
            (tc_sha256_update(&state, p_image, image_len) == TC_CRYPTO_SUCCESS) &&
            (tc_sha256_final(image_digest, &state) == TC_CRYPTO_SUCCESS) &&
            (memcmp(image_digest, m_nordic_expected_hash, sizeof(image_digest)) == 0))
        {
            result = NRF_SUCCESS;
        }

        dfu_init_nordic_reset();
        return result;
    }
#endif
#ifndef SIGNED_FW'''
)

# Expose a narrow API to the Nordic transport adapter.
replace_once(
    "lib/sdk11/components/libraries/bootloader_dfu/dfu_init.h",
    '''uint32_t dfu_init_prevalidate(uint8_t * p_init_data, uint32_t init_data_len, uint8_t image_type);''',
    '''#ifdef NORDIC_SDFU_SHA256
uint32_t dfu_init_nordic_prevalidate(uint32_t hw_version,
                                     const uint32_t * sd_req,
                                     uint32_t sd_req_count,
                                     uint32_t image_length,
                                     const uint8_t * image_hash);
uint8_t dfu_init_nordic_pending(void);
void dfu_init_nordic_start_complete(void);
void dfu_init_nordic_reset(void);
#endif

uint32_t dfu_init_prevalidate(uint8_t * p_init_data, uint32_t init_data_len, uint8_t image_type);'''
)

# Reuse the existing single-bank state machine's normal transition to RX_DATA_PKT.
replace_once(
    "lib/sdk11/components/libraries/bootloader_dfu/dfu_single_bank.c",
    '''uint32_t dfu_init_pkt_complete(void)
{
    uint32_t err_code = NRF_ERROR_INVALID_STATE;

    // DFU initialization has been done and a start packet has been received.''',
    '''uint32_t dfu_init_pkt_complete(void)
{
    uint32_t err_code = NRF_ERROR_INVALID_STATE;

#ifdef NORDIC_SDFU_SHA256
    if (dfu_init_nordic_pending())
    {
        if (IMAGE_WRITE_IN_PROGRESS() || (m_dfu_state != DFU_STATE_RDY))
        {
            return NRF_ERROR_INVALID_STATE;
        }

        dfu_init_nordic_start_complete();
        m_dfu_state = DFU_STATE_RX_DATA_PKT;
        return NRF_SUCCESS;
    }
#endif

    // DFU initialization has been done and a start packet has been received.'''
)
replace_once(
    "lib/sdk11/components/libraries/bootloader_dfu/dfu_single_bank.c",
    '''void dfu_reset(void)
{
    dfu_update_status_t update_status = { 0 };''',
    '''void dfu_reset(void)
{
#ifdef NORDIC_SDFU_SHA256
    dfu_init_nordic_reset();
#endif
    dfu_update_status_t update_status = { 0 };'''
)

print("Enabled unsigned Nordic INIT SHA-256 validation only; legacy Adafruit CRC16 and signature settings remain unchanged.")
