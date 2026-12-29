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

# Add TinyCrypt SHA-256 headers without enabling signature verification.
replace_once(
    "src/dfu_init.c",
    '#include "crc16.h"',
    '#include "crc16.h"\n#ifdef NORDIC_SDFU_SHA256\n#include "nordic_sdfu_hash.h"\n#include <tinycrypt/sha256.h>\n#include <tinycrypt/constants.h>\n#endif'
)

# Store Nordic digest metadata separately from the legacy Adafruit extended packet.
replace_once(
    "src/dfu_init.c",
    'static uint8_t m_extended_packet_length;                            //< Length of the extended data received with init packet. */',
    '''static uint8_t m_extended_packet_length;                            //< Length of the extended data received with init packet. */

#ifdef NORDIC_SDFU_SHA256
static uint8_t m_nordic_expected_hash[TC_SHA256_DIGEST_SIZE];
static uint32_t m_nordic_expected_image_length;
static uint8_t m_nordic_init_pending;
static uint8_t m_nordic_hash_active;

static bool dfu_init_nordic_sd_req_ok(uint8_t fw_type,
                                       const uint32_t * sd_req,
                                       uint32_t sd_req_count,
                                       bool has_fw_version)
{
    /* Match Nordic SDK 15's sd_req_ok() semantics used by pc-nrf-dfu-js.
     * SoftDevice updates always require an explicit compatible predecessor;
     * other component types may use SD_REQ_APP_OVERWRITES_SD (0). */
    const bool prevent_downgrade = (fw_type == 1u); /* DFU_FW_TYPE_SOFTDEVICE */

    if ((sd_req_count != 0u) && (sd_req == NULL))
        return false;

    if (is_sd_existed())
    {
        if ((sd_req_count != 0u) && (sd_req[0] != 0u))
        {
            const uint16_t current_fwid = SD_FWID_GET(MBR_SIZE);
            for (uint32_t i = 0; i < sd_req_count; ++i)
            {
                if (sd_req[i] == current_fwid)
                    return true;
            }
            return false;
        }

        if (fw_type == 0u) /* DFU_FW_TYPE_APPLICATION */
            return true;

        return (!prevent_downgrade || (fw_type != 1u));
    }

    if ((sd_req_count != 0u) && (sd_req[0] != 0u))
        return false;

    return (!prevent_downgrade || has_fw_version);
}

uint32_t dfu_init_nordic_prevalidate(uint32_t hw_version,
                                     const uint32_t * sd_req,
                                     uint32_t sd_req_count,
                                     uint32_t image_length,
                                     uint8_t fw_type,
                                     bool has_fw_version,
                                     const uint8_t * image_hash)
{
    /* Never let a failed or repeated INIT inherit an earlier digest. */
    dfu_init_nordic_reset();

    if ((image_hash == NULL) || (image_length == 0) ||
        (fw_type > 3u) || (sd_req_count > 16u))
        return NRF_ERROR_INVALID_PARAM;

    /* pc-nrfutil's documented default is 0xFFFFFFFF (any hardware).
     * This bootloader is built only for nRF52840/nice!nano; retain the
     * explicit 52 target check while accepting the official wildcard. */
    if ((hw_version != 52u) && (hw_version != 0xFFFFFFFFu))
        return NRF_ERROR_FORBIDDEN;

    if (!dfu_init_nordic_sd_req_ok(fw_type, sd_req, sd_req_count,
                                   has_fw_version))
        return NRF_ERROR_FORBIDDEN;

    memcpy(m_nordic_expected_hash, image_hash, sizeof(m_nordic_expected_hash));
    m_nordic_expected_image_length = image_length;
    m_nordic_init_pending = 1;
    m_nordic_hash_active = 1;
    return NRF_SUCCESS;
}
uint8_t dfu_init_nordic_pending(void) { return m_nordic_init_pending; }
void dfu_init_nordic_start_complete(void) { m_nordic_init_pending = 0; }
void dfu_init_nordic_reset(void)
{
    memset(m_nordic_expected_hash, 0, sizeof(m_nordic_expected_hash));
    m_nordic_expected_image_length = 0;
    m_nordic_init_pending = 0;
    m_nordic_hash_active = 0;
}
#endif'''
)

replace_once(
    "src/dfu_init.c",
    'uint32_t dfu_init_prevalidate(uint8_t * p_init_data, uint32_t init_data_len, uint8_t image_type)\n{',
    'uint32_t dfu_init_prevalidate(uint8_t * p_init_data, uint32_t init_data_len, uint8_t image_type)\n{\n#ifdef NORDIC_SDFU_SHA256\n    dfu_init_nordic_reset();\n#endif'
)

replace_once(
    "src/dfu_init.c",
    'uint32_t dfu_init_postvalidate(uint8_t * p_image, uint32_t image_len)\n{',
    '''uint32_t dfu_init_postvalidate(uint8_t * p_image, uint32_t image_len)
{
#ifdef NORDIC_SDFU_SHA256
    if (m_nordic_hash_active)
    {
        struct tc_sha256_state_struct state = {0};
        uint8_t digest[TC_SHA256_DIGEST_SIZE];
        uint32_t result = NRF_ERROR_INVALID_DATA;
        if ((p_image != NULL) && (image_len == m_nordic_expected_image_length) &&
            (tc_sha256_init(&state) == TC_CRYPTO_SUCCESS) &&
            (tc_sha256_update(&state, p_image, image_len) == TC_CRYPTO_SUCCESS) &&
            (tc_sha256_final(digest, &state) == TC_CRYPTO_SUCCESS) &&
            kuro_nordic_sdfu_sha256_matches(digest, m_nordic_expected_hash))
            result = NRF_SUCCESS;
        dfu_init_nordic_reset();
        return result;
    }
#endif'''
)

# The upstream header uses stdint but not stdbool; our adapter API exposes bool.
replace_once(
    "lib/sdk11/components/libraries/bootloader_dfu/dfu_init.h",
    '''#include <stdint.h>
#include "nrf.h"''',
    '''#include <stdint.h>
#include <stdbool.h>
#include "nrf.h"'''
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
                                     uint8_t fw_type,
                                     bool has_fw_version,
                                     const uint8_t * image_hash);
uint8_t dfu_init_nordic_pending(void);
void dfu_init_nordic_start_complete(void);
void dfu_init_nordic_reset(void);
#endif

uint32_t dfu_init_prevalidate(uint8_t * p_init_data, uint32_t init_data_len, uint8_t image_type);'''
)

# Nordic SDFU prepares flash one DATA object at a time. Do not run
# Adafruit's synchronous whole-image erase here: large SoftDevice/Bootloader
# packages can block USB long enough for nrfutil's SLIP read to time out.
replace_once(
    "lib/sdk11/components/libraries/bootloader_dfu/dfu_single_bank.c",
    '''    m_functions.prepare(m_image_size);

    return NRF_SUCCESS;''',
    '''#ifdef NORDIC_SDFU_SHA256
    if (dfu_init_nordic_pending())
    {
        /* Match the active storage handle used by the legacy single-bank path.
         * Individual Nordic DATA objects are erased in backend_create(). */
        mp_storage_handle_active = &m_storage_handle_app;
        m_dfu_state = DFU_STATE_RDY;
        return NRF_SUCCESS;
    }
#endif

    m_functions.prepare(m_image_size);

    return NRF_SUCCESS;'''
)

# Page preparation and retry rollback are implemented directly by
# firmware/nordic_sdfu_adapter.c. Do not patch that file here: this script runs
# after it is copied into the upstream tree, and a second erase path would
# duplicate or conflict with the committed-offset rewind logic.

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
        /* USB SDFU uses the synchronous flash-prepare path. The adapter has
         * already parsed and validated Nordic INIT metadata; enter the same
         * data-receive state directly, without fabricating INIT_PACKET bytes. */
        if (IMAGE_WRITE_IN_PROGRESS() || (m_dfu_state != DFU_STATE_RDY))
            return NRF_ERROR_INVALID_STATE;

        /* Each Nordic INIT starts a fresh image stream. Keep the legacy
         * byte counter synchronized with the adapter's zero data offset. */
        m_data_received = 0;
        dfu_init_nordic_start_complete();
        m_init_packet_length = 0;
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
