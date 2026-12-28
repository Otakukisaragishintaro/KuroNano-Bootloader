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
"""
new = """        if (sectionIdx < NUM_FILES) {
            memcpy(data, info[sectionIdx].content, strlen(info[sectionIdx].content));
        } else { // generate the UF2 file data on-the-fly
            sectionIdx -= NUM_FILES;
"""
assert old in s, "Expected data-region dispatch block was not found"
s = s.replace(old, new, 1)

p.write_text(s, encoding="utf-8")
print("Patched GhostFAT: CURRENT.UF2 hidden; UF2 data region remains mapped.")
