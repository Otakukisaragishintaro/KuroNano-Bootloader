#!/usr/bin/env python3
"""Add a narrow raw-SLIP hook to Adafruit HCI transport for Nordic USB SDFU.

The existing HCI SLIP decoder remains the only USB CDC/SLIP reader. Frames are
offered to an optional raw handler before HCI packet decoding; unconsumed frames
continue through the original HCI path unchanged.
"""
from pathlib import Path

def replace_once(path: str, old: str, new: str) -> None:
    p = Path(path)
    source = p.read_text(encoding="utf-8")
    count = source.count(old)
    if count != 1:
        raise SystemExit(f"{path}: expected one patch anchor, found {count}")
    p.write_text(source.replace(old, new, 1), encoding="utf-8")

replace_once(
    "lib/sdk/components/libraries/hci/hci_slip.h",
    '''uint32_t hci_slip_write(const uint8_t * p_buffer, uint32_t length);''',
    '''uint32_t hci_slip_write(const uint8_t * p_buffer, uint32_t length);
/* Resume a partially queued USB CDC SLIP frame after the previous IN transfer completes. */
void hci_slip_tx_continue(void);'''
)
replace_once(
    "lib/sdk/components/libraries/hci/hci_slip.c",
    '''uint32_t hci_slip_rx_buffer_register(uint8_t * p_buffer, uint32_t length)
{''',
    '''void hci_slip_tx_continue(void)
{
#ifdef NRF_USBD
    if (m_current_state == SLIP_TRANSMITTING)
        transmit_buffer();
#endif
}

uint32_t hci_slip_rx_buffer_register(uint8_t * p_buffer, uint32_t length)
{'''
)

replace_once(
    "lib/sdk/components/libraries/hci/hci_slip.c",
    '''    m_rx_received_count = 0;
    handle_rx_byte      = handle_rx_byte_wait_start;
    return NRF_SUCCESS;''',
    '''    m_rx_received_count = 0;
    /* Nordic Open USB DFU accepts SLIP frames without a leading END byte.
     * Keep the decoder in payload mode after every RX buffer re-arm; a
     * leading END remains harmless and is treated as an empty delimiter. */
    handle_rx_byte      = handle_rx_byte_default;
    return NRF_SUCCESS;'''
)

replace_once(
    "lib/sdk/components/libraries/hci/hci_transport.h",
    '#include <stdint.h>\n#include "nrf_error.h"',
    '#include <stdint.h>\n#include <stdbool.h>\n#include "nrf_error.h"'
)
replace_once(
    "lib/sdk/components/libraries/hci/hci_transport.h",
    '''uint32_t hci_transport_tx_done_register(hci_transport_tx_done_handler_t event_handler);''',
    '''uint32_t hci_transport_tx_done_register(hci_transport_tx_done_handler_t event_handler);

/* Optional raw SLIP path. A handler returning true consumes the decoded frame;
 * false leaves it to the original HCI packet decoder. */
typedef bool (*hci_transport_raw_rx_handler_t)(const uint8_t *packet, uint32_t length);
typedef void (*hci_transport_raw_tx_done_handler_t)(void);
typedef void (*hci_transport_raw_tx_available_handler_t)(void);
uint32_t hci_transport_raw_rx_handler_reg(hci_transport_raw_rx_handler_t handler);
uint32_t hci_transport_raw_tx_done_handler_reg(hci_transport_raw_tx_done_handler_t handler);
uint32_t hci_transport_raw_tx_available_handler_reg(hci_transport_raw_tx_available_handler_t handler);
uint32_t hci_transport_raw_tx(const uint8_t *packet, uint32_t length);'''
)
replace_once(
    "lib/sdk/components/libraries/hci/hci_transport.c",
    '''static uint8_t                         m_rx_ack_buffer[ACK_BUF_SIZE];/**< RX buffer big enough to hold an acknowledgement packet and which is taken in use upon receiving  HCI_SLIP_RX_OVERFLOW event. */''',
    '''static uint8_t                         m_rx_ack_buffer[ACK_BUF_SIZE];/**< RX buffer big enough to hold an acknowledgement packet and which is taken in use upon receiving  HCI_SLIP_RX_OVERFLOW event. */
static hci_transport_raw_rx_handler_t     m_raw_rx_handler;
static hci_transport_raw_tx_done_handler_t m_raw_tx_done_handler;
static hci_transport_raw_tx_available_handler_t m_raw_tx_available_handler;
static bool                               m_raw_tx_active;'''
)
replace_once(
    "lib/sdk/components/libraries/hci/hci_transport.c",
    '''        case HCI_SLIP_TX_DONE:
            tx_sm_event_handle(TX_EVENT_SLIP_TX_DONE);
            break;

        case HCI_SLIP_RX_RDY:
            return_code = packet_type_decode(event.packet, event.packet_length);''',
    '''        case HCI_SLIP_TX_DONE:
            if (m_raw_tx_active)
            {
                m_raw_tx_active = false;
                if (m_raw_tx_done_handler != NULL)
                    m_raw_tx_done_handler();
            }
            else
            {
                tx_sm_event_handle(TX_EVENT_SLIP_TX_DONE);
                if (m_raw_tx_available_handler != NULL)
                    m_raw_tx_available_handler();
            }
            break;

        case HCI_SLIP_RX_RDY:
            if ((m_raw_rx_handler != NULL) &&
                m_raw_rx_handler(event.packet, event.packet_length))
            {
                /* Re-arm the exact buffer used by this frame. The overflow
                 * fallback buffer is smaller than the normal HCI RX buffer. */
                err_code = hci_slip_rx_buffer_register(
                    (uint8_t *)event.packet,
                    (event.packet == m_rx_ack_buffer) ? ACK_BUF_SIZE : HCI_RX_BUF_SIZE);
                APP_ERROR_CHECK(err_code);
                break;
            }

            return_code = packet_type_decode(event.packet, event.packet_length);'''
)
replace_once(
    "lib/sdk/components/libraries/hci/hci_transport.c",
    '''uint32_t hci_transport_open(void)
{''',
    '''uint32_t hci_transport_raw_rx_handler_reg(hci_transport_raw_rx_handler_t handler)
{
    m_raw_rx_handler = handler;
    return NRF_SUCCESS;
}

uint32_t hci_transport_raw_tx_done_handler_reg(hci_transport_raw_tx_done_handler_t handler)
{
    m_raw_tx_done_handler = handler;
    return NRF_SUCCESS;
}

uint32_t hci_transport_raw_tx_available_handler_reg(hci_transport_raw_tx_available_handler_t handler)
{
    m_raw_tx_available_handler = handler;
    return NRF_SUCCESS;
}

uint32_t hci_transport_raw_tx(const uint8_t *packet, uint32_t length)
{
    uint32_t err_code;
    if ((packet == NULL) || (length == 0))
        return NRF_ERROR_NULL;
    if ((m_tx_state != TX_STATE_IDLE) || m_raw_tx_active)
        return NRF_ERROR_BUSY;

    /* Mark before calling into SLIP so a fast completion cannot be mistaken
     * for an HCI acknowledgement/retransmission event. */
    m_raw_tx_active = true;
    err_code = hci_slip_write(packet, length);
    if (err_code != NRF_SUCCESS)
        m_raw_tx_active = false;
    return err_code;
}

uint32_t hci_transport_open(void)
{'''
)
replace_once(
    "lib/sdk/components/libraries/hci/hci_transport.c",
    '''    m_tx_done_result_code        = HCI_TRANSPORT_TX_DONE_FAILURE;

    uint32_t err_code = app_timer_create''',
    '''    m_tx_done_result_code        = HCI_TRANSPORT_TX_DONE_FAILURE;
    m_raw_tx_active              = false;

    uint32_t err_code = app_timer_create'''
)
replace_once(
    "lib/sdk/components/libraries/hci/hci_transport.c",
    '''    m_transport_tx_done_handle = NULL;
    m_transport_event_handle   = NULL;

    err_code = hci_mem_pool_close();''',
    '''    m_transport_tx_done_handle = NULL;
    m_transport_event_handle   = NULL;
    m_raw_rx_handler           = NULL;
    m_raw_tx_done_handler      = NULL;
    m_raw_tx_available_handler = NULL;
    m_raw_tx_active            = false;

    err_code = hci_mem_pool_close();'''
)

replace_once(
    "lib/sdk/components/libraries/hci/hci_transport.c",
    '''                        m_tx_done_result_code = HCI_TRANSPORT_TX_DONE_SUCCESS;
                        tx_sm_event_handle(TX_EVENT_VALID_RX_ACK);''',
    '''                        m_tx_done_result_code = HCI_TRANSPORT_TX_DONE_SUCCESS;
                        tx_sm_event_handle(TX_EVENT_VALID_RX_ACK);
                        if (m_raw_tx_available_handler != NULL)
                            m_raw_tx_available_handler();'''
)

print("Added optional raw-SLIP hooks while retaining the existing HCI/SLIP reader and default HCI path.")
