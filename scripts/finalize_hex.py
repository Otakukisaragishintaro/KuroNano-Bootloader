#!/usr/bin/env python3
"""Merge APPROTECT=0x00 into the built Intel HEX without changing other UICR words."""
import sys
from intelhex import IntelHex

if len(sys.argv) != 3:
    raise SystemExit("usage: finalize_hex.py INPUT.hex OUTPUT.hex")

image = IntelHex(sys.argv[1])
# Nordic nRF52840 UICR.APPROTECT: PALL=0x00 enables protection.
# Only this four-byte word is changed; REGOUT0 and all other UICR fields remain intact.
image.puts(0x10001208, bytes((0x00, 0x00, 0x00, 0x00)))
image.write_hex_file(sys.argv[2], byte_count=16)
print(f"Wrote {sys.argv[2]} with UICR.APPROTECT=0x00000000")
