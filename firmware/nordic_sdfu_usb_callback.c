#include <stdint.h>
#include "nordic_sdfu_adapter.h"

/* Keep this definition in a translation unit that does not include TinyUSB's
 * weak callback declaration, so the application override is a strong symbol. */
void tud_cdc_tx_complete_cb(uint8_t itf)
{
    if (itf == 0u)
        kuro_nordic_sdfu_cdc_tx_complete();
}
