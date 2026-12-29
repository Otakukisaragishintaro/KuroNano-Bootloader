# Nordic USB Serial DFU

## Current implementation

The Nordic USB Serial DFU adapter is now integrated into the existing Adafruit 0.11.0 USB CDC / HCI-SLIP receive path. It does not create a second CDC reader or a second SLIP decoder. The adapter claims only fully shaped, short Nordic command frames before a Nordic session is active; once claimed, the session is exclusive until Abort or transport close.

The implementation supports the standard Nordic serial object commands, the Programmer firmware-information queries, and sequential manifest updates for Application, SoftDevice, Bootloader, and SoftDevice + Bootloader. CI builds the real nRF52840 bootloader, runs host protocol tests, audits the 38 KiB executable FLASH region, and validates one transition-compatible UF2 output. Do not treat a source commit or a queued workflow as a usable firmware artifact; use only artifacts from a successful latest workflow run.

## Target and fixed memory layout

Target: nice!nano v2 / nRF52840, USB CDC ACM, Nordic Programmer identity VID/PID `0x1915:0x521F`. Existing USB descriptors, CDC/MSC composition, UF2 volume label, UF2 board ID and UF2 family ID remain unchanged.

Do not alter these linker regions:

- Bootloader executable: `0xF4000–0xFD800` (38 KiB)
- Bootloader config: `0xFD800–0xFE000` (2 KiB)
- MBR params: `0xFE000–0xFF000` (4 KiB)
- Bootloader settings: `0xFF000–0x100000` (4 KiB)

The 40 KiB DFU application-data reservation is also fixed. The build's size audit must count code plus the .data load image and reject any executable image that exceeds the 38 KiB region.

## Host command flow

The Nordic Programmer's `fw-read-info` operation can query device information before it starts a DFU transfer. The JavaScript serial transport defines:

- `0x0A Get Hardware Version`: one-byte request; 20-byte response payload.
- `0x0B Get Firmware Version`: two-byte request (opcode + image index); 13-byte response payload.
- `0x00 Protocol Version`: one-byte request; one-byte response payload.

The transfer initialization path then sends:

1. `0x02 Set PRN` with a 16-bit little-endian interval.
2. `0x07 Get Serial MTU`; the target responds with a 16-bit little-endian wire MTU.
3. `0x01 Create Object`, `0x08 Write`, `0x03 Checksum`, and `0x04 Execute` for command/data objects, with `0x06 Select Object` used to query object size, offset and CRC32.

The implementation also accepts `0x09 Ping` as an initial request for compatibility with the older pc-nrfutil serial client. The short initial request forms (`0x00`, `0x02`, `0x07`, `0x09`, `0x0A`, `0x0B`) cannot be HCI ACK/vendor packets because those have longer HCI packet headers. A validated initial Nordic request latches the stream into Nordic mode; HCI traffic remains on the original path before that latch.

Responses use `0x60, request opcode, result code, payload`. Nordic result codes must retain their protocol values: success `0x01`, unsupported opcode `0x02`, invalid parameter `0x03`, insufficient resources `0x04`, invalid object `0x05`, unsupported type `0x07`, operation not permitted `0x08`, operation failed `0x0A`, extended error `0x0B`. Abort `0x0C` is fire-and-forget for the USB serial JavaScript transport and must not emit a response.

## Write sizing and USB SLIP transport

The wire MTU is set to 508 bytes. Both the JavaScript host and pc-nrfutil derive a maximum unescaped Write-data chunk of 252 bytes from this value; 252 is a multiple of four. The host JavaScript transport also rounds chunks down to 4-byte alignment.

The alignment rule is object-specific:

- Command/init objects are protobuf byte streams. Their final Write fragment may be any non-zero length and must not be rejected for not being word-aligned.
- Firmware data objects are written to flash and must use 4-byte-aligned offsets and lengths.

The adapter uses the upstream HCI SLIP transmitter. TinyUSB CDC can accept only part of a SLIP frame when its TX FIFO is full. The transport patch resumes the pending SLIP frame from the CDC TX-completion callback; otherwise a partially queued response would never produce `HCI_SLIP_TX_DONE`. The Nordic TX adapter also clears its pending flag before calling the raw transmitter, preventing synchronous TX_DONE callback re-entry from recursively resending the same response.

## Firmware information responses

Hardware information is read from nRF52840 FICR: part, variant, flash size, RAM size and code-page size. Firmware image index 0 always reports the Bootloader and uses `MK_BOOTLOADER_VERSION=0x00010000` (kuro?nano 1.0.0), explicitly overriding the upstream 0.11.0 tag so Nordic Programmer can distinguish this customized image from the stock bootloader; index 1 reports the SoftDevice when present; the Application is index 2 when a SoftDevice is present and index 1 otherwise. The legacy settings do not retain the Application semantic version, so that field is reported as zero. If there is no reportable Application at the requested index, the response uses image type `0xFF` as specified by Nordic.

## Package and flash validation

Nordic ZIP manifests can contain multiple sequential update entries. A SoftDevice + Bootloader entry is processed through the existing Adafruit SD/BL activation path; the Programmer waits for USB disconnect/re-enumeration and then sends the Application entry as a separate transaction. Do not combine all manifest components into one synthetic init command.

The bounded protobuf parser validates required INIT fields, image type, component sizes, SHA-256 hash metadata and generated-CRC boot-validation metadata. OpenDFU deliberately does not gate a requested component on the installed SoftDevice version: `sd_req` is retained as package metadata but is not used to reject standalone Application, SoftDevice, Bootloader or SoftDevice + Bootloader updates. The adapter still checks hardware version 52, bounds Bootloader size to the executable region, checks 64-bit component-size addition, and delegates destination/staging bounds to the existing Adafruit DFU engine.

Image integrity is checked with SHA-256 over the complete staged image before activation. Nordic generated-CRC validation metadata is required. Digital signature authentication is intentionally not implemented, per project requirements; signed Packet envelopes are syntax-checked but their signatures are not authenticated.

**Known limitation:** the INIT `fw_version` field is parsed but is not used for anti-rollback enforcement. The legacy Adafruit settings format does not persist the application semantic version. Do not claim version anti-rollback support unless a separate, layout-safe version-storage policy is designed and tested. Hardware version, SoftDevice compatibility, component size, staging/destination bounds, rolling CRC32 and final SHA-256 validation remain enforced.

## Regression gates

Every firmware change must pass:

- Python SLIP/command/response codec tests.
- Strict C tests for the bounded INIT parser.
- Strict C tests for Nordic request grammar, object state transitions, PRN/checksum, firmware-info responses, malformed/unsupported command result codes, and command-vs-data Write alignment.
- Full ARM bootloader configure/build.
- 38 KiB executable FLASH audit.
- Protected HEX finalization.
- Validation of the single UF2 output using the legacy nice!nano Board ID, accepted by both stock and customized bootloaders.

A successful CI build is necessary but not sufficient for full interoperability. The final hardware gate is to run Programmer `fw-read-info`, then transfer a small Application package, followed by a combined SoftDevice + Bootloader + Application package on a test device.
