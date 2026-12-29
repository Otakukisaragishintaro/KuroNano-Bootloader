#!/usr/bin/env python3
"""Enable APPROTECT on first boot for UF2-installed KuroNano bootloaders."""
from pathlib import Path

path = Path("src/main.c")
source = path.read_text(encoding="utf-8")

helper = r"""
#ifdef ENABLE_APPROTECT
// UF2 updates do not program UICR.APPROTECT on this stock bootloader path.
// Therefore set protection on the first execution after installation/update.
static void approtect_uicr_enable(void)
{
  if ((NRF_UICR->APPROTECT & 0xFFu) != 0u)
  {
    NRF_NVMC->CONFIG = NVMC_CONFIG_WEN_Wen;
    while (NRF_NVMC->READY != NVMC_READY_READY_Ready) { }
    NRF_UICR->APPROTECT = 0xFFFFFF00u; // PALL=0: enable access-port protection.
    while (NRF_NVMC->READY != NVMC_READY_READY_Ready) { }
    NRF_NVMC->CONFIG = NVMC_CONFIG_WEN_Ren;
    while (NRF_NVMC->READY != NVMC_READY_READY_Ready) { }
    NVIC_SystemReset();
  }
}
#endif

"""

needle = "int main(void) {"
if "static void approtect_uicr_enable(void)" not in source:
    if source.count(needle) != 1:
        raise SystemExit("Could not uniquely locate main() in src/main.c")
    source = source.replace(needle, helper + needle, 1)

call = """int main(void) {
#ifdef ENABLE_APPROTECT
  approtect_uicr_enable();
#endif
"""
if "  approtect_uicr_enable();" not in source:
    if source.count(needle) != 1:
        raise SystemExit("Could not uniquely locate main() for APPROTECT call")
    source = source.replace(needle, call, 1)

# Ensure the lock executes before the normal bootloader initialization.
main_start = source.index("int main(void) {")
call_pos = source.index("  approtect_uicr_enable();", main_start)
first_init = source.find("board_init", main_start)
if first_init != -1 and call_pos > first_init:
    raise SystemExit("APPROTECT call must run before board initialization")

path.write_text(source, encoding="utf-8")
print("APPROTECT first-boot lock is enabled before normal bootloader initialization.")
