#!/usr/bin/env python3
"""Apply the narrowly-scoped GhostFAT change for a hidden CURRENT.UF2 entry."""
from pathlib import Path

p = Path("src/usb/uf2/ghostfat.c")
s = p.read_text(encoding="utf-8")

old = """    {.name = "INFO_UF2TXT", .content = infoUf2File},
    {.name = "INDEX   HTM", .content = indexFile},

    // current.uf2 must be the last element and its content must be NULL
    {.name = "CURRENT UF2", .content = NULL},
"""
new = """    {.name = "INFO_UF2TXT", .content = infoUf2File},
    {.name = "INDEX   HTM", .content = indexFile},
"""
assert old in s, "Expected upstream info[] block was not found"
s = s.replace(old, new, 1)

old = "#define UF2_FIRST_SECTOR   ((NUM_FILES + 1) * BPB_SECTORS_PER_CLUSTER)"
new = "#define UF2_FIRST_SECTOR   ((NUM_FILES + 2) * BPB_SECTORS_PER_CLUSTER)"
assert old in s, "Expected UF2_FIRST_SECTOR definition was not found"
s = s.replace(old, new, 1)

old = """        if (sectionIdx < NUM_FILES - 1) {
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
"""
new = """        if (sectionIdx < NUM_FILES) {
            memcpy(data, info[sectionIdx].content, strlen(info[sectionIdx].content));
        }
        // The UF2 data area is intentionally write-only. read_block() zeroed
        // the sector above, so USB mass-storage reads cannot export application
        // flash contents. Incoming UF2 writes are still handled by write_block().
"""
assert old in s, "Expected data-region dispatch block was not found"
s = s.replace(old, new, 1)

p.write_text(s, encoding="utf-8")
print("Patched GhostFAT: CURRENT.UF2 hidden; UF2 data-sector reads return zero; writes remain enabled.")
