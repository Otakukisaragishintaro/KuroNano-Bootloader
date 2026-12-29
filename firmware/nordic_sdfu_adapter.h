#ifndef KURO_NORDIC_SDFU_ADAPTER_H
#define KURO_NORDIC_SDFU_ADAPTER_H

#include <stdbool.h>
#include <stdint.h>

bool kuro_nordic_sdfu_rx(const uint8_t *packet, uint32_t length);
void kuro_nordic_sdfu_tx_done(void);
void kuro_nordic_sdfu_tx_available(void);
void kuro_nordic_sdfu_cdc_tx_complete(void);
void kuro_nordic_sdfu_close(void);

#endif
