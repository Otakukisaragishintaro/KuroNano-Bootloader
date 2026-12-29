#ifndef KURO_NORDIC_SDFU_OBJECT_H
#define KURO_NORDIC_SDFU_OBJECT_H

#include "nordic_sdfu_wire.h"

#define KURO_SDFU_OBJECT_COMMAND 1u
#define KURO_SDFU_OBJECT_DATA 2u
#define KURO_SDFU_COMMAND_MAX_SIZE 512u

typedef struct {
    uint32_t max_size;
    uint32_t offset;
    uint32_t crc32;
    /* Internal resume metadata; not serialized in Select Object response. */
    uint32_t remaining_size;
    uint32_t committed_offset;
    uint32_t committed_crc32;
} kuro_sdfu_object_info_t;

/* The backend owns persistent/flash state. Callbacks must be synchronous and
 * must return false without committing partial state on failure. */
typedef struct {
    bool (*select)(void *context, uint8_t type, kuro_sdfu_object_info_t *info);
    bool (*create)(void *context, uint8_t type, uint32_t size);
    /* Precise Nordic result when backend resource/state preparation fails. */
    uint8_t (*create_failure_result)(void *context);
    bool (*write)(void *context, uint8_t type, uint32_t offset,
                  const uint8_t *data, size_t length);
    /* Optional precise Nordic result for a failed synchronous write. */
    uint8_t (*write_failure_result)(void *context);
    /* Return a Nordic DFU result code; SUCCESS is 0x01. */
    uint8_t (*execute)(void *context, uint8_t type, uint32_t size);
    bool (*abort)(void *context, uint8_t type);
    bool (*get_hardware_version)(void *context, uint8_t payload[20]);
    bool (*get_firmware_version)(void *context, uint8_t index, uint8_t payload[13]);
    void *context;
    uint32_t max_data_object_size;
    uint16_t serial_mtu;
} kuro_sdfu_backend_t;

typedef struct {
    kuro_sdfu_backend_t backend;
    bool selected;
    bool created;
    bool execute_completed;
    bool resume_pending;
    uint8_t object_type;
    uint32_t object_size;
    uint32_t object_end;
    uint32_t selected_max_size;
    uint32_t selected_remaining_size;
    /* Current in-flight object position and the last Execute-committed
     * position. A retry Create must roll back to the committed boundary. */
    uint32_t offset;
    uint32_t crc_state;
    uint32_t committed_offset;
    uint32_t committed_crc_state;
    uint16_t prn;
    uint32_t write_count;
    bool prn_pending;
} kuro_sdfu_object_session_t;

void kuro_sdfu_object_session_init(kuro_sdfu_object_session_t *session,
                                   const kuro_sdfu_backend_t *backend);
void kuro_sdfu_object_session_reset(kuro_sdfu_object_session_t *session);

/* Build an unsolicited Checksum notification when the configured PRN interval
 * has been reached. Returns 0 when no notification is pending. */
size_t kuro_sdfu_object_take_prn_response(kuro_sdfu_object_session_t *session,
                                          uint8_t *response,
                                          size_t response_capacity);

/* Process one decoded request. Returns response length; 0 means no response
 * is required (successful Write) or arguments are invalid. */
size_t kuro_sdfu_object_process(kuro_sdfu_object_session_t *session,
                                const uint8_t *request, size_t request_length,
                                uint8_t *response, size_t response_capacity);

#endif
