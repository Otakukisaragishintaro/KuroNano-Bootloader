# Nordic USB Serial DFU compatibility plan

Status: the experimental Set-PRN/MTU-only dispatcher and its obsolete test were removed. The host-side reference codec tests and standalone bounded C protobuf INIT parser are present. CI run #50 (commit `044737db6814b39e2f16393b92aaeec2bb375ad1`) completed successfully on 2026-12-29: host protocol tests, strict C parser tests, ARM bootloader build, 38 KiB FLASH audit, protected HEX finalization, UF2 validation, and artifact upload all passed. Measured FLASH use is 36,508 / 38,912 bytes (93.8%), leaving 2,404 bytes. Artifact: [kuro_nano_bootloader-0.11.0_s140_6.1.1](https://github.com/Otakukisaragishintaro/NiceNano-Bootloader/actions/runs/52413325489/artifacts/18100086912). This artifact is still the baseline bootloader with the current identity changes; the Nordic parser is not linked into the firmware, and there is no Nordic Serial DFU command dispatcher or firmware object protocol. Do not use it as a Nordic Programmer DFU build.

## Scope

Target the USB CDC ACM serial transport used by nRF Connect for Desktop Programmer on nRF52840 devices. The current public Programmer source enumerates serial ports, then reads USB VID/PID from `serialPorts` to classify Nordic USB Serial DFU devices: vendor ID `0x1915` and supported product IDs including `0x521F`. This build therefore uses `0x1915:0x521F` for Programmer classification while retaining the `kuro?nano` product display name. Only VID/PID are changed; the upstream nice!nano USB interface descriptors, CDC/MSC functions, endpoints, UF2 volume label, board ID, and UF2 family ID remain unchanged. This is an enumeration/classification compatibility step, not the DFU protocol implementation. The implementation target includes Application, SoftDevice, Bootloader, and combined firmware packages. Digital signature verification is not required by this project, but image integrity, compatibility, component-size, and flash-range validation remain mandatory.

The existing Adafruit single-bank and dual-bank engines natively support Application-only, SoftDevice-only, Bootloader-only, and SoftDevice + Bootloader updates. They reject a *single init command* that describes Application together with SoftDevice and/or Bootloader. That limitation does not by itself prevent support for a standard Nordic combined ZIP package: Nordic's package manifest can contain two sequential update entries, with SoftDevice + Bootloader (if present) as one update and Application as a separate update. Nordic's PC DFU implementation reads each manifest entry and executes the updates sequentially. For USB SDFU, it waits for the target to disconnect after each firmware image and re-discovers the same device by serial number before continuing. Therefore, the correct compatibility path is to support the standard sequence of separate Nordic DFU transactions, reusing the existing SD+BL activation path followed by a fresh Application-only transaction. Do not invent a staged-Application recovery mechanism unless tests prove the actual Programmer package format requires one.

Do not alter the fixed nRF52840 memory layout:
- Bootloader executable FLASH: 0xF4000..0xFD800 (38 KiB)
- Bootloader config: 0xFD800..0xFE000 (2 KiB)
- MBR params: 0xFE000..0xFF000 (4 KiB)
- Bootloader settings: 0xFF000..0x100000 (4 KiB)

## Measured flash budget

The latest completed size-guard CI build on 2026-12-28 (workflow run 52403345691, run #21) reported:
- Bootloader code: 35,852 bytes
- Flash load data (.data initializer): 656 bytes
- Total FLASH use: 36,508 / 38,912 bytes (93.8%)
- Remaining FLASH budget: **2,404 bytes**

The earlier 33,432-byte figure was from an older build and is superseded. The linker summary's `text` count and `CodeFlashUsed` accounting are not identical; use the guard's `TotalFlashUsed` value (code plus .data load image) for the hard 38 KiB limit. New firmware features must fit within the remaining 2,404 bytes unless code is safely reduced with behavior-preserving regression tests. Do not move any linker region boundary.

## Wire protocol

The Programmer's Nordic USB SDFU transport uses SLIP framing around command/response packets. It is **not** the Adafruit legacy HCI/RPC serial packet format, even though both use SLIP framing and the same USB CDC ACM interface.

SLIP bytes:
- END: 0xC0
- ESC: 0xDB
- ESC_END: 0xDC
- ESC_ESC: 0xDD

A response packet begins with 0x60, followed by the request opcode, result code, and response payload. Successful result code is 0x01. Error responses must be returned for malformed, unsupported, out-of-state, or out-of-range requests.

Protocol commands required for compatibility (the standalone host-tested object state machine now models most command semantics, but is not yet linked into the bootloader):
- 0x00 Protocol Version: optional in later Nordic SDK revisions; respond with the supported protocol version if the host requests it.
- 0x01 Create Object: object type (1 = command/init, 2 = data) and uint32 little-endian size.
- 0x02 Set PRN: uint16 little-endian receipt-notification interval; requires notifications at the configured packet interval.
- 0x03 Checksum: return uint32 little-endian received offset and CRC32.
- 0x04 Execute: finalize and validate the current object/chunk.
- 0x06 Select Object: object type; response is max object size, current offset, current CRC32 (three uint32 little-endian values).
- 0x07 Get Serial MTU: response is uint16 little-endian MTU.
- 0x08 Write: followed by raw object data bytes; enforce word alignment and object bounds.
- 0x09 Ping: optional in later Nordic SDK revisions; echo the request identifier.
- 0x0C Abort: abort the in-progress update and return to a safe DFU state. The Nordic USB serial JavaScript transport sends this command without waiting for a response; the target must not emit a response packet.

The Nordic `pc-nrf-dfu-js` USB serial transport's normal initialization path sends Set PRN followed by Get Serial MTU, then uses Create/Write/Checksum/Execute/Select for transfer. Protocol Version is an optional query, and Ping is used by the older `pc-nrfutil` serial client rather than the JavaScript USB Programmer transport. These optional commands are not required to complete the target Programmer's normal update path. Abort is fire-and-forget as noted above.

The host-side codec tests validate framing and packet grammar only. A first bounded C protobuf parser now exists under `firmware/nordic_init_parser.c`, with a standalone host test under `tests/c_nordic_init_parser_test.c`; it parses unsigned and signed Packet envelopes, INIT metadata, packed/unpacked `sd_req`, and SHA-256 hash metadata, and rejects malformed or inconsistent component declarations. It deliberately does not authenticate signatures, calculate the image SHA-256, enforce the board-specific version/flash policy, or access flash. It is not yet linked into the bootloader or connected to the USB receive path. The standalone `firmware/nordic_sdfu_object.[ch]` layer now models Create/Write/Checksum/Execute/Select/Abort, protocol version, Ping, MTU, PRN interval configuration, and periodic Checksum notifications. It validates object transitions, alignment, bounds, cumulative offsets, and CRC32. It is tested on the host in CI but is not yet linked into the bootloader; no USB dispatcher or actual flash backend is connected. Do not use the current firmware to flash through Nordic Programmer.

## Existing USB receive path and required dispatch point

The upstream Adafruit 0.11.0 implementation already receives CDC data through TinyUSB in `lib/sdk/components/libraries/hci/hci_slip.c`:
- `tud_cdc_rx_cb()` drains the CDC receive FIFO.
- The existing SLIP state machine decodes the frame into a bounded HCI RX buffer.
- The completed frame is handed to `hci_transport.c`, which expects the legacy HCI packet header and CRC before `dfu_transport_serial.c` sees an RPC packet.

Therefore, a second independent CDC reader or a second concurrently active SLIP decoder must **not** be added. Both would compete for the same CDC byte stream. The Nordic object protocol needs a deliberate dispatcher at the shared decoded-SLIP-frame boundary (or a mutually exclusive transport mode selected before DFU starts), so a Nordic frame is never interpreted as an HCI header and vice versa.

A first-byte-only discriminator is **not safe**. HCI reliable vendor-specific packets set both `DATA_INTEGRITY_MASK` (0x40) and `RELIABLE_PKT_MASK` (0x80), but HCI acknowledgement packets do not; their first byte can overlap Nordic request opcodes 0x01–0x0C. A Nordic request must therefore not be routed merely because `(packet[0] & 0xC0) != 0xC0`. The implementation must validate the complete HCI ACK/vendor packet grammar and the complete Nordic command grammar, and reject ambiguous frames. Prefer an explicit mutually-exclusive Nordic DFU session latch after a fully validated initial Nordic command, with a defined reset/timeout exit, while ensuring an already-valid HCI ACK or vendor packet is handled by the legacy path. Add adversarial tests for opcode/header collisions before enabling dispatch.

The Nordic USB serial implementation uses its own App USBD CDC ACM stack. This project already uses TinyUSB CDC ACM for the UF2/console composite device. Do not transplant the Nordic USB driver wholesale or add a second CDC stack: adapt only the protocol transport layer to the existing TinyUSB CDC owner and preserve the current descriptors and USB lifecycle.

The legacy serial transport must remain available. The implementation must also preserve TinyUSB CDC+MSC/CDC-only descriptor behavior, UF2 MSC handling, and the current USB lifecycle.

## Nordic Open Bootloader behavior confirmed

Nordic's nRF5 SDK v15.2.0 Open Bootloader documentation identifies the official `examples/dfu/open_bootloader` implementation as USB CDC ACM only. Its security policy is intentionally relaxed compared with Secure Bootloader:
- Application updates may be unsigned.
- SoftDevice updates may be unsigned when the bootloader does not depend on the SoftDevice.
- Bootloader updates must be signed.
- Single-bank application updates are preferred.

The exact compile-time signature policy differs across SDK releases/configurations, so do not copy macro names blindly. Confirm the selected SDK's `sdk_config.h` and validation implementation before setting the policy. We may choose to require signatures for Bootloader updates while allowing unsigned Application / SoftDevice updates under the same dependency condition, or require signatures more broadly if that is necessary for a safe migration. Image hash, hardware compatibility, SoftDevice requirement, version, size, and destination-range checks remain mandatory regardless of signature policy.

Nordic's archived `NordicSemiconductor/pc-nrf-dfu-js` repository is the host-side interoperability reference used by nRF Connect. Its behavior confirms the multi-component flow:
- `DfuUpdates.fromZipFile()` parses `manifest.json` and materializes each manifest entry as a distinct `{ initPacket, firmwareImage }` update.
- `DfuOperation.performNextUpdate()` sends each update sequentially: init packet first, firmware image second, then the next manifest entry.
- `DfuTransportUsbSerial.sendFirmwareImage()` waits for the target to disconnect after each update. The transport then searches for the same serial number and opens the re-enumerated USB CDC port for the next update.
- Thus a standard SoftDevice + Bootloader + Application package is not necessarily one mixed firmware object. It is a sequence of DFU transactions; the Application transaction follows the SD/BL transaction after the bootloader has completed its activation/reboot.

The Nordic host repository is archived and its license contains Nordic-IC-specific restrictions. Use it to understand protocol sequencing and interoperability; do not copy its implementation into this project without a separate license review. The firmware side should be independently implemented against the documented protocol and the SDK's Open Bootloader behavior.

References:
- Nordic nRF5 SDK v15.2.0 Open Bootloader: https://docs.nordicsemi.com/r/bundle/nrf5_sdk_v15.2.0/page/ble_sdk_app_open_bootloader.html
- Nordic nRF5 SDK v15.0.0 validation and package-generation behavior: https://docs.nordicsemi.com/r/bundle/nrf5_sdk_v15.0.0/page/lib_bootloader_dfu_validation.html
- Nordic PC host implementation: https://github.com/NordicSemiconductor/pc-nrf-dfu-js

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

The integration must not bypass final image validation or duplicate bootloader-settings logic. Implement Nordic package support as separate DFU transactions, not as a synthetic mixed Application+SD/BL image. Reuse the native SoftDevice + Bootloader activation path for the first manifest entry, allow the bootloader's normal reset/activation to complete, then accept the subsequent Application-only transaction after USB re-enumeration. Map each transaction into the existing DFU engine's supported update mode through a narrow adapter, and use the established bootloader update API and settings semantics rather than writing settings pages directly. Verify that the current Adafruit bootloader's completion/reset behavior matches the Nordic host's disconnect-and-reconnect sequence. Interrupted transfer recovery and recovery after reset must be explicitly tested for both transactions.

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

## Additional backend findings (Adafruit 0.11.0 source audit)

The 40 KiB application-data reservation is explicitly set by upstream `CMakeLists.txt` for nRF52840 as `10*4096`, with the comment "App reserved 40KB (8+32) to match circuitpython for 840". This project leaves that value, `BOOTLOADER_REGION_START`, the linker script, and all flash boundaries unchanged.

The legacy Adafruit validation backend is more specific than a generic flash writer:

- `dfu_start_pkt_handle()` accepts Application-only, SoftDevice-only, Bootloader-only, and SoftDevice + Bootloader. It rejects Application mixed with SoftDevice or Bootloader in one transaction, requires word-aligned component sizes, and enforces the existing application and bootloader limits.
- `dfu_init_pkt_handle()` buffers the legacy Adafruit init structure. `dfu_init_pkt_complete()` passes it to `dfu_init_prevalidate()`.
- In the current unsigned build, `dfu_init_prevalidate()` expects the Adafruit init-packet layout, checks Adafruit device type `0x0052`, checks device revision `52840` for SoftDevice/Bootloader updates, and verifies the installed SoftDevice FWID. A Nordic protobuf init command cannot be passed to it directly.
- In the current unsigned build, `dfu_init_postvalidate()` verifies the legacy trailing CRC16. The signed build instead verifies SHA-256 plus ECDSA, but enabling that full signing path is not part of the requested USB-DFU compatibility work.
- The Nordic init command includes its own declared image hash. The adapter must validate that hash independently; it must not manufacture a legacy CRC16 and mistake that for validation of the Nordic package hash.

The HCI receive path audit also confirms the shared-buffer constraint: the SLIP layer invalidates its RX buffer when it delivers a completed frame. The legacy HCI transport then either consumes the frame or explicitly registers another RX buffer. A Nordic dispatcher must therefore own the completed frame synchronously, re-arm the existing SLIP RX path on every branch, and avoid handing a Nordic frame to the HCI RPC decoder. It must also preserve the HCI ACK/vendor-specific validation rules; opcode-only routing is unsafe.

These findings narrow the implementation work to three independently testable pieces before firmware activation is enabled:
1. A strict, bounded Nordic protobuf init-command parser and component-policy validator.
2. A shared-SLIP dispatch/session layer with adversarial HCI/Nordic collision tests and explicit RX-buffer re-arming.
3. An adapter that validates the Nordic image hash and then invokes the existing Adafruit update engine without changing flash layout or bypassing its activation/settings logic.

Until all three pieces and the device-level transfer sequence are complete, the firmware must not be advertised as Nordic Programmer flash-compatible.


## Parser milestone (in progress)

The first firmware-side building block is a freestanding, allocation-free C parser in `firmware/nordic_init_parser.c`. It is intentionally kept outside the Adafruit upstream tree for now so it can be compiled and fuzzed on the host before it is connected to USB or flash operations. Its input is bounded to 1024 bytes; nested protobuf lengths, varints, wire types, duplicate scalar fields, the repeated `sd_req` count, hash algorithm/length, and component-size/type consistency are checked. The parser accepts the standard unsigned Packet and signed-command envelope syntax, but does not verify a signature.

CI now compiles this C parser with `-Wall -Wextra -Werror` and runs a host test vector before attempting the ARM bootloader build. This is a parser-only milestone, not a usable DFU transport. Next gates are broader malformed-input tests, explicit hardware/version/SoftDevice policy, SHA-256 verification over the transferred firmware object, and only then the shared-SLIP command/session implementation.


## Shared HCI/SLIP callback audit (Adafruit 0.11.0)

The upstream source audit at tag `0.11.0` confirms several details that constrain the dispatcher:

- `hci_slip_evt_handler_register()` stores exactly one global callback. Both `hci_transport_evt_handler_reg()` and `hci_transport_tx_done_register()` register the same `slip_event_handle`. Nordic support must be inserted into that existing callback path; registering a second SLIP callback would silently replace the legacy HCI handler.
- The Nordic host's actual `ready()` sequence is **Set PRN first** (`02 <prn-low> <prn-high>`, exactly 3 decoded bytes), wait for the `0x60 0x02 0x01` response, then request Serial MTU (`07`, exactly 1 decoded byte) and wait for its two-byte response. It does not begin with Get Serial MTU. The HCI receive callback only decodes a packet type when the frame is at least four bytes, so the exact 3-byte Set-PRN grammar is a better initial-session candidate than opcode 0x07. The dispatcher must still validate the full length and request shape, reject malformed variants, and preserve HCI's four-byte ACK handling.
- HCI vendor-specific packets are accepted only after the full checks in `is_rx_pkt_valid()`: minimum packet length, DATA_INTEGRITY and RELIABLE bits, vendor-specific packet type, header checksum, and trailing CRC16. Invalid frames are dropped and the RX buffer is re-registered.
- HCI ACK handling is separate: the decoded type 0 is passed to `rx_ack_pkt_type_handle()`, which checks the ACK number against the active TX sequence. The HCI dispatcher then re-registers/recycles the current SLIP RX buffer for ACK, invalid, and unknown frames.
- `hci_slip.c` owns a single TX state and a single TX buffer. `hci_slip_write()` returns busy while a frame is being emitted. Its TX-done event is delivered from the SLIP layer and is consumed by the HCI transport state machine to advance/retry legacy HCI sends. Nordic replies cannot safely call `hci_slip_write()` while an HCI transmission is outstanding, nor may Nordic code consume the TX-done event independently.
- The RX callback invalidates the completed SLIP buffer before calling the registered event handler. Every new dispatch branch must synchronously take ownership of the frame and either process it or re-register/recycle an RX buffer before returning.

Consequently, the next implementation step is not a separate Nordic transport callback. It is a small dispatcher integrated inside the existing `slip_event_handle()`, with the exact three-byte Set-PRN request as the initial Nordic handshake candidate, explicit exclusive-session state, a shared TX arbiter that preserves HCI TX state semantics, and tests for all ACK/vendor collisions and buffer-rearm paths. The legacy HCI path remains the default unless the Nordic session has been entered through a valid unambiguous handshake. A disconnect/reopen resets that session state.


## Nordic serial handshake detail

The host-side interoperability reference confirms the initial command sequence: Set PRN (`02` + 16-bit little-endian interval), then Get Serial MTU (`07`). The MTU response payload is a 16-bit little-endian wire MTU. The host computes its maximum unencoded firmware-data payload as `floor(wire_mtu / 2) - 2`, then rounds down to a multiple of four. This is important because it ensures SLIP worst-case expansion, framing, the Write opcode byte, and the flash word alignment fit the negotiated transport size. The bootloader should advertise a conservative MTU that fits its static RX/TX buffers rather than the USB CDC FIFO size.


## Firmware wire codec milestone

Added `firmware/nordic_sdfu_wire.[ch]` and `tests/c_nordic_sdfu_wire_test.c`. The C module validates complete decoded request lengths and component type selectors, exposes little-endian helpers, and builds bounded Nordic response frames. It recognizes the Nordic opcodes used by the serial transport (protocol version, Create, Set PRN, Checksum, Execute, Select, Get MTU, Write, Ping, Abort). Write requests are rejected unless their data portion is non-empty and word-aligned.

The strict C test is now part of the ARM build workflow's host-test stage. This is deliberately only a wire codec: it does not yet implement object lifecycle, CRC accumulation, flash writes, init-packet-to-Adafruit-DFU adaptation, asynchronous completion, response transmission, or HCI coexistence. No claim of Nordic Programmer compatibility should be made until those layers are integrated and tested on hardware.


## Stateful object protocol milestone (host-tested, not yet connected to USB/flash)

Added `firmware/nordic_sdfu_object.[ch]`. This layer consumes already-decoded Nordic requests and models the object lifecycle independently of the transport. It handles protocol-version, PRN configuration, serial-MTU query, Ping, Select Object, Create Object, Write, Checksum, Execute, and Abort. It enforces command-object and configured data-object limits, exact object completion before Execute, 32-bit aligned writes, bounded offset arithmetic, and incremental Nordic CRC-32. Select responses include the complete maximum-size / cumulative-offset / CRC tuple, and the CRC state resumes from the backend's committed prefix.

Flash persistence remains behind explicit synchronous backend callbacks (`select/create/write/execute/abort`). The module does not allocate a firmware-sized RAM buffer and does not itself modify flash. The callback contract requires failed writes not to leave partially committed data. CI compiles this module with strict warnings and exercises object creation, chunked writes, checksum, execute, MTU, and invalid transitions.

This is still not a usable Programmer firmware: the callbacks are not yet connected to Adafruit's asynchronous DFU engine; Nordic init-packet parsing and SHA-256 verification are not yet wired into command-object execution; PRN notifications, the shared SLIP RX dispatcher, and the HCI/Nordic TX arbiter remain outstanding. No bootloader compatibility or flashable artifact claim should be made at this stage.


### Object state machine update

The standalone object layer now includes PRN notifications: after the configured number of Write packets, the transport can request an unsolicited Checksum response. The PRN packet counter resets only after the notification is successfully built, so repeated intervals are supported. State transitions reject Select while an object is active, require a complete object before Execute, and preserve the active object if Abort cannot be completed by the backend. CI tests exercise repeated PRN intervals and invalid transitions.

A prior CI attempt caught a stack overwrite in the Select response payload (the response carries three 32-bit values). The response payload buffer was expanded to the full 12 bytes; subsequent runs are checking this correction and the new PRN behavior. The bootloader build still does not compile/link this module, pending the transport/backend integration design.
