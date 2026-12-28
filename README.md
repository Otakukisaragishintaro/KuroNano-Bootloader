# nice!nano v2 Bootloader customization

Builds Adafruit nRF52 Bootloader **0.11.0** for **nice!nano v2 / nRF52840** with **S140 6.1.1**.

## Customizations
- Removes the virtual `CURRENT.UF2` root-directory entry while preserving the two informational files.
- Keeps the UF2 firmware data area and write path intact. The GhostFAT cluster/FAT offsets are adjusted for the removed directory entry.
- Adds the nRF52840 UICR.APPROTECT word (`0x10001208 = 0x00000000`) to the final Intel HEX.

## Build
GitHub Actions can be started manually from **Actions → Build nice!nano v2 bootloader → Run workflow**. A push to main that changes the workflow, scripts, or README also starts a build.

The output artifact is:
`nice_nano_bootloader-0.11.0_s140_6.1.1.hex`

## Important protection warning
Programming this HEX enables APPROTECT. SWD/debug access will be locked after the protection takes effect. Recovery generally requires a CTRL-AP erase/recover operation, which erases user flash and UICR; do not enable it on a device unless that consequence is accepted.

This repository contains customization scripts and CI configuration; upstream source is fetched from the pinned Adafruit tag during each build. See the upstream project for its license and notices:
https://github.com/adafruit/Adafruit_nRF52_Bootloader/tree/0.11.0
