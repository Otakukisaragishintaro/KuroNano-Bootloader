#!/usr/bin/env python3
"""Patch the shared SLIP-frame dispatcher for Nordic Serial DFU negotiation.

This first firmware milestone handles Set PRN and Get Serial MTU. It does not
pretend that the Nordic object/flash backend is implemented.
"""
from pathlib import Path

TARGET = Path("lib/sdk/components/libraries/hci/hci_transport.c")
MARKER = "NORDIC_SDFU_TRANSPORT_PATCH"

CODE = r"""
/* NORDIC_SDFU_TRANSPORT_PATCH
 * Conservative full-speed USB CDC wire MTU. The host halves this value for
 * worst-case SLIP escaping and subtracts the Write opcode and leading END.
 */
#define NORDIC_SDFU_SLIP_MTU              64u
#define NORDIC_SDFU_RSP_SUCCESS            0x01u
#define NORDIC_SDFU_RSP_OPCODE_UNSUPPORTED 0x02u
#define NORDIC_SDFU_RSP_INVALID_PARAMETER  0x03u

static bool     m_nordic_sdfu_session;
static uint16_t m_nordic_sdfu_prn;
static uint8_t  m_nordic_sdfu_response[8];
static uint32_t m_nordic_sdfu_response_length;
static bool     m_nordic_sdfu_response_pending;

static void nordic_sdfu_response_flush(void)
{
    uint32_t err_code;

    if (!m_nordic_sdfu_response_pending)
    {
        return;
    }

    err_code = hci_slip_write(m_nordic_sdfu_response,
                              m_nordic_sdfu_response_length);
    if (err_code == NRF_SUCCESS)
    {
        m_nordic_sdfu_response_pending = false;
    }
}

static void nordic_sdfu_response_send(uint8_t opcode,
                                      uint8_t result,
                                      const uint8_t * p_payload,
                                      uint32_t payload_length)
{
    if (payload_length > (sizeof(m_nordic_sdfu_response) - 3u))
    {
        result = NORDIC_SDFU_RSP_INVALID_PARAMETER;
        payload_length = 0u;
    }

    m_nordic_sdfu_response[0] = 0x60u;
    m_nordic_sdfu_response[1] = opcode;
    m_nordic_sdfu_response[2] = result;

    if ((payload_length != 0u) && (p_payload != NULL))
    {
        uint32_t i;\n        for (i = 0u; i < payload_length; ++i)\n        {\n            m_nordic_sdfu_response[3u + i] = p_payload[i];\n        }
    }

    m_nordic_sdfu_response_length = 3u + payload_length;
    m_nordic_sdfu_response_pending = true;
    nordic_sdfu_response_flush();
}

/* Strict request grammar; never classify a frame by its first byte alone. */
static bool nordic_sdfu_request_length_valid(const uint8_t * p_packet,
                                             uint32_t length)
{
    if ((p_packet == NULL) || (length == 0u))
    {
        return false;
    }

    switch (p_packet[0])
    {
        case 0x01u: return length == 6u; /* Create Object */
        case 0x02u: return length == 3u; /* Set PRN */
        case 0x03u: return length == 1u; /* Checksum */
        case 0x04u: return length == 1u; /* Execute */
        case 0x06u: return length == 2u; /* Select Object */
        case 0x07u: return length == 1u; /* Get Serial MTU */
        case 0x08u: return length >= 2u; /* Write */
        case 0x0Cu: return length == 1u; /* Abort */
        default:    return false;
    }
}

/*
 * The exact 3-byte Set PRN frame cannot be a valid HCI ACK (4-byte header)
 * or HCI vendor packet (header + CRC). It is the only frame that can enter
 * Nordic mode. Once entered, the stream remains Nordic until reset.
 */
static bool nordic_sdfu_frame_handle(const uint8_t * p_packet, uint32_t length)
{
    uint8_t opcode;
    UNUSED_VARIABLE(m_nordic_sdfu_prn);

    if (!m_nordic_sdfu_session)
    {
        if ((m_tx_state != TX_STATE_IDLE) ||
            (p_packet == NULL) ||
            (length != 3u) ||
            (p_packet[0] != 0x02u))
        {
            return false;
        }

        m_nordic_sdfu_session = true;
    }

    if ((p_packet == NULL) || (length == 0u))
    {
        return true;
    }

    opcode = p_packet[0];
    if (!nordic_sdfu_request_length_valid(p_packet, length))
    {
        nordic_sdfu_response_send(opcode,
                                  NORDIC_SDFU_RSP_INVALID_PARAMETER,
                                  NULL,
                                  0u);
        return true;
    }

    switch (opcode)
    {
        case 0x02u: /* Set PRN */
            m_nordic_sdfu_prn = (uint16_t)p_packet[1] |
                                ((uint16_t)p_packet[2] << 8u);
            nordic_sdfu_response_send(opcode, NORDIC_SDFU_RSP_SUCCESS, NULL, 0u);
            return true;

        case 0x07u: /* Get Serial MTU */
        {
            const uint8_t mtu[2] = {
                (uint8_t)(NORDIC_SDFU_SLIP_MTU & 0xFFu),
                (uint8_t)(NORDIC_SDFU_SLIP_MTU >> 8u)
            };
            nordic_sdfu_response_send(opcode, NORDIC_SDFU_RSP_SUCCESS, mtu, sizeof(mtu));
            return true;
        }

        default:
            /*
             * Do not acknowledge Create/Write/Checksum/Execute/Select/Abort
             * until their persistent object store and flash backend exist.
             * An explicit error is safer than a false successful DFU.
             */
            nordic_sdfu_response_send(opcode,
                                      NORDIC_SDFU_RSP_OPCODE_UNSUPPORTED,
                                      NULL,
                                      0u);
            return true;
    }
}
/* END NORDIC_SDFU_TRANSPORT_PATCH */
"""

RX_REARM = r"""
static void nordic_sdfu_rx_buffer_rearm(void)
{
    uint32_t err_code;

    if (mp_slip_used_rx_buffer != NULL)
    {
        err_code = hci_slip_rx_buffer_register(mp_slip_used_rx_buffer, HCI_RX_BUF_SIZE);
        APP_ERROR_CHECK(err_code);
    }
    else
    {
        err_code = hci_mem_pool_rx_produce(HCI_RX_BUF_SIZE,
                                           (void **)&mp_slip_used_rx_buffer);
        APP_ERROR_CHECK_BOOL((err_code == NRF_SUCCESS) || (err_code == NRF_ERROR_NO_MEM));

        err_code = hci_slip_rx_buffer_register(
            (err_code == NRF_SUCCESS) ? mp_slip_used_rx_buffer : m_rx_ack_buffer,
            (err_code == NRF_SUCCESS) ? HCI_RX_BUF_SIZE : ACK_BUF_SIZE);
        APP_ERROR_CHECK(err_code);
    }
}
"""

def patch_source(source: str) -> str:
    if MARKER in source:
        raise ValueError("Nordic SDFU transport patch is already present")

    anchor = "static uint8_t                         m_rx_ack_buffer[ACK_BUF_SIZE];"
    pos = source.find(anchor)
    if pos < 0:
        raise ValueError("Could not locate ACK_BUF_SIZE")
    line_end = source.find("\n", pos)
    if line_end < 0:
        raise ValueError("Malformed HCI transport source")
    source = source[:line_end + 1] + CODE + "\n" + source[line_end + 1:]

    event_marker = "/**@brief Function for handling slip events."
    idx = source.find(event_marker)
    if idx < 0:
        raise ValueError("Could not locate slip_event_handle")
    source = source[:idx] + RX_REARM + "\n" + source[idx:]

    tx_old = """        case HCI_SLIP_TX_DONE:
            tx_sm_event_handle(TX_EVENT_SLIP_TX_DONE);
            break;"""
    tx_new = """        case HCI_SLIP_TX_DONE:
            tx_sm_event_handle(TX_EVENT_SLIP_TX_DONE);
            nordic_sdfu_response_flush();
            break;"""
    if tx_old not in source:
        raise ValueError("Could not locate HCI_SLIP_TX_DONE branch")
    source = source.replace(tx_old, tx_new, 1)

    rx_old = """        case HCI_SLIP_RX_RDY:
            return_code = packet_type_decode(event.packet, event.packet_length);"""
    rx_new = """        case HCI_SLIP_RX_RDY:
            if (nordic_sdfu_frame_handle(event.packet, event.packet_length))
            {
                nordic_sdfu_rx_buffer_rearm();
                break;
            }

            return_code = packet_type_decode(event.packet, event.packet_length);"""
    if rx_old not in source:
        raise ValueError("Could not locate HCI_SLIP_RX_RDY branch")
    return source.replace(rx_old, rx_new, 1)


def main() -> None:
    source = TARGET.read_text(encoding="utf-8")
    TARGET.write_text(patch_source(source), encoding="utf-8")
    print("Installed Nordic Serial DFU Set-PRN/Get-MTU transport negotiation.")
    print("Create/Write/Checksum/Execute are explicitly unsupported pending flash backend.")


if __name__ == "__main__":
    main()
