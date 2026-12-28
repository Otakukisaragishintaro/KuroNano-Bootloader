# Nordic USB Serial DFU compatibility plan

Status: protocol research and integration constraints documented; no Nordic SDFU object-protocol implementation is enabled yet.

## Scope

Target the USB CDC ACM serial transport used by nRF Connect for Desktop Programmer for nRF52840 devices (VID:PID 1915:521F). The implementation target includes Application, SoftDevice, Bootloader, and combined firmware packages. Digital signature verification is not required by this project, but image integrity, compatibility, component-size, and flash-range validation remain mandatory.

The existing Adafruit single-bank and dual-bank engines natively support Application-only, SoftDevice-only, Bootloader-only, and SoftDevice + Bootloader updates. Both engines explicitly reject Application combined with SoftDevice and/or Bootloader. The bootloader settings structure records `app_image_size` during a SoftDevice update, but the current startup recovery path swaps SoftDevice and Bootloader images and then clears the staged image metadata without installing that Application image. Therefore, full multi-component package support requires a deliberate staged-Application recovery step after SD/BL relocation, plus settings-state and power-loss recovery changes; simply removing the rejection check is unsafe. This gap exists in both existing DFU engine variants and must be resolved before claiming full combined-package support.

Do not alter the fixed nRF52840 memory layout:
- Bootloader executable FLASH: 0xF4000..0xFD800 (38 KiB)
- Bootloader config: 0xFD800..0xFE000 (2 KiB)
- MBR params: 0xFE000..0xFF000 (4 KiB)
- Bootloader settings: 0xFF000..0x100000 (4 KiB)

## Measured flash budget

The size-guard CI build completed successfully on 2026-12-28. Its linker accounting reported:
- Bootloader code: 32,780 bytes
- Flash load data (.data initializer): 652 bytes
- Total FLASH use: 33,432 / 38,912 bytes (85.9%)
- Remaining FLASH budget: **5,480 bytes**

The linker summary's `FLASH: 32780 B` line is code usage and does not include the 652-byte .data load image. New firmware features must be budgeted against the 33,432-byte total, not the code-only figure. The 38 KiB limit is a hard stop; do not move any linker region boundary.

## Wire protocol

The Programmer's Nordic USB SDFU transport uses SLIP framing around command/response packets. It is **not** the Adafruit legacy HCI/RPC serial packet format, even though both use SLIP framing and the same USB CDC ACM interface.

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

## Existing USB receive path and required dispatch point

The upstream Adafruit 0.11.0 implementation already receives CDC data through TinyUSB in `lib/sdk/components/libraries/hci/hci_slip.c`:
- `tud_cdc_rx_cb()` drains the CDC receive FIFO.
- The existing SLIP state machine decodes the frame into a bounded HCI RX buffer.
- The completed frame is handed to `hci_transport.c`, which expects the legacy HCI packet header and CRC before `dfu_transport_serial.c` sees an RPC packet.

Therefore, a second independent CDC reader or a second concurrently active SLIP decoder must **not** be added. Both would compete for the same CDC byte stream. The Nordic object protocol needs a deliberate dispatcher at the shared decoded-SLIP-frame boundary (or a mutually exclusive transport mode selected before DFU starts), so a Nordic frame is never interpreted as an HCI header and vice versa.

The legacy serial transport must remain available. The implementation must also preserve TinyUSB CDC+MSC/CDC-only descriptor behavior, UF2 MSC handling, and the current USB lifecycle. Before choosing packet-level multiplexing, prove that the two decoded packet grammars can be distinguished without ambiguous prefixes; otherwise use an explicit, mutually exclusive DFU mode rather than guessing from arbitrary payload bytes.

## Init command and validation

The init command object is a protobuf-encoded Nordic DFU init command. The implementation must parse it with bounded, allocation-free code and reject:
- malformed/truncated protobuf fields, invalid wire types, integer overflow, duplicate/conflicting required fields, and unsupported image types;
- unsupported component combinations or component ordering that the activation/recovery state machine cannot safely complete;
- any component whose image size exceeds its designated staging or destination region;
- a combined image whose total staging size exceeds the available application region;
- a hardware/version/SoftDevice requirement that does not match the target policy;
- a firmware hash algorithm or digest length that is unsupported.

Digital signature verification is intentionally out of scope per project requirements. Omitting signature verification does **not** mean omitting image integrity checks: each transferred component must be checked against its declared hash (SHA-256 where supported by the package) and the serial protocol's rolling CRC32/offset checks. Never trust host-provided sizes, component boundaries, or hashes without validating them.

## Existing application update engine

The current Adafruit single-bank engine in `dfu_single_bank.c` writes application data directly into the application region and performs its own state checks, final CRC16 validation, and bootloader-settings activation flow. Its init-packet parser expects the Adafruit legacy init-packet structure and CRC16 extension; a Nordic protobuf init command cannot be passed to it unchanged.

The integration must not bypass final image validation or duplicate bootloader-settings logic. Before connecting Nordic Object Execute to activation, determine whether a safe adapter can translate the already-validated Nordic metadata into the existing engine's state machine. Reuse the native SoftDevice + Bootloader path where possible. For Application + SoftDevice and/or Bootloader packages, extend the activation sequence so the staged Application is installed only after the SoftDevice/Bootloader relocation steps no longer overlap or destroy its source data. Use the established bootloader update API and settings semantics rather than writing settings pages directly. Interrupted-update behavior and recovery after reset must be explicitly tested at every transition.

## Implementation constraints

- Keep the current Adafruit HCI/SLIP/RPC Serial DFU path operational.
- Reuse the existing CDC receive owner and SLIP framing; add one clear dispatch boundary, not a competing reader.
- Keep UF2 MSC behavior and CDC console behavior unchanged outside the dedicated DFU mode.
- Use bounded static buffers only. No heap allocation.
- Validate all lengths, object types, offsets, integer additions, flash bounds, and 4-byte write alignment before touching flash.
- Do not write outside the application update region or the existing DFU-reserved area.
- Preserve the 38 KiB linker limit and all other linker region boundaries.
- Keep the current build and size audit in CI; every firmware change must report total code plus data-load usage.

## Test gates

Before enabling firmware integration:
1. Host-side tests for SLIP escaping, frame boundaries, overflow, malformed escape sequences, and command response framing.
2. Object-state tests for Create/Select/Write/Checksum/Execute/Abort, PRN behavior, CRC32, offsets, and chunk boundaries.
3. Bounded protobuf parser tests for valid Application, SoftDevice, Bootloader, and combined package metadata, plus malformed/unsupported packages.
4. Flash adapter tests proving that rejected metadata never triggers erase/write and all accepted writes remain in the application region.
5. CI build plus strict 38 KiB size guard with a reported remaining budget.

Do not advertise full Programmer compatibility until hardware tests cover connect, MTU, PRN, init object for each component combination, interrupted/resumed transfer, checksum/hash failure, data object, execute, power loss during each activation stage, and successful boot of the resulting firmware.

## Reference implementation used for protocol interoperability study

Nordic's archived `pc-nrf-dfu-js` source documents the serial object command sequence and packet behavior:
- `src/DfuTransportSerial.js`
- `src/DfuTransportPrn.js`
- `src/DfuAbstractTransport.js`
- `src/DfuTransportUsbSerial.js`

The firmware implementation should be independently written for this project. Review the Nordic source license before copying any source verbatim.
