#include "nordic_sdfu_object.h"

#include <assert.h>
#include <string.h>

static uint32_t mock_crc32(const uint8_t *data, uint32_t length)
{
    uint32_t crc = 0xFFFFFFFFu;
    for (uint32_t i = 0; i < length; ++i)
    {
        crc ^= data[i];
        for (uint32_t bit = 0; bit < 8; ++bit)
            crc = (crc >> 1) ^ ((crc & 1u) ? 0xEDB88320u : 0u);
    }
    return crc ^ 0xFFFFFFFFu;
}

typedef struct {
    uint8_t bytes[64];
    uint32_t size;
    uint32_t offset;
    uint32_t committed_offset;
    uint32_t object_start;
    unsigned creates, writes, executes, aborts;
    uint8_t execute_result;
    uint8_t create_result;
} mock_t;

static bool mock_select(void *ctx, uint8_t type, kuro_sdfu_object_info_t *info)
{
    mock_t *m = ctx;
    info->max_size = (type == KURO_SDFU_OBJECT_COMMAND) ? 256u : 16u;
    info->offset = m->offset;
    info->crc32 = mock_crc32(m->bytes, m->offset);
    info->committed_offset = m->committed_offset;
    info->committed_crc32 = mock_crc32(m->bytes, m->committed_offset);
    info->remaining_size = (type == KURO_SDFU_OBJECT_COMMAND) ?
        ((m->size > m->offset) ? (m->size - m->offset) : 0u) :
        ((uint32_t)sizeof(m->bytes) - m->offset);
    return true;
}
static bool mock_create(void *ctx, uint8_t type, uint32_t size)
{
    mock_t *m = ctx; (void)type;
    if (m->create_result != 0u) return false;
    /* A new Create discards any data written since the last Execute. */
    m->offset = m->committed_offset;
    m->size = size; m->object_start = m->committed_offset;
    ++m->creates; return true;
}
static uint8_t mock_create_failure_result(void *ctx)
{
    mock_t *m = ctx;
    return m->create_result;
}
static bool mock_write(void *ctx, uint8_t type, uint32_t offset,
                       const uint8_t *data, size_t length)
{
    mock_t *m = ctx; (void)type;
    if (offset != m->offset || offset + length > sizeof(m->bytes)) return false;
    memcpy(m->bytes + offset, data, length);
    m->offset += (uint32_t)length; ++m->writes; return true;
}
static uint8_t mock_execute(void *ctx, uint8_t type, uint32_t size)
{
    mock_t *m = ctx; (void)type;
    if (size != m->size || m->offset - m->object_start != size)
        return KURO_SDFU_RESULT_INVALID_PARAMETER;
    if (m->execute_result != 0u) return m->execute_result;
    ++m->executes;
    m->committed_offset = m->offset;
    m->object_start = m->offset;
    return KURO_SDFU_RESULT_SUCCESS;
}
static bool mock_abort(void *ctx, uint8_t type)
{
    mock_t *m = ctx;
    (void)type;
    ++m->aborts;
    m->offset = 0;
    m->committed_offset = 0;
    m->object_start = 0;
    m->size = 0;
    return true;
}
static bool mock_hardware_version(void *ctx, uint8_t payload[20])
{
    (void)ctx;
    for (unsigned i = 0; i < 20; ++i) payload[i] = (uint8_t)(i + 1u);
    return true;
}
static bool mock_firmware_version(void *ctx, uint8_t index, uint8_t payload[13])
{
    (void)ctx;
    memset(payload, 0, 13);
    payload[0] = (index == 0u) ? 1u : 0xFFu;
    return true;
}
static size_t send(kuro_sdfu_object_session_t *s, const uint8_t *p, size_t n,
                   uint8_t *r)
{
    return kuro_sdfu_object_process(s, p, n, r, 32);
}
int main(void)
{
    mock_t mock = {0};
    kuro_sdfu_backend_t backend = {
        .select = mock_select, .create = mock_create,
        .create_failure_result = mock_create_failure_result, .write = mock_write,
        .execute = mock_execute, .abort = mock_abort,
        .get_hardware_version = mock_hardware_version,
        .get_firmware_version = mock_firmware_version, .context = &mock,
        .max_data_object_size = 16, .serial_mtu = 128
    };
    kuro_sdfu_object_session_t s;
    uint8_t r[32];
    const uint8_t select_data[] = {0x06, 2};
    const uint8_t create_data[] = {0x01, 2, 16, 0, 0, 0};
    const uint8_t write_unaligned_data[] = {0x08, 1, 2, 3};
    const uint8_t write_a[] = {0x08, 1, 2, 3, 4};
    const uint8_t write_b[] = {0x08, 5, 6, 7, 8};
    const uint8_t write_c[] = {0x08, 9, 10, 11, 12};
    const uint8_t write_d[] = {0x08, 13, 14, 15, 16};
    const uint8_t checksum[] = {0x03};
    const uint8_t execute[] = {0x04};
    const uint8_t mtu[] = {0x07};
    const uint8_t set_prn[] = {0x02, 3, 0};
    const uint8_t abort_cmd[] = {0x0C};
    const uint8_t protocol_version[] = {0x00};
    const uint8_t hardware_version[] = {0x0A};
    const uint8_t firmware_version[] = {0x0B, 0};
    const uint8_t create_data_2[] = {0x01, 2, 16, 0, 0, 0};
    const uint8_t write_e[] = {0x08, 17, 18, 19, 20};
    const uint8_t write_f[] = {0x08, 21, 22, 23, 24};
    const uint8_t write_g[] = {0x08, 25, 26, 27, 28};
    const uint8_t write_h[] = {0x08, 29, 30, 31, 32};
    const uint8_t write_i[] = {0x08, 33, 34, 35, 36};
    const uint8_t create_data_retry_partial[] = {0x01, 2, 12, 0, 0, 0};

    kuro_sdfu_object_session_init(&s, &backend);
    assert(send(&s, protocol_version, sizeof(protocol_version), r) == 4);
    assert(r[0] == 0x60 && r[1] == 0x00 && r[2] == 0x01 && r[3] == 0x01);
    assert(send(&s, hardware_version, sizeof(hardware_version), r) == 23);
    assert(r[0] == 0x60 && r[1] == 0x0A && r[2] == 0x01 && r[3] == 1 && r[22] == 20);
    assert(send(&s, firmware_version, sizeof(firmware_version), r) == 16);
    assert(r[0] == 0x60 && r[1] == 0x0B && r[2] == 0x01 && r[3] == 1);
    {
        const uint8_t malformed_info[] = {0x0A, 0x00};
        const uint8_t unsupported[] = {0x05};
        assert(send(&s, malformed_info, sizeof(malformed_info), r) == 3);
        assert(r[2] == KURO_SDFU_RESULT_INVALID_PARAMETER);
        assert(send(&s, unsupported, sizeof(unsupported), r) == 3);
        assert(r[2] == KURO_SDFU_RESULT_OP_CODE_NOT_SUPPORTED);
        {
            const uint8_t select_bad_type[] = {0x06, 3};
            const uint8_t create_bad_type[] = {0x01, 3, 1, 0, 0, 0};
            assert(send(&s, select_bad_type, sizeof(select_bad_type), r) == 3);
            assert(r[2] == KURO_SDFU_RESULT_UNSUPPORTED_TYPE);
            assert(send(&s, create_bad_type, sizeof(create_bad_type), r) == 3);
            assert(r[2] == KURO_SDFU_RESULT_UNSUPPORTED_TYPE);
        }
    }
    assert(send(&s, set_prn, sizeof(set_prn), r) == 3);
    assert(send(&s, select_data, sizeof(select_data), r) == 15);
    assert(kuro_sdfu_read_u32_le(r + 3) == 16);
    assert(send(&s, create_data, sizeof(create_data), r) == 3);
    /* Simulate a partial WRITE followed by OpenDFU's checksum-failure retry:
       Create must rewind both the protocol offset and backend write pointer. */
    assert(send(&s, write_a, sizeof(write_a), r) == 0);
    assert(s.offset == 4 && mock.offset == 4);
    assert(send(&s, create_data, sizeof(create_data), r) == 3);
    assert(s.offset == 0 && mock.offset == 0);
    assert(s.crc_state == 0xFFFFFFFFu);
    assert(mock.creates == 2);
    /* Firmware data remains word-aligned even though command objects do not.
       Verify the malformed packet does not reach the backend; earlier valid
       writes in this same object have already incremented the counter. */
    {
        unsigned writes_before = mock.writes;
        assert(send(&s, write_unaligned_data, sizeof(write_unaligned_data), r) == 3);
        assert(r[2] == KURO_SDFU_RESULT_INVALID_PARAMETER);
        assert(mock.writes == writes_before);
    }
    assert(send(&s, write_a, sizeof(write_a), r) == 0);
    assert(kuro_sdfu_object_take_prn_response(&s, r, sizeof(r)) == 0);
    assert(send(&s, write_b, sizeof(write_b), r) == 0);
    assert(kuro_sdfu_object_take_prn_response(&s, r, sizeof(r)) == 0);
    assert(send(&s, write_c, sizeof(write_c), r) == 0);
    assert(kuro_sdfu_object_take_prn_response(&s, r, sizeof(r)) == 11);
    assert(kuro_sdfu_read_u32_le(r + 3) == 12);
    assert(send(&s, write_d, sizeof(write_d), r) == 0);
    assert(kuro_sdfu_object_take_prn_response(&s, r, sizeof(r)) == 0);
    assert(mock.writes == 5);
    assert(send(&s, checksum, sizeof(checksum), r) == 11);
    assert(kuro_sdfu_read_u32_le(r + 3) == 16);
    assert(kuro_sdfu_read_u32_le(r + 7) == mock_crc32(mock.bytes, 16));
    assert(send(&s, execute, sizeof(execute), r) == 3);
    assert(mock.executes == 1);
    /* OpenDFU may resend Execute after a lost response or at a chunk boundary. */
    assert(send(&s, execute, sizeof(execute), r) == 3);
    assert(r[2] == KURO_SDFU_RESULT_SUCCESS);
    assert(mock.executes == 1);
    /* A Nordic data object remains selected after Execute. The next object
       starts at the previous cumulative offset, without another Select. */
    assert(send(&s, create_data_2, sizeof(create_data_2), r) == 3);
    assert(send(&s, write_e, sizeof(write_e), r) == 0);
    assert(kuro_sdfu_object_take_prn_response(&s, r, sizeof(r)) == 0);
    assert(send(&s, write_f, sizeof(write_f), r) == 0);
    assert(kuro_sdfu_object_take_prn_response(&s, r, sizeof(r)) == 0);
    assert(send(&s, write_g, sizeof(write_g), r) == 0);
    /* Nordic resets PRN count at Create Object; the next receipt is after
       three writes in this object, not two due to a leftover prior count. */
    assert(kuro_sdfu_object_take_prn_response(&s, r, sizeof(r)) == 11);
    assert(kuro_sdfu_read_u32_le(r + 3) == 28);
    assert(send(&s, write_h, sizeof(write_h), r) == 0);
    assert(kuro_sdfu_object_take_prn_response(&s, r, sizeof(r)) == 0);
    assert(send(&s, checksum, sizeof(checksum), r) == 11);
    assert(kuro_sdfu_read_u32_le(r + 3) == 32);
    assert(kuro_sdfu_read_u32_le(r + 7) == mock_crc32(mock.bytes, 32));
    assert(send(&s, execute, sizeof(execute), r) == 3);
    assert(mock.executes == 2);

    /* Reconnect at an Execute-committed boundary. OpenDFU re-selects the
       object, sends an idempotent Execute, then resumes with Write directly. */
    kuro_sdfu_object_session_init(&s, &backend);
    /* OpenDFU re-sends Set PRN for each new serial transport session. */
    assert(send(&s, set_prn, sizeof(set_prn), r) == 3);
    assert(send(&s, select_data, sizeof(select_data), r) == 15);
    assert(kuro_sdfu_read_u32_le(r + 7) == 32);
    assert(s.crc_state == (mock_crc32(mock.bytes, 32) ^ 0xFFFFFFFFu));
    assert(send(&s, execute, sizeof(execute), r) == 3);
    assert(r[2] == KURO_SDFU_RESULT_SUCCESS);
    assert(send(&s, write_a, sizeof(write_a), r) == 0);
    assert(s.created && s.object_size == 16 && s.offset == 36);
    assert(mock.offset == 36 && mock.creates == 3);
    assert(send(&s, checksum, sizeof(checksum), r) == 11);
    assert(kuro_sdfu_read_u32_le(r + 3) == 36);
    assert(kuro_sdfu_read_u32_le(r + 7) == mock_crc32(mock.bytes, 36));

    /* Reconnect halfway through an object. Select must return the live offset
       and CRC so OpenDFU resumes the same object without Create or erase. */
    kuro_sdfu_object_session_init(&s, &backend);
    /* PRN is negotiated again after reconnect; it is not persisted in DFU state. */
    assert(send(&s, set_prn, sizeof(set_prn), r) == 3);
    assert(send(&s, select_data, sizeof(select_data), r) == 15);
    assert(kuro_sdfu_read_u32_le(r + 7) == 36);
    assert(kuro_sdfu_read_u32_le(r + 11) == mock_crc32(mock.bytes, 36));
    assert(s.created && s.object_size == 16 && s.offset == 36 &&
           s.committed_offset == 32 && s.object_end == 48);
    assert(send(&s, write_b, sizeof(write_b), r) == 0);
    assert(send(&s, write_c, sizeof(write_c), r) == 0);
    assert(send(&s, write_d, sizeof(write_d), r) == 0);
    assert(kuro_sdfu_object_take_prn_response(&s, r, sizeof(r)) == 11);
    assert(kuro_sdfu_read_u32_le(r + 3) == 48);
    assert(send(&s, checksum, sizeof(checksum), r) == 11);
    assert(kuro_sdfu_read_u32_le(r + 3) == 48);
    assert(kuro_sdfu_read_u32_le(r + 7) == mock_crc32(mock.bytes, 48));
    assert(send(&s, execute, sizeof(execute), r) == 3);
    assert(mock.executes == 3);

    /* OpenDFU's transport-level retry after a mid-object resume creates the
       remaining-byte count, but retransmits from the object boundary. The
       target must restore the entire selected window, not truncate the object. */
    assert(send(&s, create_data, sizeof(create_data), r) == 3);
    assert(send(&s, write_e, sizeof(write_e), r) == 0);
    kuro_sdfu_object_session_init(&s, &backend);
    /* Reconnected OpenDFU transport re-applies its PRN interval. */
    assert(send(&s, set_prn, sizeof(set_prn), r) == 3);
    assert(send(&s, select_data, sizeof(select_data), r) == 15);
    assert(kuro_sdfu_read_u32_le(r + 7) == 52);
    assert(s.created && s.object_size == 16 && s.object_end == 64);
    assert(send(&s, create_data_retry_partial,
                sizeof(create_data_retry_partial), r) == 3);
    assert(s.created && s.object_size == 16 && s.offset == 48);
    assert(mock.size == 16 && mock.offset == 48);
    assert(send(&s, write_e, sizeof(write_e), r) == 0);
    assert(send(&s, write_i, sizeof(write_i), r) == 0);
    assert(send(&s, write_b, sizeof(write_b), r) == 0);
    assert(kuro_sdfu_object_take_prn_response(&s, r, sizeof(r)) == 11);
    assert(kuro_sdfu_read_u32_le(r + 3) == 60);
    assert(send(&s, write_c, sizeof(write_c), r) == 0);
    assert(send(&s, checksum, sizeof(checksum), r) == 11);
    assert(kuro_sdfu_read_u32_le(r + 3) == 64);
    assert(kuro_sdfu_read_u32_le(r + 7) == mock_crc32(mock.bytes, 64));
    assert(send(&s, execute, sizeof(execute), r) == 3);
    assert(mock.executes == 4);

    assert(send(&s, mtu, sizeof(mtu), r) == 5);
    assert(kuro_sdfu_read_u16_le(r + 3) == 128);

    /* Abort must cancel the backend session even between data objects. */
    assert(send(&s, abort_cmd, sizeof(abort_cmd), r) == 0);
    assert(mock.aborts == 1);
    assert(send(&s, execute, sizeof(execute), r) == 3);
    assert(r[2] != KURO_SDFU_RESULT_SUCCESS);
    assert(send(&s, select_data, sizeof(select_data), r) == 15);
    assert(send(&s, create_data, sizeof(create_data), r) == 3);
    assert(send(&s, select_data, sizeof(select_data), r) == 3);
    assert(r[2] == KURO_SDFU_RESULT_OPERATION_NOT_PERMITTED);
    assert(send(&s, abort_cmd, sizeof(abort_cmd), r) == 0);
    assert(mock.aborts == 2);
    kuro_sdfu_object_session_reset(&s);

    /* Init/command objects are protobuf byte streams and need not be word-sized. */
    memset(&mock, 0, sizeof(mock));
    kuro_sdfu_object_session_init(&s, &backend);
    {
        const uint8_t select_command[] = {0x06, 1};
        const uint8_t create_command[] = {0x01, 1, 3, 0, 0, 0};
        const uint8_t write_command[] = {0x08, 0xAA, 0xBB, 0xCC};
        assert(send(&s, select_command, sizeof(select_command), r) == 15);
        assert(send(&s, create_command, sizeof(create_command), r) == 3);
        assert(send(&s, write_command, sizeof(write_command), r) == 0);
        assert(mock.writes == 1 && mock.offset == 3);
        assert(send(&s, execute, sizeof(execute), r) == 3);
        assert(r[2] == KURO_SDFU_RESULT_SUCCESS);
        /* A repeated Select reports the fully committed command offset, and
           the follow-up Execute is an idempotent success. */
        assert(send(&s, select_command, sizeof(select_command), r) == 15);
        assert(kuro_sdfu_read_u32_le(r + 7) == 3);
        assert(send(&s, execute, sizeof(execute), r) == 3);
        assert(r[2] == KURO_SDFU_RESULT_SUCCESS);
        assert(mock.executes == 1);
    }

    /* Command objects also resume from their live byte offset and CRC. */
    {
        const uint8_t select_command[] = {0x06, 1};
        const uint8_t create_command[] = {0x01, 1, 3, 0, 0, 0};
        const uint8_t write_command_first[] = {0x08, 0xAA};
        const uint8_t write_command_rest[] = {0x08, 0xBB, 0xCC};
        memset(&mock, 0, sizeof(mock));
        kuro_sdfu_object_session_init(&s, &backend);
        assert(send(&s, select_command, sizeof(select_command), r) == 15);
        assert(send(&s, create_command, sizeof(create_command), r) == 3);
        assert(send(&s, write_command_first, sizeof(write_command_first), r) == 0);
        kuro_sdfu_object_session_init(&s, &backend);
        assert(send(&s, select_command, sizeof(select_command), r) == 15);
        assert(kuro_sdfu_read_u32_le(r + 7) == 1);
        assert(kuro_sdfu_read_u32_le(r + 11) == mock_crc32(mock.bytes, 1));
        assert(s.created && s.object_size == 3 && s.offset == 1);
        assert(send(&s, write_command_rest, sizeof(write_command_rest), r) == 0);
        assert(send(&s, execute, sizeof(execute), r) == 3);
        assert(r[2] == KURO_SDFU_RESULT_SUCCESS);
        assert(mock.committed_offset == 3);
    }

    /* Set PRN is only a transport setting. Reinitializing its object-session
       bookkeeping must not Abort an in-flight firmware update. */
    memset(&mock, 0, sizeof(mock));
    kuro_sdfu_object_session_init(&s, &backend);
    assert(send(&s, select_data, sizeof(select_data), r) == 15);
    assert(send(&s, create_data, sizeof(create_data), r) == 3);
    assert(s.created);
    kuro_sdfu_object_session_init(&s, &backend);
    assert(!s.created && !s.selected);
    assert(mock.aborts == 0);
    assert(send(&s, select_data, sizeof(select_data), r) == 15);
    assert(r[2] == KURO_SDFU_RESULT_SUCCESS);
    assert(send(&s, create_data, sizeof(create_data), r) == 3);
    assert(s.created);

    /* Backend Execute failures retain their specific Nordic result code. */
    {
        const uint8_t select_command[] = {0x06, 1};
        const uint8_t create_command[] = {0x01, 1, 1, 0, 0, 0};
        const uint8_t write_command[] = {0x08, 0xAA};
        memset(&mock, 0, sizeof(mock));
        kuro_sdfu_object_session_init(&s, &backend);
        assert(send(&s, select_command, sizeof(select_command), r) == 15);
        assert(send(&s, create_command, sizeof(create_command), r) == 3);
        assert(send(&s, write_command, sizeof(write_command), r) == 0);
        mock.execute_result = KURO_SDFU_RESULT_OPERATION_FAILED;
        assert(send(&s, execute, sizeof(execute), r) == 3);
        assert(r[2] == KURO_SDFU_RESULT_OPERATION_FAILED);
        assert(s.created);
        /* Failed Execute leaves the object uncommitted; Create retries from
           the previous committed boundary rather than the failed tail. */
        assert(send(&s, create_command, sizeof(create_command), r) == 3);
        assert(s.offset == 0 && mock.offset == 0);
        assert(s.crc_state == 0xFFFFFFFFu);
    }

    /* Backend Create failures must retain their precise Nordic result code. */
    {
        memset(&mock, 0, sizeof(mock));
        kuro_sdfu_object_session_init(&s, &backend);
        assert(send(&s, select_data, sizeof(select_data), r) == 15);
        mock.create_result = KURO_SDFU_RESULT_OPERATION_NOT_PERMITTED;
        assert(send(&s, create_data, sizeof(create_data), r) == 3);
        assert(r[2] == KURO_SDFU_RESULT_OPERATION_NOT_PERMITTED);
        assert(mock.creates == 0);
    }

    return 0;
}
