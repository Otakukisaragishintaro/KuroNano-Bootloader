#!/usr/bin/env python3
"""Add a first-boot UICR.APPROTECT lock for UF2-installed bootloaders."""
from pathlib import Path

path = Path("src/main.c")
source = path.read_text()

helper = r"""
#ifdef ENABLE_APPROTECT
// The stock UF2 self-update path validates UICR boot addresses but does not
// program UICR. Set APPROTECT here so a UF2-installed bootloader also locks
// older nRF52840 revisions that do not implement FORCEPROTECT.
static void approtect_uicr_enable(void)
{
  uint32_t current = NRF_UICR->APPROTECT;
  uint32_t value = current & ~0xFFu; // PALL=0 enables access-port protection.

  if ((current & 0xFFu) != 0u)
  {
    NRF_NVMC->CONFIG = NVMC_CONFIG_WEN_Wen;
    while (NRF_NVMC->READY != NVMC_READY_READY_Ready) { }
    NRF_UICR->APPROTECT = value;
    while (NRF_NVMC->READY != NVMC_READY_READY_Ready) { }
    NRF_NVMC->CONFIG = NVMC_CONFIG_WEN_Ren;
    while (NRF_NVMC->READY != NVMC_READY_READY_Ready) { }
    NVIC_SystemReset();
  }
}
#endif

"""

needle = "int main(void) {"
if helper.strip() not in source:
    if source.count(needle) != 1:
        raise SystemExit("Could not uniquely locate main() in src/main.c")
    source = source.replace(needle, helper + needle, 1)

call = """int main(void) {
#ifdef ENABLE_APPROTECT
  approtect_uicr_enable();
#endif
"""
if "approtect_uicr_enable();" not in source:
    source = source.replace(needle, call, 1)

path.write_text(source)
print("Patched src/main.c: first-boot UICR.APPROTECT programming enabled")
