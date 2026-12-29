#!/usr/bin/env python3
"""Remove CURRENT.UF2 export generation from Adafruit GhostFAT, preserving UF2 writes."""
from pathlib import Path

p = Path("src/usb/uf2/ghostfat.c")
s = p.read_text(encoding="utf-8")

pairs = [
("""    // current.uf2 must be the last element and its content must be NULL
    {.name = "CURRENT UF2", .content = NULL},
""", """    // CURRENT.UF2 export is intentionally omitted on KuroNano.
"""),
("""            // WARNING -- code presumes only one NULL .content for .UF2 file
            //            and all non-NULL .content fit in one sector
            //            and requires it be the last element of the array
            uint32_t const end = (NUM_FILES * FAT_ENTRY_SIZE) + (2 * FAT_ENTRY_SIZE);
""", """            // Reserve FAT entries only for the static information files.
            uint32_t const end = (NUM_FILES + 2) * FAT_ENTRY_SIZE;
"""),
("""            d->size = (inf->content ? strlen(inf->content) : UF2_SIZE);
""", """            d->size = strlen(inf->content);
"""),
("""        if (sectionIdx < NUM_FILES - 1) {
            memcpy(data, info[sectionIdx].content, strlen(info[sectionIdx].content));
        } else { // generate the UF2 file data on-the-fly
            sectionIdx -= NUM_FILES - 1;
            uint32_t addr = USER_FLASH_START + (sectionIdx * UF2_FIRMWARE_BYTES_PER_SECTOR);
            if (addr < CFG_UF2_FLASH_SIZE) {
                UF2_Block *bl = (void *)data;
                bl->magicStart0 = UF2_MAGIC_START0;
                bl->magicStart1 = UF2_MAGIC_START1;
                bl->magicEnd = UF2_MAGIC_END;
                bl->blockNo = sectionIdx;
                bl->numBlocks = UF2_SECTORS;
                bl->targetAddr = addr;
                bl->payloadSize = UF2_FIRMWARE_BYTES_PER_SECTOR;
                bl->flags = UF2_FLAG_FAMILYID;
                bl->familyID = CFG_UF2_BOARD_APP_ID;
                memcpy(bl->data, (void *)addr, bl->payloadSize);
            }
        }
""", """        if (sectionIdx < NUM_FILES) {
            memcpy(data, info[sectionIdx].content, strlen(info[sectionIdx].content));
        }
        // No CURRENT.UF2 entry or firmware readback data is generated.
"""),
]

for old, new in pairs:
    if s.count(old) != 1:
        raise SystemExit(f"Expected exactly one source block; found {s.count(old)}: {old[:80]!r}")
    s = s.replace(old, new, 1)

p.write_text(s, encoding="utf-8")
print("Removed CURRENT.UF2 directory entry and firmware readback generator; UF2 write_block() is untouched.")
