import unittest

from patch_nordic_sdfu_transport import patch_source


FIXTURE = """#define ACK_BUF_SIZE 5u
static tx_state_t m_tx_state;
static uint8_t                         m_rx_ack_buffer[ACK_BUF_SIZE];
void slip_event_handle(hci_slip_evt_t event)
{
    switch (event.evt_type)
    {
        case HCI_SLIP_TX_DONE:
            tx_sm_event_handle(TX_EVENT_SLIP_TX_DONE);
            break;
        case HCI_SLIP_RX_RDY:
            return_code = packet_type_decode(event.packet, event.packet_length);
        default:
            break;
    }
}
"""


class TransportPatchTests(unittest.TestCase):
    def test_dispatch_precedes_hci_decoder(self):
        patched = patch_source(FIXTURE)
        self.assertLess(
            patched.index("nordic_sdfu_frame_handle(event.packet"),
            patched.index("packet_type_decode(event.packet"),
        )
        self.assertIn("NORDIC_SDFU_SLIP_MTU              64u", patched)
        self.assertIn("nordic_sdfu_rx_buffer_rearm();", patched)
        self.assertIn("nordic_sdfu_response_flush();", patched)

    def test_patch_refuses_duplicate_application(self):
        with self.assertRaises(ValueError):
            patch_source(patch_source(FIXTURE))


if __name__ == "__main__":
    unittest.main()
