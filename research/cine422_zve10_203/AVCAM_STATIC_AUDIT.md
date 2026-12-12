# ZV-E10 FW 2.03 Cine422 static audit (av-cam.bin)

**Status: partial static map; not a port and not deployable.**  
**Target image:** 17,289,388 bytes, SHA-256 `bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa`.  
**ORIL:** version 4, data VA `0x64560700`, data size `0x000D7A20`.  
**Address conversion:** file offset = VA - `0x635C6000`; PA = `0x035C6000` + file offset.

All findings below came from offline analysis of the uploaded firmware binary. No camera connection or write was performed.

## 1. HD encoder rows

The target's AVC row table starts at PA `0x03E8A620`, stride `0x64`. Rows 10–14 are native 1920×1080 encoder records:

| Row | Mode | Frame code | Profile word | M/N word | IDR/SL word |
|---:|---|---:|---:|---:|---:|
| 10 | 59.94p | 0 | `0x012A6401` | `0x001E0003` | `0x0400003C` |
| 11 | 50p | 1 | `0x012A6401` | `0x00180003` | `0x04000030` |
| 12 | 29.97p | 2 | `0x01296401` | `0x000F0003` | `0x0400001E` |
| 13 | 25p | 3 | `0x01296401` | `0x000C0003` | `0x04000018` |
| 14 | 23.98p | 5 | `0x01296401` | `0x000C0003` | `0x04000018` |

Every one has raster word `0x04380780` (1920×1080), quality 13. Row 10 confirms the encoder has a native 1080p59.94 record. It does **not** prove that the sensor/YC path feeding it is 6K oversampled at 59.94p.

## 2. create_ch table candidates

The following bases have the expected six-byte record signature `00 01 01 03 05 07` in every expected record:

- 4K candidate: PA `0x03E8EFC0`, six records, stride `0x28`.
- HD candidate: PA `0x03E8F150`, five records, stride `0x28`.

Their offsets from the AVC row table (`+0x49A0` and `+0x4B30`) match the established A6400/A7C layouts. They remain candidates until their ZV-E10 call sites are cross-referenced to the corresponding row groups.

## 3. IMOLA input-format and stride sites

### IMOLA input_image_chroma — high-confidence target-specific setter

- Helper VA: `0x6368C924`.
- Instruction VA / PA: `0x6368C976` / `0x0368C976`.
- Stock bytes: `00 23 e3 61`.
- Candidate instruction change: `00 23` (`movs r3,#0`) → `01 23` (`movs r3,#1`), matching the reference Cine422 behavior.

This location is no longer inferred from a matching instruction offset alone. The ZV-E10 caller at `0x6368E848` proves the output-buffer relationship:

1. At `0x6368E96E`, the caller invokes `0x6368C924` with `r3 = sp + 0x5c`.
2. At `0x6368E9A4`, the same caller invokes the IMOLA open-parameter diagnostic `0x6368CFFC` with `r1 = sp + 0x20`.
3. Therefore the helper output block is request `+0x3c`.
4. Inside `0x6368C924`, `0x6368C976` sets `r3=0` and `0x6368C978` stores it at helper-output `+0x1c`, which is request `+0x58`.
5. The diagnostic at `0x6368CFFC` reads request `+0x58` as `input_image_chroma`.

The same helper maps source metadata byte `+0x2f` to request `+0x54` (`input_image_compress`), and byte `+0x36` to request `+0x50` (`input_image_bit_depth`). The diagnostic independently confirms these request offsets. This establishes `0x0368C976` as the ZV-E10's hard-coded chroma setter, not an unrelated metadata-normalization site.

This is a high-confidence static mapping, not yet a validated recording result. The target-specific Unicorn replay and downstream output correctness still need to be checked.

### IMOLA InputBufferWidth ×2 — high-confidence structural candidate

- VA / PA: `0x639FA568` / `0x039FA568`.
- The exact 26-byte stock sequence used by the A6400/A7C/A7M3 implementations occurs once in this image.
- The surrounding function reads a width-like value from `[r5,#0x798]`, stores it at `[r4,#0x1c]`, and branches on a separate state at `[r5,#0x7b0]`.
- This resembles the reference conditional width-doubling patch for an uncompressed input. The precise ZV-E10 function identity, its caller chain into IMOLA start, and an instruction-level replay are still required.

### IMOLA open-parameter field offsets

The diagnostic routine at VA `0x6368CFFC` belongs to `enc/sfmc_enc_codec_video.cpp` and reads an existing IMOLA encoder open-parameter object:

- object `+0x38`: input-info-valid flag;
- object `+0x50`: `input_image_bit_depth`;
- object `+0x54`: `input_image_compress`;
- object `+0x58`: `input_image_chroma`.

The routine is a diagnostic dump, not the request builder. Its value here is that it confirms the offsets used in the caller/output-buffer cross-reference above.

### APL0 bypass — unconfirmed candidate only

- VA / PA: `0x639253AC` / `0x039253AC`.
- Stock bytes: `01 3b 04 2b 1a d8 e6 4b`, unique in the image.
- The instruction sequence reads a value at `[r4,#0xe60]`, subtracts one, compares it to four, and branches.
- Its bytes resemble the A6400 APL0 bypass signature. However, its function identity and caller/data-flow have not yet been tied to the ZV-E10 movie APL0 path. The A6400/A7C replacement bytes must not be applied here on signature alone.

## 4. ZV-E10 SSYC serialization path located; source addresses still open

A key function is present at VA `0x6374AE88`. It serializes a 0x36-byte ImageSizeInfo-like output record from a per-mode source object:

| Output field | Source read |
|---|---|
| output `+0x04` | `[r1 + index*0x40 + 0x24]` (32-bit value) |
| output `+0x08` | `[r1 + index*0x40 + 0x28]` (16-bit value) |
| output `+0x0c` | `[r1 + 0x2c]` (32-bit data offset) |
| output `+0x2e` | `[r1 + 0x0a]` (data-transfer byte) |
| output `+0x2f` | byte at a separate geometry table plus `index*12 + 8` (compression flag) |

The function also copies the geometry and auxiliary metadata fields. Its callers include `0x6374C58C` and `0x6374C5B6` with index 1, and `0x6374C8C6` with index 2. In the caller, a temporary property object is built and a record keyed by `0x11` is looked up before these rows are serialized.

This is the correct target-side path to pursue for the three SSYC memory-type/compression fields. The dynamic source object and the three concrete backing fields have **not** yet been mapped to stable firmware/BSS addresses. The A6400/A7C SSYC addresses must not be transplanted.

## 5. Liro mode configuration: what the 0x2d9 match actually proves

The ZV-E10 has a Liro startup path at `0x6391AE58`, which calls a mode-record builder at `0x6391B21C`. That routine uses helper `0x63D8DD46` to write 0x24-byte mode descriptors.

The disassembly shows:

- A 3840×2160 descriptor at context offset `+0x94`, with `0x2d7` at descriptor `+0x04` and `0x2d9` at descriptor `+0x10`.
- Multiple 1920×1080 descriptors, including one at context offset `+0x148`, with `0x297` at `+0x04` and `0x295` at `+0x10`; another related descriptor uses `0x294` at `+0x10`.

This establishes that `0x2d9` and `0x295` are actively supplied as fields in ZV-E10 Liro image-pipeline mode descriptors. It does **not** establish that descriptor `+0x10` is the SSYC/DMM unit type, nor that this 4K descriptor is the Cine422 6K-to-1080p route. The descriptor consumers and field semantics remain to be traced.

## 6. 1080p60 / sensor-readout qualification

Separate ZV-E10 sensor-pipeline work documents 6000×4000 active sensor geometry and a 60000/1001 timing configuration in the DFE/LiveView path. That, plus encoder row 10, is not enough to prove full-sensor movie readout followed by 1080p59.94 encoding. The exact movie-mode sensor scan, its YC producer configuration, and end-to-end frame timing remain unverified.

## 7. Next offline gates

1. Trace the source object passed to `0x6374AE88` and resolve its backing records for the three serialized SSYC indices.
2. Locate the real ZV-E10 `sfmc_enc_codec_video` input-chroma assignment and trace its caller into IMOLA start.
3. Cross-reference the create_ch candidate tables and the APL0 candidate through their actual consumers.
4. Build target-locked Unicorn/ARM replays for each confirmed code patch, including stock → ON → OFF restoration and firmware-mismatch refusal.
5. Prove the movie-mode 6K-to-1080p59.94 sensor/YC route and frame timing. Only then consider a separate live-validation review.

No Cine422 mod binary or installation instructions are produced by this audit.

## References

- AlphaPrism A6400 retail port: https://github.com/AlphaPrism-dev/prism-research/blob/main/docs/evidence/0837-cine422-port-a6400-8257.md
- AlphaPrism A7C FW 2.03 port: https://github.com/AlphaPrism-dev/prism-research/blob/main/docs/evidence/0841-a7c-203-cine422-silent-wifisync-and-qemu-e2e.md
- AlphaPrism Cine422 source: https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/cine422/cine422.c
- ZV-E10 YC subsystem findings: https://github.com/AlphaPrism-dev/prism-research/blob/main/research/zve10/docs/usb/uvc_yc_subsystem_and_codex_findings.md
- ZV-E10 sensor pipeline: https://github.com/AlphaPrism-dev/prism-research/blob/main/research/zve10/docs/hardware/SENSOR_PIPELINE.md


## 8. ADF YC stocker ownership trace

The target RTTI map identifies ProcPinCtrlYc at typeinfo VA 0x6459AD84 with vtable 0x64572050. The vtable contains PinStockerInit at 0x63600174 (+0x0C) and StockEntry at 0x63600280 (+0x10). Their diagnostic strings identify ProcPinStockerYc0, so the RTTI class label and diagnostic class name are recorded separately rather than treated as interchangeable.

The stocker singleton resolves to VA 0x6420AB84 from the literal at 0x6360AB44 (0x00C00064) plus the Thumb PC at the ADD instruction (0x6360AB20). Its ring has:
- read index at object +4;
- write index at object +5;
- count at object +6;
- ten 0x84-byte record slots starting at object +8.

The append helper 0x63C52BAA copies one 0x84-byte input record into the write slot and increments count/write index modulo ten. The get-entry helper 0x63C52BD8 checks the requested index against count, computes the read-index-adjusted slot and copies 0x84 bytes out. The pop helper 0x63C52C20 updates the read index and decrements count. StockEntry at 0x63600280 builds a temporary 0x84-byte record and passes it to 0x6360AC6C, the append wrapper. GetYcRecordingState at 0x63600F1C requests the newest stocked entry (count - 1) and checks DelayMgr validity, VFC and sample state.

This establishes a target-specific ADF YC stocker and a useful source-owner trail. It does **not** establish that one of these ring slots is the Cine422 SSYC structure.

The SSYC serializer at 0x6374AE88 reads a 0x120-byte property-key-0x11 payload by index (three source rows at 0x40-byte stride are structurally possible). A separate property builder at 0x63729258 was initially a candidate source because it creates a 0x120-byte key-0x11 value through methods at vtable offsets +0xB80, +0xB88 and +0xB90. Further function-string resolution shows that this builder is inside VDF::VdfInputCmdSetHdTrimming::PinSendMyself (caller at 0x6372939A), while a second similar builder at 0x63730590 belongs to VDF::VdfInputCmdUpdateYuvPin::UpdateYuvQfhdThroughResize (entry at 0x6373049A). These are VDF input-command paths. They are **not proven** to populate the property map consumed by the out_pin0_send serializer; matching key and payload size do not establish that relationship.

The vtable owner for the +0xB80/+0xB88/+0xB90 getters, the actual source object for the out_pin0_send key-0x11 property, and its relationship (if any) to the 0x84-byte ADF stocker records remain unresolved.

Detailed method/ring evidence and this distinction are in [ADF_STOCKER_TRACE.md](ADF_STOCKER_TRACE.md). The read-only audit script now checks the stocker function entry signatures and singleton literal as well as the firmware identity and earlier code/table signatures.


## 9. IMX284 sensor-mode dispatch: selector traced, readout identity unresolved

The uploaded binary contains the native IMX284 sensor-controller path. This is separate from the AVC encoder-row table and is the route that must be understood before claiming a full-sensor 6K-to-1080p59.94 recording mode.

### Controller and native setter

- IMX284 controller global slot: VA 0x6463E068.
- Getter: 0x637AAC18.
- Constructor: 0x637ABBE4.
- RTTI identifies the controller as Camera::Imager::IMX284::C_ImagerCtrl_IMX284.
- Vtable: VA 0x64588E88.

Verified vtable entries (stored pointers are Thumb pointers):

| Offset | Target |
|---:|---:|
| +0x28 | 0x637ACD98 — native mode setter |
| +0x3C | 0x637ACA24 — image read request |
| +0x44 | 0x637AD06C |
| +0x48 | 0x637AB588 |
| +0x6C | 0x637ACEE8 — stream control |
| +0x98 | 0x637AD310 — wake |

Capture-side wrapper ImagerSetMode at 0x6390B8FC calls 0x637AADD8 and then invokes the controller vtable +0x28 setter. The call path is present at 0x638F51B8/0x638F51C6 after its mode descriptor is built through 0x638D02A8.

At 0x637ACD98, the setter reads the internal mode ID from descriptor[0]. It rejects ID 0 and values above 0xDA, stores the requested ID at controller +0x11C, and normalizes descriptor[4] to a boolean stored at +0x258. A table search through helper 0x63D2ABF0 (table count argument 0x17) resolves a corresponding mode index; the result is stored at controller +0x128, with 0xFF treated as lookup failure. The setter then continues through the controller's sensor-state and mode-transition routines.

A special conditional path exists for internal ID 0x11 when the controller's global gate is enabled. It calls a handler through the controller vtable at +0x100. The separate sensor reset routine 0x63D2B6EE performs ordered receiver-lane/PHY clearing writes for this special transition. This supports classifying 0x11 as a special mode, not as the HD 59.94 encoder row.

### Capture-side selector

The capture-side helper at 0x6390B4F8 calculates an internal sensor mode ID from fields in a capture context. The helper examines selector field context +0x790 and, depending on that selector, uses additional context values including +0x504, +0x85C, +0x208, +0x48, +0x4C, and +0x78C.

The following mappings are visible in the target code:

| Capture context +0x790 | Result |
|---:|---:|
| 1 | base internal mode ID 0x52 |
| 2 | base internal mode ID 0xA6 |
| 3 | conditional branches produce IDs including 0xA0, 0x8C, 0x90, 0xB1, and 0x6F |
| Other branches | include a 0xC0 selection |

These are internal IDs, not documented frame sizes or frame rates. In particular, no evidence currently maps ID 0xA6 to 6000-wide sensor readout, 1080p59.94, or a Cine422-compatible YC stream.

### ImageParamCapture sync branch

The routine at 0x638DA894 is identified as an ImageParamCapture sync-branch path by its diagnostic strings and code behavior. It reads a branch/state value from context +0x314. One branch, where that value is 3, selects value 2 and stores it in the capture context +0x790 at 0x638DA9EE. The same routine copies a value from +0x1B0 to +0x504 and computes the derived +0x788 field.

This proves one producer of selector value 2. It does not identify the Sony ImageRecordSetting enum meaning of branch value 3, nor prove that the branch corresponds to an HD60 recording choice. The selector's other producers and the complete UI/recording-setting producer chain remain to be mapped.

### Sensor register-profile gap

The controller setter's mode-ID lookup has not yet been tied to a concrete IMX284 register list and readout geometry. The candidate register/profile table structures at 0x645BC738 and 0x645BC804, and data arrays in the 0x64618xxx region, still need to be decoded and cross-referenced against the selected internal IDs. The 60000/1001 timing noted in the separate DFE/LiveView material is not evidence of the movie recording sensor scan timing.

### Interpretation and next gates

What is now established:
- ZV-E10 2.03 has a native IMX284 mode controller and a capture-side internal-mode selector.
- The selector value 2 produces internal mode ID 0xA6.
- An ImageParamCapture branch can write selector value 2.
- The controller setter accepts IDs 1 through 0xDA and performs a target-specific mode lookup.
- The native HD encoder table independently contains a 1920x1080 59.94p record.

What remains unproven:
- What user-facing movie setting creates the observed branch value 3.
- Whether selector 2 / ID 0xA6 is used by stock 1080p59.94 recording.
- Which register sequence and sensor crop/scan geometry are selected by ID 0xA6.
- Whether that sensor output is connected to the YC/SSYC/IMOLA input path used by the Cine422 modification.
- Whether the end-to-end path sustains 59.94 frames per second.

Next offline work should resolve the branch producer and the internal-ID-to-register-profile table before any candidate patch is considered. No ID mapping is to be guessed from the numeric value or copied from A6400/A7C firmware.



## 10. IMX284 readout dispatcher and register-profile resources

The exact target also contains a readout dispatcher at VA 0x63D2A758. It chooses controller vtable +0x48 (0x637AB588) for a zero second argument and +0x44 (0x637AD06C) for a nonzero argument. The +0x44 method updates mode-transition state using requested mode object +0x11C, current/prior fields +0x120/+0x124, and copies a profile byte from +0x128 to +0x129.

Two functions, 0x637AC228 and 0x637AC314, consume that profile byte through a provider object at controller +0x284: they call its vtable +0x14 with the byte at controller +0x128 and use the returned profile object. This shows a profile-provider stage between the stored byte and downstream configuration, but does not yet identify the selected profile for internal mode ID 0xA6.

Two target-side mode/profile array structures were checked:
- VA 0x645BC738: first four words 0x646187DE, 0x646187DE, 0x646186FA, 0x64618642.
- VA 0x645BC804: first four words 0x6449ACE8, 0x6461879A, 0x646188B2, 0x6461879E.

The target's first array entries point into the packed IMX284 (u16 register,u16 value) resource area documented at 0x6461861E..0x64618916. The 16-byte pool prefix at 0x6461861E is 1a 00 00 00 2e 00 0a 00 11 00 18 00 76 09 04 00. The second array starts with 0x6449ACE8, so its representation must not be assumed identical without tracing its consumer.

The ZV-E10-specific sensor-pipeline reference documents 0x645BC738 as the frame-synchronous Mode-1 table; it references 0x646187DE twice and then 0x646186FA for the third 0x0832 stream-latch write. The corresponding Mode-1 live-view geometry in the reference code is 1996x1122 active crop with 2016-pixel stride. This is Mode-1 live-view evidence, not proof about selector 2 / internal ID 0xA6 or a 6K movie mode.

The validator now checks the dispatcher and the two profile-consumer entry signatures, both arrays' first four words, and the register-pool prefix. The mapping from mode ID to profile byte to chosen array/resource remains unresolved.

