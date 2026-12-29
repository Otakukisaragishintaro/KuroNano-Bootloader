#!/usr/bin/env python3
"""Hide CURRENT.UF2 without changing GhostFAT's reserved UF2 cluster/LBA layout."""
from pathlib import Path

p = Path("src/usb/uf2/ghostfat.c")
s = p.read_text(encoding="utf-8")

# Keep the third TextFile slot as a layout reservation. NUM_FILES drives
# UF2_FIRST_SECTOR and FAT allocation; removing this slot shifts the UF2 file
# onto INDEX.HTM's cluster and makes host writes land at the wrong LBA.
old_slot = """    // current.uf2 must be the last element and its content must be NULL
    {.name = "CURRENT UF2", .content = NULL},
"""
new_slot = """    // Reserved UF2 layout slot. It is deliberately not exposed in the root directory.
    {.name = "", .content = NULL},
"""
if s.count(old_slot) != 1:
    raise SystemExit(f"Expected exactly one CURRENT.UF2 layout slot; found {s.count(old_slot)}")
s = s.replace(old_slot, new_slot, 1)

# Keep the original NUM_FILES-based FAT allocation and UF2_FIRST_SECTOR math.
# Expose only the two real information files in the root directory.
old_dir = """        for (uint32_t i = DIRENTRIES_PER_SECTOR * sectionIdx;
             remainingEntries > 0 && i < NUM_FILES;
             i++, d++) {
"""
new_dir = """        for (uint32_t i = DIRENTRIES_PER_SECTOR * sectionIdx;
             remainingEntries > 0 && i < NUM_FILES - 1;
             i++, d++) {
"""
if s.count(old_dir) != 1:
    raise SystemExit(f"Expected exactly one root-directory file loop; found {s.count(old_dir)}")
s = s.replace(old_dir, new_dir, 1)

# read_block() zeroes the sector at entry. Keep the static file LBA range
# unchanged, but never synthesize UF2 blocks from application flash.
old_data = """        if (sectionIdx < NUM_FILES - 1) {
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
new_data = """        if (sectionIdx < NUM_FILES - 1) {
            memcpy(data, info[sectionIdx].content, strlen(info[sectionIdx].content));
        }
        // All remaining data-region sectors stay zero-filled: no flash readback.
"""
if s.count(old_data) != 1:
    raise SystemExit(f"Expected exactly one firmware readback generator; found {s.count(old_data)}")
s = s.replace(old_data, new_data, 1)

# Fail closed if a future upstream change invalidates the layout assumptions.
assert "NUM_FILES          (ARRAY_SIZE(info))" in s
assert "UF2_FIRST_SECTOR   ((NUM_FILES + 1) * BPB_SECTORS_PER_CLUSTER)" in s
assert "remainingEntries > 0 && i < NUM_FILES - 1" in s
assert "if (sectionIdx < NUM_FILES - 1)" in s
assert "memcpy(bl->data, (void *)addr" not in s
assert '"CURRENT UF2"' not in s

p.write_text(s, encoding="utf-8")
print("CURRENT.UF2 hidden; original NUM_FILES/FAT/UF2 LBA reservation retained; firmware readback sectors remain zero.")
