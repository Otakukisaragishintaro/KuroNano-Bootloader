#include "nordic_sdfu_object.h"

#include <string.h>

#define RESPONSE_MAX_PAYLOAD 20u
#define CRC32_POLY 0xEDB88320u

static uint32_t crc32_update(uint32_t crc, const uint8_t *data, size_t length)
{
    for (size_t i = 0; i < length; ++i) {
        crc ^= data[i];
        for (unsigned bit = 0; bit < 8; ++bit)
            crc = (crc >> 1) ^ ((crc & 1u) ? CRC32_POLY : 0u);
    }
    return crc;
}

static uint32_t crc32_value(uint32_t state)
{
    return state ^ 0xFFFFFFFFu;
}

static size_t reply(uint8_t opcode, uint8_t result, const uint8_t *payload,
                    size_t payload_length, uint8_t *out, size_t capacity)
{
    return kuro_sdfu_response_build(opcode, result, payload, payload_length,
                                    out, capacity);
}

static size_t fail(uint8_t opcode, uint8_t result, uint8_t *out, size_t cap)
{
    return reply(opcode, result, NULL, 0, out, cap);
}

static bool valid_type(uint8_t type)
{
    return type == KURO_SDFU_OBJECT_COMMAND || type == KURO_SDFU_OBJECT_DATA;
}

static bool supported_opcode(uint8_t opcode)
{
    switch (opcode) {
    case KURO_SDFU_OP_PROTOCOL_VERSION:
    case KURO_SDFU_OP_CREATE_OBJECT:
    case KURO_SDFU_OP_SET_PRN:
    case KURO_SDFU_OP_CHECKSUM:
    case KURO_SDFU_OP_EXECUTE:
    case KURO_SDFU_OP_SELECT_OBJECT:
    case KURO_SDFU_OP_GET_SERIAL_MTU:
    case KURO_SDFU_OP_WRITE:
    case KURO_SDFU_OP_PING:
    case KURO_SDFU_OP_GET_HARDWARE_VERSION:
    case KURO_SDFU_OP_GET_FIRMWARE_VERSION:
    case KURO_SDFU_OP_ABORT:
        return true;
    default:
        return false;
    }
}

void kuro_sdfu_object_session_init(kuro_sdfu_object_session_t *s,
                                   const kuro_sdfu_backend_t *backend)
{
    if (s == NULL) return;
    memset(s, 0, sizeof(*s));
    if (backend != NULL) s->backend = *backend;
}

void kuro_sdfu_object_session_reset(kuro_sdfu_object_session_t *s)
{
    if (s == NULL) return;
    if ((s->created || s->selected) && s->backend.abort != NULL)
        (void)s->backend.abort(s->backend.context, s->object_type);
    s->selected = false;
    s->created = false;
    s->execute_completed = false;
    s->resume_pending = false;
    s->object_type = 0;
    s->object_size = 0;
    s->selected_max_size = 0;
    s->selected_remaining_size = 0;
    s->object_end = 0;
    s->offset = 0;
    s->crc_state = 0xFFFFFFFFu;
    s->committed_offset = 0;
    s->committed_crc_state = 0xFFFFFFFFu;
    s->write_count = 0;
    s->prn_pending = false;
    s->prn = 0;
}

size_t kuro_sdfu_object_take_prn_response(kuro_sdfu_object_session_t *s,
                                          uint8_t *out, size_t cap)
{
    uint8_t payload[8];
    size_t length;
    if (s == NULL || out == NULL || !s->prn_pending) return 0;
    kuro_sdfu_write_u32_le(payload, s->offset);
    kuro_sdfu_write_u32_le(payload + 4, crc32_value(s->crc_state));
    length = reply(KURO_SDFU_OP_CHECKSUM, KURO_SDFU_RESULT_SUCCESS,
                   payload, sizeof(payload), out, cap);
    if (length != 0) {
        s->prn_pending = false;
        s->write_count = 0;
    }
    return length;
}

size_t kuro_sdfu_object_process(kuro_sdfu_object_session_t *s,
                                const uint8_t *packet, size_t length,
                                uint8_t *out, size_t cap)
{
    kuro_sdfu_request_t req;
    uint8_t payload[RESPONSE_MAX_PAYLOAD];
    uint8_t result = KURO_SDFU_RESULT_SUCCESS;
    size_t payload_len = 0;
    if (s == NULL || out == NULL) return 0;
    if (!kuro_sdfu_request_parse(packet, length, &req))
    {
        if (packet == NULL || length == 0) return 0;
        return fail(packet[0], supported_opcode(packet[0]) ?
                    KURO_SDFU_RESULT_INVALID_PARAMETER :
                    KURO_SDFU_RESULT_OP_CODE_NOT_SUPPORTED, out, cap);
    }

    switch (req.opcode) {
    case KURO_SDFU_OP_PROTOCOL_VERSION:
        payload[0] = 1u;
        payload_len = 1;
        break;
    case KURO_SDFU_OP_GET_HARDWARE_VERSION:
        if (s->backend.get_hardware_version == NULL ||
            !s->backend.get_hardware_version(s->backend.context, payload))
            result = KURO_SDFU_RESULT_OPERATION_FAILED;
        else
            payload_len = 20;
        break;
    case KURO_SDFU_OP_GET_FIRMWARE_VERSION:
        if (s->backend.get_firmware_version == NULL ||
            !s->backend.get_firmware_version(s->backend.context, req.payload[0], payload))
            result = KURO_SDFU_RESULT_OPERATION_FAILED;
        else
            payload_len = 13;
        break;
    case KURO_SDFU_OP_SET_PRN:
        s->prn = kuro_sdfu_read_u16_le(req.payload);
        s->write_count = 0;
        s->prn_pending = false;
        break;
    case KURO_SDFU_OP_GET_SERIAL_MTU:
        if (s->backend.serial_mtu == 0) result = KURO_SDFU_RESULT_OPERATION_NOT_PERMITTED;
        else {
            kuro_sdfu_write_u16_le(payload, s->backend.serial_mtu);
            payload_len = 2;
        }
        break;
    case KURO_SDFU_OP_PING:
        payload[0] = req.payload[0];
        payload_len = 1;
        break;
    case KURO_SDFU_OP_SELECT_OBJECT: {
        uint8_t type = req.payload[0];
        kuro_sdfu_object_info_t info = {0};
        uint32_t max_size;
        if (!valid_type(type)) {
            result = KURO_SDFU_RESULT_UNSUPPORTED_TYPE;
            break;
        }
        if (s->created) {
            result = KURO_SDFU_RESULT_OPERATION_NOT_PERMITTED;
            break;
        }
        if (s->backend.select == NULL ||
            !s->backend.select(s->backend.context, type, &info)) {
            result = KURO_SDFU_RESULT_OPERATION_FAILED;
            break;
        }
        max_size = type == KURO_SDFU_OBJECT_COMMAND
                 ? KURO_SDFU_COMMAND_MAX_SIZE : s->backend.max_data_object_size;
        if (info.max_size != 0 && info.max_size < max_size) max_size = info.max_size;
        if (max_size == 0 || info.committed_offset > info.offset ||
            (type == KURO_SDFU_OBJECT_DATA &&
             ((info.offset & 3u) != 0u || (info.committed_offset & 3u) != 0u))) {
            result = KURO_SDFU_RESULT_OPERATION_FAILED;
            break;
        }
        s->selected = true;
        s->created = (info.offset > info.committed_offset);
        /* OpenDFU starts a fresh PRN counter for each payload-object write. */
        s->write_count = 0;
        s->prn_pending = false;
        s->execute_completed = (info.offset == info.committed_offset &&
                                info.offset != 0u);
        s->resume_pending = (info.offset == info.committed_offset &&
                             info.remaining_size != 0u);
        s->selected_max_size = max_size;
        s->selected_remaining_size = info.remaining_size;
        s->object_type = type;
        s->object_size = 0;
        s->object_end = 0;
        s->offset = info.offset;
        s->crc_state = info.crc32 ^ 0xFFFFFFFFu;
        s->committed_offset = info.committed_offset;
        s->committed_crc_state = info.committed_crc32 ^ 0xFFFFFFFFu;

        if (s->created)
        {
            uint32_t object_remaining;
            uint32_t object_capacity = max_size;
            if (info.remaining_size > UINT32_MAX -
                                      (info.offset - info.committed_offset)) {
                result = KURO_SDFU_RESULT_OPERATION_FAILED;
                break;
            }
            object_remaining = (info.offset - info.committed_offset) +
                               info.remaining_size;
            if (type == KURO_SDFU_OBJECT_DATA)
            {
                uint32_t within_window = info.committed_offset % max_size;
                object_capacity = max_size - within_window;
            }
            s->object_size = (object_remaining < object_capacity) ?
                             object_remaining : object_capacity;
            if (s->object_size == 0u ||
                s->object_size > UINT32_MAX - info.committed_offset ||
                info.offset > info.committed_offset + s->object_size) {
                result = KURO_SDFU_RESULT_OPERATION_FAILED;
                break;
            }
            s->object_end = info.committed_offset + s->object_size;
        }

        /* The wire response reports current received offset/CRC, not merely
         * the last Execute boundary. This is what OpenDFU uses to resume a
         * partially received object without recreating it. */
        kuro_sdfu_write_u32_le(payload, max_size);
        kuro_sdfu_write_u32_le(payload + 4, info.offset);
        kuro_sdfu_write_u32_le(payload + 8, info.crc32);
        payload_len = 12;
        break;
    }
    case KURO_SDFU_OP_CREATE_OBJECT: {
        uint8_t type = req.payload[0];
        uint32_t size = kuro_sdfu_read_u32_le(req.payload + 1);
        uint32_t effective_size = size;
        /* Nordic resets the receipt-notification interval for every
         * Create Object request, including the first write of a new data
         * object. This is transport state, not a continuous image counter. */
        s->write_count = 0;
        s->prn_pending = false;
        uint32_t limit = type == KURO_SDFU_OBJECT_COMMAND
                       ? KURO_SDFU_COMMAND_MAX_SIZE : s->backend.max_data_object_size;
        if (!valid_type(type)) {
            result = KURO_SDFU_RESULT_UNSUPPORTED_TYPE;
        } else if (!s->selected || s->object_type != type ||
                   size == 0 || size > limit ||
                   size > UINT32_MAX - s->committed_offset) {
            result = KURO_SDFU_RESULT_INVALID_PARAMETER;
        } else {
            /* OpenDFU's retry path can issue Create with the remaining byte
             * count after a mid-object resume, then retransmit from the
             * beginning of the object. Restore the complete selected window. */
            if (s->created && s->object_end > s->committed_offset)
            {
                uint32_t active_size = s->object_end - s->committed_offset;
                if (size > active_size)
                {
                    result = KURO_SDFU_RESULT_INVALID_PARAMETER;
                    break;
                }
                effective_size = active_size;
            }
            if (effective_size > limit ||
                effective_size > UINT32_MAX - s->committed_offset)
            {
                result = KURO_SDFU_RESULT_INVALID_PARAMETER;
                break;
            }
            if (s->backend.create == NULL)
            {
                result = KURO_SDFU_RESULT_OPERATION_FAILED;
                break;
            }
            if (!s->backend.create(s->backend.context, type, effective_size))
            {
                result = (s->backend.create_failure_result != NULL)
                    ? s->backend.create_failure_result(s->backend.context)
                    : KURO_SDFU_RESULT_INSUFFICIENT_RESOURCES;
                break;
            }

            /* Nordic Create Object discards any unexecuted bytes from the
             * current object. Resume from the last successful Execute, not
             * from the tail of a failed/partial Write sequence. */
            s->offset = s->committed_offset;
            s->crc_state = s->committed_crc_state;
            s->execute_completed = false;
            s->resume_pending = false;
            s->created = true;
            s->object_size = effective_size;
            s->object_end = s->committed_offset + effective_size;
            /* PRN interval was reset above to match Nordic's serial transport. */
        }
        break;
    }
    case KURO_SDFU_OP_WRITE:
        if (req.payload_length == 0 ||
            (s->selected && s->object_type == KURO_SDFU_OBJECT_DATA &&
             (req.payload_length & 3u) != 0u))
            return fail(req.opcode, KURO_SDFU_RESULT_INVALID_PARAMETER, out, cap);

        /* At an Execute boundary OpenDFU deliberately resumes with Write
         * without another Create. The image staging area was prepared by the
         * START packet, so open the next object window without erasing it. */
        if (!s->created && s->resume_pending)
        {
            uint32_t resume_size = s->selected_max_size;
            if (resume_size > s->selected_remaining_size)
                resume_size = s->selected_remaining_size;
            if (resume_size == 0u ||
                resume_size > UINT32_MAX - s->committed_offset ||
                req.payload_length > resume_size)
                return fail(req.opcode, KURO_SDFU_RESULT_INVALID_PARAMETER, out, cap);
            s->offset = s->committed_offset;
            s->crc_state = s->committed_crc_state;
            s->object_size = resume_size;
            s->object_end = s->committed_offset + resume_size;
            s->created = true;
            s->execute_completed = false;
            s->resume_pending = false;
        }
        /* Reject protocol/object-state errors explicitly. Do not ask the
         * backend for a stale write result when its callback was never run. */
        if (!s->created)
            return fail(req.opcode, KURO_SDFU_RESULT_OPERATION_NOT_PERMITTED, out, cap);
        if (s->offset > s->object_end ||
            req.payload_length > s->object_end - s->offset ||
            (s->object_type == KURO_SDFU_OBJECT_DATA &&
             (s->offset & 3u) != 0u))
            return fail(req.opcode, KURO_SDFU_RESULT_INVALID_PARAMETER, out, cap);
        if (s->backend.write == NULL)
            return fail(req.opcode, KURO_SDFU_RESULT_OPERATION_FAILED, out, cap);
        if (!s->backend.write(s->backend.context, s->object_type, s->offset,
                              req.payload, req.payload_length)) {
            uint8_t write_result = (s->backend.write_failure_result != NULL)
                ? s->backend.write_failure_result(s->backend.context)
                : KURO_SDFU_RESULT_OPERATION_FAILED;
            return fail(req.opcode, write_result, out, cap);
        }
        s->crc_state = crc32_update(s->crc_state, req.payload, req.payload_length);
        s->offset += (uint32_t)req.payload_length;
        ++s->write_count;
        if (s->prn != 0 && s->write_count >= s->prn) s->prn_pending = true;
        /* Write has no immediate response in the Nordic serial protocol. */
        return 0;
    case KURO_SDFU_OP_CHECKSUM:
        kuro_sdfu_write_u32_le(payload, s->offset);
        kuro_sdfu_write_u32_le(payload + 4, crc32_value(s->crc_state));
        payload_len = 8;
        break;
    case KURO_SDFU_OP_EXECUTE:
        if (!s->created) {
            /* OpenDFU deliberately re-sends Execute after reconnects and at
             * exact object boundaries. A previously committed object makes
             * that duplicate Execute an idempotent success. */
            result = (s->selected && s->execute_completed)
                   ? KURO_SDFU_RESULT_SUCCESS
                   : KURO_SDFU_RESULT_OPERATION_NOT_PERMITTED;
        } else if (s->offset != s->object_end || s->backend.execute == NULL) {
            result = KURO_SDFU_RESULT_OPERATION_NOT_PERMITTED;
        } else {
            uint8_t execute_result = s->backend.execute(
                s->backend.context, s->object_type, s->object_size);
            if (execute_result != KURO_SDFU_RESULT_SUCCESS) {
                /* Preserve the backend's specific Nordic result so host
                 * diagnostics can distinguish malformed INIT from a DFU
                 * state/flash failure instead of collapsing both to 0x08. */
                result = execute_result;
            } else {
                /* Nordic keeps the data object selected across Execute calls.
                 * The offset and CRC are cumulative across all data chunks. */
                s->committed_offset = s->offset;
                s->committed_crc_state = s->crc_state;
                s->created = false;
                s->execute_completed = true;
                s->resume_pending = false;
                s->object_size = 0;
                s->object_end = 0;
            }
        }
        break;
    case KURO_SDFU_OP_ABORT:
        if ((s->created || s->selected) && (s->backend.abort == NULL ||
            !s->backend.abort(s->backend.context, s->object_type))) {
            /* Nordic's USB serial Abort is fire-and-forget: the host does not
             * read a response. Preserve state if the backend could not abort. */
            return 0;
        }
        s->created = false;
        s->selected = false;
        s->execute_completed = false;
        s->resume_pending = false;
        s->object_size = 0;
        s->object_end = 0;
        s->selected_max_size = 0;
        s->selected_remaining_size = 0;
        s->offset = 0;
        s->crc_state = 0xFFFFFFFFu;
        s->committed_offset = 0;
        s->committed_crc_state = 0xFFFFFFFFu;
        s->write_count = 0;
        s->prn_pending = false;
        /* DfuTransportSerial.abortObject() sends Abort without waiting for a
         * response. Sending one would poison the next response read. */
        return 0;
    default:
        result = KURO_SDFU_RESULT_OPERATION_NOT_PERMITTED;
        break;
    }
    return reply(req.opcode, result, payload, payload_len, out, cap);
}
