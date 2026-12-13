# ZV-E10 FW 2.03 ADF YC stocker trace

**Status: runtime owner path identified statically; Cine422 SSYC patch words not yet identified.**  
**Target:** exact uploaded ZV-E10 2.03 av-cam.bin, SHA-256 bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa.

No camera connection, RAM write, firmware write, reboot, or deployment was performed.

## 1. ProcPinCtrlYc vtable and methods

The target RTTI map identifies ProcPinCtrlYc typeinfo at VA 0x6459AD84, with vtable at 0x64572050.

| Vtable offset | Stored Thumb pointer | Function VA | Static evidence |
|---:|---:|---:|---|
| +0x0C | 0x63600175 | 0x63600174 | Function contains the ProcPinStockerYc0::PinStockerInit diagnostic |
| +0x10 | 0x63600281 | 0x63600280 | Function contains the ProcPinStockerYc0::StockEntry diagnostic |

The RTTI label is ProcPinCtrlYc; the error strings name ProcPinStockerYc0. The code is in the expected YC pin-control area, but the two names should not be collapsed into a claim that they are necessarily the same C++ class.

## 2. Singleton stocker object and ring layout

The initialization helper at 0x6360AB08 loads a static object address from a PC-relative literal and passes it to the stocker initializer. The literal at 0x6360AB44 is 0x00C00064. The ADD at 0x6360AB1C uses the Thumb PC value 0x6360AB20, resolving the object VA to 0x6420AB84. This is derived from the target binary, not copied from the A6400/A7C.

The ring helpers establish this object layout:

| VA | Field | Evidence |
|---|---|---|
| 0x6420AB84 | Object / vtable pointer | Initialized by helper 0x6360AAE0 |
| 0x6420AB88 | Read index | Read by the dequeue/get-entry helper |
| 0x6420AB89 | Write index | Read and advanced by the stock-entry helper |
| 0x6420AB8A | Entry count | Read by the count helper; incremented/decremented on enqueue/dequeue |
| 0x6420AB8C | Slot 0 start | object + 8 |
| 0x6420AC10 | Slot 1 start | object + 8 + 0x84 |
| 0x6420AC94 | Slot 2 start | object + 8 + 2*0x84 |
| 0x6420AD18 | Slot 3 start | object + 8 + 3*0x84 |
| 0x6420AD9C | Slot 4 start | object + 8 + 4*0x84 |
| 0x6420AE20 | Slot 5 start | object + 8 + 5*0x84 |
| 0x6420AEA4 | Slot 6 start | object + 8 + 6*0x84 |
| 0x6420AF28 | Slot 7 start | object + 8 + 7*0x84 |
| 0x6420AFAC | Slot 8 start | object + 8 + 8*0x84 |
| 0x6420B030 | Slot 9 start | object + 8 + 9*0x84 |

The ring contains 10 records, each 0x84 bytes. The record storage ends at 0x6420B0B4 (exclusive). A separate initialization word is written at object offset +0x530 (0x6420B0B4); the global once/init guard used by 0x6360AB08 resolves separately to 0x6420B0B8.

The append helper at 0x63C52BAA:
1. Reads count from object +6 and refuses a count above 9.
2. Reads write index from object +5.
3. Copies exactly 0x84 bytes from the caller's record to object + 8 + write_index*0x84.
4. Increments count and advances write index modulo 10.

The get-entry helper at 0x63C52BD8 checks the requested index against count, adds it to the read index at +4, wraps modulo 10, computes object + 8 + index*0x84, and copies 0x84 bytes into the caller's output buffer. The pop helper at 0x63C52C20 advances the read index and decrements count. These operations establish a bounded ten-entry FIFO-like store.

## 3. StockEntry and GetYcRecordingState flow

- PinStockerInit entry: 0x63600174.
- StockEntry entry: 0x63600280.
- Get-stocked-entry wrapper: 0x63600AE0; it initializes/retrieves the singleton through 0x6360AB08, then calls 0x63C52C0C.
- GetYcRecordingState entry: 0x63600F1C. It obtains the count through 0x63C5048E, requests entry count - 1, then checks DelayMgr validity and related VFC/sample status. Its embedded error strings explicitly mention GetYcRecordingState, DelayMgr isValid, and GetStockedYcEntry.
- The clear-related routine at 0x6360AB54 contains the stocker Clear Err and Clear Err1 diagnostic paths; it is called by the bounded clear loop at 0x6360ABCC.

In StockEntry, the code constructs a 0x84-byte temporary record at sp+0xC4, combines data returned by the YC processing object at this+0x2880+0x6C, and passes the completed record to 0x6360AC6C for storage. This confirms where the stocker record originates, although every field in that 0x84-byte record has not yet been semantically decoded.

## 4. Relationship to the SSYC serializer: not yet proven to be the same buffer

The separate ImageSizeInfo serializer at 0x6374AE88 reads a mode-indexed source structure with a 0x40-byte stride and takes the compression byte from another 12-byte-stride geometry table. The parent producer obtains a property keyed 0x11 through 0x63CE259A and invokes that serializer for indices 1 and 2.

Two other target-side 0x120-byte property builders were located, but their function identity now shows that they are separate VDF input-command paths:

- The builder at 0x63729328 is inside VDF::VdfInputCmdSetHdTrimming::PinSendMyself (caller at 0x6372939A). It installs property key 0x11 with a 0x120-byte payload from sp+8, populated through virtual methods at offsets +0xB80, +0xB88, and +0xB90 on the supplied input object.
- The builder at 0x63730590 is inside VDF::VdfInputCmdUpdateYuvPin::UpdateYuvQfhdThroughResize (entry at 0x6373049A). It copies/updates another 0x120-byte payload and installs it under key 0x11.

These are useful evidence that the VDF input command layer uses a 0x120-byte key-0x11 property, but they are **not proven to be the source map** consumed by the out_pin0_send serializer at 0x6374AE88. Matching property key and payload size are insufficient to establish object identity or a link to the movie-recording path.

A separate upstream source-recovery trace clarifies the actual `out_pin0_send` route: it is an inline block in `VDF::SystemCmdSysv::Execute` (source label at 0x6374C55A, not a standalone function entry). That block obtains native YUVInfo from its MsgAccessor using property key 0x11 and helper 0x63CE259A, then calls the ImageSizeInfo serializer 0x6374AE88 for source slots 1 and 2. It subsequently invokes the VDF ownership manager's first virtual method (share operation) and sends the SDS through output registration index 2; another slot-2 metadata build is followed by registration index 3. This producer trace is separate from the +0xB80/+0xB88/+0xB90 calls in `VdfInputCmdSetHdTrimming::PinSendMyself` and `VdfInputCmdUpdateYuvQfhdThroughResize`. The latter are not evidence for the actual out_pin0_send property source. The native YUVInfo source structure and its memory-type/compression backing fields still need to be mapped to their producer configuration.

The concrete owner of the three virtual slots is now identified from the target RTTI/vtable map; this is the interface implementation used by the separate VDF input-command builders, not a proven accessor used by out_pin0_send. The typeinfo records at 0x645B386C/0x645B3870 pair vtable 0x6458F438 with the RTTI name `N3VDF17SubsystemAccessorE`; the adjacent interface record at 0x645B3860/0x645B3864 identifies `VDF::SubsystemAccessorIf` with vtable 0x6458F570. The concrete `VDF::SubsystemAccessor` vtable contains:

| Slot | Stored Thumb pointer | Function VA | What the function body shows |
|---:|---:|---:|---|
| +0xB80 | 0x63DFE5DF | 0x63DFE5DE | Calls the output object's vtable +0x2C, then clears output byte +0x10E |
| +0xB88 | 0x63DFDCC5 | 0x63DFDCC4 | Calls the output object's vtable +0x24 and returns its low byte |
| +0xB90 | 0x63AE1AA5 | 0x63AE1AA4 | Shared helper; full semantic identity not yet established |

The three callsites in the builder at 0x63729258 dispatch through these offsets on its SubsystemAccessorIf* argument and invoke them with separate stack output objects at sp+8, sp+0x128 and sp+0x158. The caller at 0x6372939A passes its third argument into that interface parameter. A concrete VDF::SubsystemAccessor implementation with the required slots is present in the target RTTI/vtable map, although the exact dynamic class of the runtime object at this callsite is not observed in static code alone. This identifies a concrete vtable owner and its implementations, but does not yet tell us what each returned/output object represents or prove that the resulting key-0x11 property is the same property map later consumed by out_pin0_send.

The ten-entry 0x84-byte stocker ring must not be assumed to be the same object as either VDF input-command payload: they have different record sizes and access paths.

## 5. What this does and does not solve

**Solved:** the exact address and layout of the ZV-E10 ADF YC stocker's ten-entry record ring, plus the code path that appends and retrieves its 0x84-byte records.

**Not solved:** the three Cine422 SSYC memory-type/compression words. The ADF ring is a relevant source-owner lead, not proof that any ring slot is a patch target. Likewise, the three mode rows in the 0x120-byte property payload are structurally plausible serializer inputs, but their underlying source fields and their connection to the stocker have not been proven.

## 6. Next offline gates

1. Decode the three SubsystemAccessor slot implementations (+0xB80/+0xB88/+0xB90) and the output-object types they initialize or query.
2. Decode the three 0x40-byte records consumed by 0x6374AE88, including the words emitted to SSYC output +0x04/+0x08 and the geometry-table compression byte.
3. Establish how the key-0x11 object relates, if at all, to ProcPinCtrlYc::StockEntry and GetYcRecordingState.
4. Only after those links are proven should any candidate source fields be considered Cine422 patch sites.

No mod binary, camera writes, or deployment instructions are part of this trace.
