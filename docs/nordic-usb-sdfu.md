# Nordic USB Serial DFU compatibility plan

Status: design notes only; no Nordic SDFU object-protocol implementation is enabled yet.

## Scope

Target the USB CDC ACM serial transport used by nRF Connect for Desktop Programmer for nRF52840 devices (VID:PID 1915:521F). The first supported update type is **application-only**. SoftDevice, bootloader, and combined updates remain rejected.

Do not alter the fixed nRF52840 memory layout:
- Bootloader executable FLASH: 0xF4000..0xFD800 (38 KiB)
- Bootloader config: 0xFD800..0xFE000 (2 KiB)
- MBR params: 0xFE000..0xFF000 (4 KiB)
- Bootloader settings: 0xFF000..0x100000 (4 KiB)

The latest known baseline build uses 32,780 / 38,912 bytes in executable FLASH, leaving 6,132 bytes before any new firmware code. This is a measured baseline from the pre-size-guard build and must be re-measured by CI before budgeting implementation.

## Wire protocol

The Programmer's Nordic USB SDFU transport uses SLIP framing around command/response packets. It is **not** the Adafruit legacy HCI/RPC serial transport currently in this bootloader.

SLIP bytes:
- END: 0xC0
- ESC: 0xDB
- ESC_END: 0xDC
- ESC_ESC: 0xDD

A response packet begins with 0x60, followed by the request opcode, result code, and response payload. Successful result code is 0x01. Error responses must be returned for malformed, unsupported, out-of-state, or out-of-range requests.

Implemented command subset required by the Programmer:
- 0x01 Create Object: object type (1 = command/init, 2 = data) and uint32 little-endian size.
- 0x02 Set PRN: uint16 little-endian receipt-notification interval.
- 0x03 Checksum: return uint32 little-endian received offset and CRC32.
- 0x04 Execute: finalize the current object/chunk.
- 0x06 Select Object: object type; response is max object size, current offset, current CRC32 (three uint32 little-endian values).
- 0x07 Get Serial MTU: response is uint16 little-endian MTU.
- 0x08 Write: followed by raw object data bytes.
- 0x0C Abort: abort the in-progress update and return to a safe DFU state.

The Programmer sends a Set PRN request and reads its acknowledgement, then requests MTU. It transfers the init command object before the firmware data object. Data is split into chunks bounded by the selected object's maximum size. The host checks offsets and CRC32, and sends Execute between chunks.

## Init command and validation

The init command object is a protobuf-encoded Nordic DFU init command. The implementation must parse it with bounded, allocation-free code and reject:
- malformed/truncated protobuf fields, invalid wire types, integer overflow, duplicate/conflicting required fields, and unsupported image types;
- any update that is not application-only;
- an image size that exceeds the currently available application region;
- a hardware/version/SoftDevice requirement that does not match the target policy;
- a firmware hash algorithm or digest length that is unsupported.

Digital signature verification is intentionally out of scope per project requirements. Omitting signature verification does **not** mean omitting image integrity checks: the firmware data must still be checked against the init command's declared hash (SHA-256 where supported by the package) and the serial protocol's rolling CRC32/offset checks. Never trust the host-provided image size or hash without checking them.

After the init command is accepted, the existing bootloader application-update/activation mechanism should be reused where its semantics match. Do not introduce a second bootloader-settings implementation or allow two DFU engines to manage the same flash/settings pages.

## Integration constraints

- Keep the current Adafruit HCI/SLIP/RPC Serial DFU path operational. The new Nordic SDFU parser needs a separate framing/dispatch path; do not feed object-protocol packets into the legacy HCI parser.
- Keep UF2 MSC behavior and CDC console behavior unchanged outside the dedicated DFU mode.
- Use bounded static buffers only. No heap allocation.
- Do not write outside the application update region or the existing DFU-reserved area.
- Preserve the 38 KiB linker limit and all other linker region boundaries.
- Do not advertise full Programmer compatibility until hardware tests cover connect, MTU, PRN, init object, interrupted/resumed transfer, checksum failure, data object, execute, and successful application boot.

## Reference implementation used for protocol interoperability study

Nordic's archived `pc-nrf-dfu-js` source documents the exact serial object command sequence and packet behavior:
- `src/DfuTransportSerial.js`
- `src/DfuTransportPrn.js`
- `src/DfuAbstractTransport.js`
- `src/DfuTransportUsbSerial.js`

The firmware implementation should be independently written for this project, with only the protocol behavior reproduced. Review the Nordic source license before copying any source verbatim.
