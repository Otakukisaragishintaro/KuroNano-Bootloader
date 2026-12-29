#!/usr/bin/env python3
"""Disable only the bootloader-image VID/PID board-ID equality check.

The incoming UF2 must still have the correct UF2 bootloader family, valid
addresses, required UICR bootloader/MBR pointers, and valid block structure.
"""
from pathlib import Path

path = Path("src/usb/uf2/ghostfat.c")
source = path.read_text(encoding="utf-8")
old = """        // Bootloader CF2 config
        if ( !state->boot_id_matches && (bl->targetAddr >= ((uint32_t) bootloaderConfig)) )
        {
          // check if bootloader ID matches current VID/PID
          for (uint32_t i=0; i < bl->payloadSize; i += 8)
          {
            uint32_t key;
            memcpy(&key, bl->data+i, 4);

            if ( key == CFG_BOOTLOADER_BOARD_ID )
            {
              uint32_t value;
              memcpy(&value, bl->data+i+4, 4);

              PRINTF("Bootloader ID = 0x%08lX and ", value);
              if ( value == ((USB_DESC_VID << 16) | USB_DESC_UF2_PID) )
              {
                PRINTF("matches our VID/PID\\r\\n");
                state->boot_id_matches = true;
                break;
              }
              else
              {
                PRINTF("DOES NOT match our VID/PID\\r\\n");
                state->aborted = true;
                return -1;
              }
            }
          }
        }

"""
if source.count(old) != 1:
    raise SystemExit(f"Expected exactly one VID/PID board-ID check; found {source.count(old)}")
source = source.replace(old, """        // Board-ID VID/PID equality check intentionally disabled.
        // This permits stock nice!nano and KuroNano bootloader images to
        // update each other. UF2 family, address and UICR safety checks remain.
""", 1)
path.write_text(source, encoding="utf-8")
print("Disabled only the bootloader board-ID VID/PID equality check.")
