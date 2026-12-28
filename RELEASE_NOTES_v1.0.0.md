# NiceNano-Bootloader 1.0.0

Stable release for **nice!nano v2 (nRF52840)**, based on Adafruit nRF52 Bootloader 0.11.0 and S140 6.1.1.

## Tested status

The device owner reports that the UF2 installation and normal operation were tested successfully on hardware.

This release is considered the 1.0.0 stable baseline. The hardware test does not constitute an independent security audit or a test against invasive physical attacks.

## Included files

- `nice_nano_bootloader-0.11.0_s140_6.1.1.uf2` — UF2 bootloader-update image. Use with the compatible nice!nano UF2 update workflow.
- `nice_nano_bootloader-0.11.0_s140_6.1.1.hex` — complete Intel HEX image for SWD/external programming.

Both files were produced by GitHub Actions run [52398281958](https://github.com/Otakukisaragishintaro/NiceNano-Bootloader/actions/runs/52398281958), from source commit `c24ea73b25577bae46bdecd455d1e7e73b38adce`.

## Customizations

- Enables nRF52840 APPROTECT in the final HEX.
- Adds first-boot APPROTECT activation for the UF2 update path.
- Hides the virtual `CURRENT.UF2` file from the USB mass-storage root.
- Makes USB reads of the UF2 firmware data area return zero while retaining the UF2 write/update path.
- Uses the bootloader-update UF2 family ID `0xD663823C`.

## Important security and recovery notes

- APPROTECT/FORCEPROTECT restricts debug access; it is not encryption and is not a guarantee against invasive physical extraction.
- Hiding USB readback is separate from debug-port protection.
- UF2 update support is not equivalent to signed-firmware enforcement. This build does not provide cryptographic authorization of replacement firmware.
- Recovering a protected nRF52840 through CTRL-AP / `nrfjprog --recover` generally erases user flash and UICR. Do not assume recovery is non-destructive.
- Keep a copy of the original bootloader and the exact HEX/UF2 files before deployment.

## Build provenance

- Upstream: [Adafruit_nRF52_Bootloader 0.11.0](https://github.com/adafruit/Adafruit_nRF52_Bootloader/tree/0.11.0)
- SoftDevice: S140 6.1.1
- Board: nice!nano v2
- Source commit: `c24ea73b25577bae46bdecd455d1e7e73b38adce`
- CI run: [52398281958](https://github.com/Otakukisaragishintaro/NiceNano-Bootloader/actions/runs/52398281958)

## SHA-256

See [SHA256SUMS.txt](SHA256SUMS.txt).
