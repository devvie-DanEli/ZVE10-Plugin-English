# Cine422 — ZV-E10 2.03 4K path audit

**Status: exact-target 4K and ordinary-HD AVC/create-channel table groups are extracted and structurally validated. Runtime recording-mode selection, source-pixel format, and parameter acceptance remain open. No patch is approved by this note.**

## 1. Target image and stock rows

Target `av-cam.bin`:

- Size: `17,289,388` bytes
- SHA-256: `bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa`
- PA image base: `0x035C6000`

The six AVC rows for the native 4K modes begin at PA `0x03E8A620`, stride `0x64`. Independent offline extraction from the supplied image confirmed for each row:

- row type = `4`;
- raster word = `0x08700F00` (3840×2160);
- stock profile field at row offset `+0x25` = `64 33 01 00 05 07`.

SHA-256 of the full six-row, 600-byte region:

`59030ef69feb6b3f51d23b70eb396c39538c8812ae0c8dd558d15bcb63cb5234`

The first six create-channel records begin at PA `0x03E8EFC0`, stride `0x28`. Each record's six-byte field at `+0x1C` is `00 01 01 03 05 07`. SHA-256 of this 240-byte 4K prefix:

`139897bd6b8ac31348d55bbe453e676d80764ca897e0933023ef9373189c2ac1`

The consumer trace below establishes that this is the prefix of a 168-entry create-channel table, not a standalone six-record table.

## 2. A6400 parameter sets are references, not ZV-E10 patch values

AlphaPrism's A6400 Cine422 implementation uses these profile combinations:

| Mode idea | AVC profile bytes | create-channel bytes |
|---|---|---|
| 4K 10-bit 4:2:0 | `6E 33 01 01 04 06` | `01 01 01 01 04 06` |
| 4K 10-bit 4:2:2 All-Intra | `7A 33 02 01 06 06` | `01 02 01 00 06 06` |
| 4K 8-bit 4:2:2 | `7A 33 02 00 05 07` | `00 02 01 01 05 07` |
| 4K 10-bit 4:2:2 long-GOP | `7A 33 02 01 04 06` | `01 02 01 03 04 06` |

The ZV-E10 stock fields are structurally similar, but that does not prove these values are accepted by its firmware or that they produce valid 4:2:2 footage. Do not write them into the camera on the basis of the table signature alone.

## 3. Encoder path gates

### Gate A — AVC row consumer

Prove that the target 4K recorder looks up the AVC row group at `0x03E8A620`, and establish which fields govern profile, bit depth, chroma, GOP and rate control. The six rows being structurally valid does not by itself prove the caller's mode selection or profile acceptance.

### Gate B — create-channel consumers

The direct consumer is now located at helper VA `0x639FD6F4`, called from the wrapper at `0x639FD7CC`. It uses a `0x28` stride and reads the target create-channel records. The remaining task is to prove which row is selected by each active ZV-E10 recording state.

### Gate C — encoder handoff

The IMOLA helper at VA `0x6368C924` contains a high-confidence `input_image_chroma` setter:

- instruction VA / PA: `0x6368C976` / `0x0368C976`;
- stock instruction bytes: `00 23` (`movs r3,#0`);
- reference-style candidate: `01 23` (`movs r3,#1`).

The caller/diagnostic trace ties the helper's stored request field at `+0x58` to `input_image_chroma`. This makes the field identity high-confidence static evidence, but the candidate change has not yet been emulated or checked against recorded output.

Other 4:2:2/10-bit dependencies are not ready:

- IMOLA InputBufferWidth ×2 candidate `0x039FA568`: surrounding width-like logic is found, but function identity/caller chain and target replay remain open.
- APL0 bypass candidate `0x039253AC`: signature resembles the A6400 path, but the ZV-E10 function and movie APL0 data flow are not established.
- SSYC serializer at VA `0x6374AE88`: output fields are traced to per-mode source structures, but stable backing field addresses and their producer values remain unresolved.

## 4. Next implementation milestone

1. Map the request-object fields that select the 4K AVC row and create-channel row for each recording setting.
2. Prove which active 4K 24p/25p/30p selections resolve to indices 0–5, rather than inferring from table order.
3. Emulate the target-specific profile swap and restoration, with exact stock/patched byte checks.
4. Validate the target IMOLA request field and the actual YC/SSYC producer's bit-depth/chroma metadata.
5. Only then build a standalone target-specific test mod and consider a controlled camera trial.

Until these gates pass, the current result is a target-specific research map, not a Cine422 port and not a recording-ready package.

## References

- A6400 Cine422 source: https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/cine422/cine422.c
- A6400 Cine422 hardware/offline evidence: https://github.com/AlphaPrism-dev/prism-research/blob/main/docs/evidence/0837-cine422-port-a6400-8257.md
- Exact ZV-E10 2.03 static inventory: ../cine422_zve10_203/CINE422_4K_ENCODER_TRACE.md
- Exact ZV-E10 2.03 IMOLA/SSYC inventory: ../cine422_zve10_203/AVCAM_STATIC_AUDIT.md


## 5. AVC table consumer located (exact-target static call/dataflow)

A routine in the ZV-E10 `enc/imola_enc_param.cpp` code path contains PC-relative references that resolve to the AVC table base at VA `0x63E8A620` (PA `0x03E8A620`).

Key instructions:

- VA `0x639FB0B2`: loads a literal-pool offset; `0x639FB0B8` adds PC, resolving the base to `0x63E8A620`.
- The routine walks candidate records using the `0x64` stride.
- VA `0x639FB140` loads the same table base, sets stride `0x64`, calculates `base + 0x64 × index`, and stores the selected record pointer at `[r4 + 0x7E0]`.
- The same routine has PC-relative references to the firmware strings `[IMLENCPRM] overwrite config_start_param_avc !`, `found config_start_param_avc index:%d`, and `found config_start_param_avc index:%d ->fixed`.

This proves the ZV-E10 encoder-parameter path consumes the table address and uses its record stride to derive a selected AVC parameter-record pointer. It closes the earlier uncertainty that the 4K AVC region was only a coincidental matching data layout.

**Remaining distinction:** this static trace has not yet demonstrated which exact table indices are selected for the ZV-E10 4K 24p/25p recording states. The AVC resolver walks 148 active records and stops at a type-`0x16` sentinel at index 148; the 4K records are indices 0–5. The separate create-channel table contains 168 records. The active mode-to-index selection conditions must be traced before changing those six profile fields. This evidence also does not prove that the separate create-channel candidate table at `0x63E8EFC0` is the matching create-channel consumer.



## 6. Create-channel table consumer and cross-table index check

The candidate create-channel data is directly consumed by the exact-target encoder-parameter path.

- Create-channel table base: VA `0x63E8EFA4`, PA `0x03E8EFA4`, file offset `0x008C8FA4`.
- Record stride: `0x28`.
- The table has 168 records (`0xA8 × 0x28 = 0x1A40` bytes).
- SHA-256 of the full 6,720-byte region: `46e943ea674f87c60eb944615ddb8b8c13f83dc2ae55ffe4c7cac61ba28b814d`.
- The six 4K records begin at PA `0x03E8EFC0` because their copied channel-format field starts at record offset `+0x1C`.

Helper VA `0x639FD6F4` receives the candidate index in `r2` and an output pointer in `r3`. It derives a record pointer using the `0x28` stride, copies the channel-format bytes at record offsets `+0x1C..+0x21` into the output structure, and also copies the adjacent mode fields at `+0x23..+0x25`. Its wrapper at VA `0x639FD7CC` calls this helper at `0x639FD906`, `0x639FD94C`, `0x639FD9B4`, and `0x639FDA14` while matching candidate configurations. The wrapper's scan uses an upper bound of `0xA8` records.

The same wrapper calls the AVC resolver at VA `0x639FB080` (callsite `0x639FD82A`). That resolver independently searches the AVC table at VA `0x63E8A620`, uses its `0x64` stride, stores the selected AVC record pointer at parent-object offset `+0x7E0`, and stops when it reaches the type-`0x16` sentinel at AVC row index 148. This is direct evidence that the channel-record builder and AVC resolver participate in the same higher-level encoder-parameter path.

An exact row-field comparison against the pinned image shows that create-channel records 0–92 and AVC records 0–92 align on all of these fields:

| Create-channel field | AVC field | Match |
|---|---|---|
| `+0x00` (record type) | `+0x00` | exact |
| `+0x04` | `+0x08` | exact |
| `+0x08` | `+0x0C` | exact |
| `+0x10` | `+0x14` | exact |
| `+0x14` | `+0x18` | exact |
| `+0x18/+0x1A` (width/height) | `+0x04/+0x06` | exact |

In particular, indices 0–5 match exactly across the two table families and all describe 3840×2160 rows. Indices 93 onward diverge between the tables, so the index alignment must not be generalized beyond the verified 0–92 range.

**What remains unknown:** the request-object producer and its state values have not yet been traced far enough to map each visible 4K recording option to the resulting AVC and create-channel indices. The fact that the first six records align and are directly consumed does not establish whether a given menu selection resolves to index 0, 1, 2, 3, 4, or 5, nor does it establish that the A6400's 4:2:2 profile bytes are accepted by the ZV-E10 encoder.


## 7. Mode-match fields and reproducible audit

The AVC resolver compares the runtime encoder-parameter object against each AVC row before storing the selected row pointer. The exact comparison pairs are:

| AVC row field | Runtime parameter-object field |
|---|---|
| row `+0x08` | object `+0x6F8` (32-bit) |
| row `+0x06` | object `+0x6EE` (16-bit) |
| row `+0x04` | object `+0x6EC` (16-bit) |
| row `+0x0C` | object `+0x704` (32-bit) |
| row `+0x10` | object `+0x700` (32-bit) |
| row `+0x14` | object `+0x718` (32-bit) |

The resolver first clears object fields `+0x7E0/+0x7E4/+0x7E8`, walks the AVC table in `0x64)-byte steps, stops at type `0x16`, and on a match stores the selected row pointer into `+0x7E0`. This closes the selection mechanism but not the runtime values of the six request fields.

The create-channel wrapper uses its request object separately. Its table-row match compares these pairs:

| Create-channel row field | Request object field |
|---|---|
| row `+0x00` | request `+0x14` |
| row `+0x08` | request `+0x20` |
| row `+0x0C` | request `+0x1C` |
| row `+0x10` | request `+0x34` |
| row `+0x18` | request `+0x08` (16-bit) |
| row `+0x1A` | request `+0x0A` (16-bit) |

The wrapper's principal candidate scan begins at index 4 and advances through the `0xA8)-record table; secondary matching passes can scan from index 0. It calls helper `0x639FD6F4` to materialize the channel record and invokes the AVC resolver at `0x639FB080` as part of the same parameter-build routine. These comparisons identify the exact state fields needed for the next trace; they do not reveal their live values for the ZV-E10 4K24/25 menu states.

### Offline validator

The read-only script [`audit_cine422_zve10_203.py`](audit_cine422_zve10_203.py) is pinned to the exact ZV-E10 2.03 image SHA-256. It checks the six 4K AVC rows, the AVC sentinel index, the complete 168-row create-channel table, the first 93 cross-table field alignments, and SHA-256 hashes of the three audited code windows. It was rerun against the supplied `av-cam.bin` and passed every structural/hash check.

The script intentionally does **not** validate menu-selected runtime indices or prove 4:2:2 clips can be encoded. It fails closed on a different firmware image or changed code/data windows.


## 8. Request-object match details and remaining caller edge

Disassembly of the exact wrapper at VA `0x639FD7CC` confirms the same request object is used for the AVC and create-channel selection sequence:

- The wrapper retains the caller's request pointer in `r5`.
- It calls the AVC resolver at `0x639FB080` with that request pointer, which compares six AVC-row fields against request offsets `+0x6EC`, `+0x6EE`, `+0x6F8`, `+0x700`, `+0x704`, and `+0x718`.
- It then scans the 168 create-channel records at `0x63E8EFA4` in `0x28)-byte steps. The comparisons use request offsets `+0x14`, `+0x20`, `+0x1C`, `+0x34`, `+0x08`, and `+0x0A`.
- When a matching record is found, the wrapper calls the create-channel record helper at `0x639FD6F4` to copy the corresponding row into its output structure. The helper itself derives the 4K output raster fields from the mode group and copies the channel-format fields from the row.

This verifies the two table lookups are coupled through one request object. It does **not** reveal how the request object's fields are initially set for the camera's user-facing 4K frame-rate / codec / recording-quality choices.

A scan of the `av-cam.bin` code and data found no direct Thumb `BL` call to the wrapper entry and no raw little-endian code-pointer literal for `0x639FD7CD`. That does not prove the dispatcher is outside `av-cam.bin` (an indirect dispatch or a dynamically registered callback remains possible); it only means the incoming call edge has not been statically located in this image. The request-object producer and the wrapper's runtime caller remain explicit open items.

**Next decision gate:** do not change the profile bytes yet. First locate the producer/dispatcher that fills the request object, or obtain a read-only runtime dump of the relevant request fields during stock 4K 24p/25p/30p operation. Until then, row identities can be structurally audited but not assigned confidently to the visible recording modes.


## 9. Cross-donor warning: encoded 10-bit is not proof of a 10-bit sensor-to-encoder path

A later AlphaPrism donor audit of the **A6400 / PXW-Z90 CXD90045 family** adds an important distinction for this port. Its evidence E0815 separates the ARM-side encoder input format from the codec's internal/output format. In that donor family, the codec can be configured for a High 4:2:2 10-bit profile while the incoming image path is still 8-bit 4:2:2 (InputFormat 3) or 8-bit 4:2:0 (InputFormat 6). The donor audit explicitly concludes that this is not proof of greater-than-8-bit sensor precision reaching DRAM; the input and output/internal format fields are independent.

This is **not a ZV-E10 2.03 finding** and must not be copied as its format contract. It changes the acceptance criteria for this investigation:

1. A successful 10-bit container/profile selection is not enough to claim true 10-bit source precision.
2. A 4:2:2 encoder profile is not enough to prove the YC producer supplies 4:2:2 samples.
3. The ZV-E10 path must independently establish the producer-side `input_image_chroma` and bit-depth/packing metadata, then follow those values through YC/SSYC/IMOLA into the codec request.
4. A valid sample clip must be checked for both the encoded SPS/PPS/profile/chroma/bit-depth signalling and actual sample precision/chroma. Metadata alone cannot prove the sensor-to-encoder path.

This strengthens the existing Gate C requirement: the target-specific IMOLA `input_image_chroma` setter at VA `0x6368C976` and the unresolved YC/SSYC producer are not optional polish; they are necessary evidence before calling Cine422 a real 4:2:2 port. The A6400 donor report is useful as a failure-mode reference only, not as proof of ZV-E10 compatibility.

Reference: AlphaPrism E0815, [ILCE-6400 / PXW-Z90 10-bit pre-IMOLA pipeline audit](https://github.com/AlphaPrism-dev/prism-research/blob/475d1fb3384a9ee57b8efc64e042c1422a447ead/docs/evidence/0815-a6400-cxd90045-10bit-pre-imola-donor-audit.md).


## 10. Cross-workstream ZV-E10 high-depth YC findings — useful lead, not proof of 10-bit capture

A separate AlphaPrism ZV-E10 YC investigation (30 October 2026) contains additional analysis of the same family of RTOS functions and is relevant to the unresolved input side. It must be treated as a cross-workstream lead until its exact `av-cam.bin` hash is matched to the target hash pinned above.

What its retained evidence supports:

- A Linux-side recording-format enum maps `0` to 8-bit, `1` to 10-bit, and `255` to invalid. A parameter lookup uses key `0x2007` and logs `PARAMID_REC_FORMAT_VIDEO_BIT_DEPTH`; a native command string advertises `MOVREC SetRecFormat` with an 8-bit/10-bit selector. This proves a recording-format configuration concept exists in user space, **not** that the selector reaches the sensor/ISP producer or yields 10-bit pixels.
- The RTOS diagnostic routine at VA `0x6368CFFC` reads and logs an existing encoder `open_param` structure. Executing the original diagnostic code verified field offsets `+0x50` (`input_image_bit_depth`), `+0x54` (`input_image_compress`), and `+0x58` (`input_image_chroma`). It is a diagnostic reader, not the request builder or IPC sender. It does not prove the values are populated from SSYC, that an OPEN message is sent with them, or that the ISP produces the requested precision.
- The YC metadata consumer at `0x6368C924..0x6368C976` maps its input byte `+0x36` to a zero/nonzero processing flag and normalizes compression separately. Forty-five original-instruction combinations were reportedly replayed. This still does not identify the exact sample precision, packing, producer configuration, or valid allocation size.
- A later independent review corrected an earlier interpretation of decoder constants at `0x639F506E`: the compared values are pixel-count thresholds, not proof of 10-bit packed/padded byte sizes. Likewise, the branch at `0x639E953E` is a 64-byte record-copy/pointer-adjustment path, not proof of bypassing an 8-bit pixel-plane copy.

**Implication for Cine422:** 10-bit should remain an open research goal, not be declared impossible. But none of these findings justifies setting a metadata byte, an encoder profile, or a guessed decoder flag and calling it true 10-bit. The immediate 4K 8-bit 4:2:2 work remains the more bounded first milestone. For a genuine 10-bit extension, the missing proof is the actual producer/request builder and OPEN dispatch, the source allocation/capacity and pixel packing, and the link from the user-space recording-depth selector to those producer-side values.

References:
- [ZV-E10 native 10/12-bit YC initial trace](https://github.com/AlphaPrism-dev/prism-research/blob/475d1fb3384a9ee57b8efc64e042c1422a447ead/research/zve10/research/firmware/raw_frame_source/verified_yc/evidence/high-depth-20261030/REPORT.md)
- [Independent review and material corrections](https://github.com/AlphaPrism-dev/prism-research/blob/475d1fb3384a9ee57b8efc64e042c1422a447ead/research/zve10/research/firmware/raw_frame_source/verified_yc/evidence/high-depth-review-20261030/REPORT.md)


## 11. Exact-image qualification of the cross-workstream RTOS evidence

The upstream high-depth YC evidence bundle includes an input-binary manifest. Its RTOS `av-cam.bin` entry is:

- Size: `17,289,388` bytes
- MD5: `cdcae9d4fdbf66a33704a4c7564e346d`
- SHA-256: `bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa`

These values match the exact target image pinned in this audit (including the full SHA-256 and size). Therefore the RTOS code addresses and instruction-level findings cited in Sections 10 and below are qualified against the same `av-cam.bin`, not merely a similarly named firmware family. The upstream report's Linux `libObj.so` / `libBizFw.so` inputs are separate binaries from its `camera_2025` dump and are **not** hash-qualified as the user's ZV-E10 2.03 user-space environment. Do not transfer its Linux property/configuration behavior without matching those libraries independently.

### 11.1 What the matching RTOS image adds to the producer trace

The same-image YC source-recovery notes describe a real VDF/SDS producer path:

- VDF initialization at `0x63744F30` copies pin registrations from `0x63E4423C`; type-0 output registrations include source indices 0–3.
- The inlined `out_pin0_send` path in `VDF::SystemCmdSysv::Execute` builds YC metadata via `0x6374AE88`, shares the YC allocation through the VDF ownership manager (`0x63748BEC` → DMM share wrapper `0x6371F60C`), then sends an SDS handle through the registered output pin.
- The metadata builder reads per-slot unit type/handle and common offset fields from a native YUVInfo structure, while geometry is taken from a separate table. Its offline initialization fixtures include 3840×2160 records, but those are explicitly **initial data**, not proof of active recording geometry or a live encoder input.
- The SSYC ImageSizeInfo metadata has a YcBitDepth byte at +0x36. The separately analysed consumer at `0x6368C924..0x6368C976` reduces that byte to a zero/nonzero processing flag. That behavior is not a chroma-subsampling selector and does not establish the meaning of the byte as an 8/10-bit enum.

This is a useful exact-image map of a real YC metadata and allocation-sharing path. It is **not yet the missing Cine422 encoder-input bridge**: the evidence does not show that these VDF pin registrations feed the movie encoder's `open_param`, nor does it prove the source pixel layout is 4:2:2. The 4K dimensions in initialization records and the existence of a YC metadata path must not be used as substitutes for runtime producer configuration or actual sample-layout evidence.

### 11.2 Revised next static target

Keep the immediate milestone at 4K 8-bit 4:2:2. The next high-value trace is to identify the exact producer/request-builder that populates encoder `open_param` fields `+0x50/+0x54/+0x58`, then establish whether its source is the VDF/SDS path above or a separate movie-recording path. Follow the assignments and IPC sender, not just the diagnostic reader at `0x6368CFFC`. In parallel, trace the source allocation and chroma/plane layout far enough to distinguish genuine 4:2:2 input from a 4:2:0 or 8-bit conversion path.

No camera test is requested by this finding. No firmware, RAM, settings, or SD-card changes are authorized or implied.


## 12. ZV-E10 codec-format stage and encoder-start path: next trace narrowed

A review of the ZV-E10-specific firmware pipeline notes identifies a more direct movie-codec path than the generic VDF metadata route in §11. The notes are for the same 17,289,388-byte ZV-E10 image family and use file-offset names with runtime base `0x635C6000`. Their provenance caveat is retained: the original Ghidra session was retired and the notes were migrated to retool; these are research leads to re-derive against the pinned image before patching.

### 12.1 Format/chroma configuration stage

- File offset `0x000AD5D8`, runtime VA `0x636735D8`, is identified as the handler associated with the `chromaFormat` anchor at file offset `0x95ACE1`.
- The existing pipeline analysis describes a switch over format values `0x11..0x38` and writes a set of video-format/chroma configuration registers, including command IDs `0x174`, `0x17A`, `0x180`, `0x18A`, `0x1B4`, `0x1BB`, `0x1C5`, `0x1FC`, `0x208`, and `0x238`.
- The same notes mention format/resolution parameter values such as `0x2D0`, `0x438`, `0x870`, and `0xF00`. These are not decoded here as pixel formats, and none is asserted to mean 4:2:2.

This is the first named target to inspect for a format selector that may distinguish 4:2:0 from 4:2:2. The string anchor and function label alone do not establish which cases correspond to which chroma layout, nor whether the stage controls the movie-recording mode used by this camera.

### 12.2 Encoder-start chain

The same pipeline notes map the following candidate chain:

- Video encoder state machine: file offset `0x000EE464`, runtime VA `0x636B0464`.
- Encode execution wrapper: file offset `0x000EC2F8`, runtime VA `0x636D22F8`.
- Video encode start: file offset `0x006BE8A0`, runtime VA `0x63C848A0`.
- 272-byte encode-parameter struct construction includes file offsets `0x004FB504` and `0x004FC3E0`.
- Further stages include GOP configuration, encode-parameter validation/packing, encoder setup/start, and the ZIMA DVENC launch command.

This chain is a stronger candidate for locating the actual encoder start parameter construction than the diagnostic reader at `0x6368CFFC`. The next static task is to trace the 272-byte builder's source fields and the format/chroma stage's selected case into the final encoder request, then compare the resulting input-format fields with the encoder-side consumer.

### 12.3 Separation from the Imola logging evidence

A separate upstream A6400 evidence report for `create_imola_enc_start_param` contains useful field names such as `InputFormat`, but its image SHA-256 is `dd8f8d0cc74ad4b70100e5728cf8b159b5155e7fb50eaf1147b99c9054740209`, not this ZV-E10 target SHA-256. Its addresses, offsets, accepted values, and structure layout are therefore **not imported** into this audit. It is a useful search vocabulary only, not ZV-E10 proof.

### 12.4 Evidence required before proposing a patch

1. Re-derive the format/chroma handler and enumerate each case, including the input selector and all register/parameter writes.
2. Trace the selected case through the encoder-start path into the final start parameter block.
3. Identify the source allocation and input-plane layout actually supplied to the encoder; prove 4:2:2 rather than infer it from codec profile or register labels.
4. Check that the 4K mode's buffers, strides, alignment, and bandwidth are compatible with the selected format.
5. Only then propose a minimal static candidate and its independent validation plan.

No camera test is requested yet. No firmware, RAM, settings, or SD-card changes are authorized or implied.


## 13. Five CODEC V stream-profile writers identified

The ZV-E10 pipeline map also identifies a profile dispatcher separate from the encoder-start builder:

- `CODECV_stream_type_dispatch`: file offset `0x006B5FA6`, runtime VA `0x63C7BFA6`.
- It obtains a stream node from the context, checks whether the stream is active, reads a profile selector, and dispatches values 0–4 to five profile-specific writers.
- Profile 0 → `CODECV_write_stream0_reg_0x12b`, file offset `0x000BEA28`, runtime VA `0x63684A28`, input node offset `+0x11`.
- Profile 1 → `CODECV_write_stream1_reg_0x12b`, file offset `0x000BE820`, runtime VA `0x63684820`, input node offset `+0x5F`.
- Profile 2 → `CODECV_write_stream2_reg_0x12b`, file offset `0x000BE618`, runtime VA `0x63684618`, input node offset `+0x7D`.
- Profile 3 → `CODECV_write_stream3_reg_0x12b`, file offset `0x000BE410`, runtime VA `0x63684410`, input node offset `+0x9E`.
- Profile 4 → `CODECV_write_stream4_reg_0x12b`, file offset `0x000BE208`, runtime VA `0x63684208`, input node offset `+0xD4`.

The exact-image disassembly now clarifies the control-flow shape. The entry at file offset `0x006B5FA6` is a short trampoline to the full dispatcher at `0x006BBB58`. That body reads a selector, bounds it to 0–4, uses a Thumb table branch, and calls the five writer entry points above. Each writer submits command `0x12B` through the common ISP register-write routine after obtaining its profile-specific helper result. The numeric payloads and the selector's mapping to a named Sony recording mode are still undecoded.

This narrows the next investigation: recover the five profile writer bodies and the helper that supplies the profile selector, then compare their register payloads and source descriptors with the 4K AVC mode path. The current pipeline note only provides the dispatch skeleton; it does **not** map profile 0–4 to a named Sony recording mode, codec, bit depth, or chroma format. Do not label any profile as 4:2:2 without decoding its payload and proving the encoder input layout.

Related CODEC V entry points listed by the same map include `CODECV_validate_codec_type_reg_0x1c2` (file offset `0x000C6678`), `CODECV_get_scan_type_reg_0x34f` (`0x000C6A10`), `CODECV_cmd_dispatch_with_motion` (`0x006BE444`), `CODECV_prepare_encode_ctx` (`0x006BEB86`), and `CODECV_stream_launch_prep` (`0x006BEE5A`). Their roles are useful navigation labels, not yet a complete mode-to-profile mapping.

No camera test is requested. No candidate patch or camera-side change is authorized by this static finding.


## 14. Encoder-side YUV-format and bit-depth registers identified

A further review of the ZV-E10-specific av-cam.bin pipeline notes exposes a more concrete encoder configuration surface than the five stream-profile dispatch labels alone. The documented CODEC V writer is FUN_000C46DC (file offset 0x000C46DC, runtime VA 0x6368A6DC).

The retained decompilation describes this writer as unpacking a codec-parameter block and submitting these values to the CODEC V register interface:

| Register | Source field | Documented meaning |
|---|---|---|
| 0x651 | params[0] | mode |
| 0x652 | params[1] | profile / level |
| 0x654 | params[2] | slice structure |
| 0x656 | params[3] plus derived scale | timebase |
| 0x657 | low byte of params[4] | YUV format |
| 0x659 | params[5] | bit depth |
| 0x65B | params[6] | QP bounds |
| 0x65D | params[7] | intra refresh |
| 0x65F | params[8] | loop filter |
| 0x661 | params[10] | CABAC / CAVLC |

The source note calls this an 11-register writer, but the listed implementation contains ten register submissions; the audit follows the actual ten listed writes rather than repeating the count. Runtime values for the YUV-format and bit-depth fields have not been recovered, and the comments are labels from the retained analysis, not a decoded enum specification.

### 14.1 Why this matters for the first 8-bit 4:2:2 milestone

This identifies two distinct encoder-side controls that must be tracked independently:
- 0x657: the codec's YUV-format selection.
- 0x659: the codec's bit-depth selection.

It is therefore not enough to identify a 4:2:2-looking value in one field. The mode's source pixels, the YUV-format field, and the bit-depth field must agree. A codec register accepting an 8-bit/4:2:2 configuration would still not prove the ISP/YC producer supplies 8-bit 4:2:2 samples.

### 14.2 Remaining source chain

The available notes show that the writer receives an unpacked codec-parameter block, but do not establish:
1. The exact address and structure layout of the source block for this call.
2. Which caller populates the YUV-format and bit-depth entries.
3. Whether those entries are selected from the same mode/profile descriptor as the five stream writers, or from a separate encoder mode table.
4. The accepted numeric values for 4:2:0 versus 4:2:2 and 8-bit versus 10-bit on this target.
5. Whether the source image buffer delivered to the encoder has matching chroma planes, stride, packing, and capacity.

The OpenGate pipeline notes independently place CODECV_write_config_0x651_0x661 in the VideoEncode_Start path, but that is architectural corroboration only; it does not provide the missing runtime field values or prove a source-side 4:2:2 path.

### 14.3 Next static trace

Prioritize the caller of FUN_000C46DC and the parameter-block producer:
- recover the exact unpack routine and source descriptor;
- follow the assignments feeding params[4] and params[5];
- correlate those values with the 4K AVC table row / create-channel request and the profile selector;
- then trace the upstream YC allocation and plane layout into the encoder input.

Do not patch 0x657, 0x659, or any profile table until the source descriptor and input buffer format are understood. No camera test is requested by this static finding, and no camera-side changes are authorized.

Reference: [ZV-E10 av-cam.bin pipeline notes](https://github.com/AlphaPrism-dev/prism-research/blob/475d1fb3384a9ee57b8efc64e042c1422a447ead/research/zve10/research/avcam/pipeline.md), CODEC V writer FUN_000C46DC and its register submissions.

## 15. HD Cine422 scope: ordinary 1080p profiles are separate from 6K-to-1080p routing

The A6400 donor source makes an important architectural distinction that should govern the ZV-E10 port plan.

### 15.1 Ordinary HD profile upgrade

In the A6400 mods/cine422/cine422.c reference, the regular HD profile group is explicitly rows 10–14. The source defines five HD row descriptors and, for the standard Cine422 modes, upgrades those rows to High 4:2:2 10-bit profile settings at 100 Mbps. The same source defines a separate HD create-channel table base, with the HD records beginning at row 10 and a 0x28 record stride.

This is an ordinary HD profile modification. It is not inherently a 6K oversampling mode. It is the donor precedent to investigate first for a ZV-E10 1080p Cine422 port.

### 15.2 Special 6K-to-1080p route

The A6400's 6K-1080 10b option is a different path. In addition to the profile-table changes, it has a dedicated set of HD processing sites involving SSYC/YC mode state, APL0 bypass, and IMOLA input chroma/stride handling. Those sites are guarded separately in the donor implementation. They must not be conflated with the ordinary HD profile-row upgrade.

### 15.3 Cross-body evidence warns against copying the special route

The same donor source documents a distinct ILCE-7M3 implementation for ordinary 1080p 24/25/30p uncompressed 4:2:2. That route changes YC mode/compression state, VFX source/destination formats, AIC/SAIC processing, IMOLA input chroma and buffer width, and APL0 handling. It is not the A6400's 6K-to-1080p route, and it is not evidence that the ZV-E10 uses either implementation.

The donor source also marks the ordinary HD-row 4:2:2 upgrade as not yet tested on the ILCE-7M3, including the 50/60p HD rows. This is a reminder that matching table structure alone does not prove that the producer path accepts the altered format.

### 15.4 ZV-E10 2.03 work order

For this target, keep two independent work items:

1. **Standard 1080p Cine422:** identify the ZV-E10's HD AVC rows and corresponding create-channel records, prove their consumers and mode-selection conditions, then trace the selected HD source format into the encoder. This is the first HD milestone.
2. **6K-oversampled 1080p:** only after the ordinary HD path is understood, investigate whether a compatible high-resolution sensor mode and the required YC/SSYC, APL0, IMOLA and buffer-routing changes exist on the ZV-E10.

The existing exact-image audit in Sections 1–14 has established the 4K table consumers and several encoder-side leads, but it has not yet extracted or validated the ZV-E10 HD row group. The target HD row addresses, dimensions, profile bytes, create-channel counterparts, and runtime mode mapping remain unknown in this audit. Do not infer that the donor's rows 10–14 or any donor physical addresses transfer to the ZV-E10.

**Current blocker:** the target av-cam.bin is not present in the current working session. Re-upload the exact binary (expected SHA-256 bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa) before attempting a new target-specific HD extraction. Until then, this section records the donor-derived scope and prevents the regular HD profile route from being confused with the special 6K-to-1080p route.

No camera test is requested. No firmware, RAM, settings, or SD-card changes are authorized or implied.

Reference: [A6400 Cine422 source](https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/cine422/cine422.c), including its HD_ROWS, CINE_CH_HD_BASE_PA, and HD1080_SITES definitions; [Cine422 README](https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/cine422/README.md), including the distinct ILCE-7M3 HD 4:2:2 route.


## 16. Donor HD row values and verification boundary

A closer read of the A6400 Cine422 implementation makes the ordinary-HD donor recipe concrete, while also showing why it is not yet a ZV-E10 patch recipe.

### 16.1 A6400 donor row recipe

The donor defines five HD AVC records, indices 10–14, and five matching HD create-channel records at a separate table base with a 0x28-byte stride. The HD AVC row stride is 0x64 bytes.

- Rows 10–11 use stock High profile level bytes `64 2A 01 00 05 07` (L4.2).
- Rows 12–14 use stock High profile level bytes `64 29 01 00 05 07` (L4.1).
- The donor's HD Cine422 target profile is `7A 33 02 01 04 06`.
- Its matching create-channel field is `01 02 01 03 04 06`.
- It changes the HD target/peak/CPB rate-control fields from the stock 50 Mbps values to the donor's 100 Mbps values.
- It also updates GOP fields according to the selected GOP option.

These bytes are recorded strictly as A6400 donor reference values. They are not approved values for the ZV-E10.

### 16.2 What the donor verification actually proves

Evidence E0837 is explicitly marked **verified offline**: the mod was built for the retail A6400 8.2.5.7 image and replayed in Unicorn against that real image, including mode changes, restore behavior, and refusal on a mismatched ORIL header. The same evidence explicitly says physical A6400 execution remains unverified pending on-device testing.

Therefore the accurate evidence level is:

- A6400 donor table edits and restore logic: offline emulator-verified.
- A6400 physical camera operation: not verified by E0837.
- ZV-E10 2.03 HD table layout/values: not yet extracted from the target image in this work session.
- ZV-E10 physical operation: not tested, and no camera test is being requested yet.

The donor README further records that the analogous ordinary HD-row upgrade was not tested on the ILCE-7M3, including its 50/60p rows. That is an additional reason not to treat cross-body table similarity as proof of the source image pipeline's compatibility.

### 16.3 Updated port sequence

1. Extract and hash the ZV-E10 HD AVC table region from the exact 2.03 image.
2. Identify all HD raster groups and the five (or otherwise mode-specific) HD rows by dimensions and resolver match fields, rather than assuming the donor's row numbers.
3. Locate the matching ZV-E10 HD create-channel records and verify their relationship to the same request object.
4. Trace the HD request producer and selected CODEC V profile writer, including the source-side YC format and buffer geometry.
5. Only after these static gates pass, build an offline target-image emulator test. Hardware testing remains a later, separately approved step.

No target HD address, target profile bytes, or physical success claim is introduced by this donor comparison. No camera test is requested and no camera-side changes are authorized.

References: [A6400 Cine422 source](https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/cine422/cine422.c), [E0837 retail A6400 offline validation](https://github.com/AlphaPrism-dev/prism-research/blob/main/docs/evidence/0837-cine422-port-a6400-8257.md), and [Cine422 README / ILCE-7M3 caveats](https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/cine422/README.md).


## 17. HD donor mode-selection fingerprint

The A6400 Bitrate Boost reference and its Sony-lookup Unicorn tests add a useful way to identify the ordinary 1080p rows without relying only on their table order.

For the A6400 retail image, the five 1920×1080 AVC records at indices 10–14 are selected by the real Sony lookup using quality enum 13 and the five frame-rate enum values corresponding to 59.94, 50, 29.97, 25, and 23.98 fps. The lookup test calls Sony's own row resolver and verifies that each request resolves to its expected row. The reference README labels these as the HD 50M rows; it separately excludes 1080p 100/120p and S&Q rows from the bitrate changes.

This gives the ZV-E10 static extraction a stronger search recipe:

- Search the target AVC records for 1920×1080 dimensions (height<<16 | width = 0x04380780), but do not assume all matching records are ordinary XAVC S HD.
- Group candidates by stream type, progressive flag, frame-rate enum, quality enum, and mode identifier.
- Reconstruct the resolver's request object and determine which HD candidates are selected for each standard frame-rate request.
- Then match those exact requests to create-channel rows and verify the corresponding profile writer / source format.

The A6400 lookup behavior is a donor-side test result only. ZV-E10 resolver field offsets already identified in Sections 6–8 provide a starting point, but the target's request producer and mode enums must still be traced independently. No ZV-E10 frame-rate enum or row index is inferred from the A6400.

Reference: [A6400 Bitrate Boost README](https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/bitrate_boost/README.md) and [Sony lookup / record-start Unicorn tests](https://github.com/AlphaPrism-dev/prism-research/blob/main/tests/test_bitrate_boost_mod.py).


## 18. Exact ZV-E10 2.03 ordinary 1080p AVC and create-channel rows recovered

The original updater upload was unpacked offline and its embedded `av-cam.bin` was verified against the already-pinned target identity:

- `av-cam.bin` size: 17,289,388 bytes.
- SHA-256: `bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa` (exact match).
- The five HD rows and their channel records below were extracted from that exact image, not transferred from A6400 addresses or bytes.

### 18.1 AVC HD candidate rows

The candidate ordinary 1920×1080 progressive group is AVC table indices 10–14. Its exact PA row starts (stride `0x64`) are:

| AVC index | PA row start | +0x0C key | +0x14 key | Stock six-byte profile |
|---:|---:|---:|---:|---|
| 10 | `0x03E8AA08` | `0` | `13` | `64 2A 01 00 05 07` |
| 11 | `0x03E8AA6C` | `1` | `13` | `64 2A 01 00 05 07` |
| 12 | `0x03E8AAD0` | `2` | `13` | `64 29 01 00 05 07` |
| 13 | `0x03E8AB34` | `3` | `13` | `64 29 01 00 05 07` |
| 14 | `0x03E8AB98` | `5` | `13` | `64 29 01 00 05 07` |

For all five records, the static fields are type `4`, raster 1920×1080, row `+0x08 = 0xFFFFFFFF`, and row `+0x10 = 0`. Rows 10–11 use the stock High profile level byte `0x2A`; rows 12–14 use `0x29`. The frame/mode keys are preserved exactly as stored; this audit does not assume their numeric values mean a particular FPS on the ZV-E10 without tracing the request producer.

SHA-256 pins:
- Full five-row AVC span (500 bytes): `a3124aa152775c141e7920394c556f63151c7e2feb577682d3ce417711989ed1`.
- Concatenated five six-byte profile fields (30 bytes): `23b7a6a4ff0d36ed507a5475cc1f28a9b8dce1ff8cde2ef8ed1cc682d14c22a7`.

### 18.2 Matching create-channel rows

The exact corresponding create-channel records are also indices 10–14, beginning at PA `0x03E8F134` (stride `0x28`). Each has stock format bytes at `+0x1C`:

```
00 01 01 03 05 07
```

For every one of the five indices, all seven audited identity fields match between the AVC and create-channel records:

- create `+0x00` ↔ AVC `+0x00` (type);
- create `+0x04` ↔ AVC `+0x08`;
- create `+0x08` ↔ AVC `+0x0C` (frame/mode key);
- create `+0x10` ↔ AVC `+0x14`;
- create `+0x14` ↔ AVC `+0x18`;
- create `+0x18` ↔ AVC `+0x04` (width);
- create `+0x1A` ↔ AVC `+0x06` (height).

SHA-256 pins:
- Full five-record create-channel span (200 bytes): `bee610ebc9c56658e7c46da08e5b31b0c8c9563444a41b9c5142d737aac894be`.
- Concatenated five six-byte create-channel format fields (30 bytes): `97bf25d4be8a77f7d48537484faf23d88833927e4e2d0305373c38ad4808fafc`.

These are target-side static facts. They close the earlier blocker that the ZV-E10 HD rows and their same-index channel counterparts were unknown. They do **not** yet prove which of these records is selected by each user-facing recording mode, nor that a profile edit will be accepted by the actual pixel-input path.

## 19. Exact 2.03 user-space recorder library exposes color-format and bit-depth controls

The same updater contains the ZV-E10 2.03 root filesystem. Read-only extraction of `/lib/libObj.so` from partition `nflasha15` produced:

- Root partition size: 249,105,408 bytes; SHA-256 `91d97073a43a17122dc81bb5796353a0a69ba1bb594d089e0415c79a1ca92022`.
- `/lib/libObj.so` size: 21,305,528 bytes; SHA-256 `cfdc59b94fa56116e9d99154ca03a2c1aaf6039dd272679b78b0b76e21c722ac`.
- ELF identity: 32-bit little-endian ARM EABI5 shared object.

The library contains a `MOVREC SetRecFormat` diagnostic command interface with explicit arguments:

- `-CO ColorFormat(420/422/INVALID)` (string at ELF VA/file offset `0x0107CE44`);
- `-VI VideoBitDepth(8bit/10bit/INVALID)` (string at `0x0107CE83`).

It also contains these related internal labels:

- `MOVIE_COLOR_FORMAT_YCbCr420` at `0x01075C61`;
- `MOVIE_COLOR_FORMAT_YCbCr422` at `0x01075C7D`;
- `VIDEO_BIT_DEPTH_8BIT` at `0x01075CB4`;
- `VIDEO_BIT_DEPTH_10BIT` at `0x01075CC9`.

Recorder diagnostics name the parameters `PARAMID_REC_FORMAT_MOVIE_COLOR_FORMAT` (log string at `0x0107B325)) and `PARAMID_REC_FORMAT_VIDEO_BIT_DEPTH` (at `0x0107B3DE`), including separate null/error diagnostics for XAVC S and other recording formats.

**Interpretation boundary:** this is exact-target evidence that the 2.03 user-space recorder has color-format and bit-depth configuration concepts and exposes a diagnostic/test command that names 4:2:2 and 8/10-bit options. It is not yet proof that the ordinary camera menu exposes those choices, that the command is available in the normal runtime, that either selector reaches the RTOS YC producer, or that the encoder receives 4:2:2/10-bit samples. No command was executed on a camera and no setting was changed.

### 19.1 Next static bridge

Use this exact-hash-qualified `libObj.so` to trace `SetRecFormat` and the two `PARAMID_REC_FORMAT_*` parameters into the MPR/IPC message path. Then compare the values sent to the RTOS movie recorder with the existing exact-image readers for `open_param +0x50/+0x54/+0x58`, the IMOLA chroma/bit-depth consumers, and the CODEC V registers `0x657` and `0x659`. The immediate 8-bit 4:2:2 milestone remains first; do not infer support from the option strings alone.

No camera test or camera-side write is requested by this static finding.


### 19.2 SetRecFormat parser and mode-specific dispatch traced

The exact-hash-qualified `libObj.so` disassembly resolves the command path beyond the option strings:

- Command descriptor at ELF VA `0x013C5580` (file offset `0x013BD580`), 12 bytes, contains name pointer `0x0107CF2A` (`SetRecFormat`), handler Thumb pointer `0x00975DFD`, and help pointer `0x0107CF37`.
- The handler entry is VA/file offset `0x00975DFC`. Its usage text describes the monitor command as `MOVREC SetRecFormat` and lists record modes `MOVIE/HSMOVIE/GOLFSHOT/MVC/TWIN/SHSMOVIE/R5`.
- The parser recognises `-CO` tokens `420`, `422`, `INVALID`, and `-VI` tokens `8bit`, `10bit`, `INVALID`.
- The parser constructs a parameter-list entry using key `0x2006` for the `-CO` option and key `0x2007` for `-VI`.
- After building the parameter-list objects, it selects a record-mode-specific handler object from a table and calls that object's virtual method at vtable offset `+0x14`, passing two parameter-list structures.

This ties the visible color-format and bit-depth option names to concrete parameter IDs and to a per-record-mode dispatch path inside the exact 2.03 recorder library. The code path is a monitor/control command registration; this is **not evidence** that ordinary camera menus expose these options. It is also not evidence that the handler ultimately programs the RTOS YC producer or CODEC V input.

The parser's internal comparison/conversion helper has not yet been decoded well enough to safely assign the numeric enum values for 420 versus 422. The textual accepted tokens and parameter IDs are established; numeric mappings remain open.

### 19.3 Recorder-side property cache identified

A separate recorder status/configuration routine reads the same parameter IDs and stores them in per-mode recorder state:

- The lookup for key `0x2006` is at VA/file offset `0x00970B48`; the resulting value is stored through helper `0x009625B2` at per-mode object offset `+0x26C`.
- The lookup for key `0x2007` is at VA/file offset `0x00970C08`; the resulting value is stored through helper `0x009625C4` at per-mode object offset `+0x270`.
- Both helpers calculate the per-mode object as `base + mode_index × 0x19C`. Matching getters at `0x0095DA7A` and `0x0095DA8C` read back offsets `+0x26C` and `+0x270` respectively.

This confirms that the two parameter IDs have persistent recorder-side state slots in this component. It does not close the downstream bridge: the exact setter/IPC path from the mode-specific virtual handler to the RTOS movie-recording process and then to `open_param` remains unresolved.

### 19.4 Reproducibility pins for the recorder-format trace

The following SHA-256 values pin the exact code/data windows in the target `libObj.so`:

| ELF VA / file offset | Length | SHA-256 |
|---|---:|---|
| `0x00975DFC` | `0x824` | `1336528ba483fee639a20992e54446267e9b7aa7b71b340ed9272923b4b79d1b` |
| `0x00970A40` | `0x304` | `783febaa119c96829f143291d85fe5a157a629ce3e910dbb57d4adbd222821a2` |
| `0x009625A0` | `0x36` | `34d6b25b465216b296a75562749e3a0c35266ade6d1632c2b3f2bc4a2d779b9d` |
| `0x0095DA68` | `0x36` | `c9c64ccfe24195cceaee7dddff4532ede6ebd0c99ce20dd0c14fd6b1f4e3cd77` |
| `0x013BD580` | `0x0C` | `06203b26bb92d868ec809b00171b0a380c2273466cb06ac746cb3e2a690e5ab4` |

All addresses refer to the first-load ELF VA/file-offset region except the command descriptor; its file offset is shown explicitly because it resides in the second load segment.

No monitor command was executed. No camera test, firmware write, setting change, or RTOS interaction was performed.


## 20. Reproducible 2.03 updater-to-av-cam extraction receipt

The newly supplied official Windows updater was unpacked offline without launching it. The extraction reproduces the previously pinned RTOS image and the exact root-filesystem library used in Section 19.

### 20.1 Container and firmware payload

| Stage | Size | SHA-256 |
|---|---:|---|
| Original `Update_ZVE10V203.exe` | 376,353,248 | `386970919b758b59de849cd954efd31de00e5f9e435056ce99a7c212a4aca584` |
| Inverted-MSCF CAB, extracted from EXE offset `0x71A24` by XOR `0xFF` | 375,877,134 | `5b73eb2e4b7c5b30efef027fad87c88aeabbf4cdffd051aaf63e5a8c3dfa4b7a` |
| `FirmwareData_ZVE10V203.dat` from CAB | 372,454,920 | `8f1cae050e96403ee035dd0b858417916c0c8c60d6eed777afbea159c71ace64` |
| Decrypted FDAT stream | 370,998,784 | `71ae3c60cc9f5c9c37aaf9e7c67d1c68ac981f5418793d73edd74f17c1de2509` |
| Firmware TAR extracted from FDAT | 370,850,816 | `ee11f57d5643e53f04326c05d9affa345233ce773751e2f6e7b661ebc8f3d03b` |

The CAB contains 45 files and 381,381,404 expanded bytes. The DAT FDAT chunk begins at offset `0xEC`, has size 372,454,672 bytes, and uses the CXD90045 decryption path. The decrypted FDAT header identifies model `0x01030010`, region 0, version 2.03; its header CRC validates. The firmware TAR is the FDAT firmware member, not an updater executable.

### 20.2 Exact RTOS and user-space image identity

The firmware TAR contains the FAT12 partition `0700_part_image/dev/nflasha3`. Its root directory contains `AV-CAM.BIN` (17,289,388 bytes). Extracted SHA-256 is:

`bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa`

This exactly matches the pinned ZV-E10 2.03 RTOS image from the earlier audit. MD5 is `cdcae9d4fdbf66a33704a4c7564e346d`.

The same TAR contains `nflasha15`, the 249,105,408-byte ext2 root partition (SHA-256 `91d97073a43a17122dc81bb5796353a0a69ba1bb594d089e0415c79a1ca92022`). Read-only extraction of `/lib/libObj.so` reproduces the Section 19 file identity: 21,305,528 bytes, SHA-256 `cfdc59b94fa56116e9d99154ca03a2c1aaf6039dd272679b78b0b76e21c722ac`.

### 20.3 HD table revalidation and validator correction

The exact-image table audit was independently rerun against the newly extracted `av-cam.bin`:

- All five AVC rows 10–14 and create-channel rows 10–14 match their pinned 500-byte / 200-byte SHA-256 spans.
- All seven cross-table identity fields match for each of the five rows.
- The five AVC profile fields and five create-channel format fields match their separate 30-byte SHA-256 pins.
- The AVC resolver, channel helper, wrapper, CODEC V dispatcher, and five writer code windows all match their pinned hashes (17/17 hash checks passed in the independent run).
- The HD selector-key values are exactly `0, 1, 2, 3, 5`; their mapping to ZV-E10 user-visible frame rates remains unproven.

The repository's read-only audit script had a variable-name defect in the HD selector assertion: it referenced undefined `frame_key` instead of the loop's `selector_key`. This was corrected in commit `efaad24be40d50d027ca6defb731789dd32bf6cc`. The correction changes only the validator, not firmware bytes or candidate patches.

No updater program was launched, no camera was connected, and no firmware, RAM, settings, or SD-card data was written. These results close the binary-availability blocker; they do not close the request-producer, mode-to-row mapping, input-pixel-format, or hardware-validation gates.


## 21. Encoder input-format dataflow: register writer to context fields

With the exact 2.03 image restored, the CODEC V writer can now be followed one step upstream into the VideoEncode_Start preparation path. This is a concrete dataflow finding, but it does not yet decode the Sony enum values.

### 21.1 Confirmed writer-side field mapping

At VA `0x6368A6DC` (file offset `0x000C46DC`), the CODEC V writer calls `0x63C61F16`, which is simply `r0 = r1 + 8`. The returned pointer is therefore the beginning of the parameter array at input-object offset +8.

The writer then submits the following values:

- Register `0x651` ← parameter word +0x00.
- Register `0x652` ← parameter word +0x04.
- Register `0x654` ← parameter word +0x08.
- Register `0x656` ← parameter word +0x0C, after a conversion helper.
- Register `0x657` ← low byte of parameter word +0x10.
- Register `0x659` ← parameter word +0x14.
- Register `0x65B` ← parameter word +0x18.
- Register `0x65D` ← parameter word +0x1C.
- Register `0x65F` ← parameter word +0x20.
- Register `0x661` ← parameter word +0x28.

The writer does not submit the word at +0x24. This preserves the earlier 11-register/10-submission discrepancy: the code window has ten explicit register submissions, not eleven.

### 21.2 VideoEncode_Start caller builds the parameter block

At VA `0x6368B914`, the VideoEncode_Start-side helper allocates a 52-byte parameter array at `sp+0x168`, wraps/copies it into the writer object, and directly calls the writer at `0x6368A6DC` from callsite `0x6368B9AE`.

The two format-relevant assignments are:

- Parameter +0x10 (the byte sent to register `0x657`) is loaded from context object `+0x6300+0xD9`.
- Parameter +0x14 (the word sent to register `0x659`) is loaded from context object `+0x6300+0xCC`.

The same caller also takes parameter +0x0C from context `+0x6300+0x9C`, +0x18 from `+0x6300+0xD0`, and +0x28 from another context object at `r8+0x30`. Thus the writer's format fields are not hardcoded at the register-write site; they are copied from a larger encoder context.

### 21.3 Producers found, but mode-specific source still unresolved

Several independent code paths write the context fields used above:

- At VA `0x6368AE88`, a preconfiguration routine reads a byte at nested descriptor `[r1+4]+0x42`, derives a 0/1 result using a threshold comparison against `0x0F`, and stores it to context `+0x6300+0xD9`. Its wrapper is `0x63C84A78`, called from `0x63CA1764`. This proves one producer of the byte later consumed by register `0x657`; it does **not** yet prove this is the same object instance/path used by the `0x6368B914` VideoEncode_Start caller.
- At VA `0x63A29A4C`, a descriptor-copy routine writes the newly allocated output object's `+0xCC` from source descriptor `+0x24`. Its caller at `0x63A28E68` stores that allocated object pointer at the caller object's `+0x25C`. The caller returns a status code, not the descriptor pointer. This is a candidate upstream descriptor object, but it is not yet proven to be the same object later read as VideoEncode context `+0x6300+0xCC`. The semantic enum/value at source descriptor +0x24 is not yet decoded.
- Other initialization/configuration paths clear or assign context +0xCC/+0xD0 and may initialize +0xD9 to zero (including code around `0x6377D6C4`, `0x6377E30A`, and `0x6377E64C`). A separate path at `0x63CC07AA` assigns +0xCC = 4 and +0xD0 = 16. These are separate producers; their mode conditions must be traced before attributing any value to a recording profile.

### 21.4 What this does and does not establish

This is the first target-side bridge from the CODEC V YUV-format and bit-depth register writes back to fields in the encoder context. It narrows the next static task to the descriptor producers and the object/path identity:

1. Prove which producer initializes the exact context consumed by the `0x6368B914` VideoEncode_Start path.
2. Trace the source descriptor feeding context +0xCC and identify the accepted bit-depth values.
3. Trace the source descriptor feeding context +0xD9 and identify what the thresholded byte means; do not label 0/1 as 4:2:0/4:2:2 until the enum or hardware behavior is established.
4. Link those descriptor values to the five ordinary HD AVC/create-channel candidates and their selected recording modes.

Pinned code windows (file offset = VA - `0x635C6000`):

| Code window | VA | Length | SHA-256 |
|---|---:|---:|---|
| CODEC V register writer | `0x6368A6DC` | `0x180` | `4ff1eff22050944fe19bfe7e58c7272231d407c58314bb3869cb9610cd22018b` |
| VideoEncode_Start caller | `0x6368B914` | `0x120` | `c3ae6f7ee826e0acbad8bec2085d12f851c83b9f544d99349a7e8ce808613947` |
| Context preconfiguration producer | `0x6368AE88` | `0x180` | `85c6c535c0692f91b2f8828464e6ab4d9afef63e1d09a932c88d49a8e63d440d` |
| Descriptor-copy producer | `0x63A29A4C` | `0x180` | `71add34f740bbcb2b6a91ea589b5e169be61debbe03c788290e82858c30f25b3` |
| Descriptor-copy caller | `0x63A28E68` | `0x80` | `bf71405f918aba9b33873c40119998c7fa2f3224d0f53a8513c2f851efbf08ba` |
| Preconfiguration wrapper | `0x63C84A78` | `0x90` | `0734f0e582d565819b334dd9de8a276de84717dec8c9206ba35a378d275ee9a3` |
| Preconfiguration wrapper caller | `0x63CA1764` | `0x2C` | `46adfbe025da52fe0fa08318f12bb4e2658fd3e6d30d187a1928e2a57731a75a` |

No profile bytes have been changed and no camera test is requested. The register names are still working labels from the prior reverse-engineering notes; the actual 4:2:2/bit-depth enum semantics remain unproven.


## 22. Bit-depth descriptor source narrowed to the 0x103 mode branch

A further call-chain step identifies the exact source address for the descriptor word copied into encoder-context +0xCC.

At VA `0x63A28E68`, the caller passes `r4+0x1F4` as its second stack argument. In the callee `0x63A29A4C`, the corresponding argument becomes `r6`; the copy at `0x63A29B66–0x63A29B6A` reads `[r6+0x24]` and stores it to `[r5+0xCC]`. Therefore, in that branch, the word ultimately consumed by CODEC V register `0x659` originates at outer object offset `+0x218`.

The caller `0x63A28E68` is reached from `0x63A27ADA` with `r1` pointing to the selector object's `+8` subobject. Its inline source descriptor is therefore at selector-object `+0x220` (the `+0x1F4` stack argument plus `+0x24`). The newly allocated output object is stored at selector-object `+0x25C`; `0x63A28E68` returns a status code rather than the object pointer. The surrounding selector function at `0x63A27A70` compares a mode key against `0x103` and `0x203`:

- For key `0x103`, it builds/uses an object at `r5+8` and calls `0x63A28E68`, which reaches the descriptor-copy path described above.
- For key `0x203`, it uses a separate object at `r5+0x168` and calls a different helper sequence; it does not call `0x63A28E68` in this branch.

This narrows the source to the `0x103` configuration path, but the meaning of mode keys `0x103` and `0x203` is not yet decoded. In particular, this does not yet identify `0x103` as 4K, HD, or a particular frame-rate mode, and it does not establish the numeric bit-depth enum stored at selector-object +0x220. Most importantly, the returned descriptor object's handoff into the VideoEncode context field +0x6300+0xCC remains unproven.

Next target: trace writes to the inline descriptor field `outer_object+0x218`, identify the mode that selects key `0x103`, then correlate its value with the matching AVC/create-channel request and the CODEC V writer path.

Additional pinned window: selector/caller function at VA `0x63A27A70`, length `0xB0`, SHA-256 `cff397ba5cbb5210c8bcef877ca08d4a8fa08588d7709e02e40bc8c1c171fe14`.


## 23. Correction: +0x2D8 is a scalar result field, not the descriptor pointer

A closer check of the caller's register flow corrects the interpretation in the previous section draft. The helper `0x63DBBEAA` does store `r1` into parent `+0x2D8`, but in the `0x103` path `r1` is the status/result returned by `0x63A28E68`, not the allocated descriptor pointer.

The allocated descriptor object is stored separately at parent `+0x25C` by `0x63A29A4C` through its output-pointer argument. The caller `0x63A28E68` returns the operation status. The selector then stores that status in parent `+0x2D8`.

Two nearby getter/serialization helpers confirm the distinction: at VAs `0x63A27836` and `0x63A2794C`, code loads parent `+0x2D8` and writes its low byte to an output structure at `+0x10`. This is consistent with a scalar result/selector field, not a heap pointer.

The valid handoff found so far is therefore:

- Descriptor source: selector-object `+0x220`.
- Allocated descriptor object's `+0xCC): copied from source descriptor `+0x24`.
- Descriptor pointer destination: selector-object `+0x25C`.
- Selector/status result destination: selector-object `+0x2D8`.

The connection from the descriptor pointer at `+0x25C` to the VideoEncode context field `+0x6300+0xCC` remains unproven. The previous claim that `+0x2D8` was the pointer handoff is withdrawn.

Pinned windows:

- Selector result store site VA `0x63A27B5C`, length `0x0C`, SHA-256 `e9b90890a7d9c663820df86c2fe7609bd7c3c85c9efab157b2f3d77d672bd734`.
- Scalar result setter VA `0x63DBBEAA`, length `0x08`, SHA-256 `38864a4cb636587faf5f95587cc564f910947c649e66cb9f62e0f1ec7008536d`.
- Getter at VA `0x63A27836` and getter at VA `0x63A2794C` both read `+0x2D8` as a scalar byte source.



## 24. Encoder-open field copy path and separate CODEC-V context setter

This pass identifies two additional producer paths, but they remain separate. Neither path currently proves that a selected Cine422 AVC profile changes the actual incoming image format.

### 24.1 Encoder-open structure copy

The routine at VA `0x63689124` copies fields from a source structure (`r1`) into an encoder-open parameter structure (`r3`). The relevant exact mappings are:

| Source offset | Destination offset | Copy width |
|---|---:|---|
| `+0x30` | `+0x50` | 32-bit |
| `+0x34` | `+0x54` | 16-bit |
| `+0x36` | `+0x56` | 16-bit |
| `+0x38` | `+0x58` | 16-bit |
| `+0x3A` | `+0x5A` | 16-bit |
| `+0x3C` | `+0x5C` | 16-bit |
| `+0x3E` | `+0x5E` | 8-bit |
| `+0x3F` | `+0x5F` | 8-bit |
| `+0x40`–`+0x54` | `+0x60`–`+0x74` | 32-bit fields |
| `+0x58` | `+0x78` | 8-bit |

The target firmware contains CODEC V / TSKVIDENC diagnostic labels `input_image_bit_depth`, `input_image_compress`, and `input_image_chroma`, previously associated with open-parameter offsets `+0x50`, `+0x54`, and `+0x58`. The copy routine confirms the source-to-destination transfer, while also showing that the `+0x54` and `+0x58` destinations are written as halfwords in this routine. Do not silently treat all three as byte fields based only on the diagnostic labels.

The caller at VA `0x63C86B0C` passes a source pointer at input-argument `+0x6C` into this copy routine and writes the result into a larger buffer at `buffer+0x8C`. Two high-level callers were found:

- VA `0x63692562`, inside the builder beginning at `0x63692368`. Its source object is the local stack block at `sp+0x28`.
- VA `0x63692B52`, inside the builder beginning at `0x63692968`. Its source object is the local stack block at `sp+0x24`.

Both builder paths explicitly zero their respective `0x318`-byte source blocks with the ARM fill routine at `0x63AE8AD0` before passing them into `0x63C86B0C`. Therefore, for these two traced call paths, source fields `+0x30`, `+0x34`, and `+0x38` are zero when copied to open-parameter destinations `+0x50`, `+0x54`, and `+0x58`. This is evidence about those two call paths only; it does not prove that every encoder-open path uses zero values or that these fields are the final source-pixel-format controls.

### 24.2 Separate CODEC-V context setter

A separate routine at VA `0x63C844E4` writes fields in the context consumed by the CODEC V writer. Its wrapper thunk at `0x63C84A26` adds `0x408` to the outer object before branching to the setter.

With context base `outer+0x408`, the setter writes:

- Context `+0x6300+0xCC`: zero by default; when input descriptor `[r1+0x04]` equals `2`, stores `[r1+0x18] + 1`.
- Context `+0x6300+0xD0`: iterates `count=[r1+0x784]` entries at `0x18)-byte strides. For each entry whose type field at `+0x04` is not `3`, it adds the word at the next-stride address `entry+0x18`. It then stores the sum minus `0x17700` (decimal 96,000).

These are the actual calculations that feed the context fields later consumed by the CODEC V writer's registers `0x659` and `0x65B`. Their semantic units and enum meanings are still unknown. The descriptor/list input has not yet been tied to the 2.03 AVC/create-channel row selection, and the setter's invocation on the exact same context instance used by the traced VideoEncode_Start path is not yet proven.

This setter is also distinct from the `+0x63D9` producer in `0x6368AE88`, which thresholds a nested descriptor byte at `+0x42) and stores a boolean. That boolean is consumed by writer register `0x657`; its 4:2:2 interpretation remains unverified.

### 24.3 Result and remaining boundary

The target binary now exposes a concrete encoder-open copy path and a concrete CODEC-V context setter, but they do not yet join into one proven source-format pipeline. The two open-parameter builder paths traced here pass zeroed source-format fields. The context setter derives its own values from a descriptor and counted list, but the descriptor's producer, meaning, and relationship to the encoder-open fields remain unresolved.

No 4:2:2 or 10-bit input enum has been established. No profile/table values should be changed on the basis of these findings.

Pinned code windows (file offset = VA - `0x635C6000`):

| Code window | VA | Length | SHA-256 |
|---|---:|---:|---|
| CODEC-V context setter | `0x63C844E4` | `0x50` | `9a465f95d262ff4a3764c571cd82bf614c2a630155d264348048a1434d75218b` |
| Setter wrapper thunk | `0x63C84A26` | `0x08` | `41b1b875424eb9b92c1326d6247baa7374a18d705f4ef7102abc5d22c4d41176` |
| Encoder-open copy routine | `0x63689124` | `0x110` | `e2c404aa081fa712c62de14b26a9114fdb8f78729c8f9b5a87f07058a075dc34` |
| Encoder-open caller | `0x63C86B0C` | `0xA0` | `d3f0655e4eba75592037fee2f2b0bd82bb3bdd3ff07f7ef4a2bedc15f9d6fd33` |
| First high-level builder / caller | `0x63692368` | `0x200` | `003515c250abc68fc4c119d9f86786390e52685ff6d636a3a3f8ce75ddec58e8` |
| Second high-level builder / caller | `0x63692968` | `0x200` | `2815abb317554344231db3164593c44a89820bcefeee99272da6a00bf637de32` |

Next target: find the descriptor/list producer that invokes the `0x63C844E4` setter, then connect that exact context instance to the input-image source fields and AVC/create-channel mode request. Until then, the codec-profile, incoming pixel format, and CODEC-V register fields must be treated as distinct layers.


## 25. CODEC-V setter invocation path narrowed to one mode-dispatch branch

A full Thumb disassembly of the exact 2.03 `av-cam.bin` found one direct call to the wrapper thunk at VA `0x63C84A26`. The call is at VA `0x63CA1B28), inside the handler beginning at `0x63CA1B16`. The wrapper adds `0x408` to its input pointer and branches to the context setter at `0x63C844E4`.

### 25.1 Exact caller register/data flow

At handler entry `0x63CA1B16`:

- `r0` is the handler's parent/configuration object.
- `r1` points to a small result structure. The handler loads the pointer stored at `[r1]` and saves it at parent `+0x41C`.
- The handler then loads the object pointer from parent `+0x0C) and passes that pointer to the wrapper at `0x63C84A26`.
- The wrapper adds `0x408`, so the context setter receives `[parent+0x0C] + 0x408), not `parent + 0x408`.
- After the setter, the handler prepares an object at parent `+0x270` and calls helper routines before returning through `0x63CA1764`.

This establishes a concrete invocation of the setter and narrows the context owner to the pointer stored at handler-parent `+0x0C). It does **not** establish that this pointer is the same outer object/context used by the already traced VideoEncode_Start writer path. In particular, do not collapse `[parent+0x0C]+0x408` and `outer+0x408` into one object without a pointer-identity proof.

### 25.2 The setter is selected by a mode-dispatch table

The direct caller of handler `0x63CA1B16` is VA `0x636B47EA), in dispatcher `0x636B4770). That dispatcher:

- Reads a type/selector value from `[r5+0x08]`.
- Rejects values above 6 for this dispatch.
- Uses a TBB table to choose a handler.
- Dispatch case 6 calls `0x63CA1B16`.

The dispatcher obtains its parent/configuration object from `[r0+0x248]) before invoking a virtual method at `0x63CA1BAA), which populates the small result structure consumed by the case-6 handler. The result structure's producer and the semantic meaning of dispatch type 6 are not yet identified. The fact that this setter is reached through one of these mode-dispatch cases is useful, but it is not yet a mapping to 4K, HD, frame rate, bit depth, or chroma.

### 25.3 Implications and next trace

The exact setter invocation path is now known:

`dispatcher 0x636B4770 (case 6)` → `handler 0x63CA1B16` → `wrapper 0x63C84A26` → `setter 0x63C844E4`.

The setter's context base is `[handler-parent+0x0C]+0x408). The next decisive task is to identify the producer of the pointer at handler-parent `+0x0C` and the virtual callback at `0x63CA1BAA), then compare that context pointer with the VideoEncode_Start context passed to the CODEC-V writer. Until that identity is established, the setter's calculated `+0xCC/+0xD0` values cannot be attributed to the Cine422 row candidates.

Pinned code windows (file offset = VA - `0x635C6000`):

| Code window | VA | Length | SHA-256 |
|---|---:|---:|---|
| Setter handler | `0x63CA1B16` | `0x48` | `9a5edb3df5bc396381d2b6fd8daba97f2261242d25b5aafe5de4046fc3154757` |
| Mode dispatcher / case-6 call site | `0x636B4794` | `0x5C` | `da1bdde48b6c1b49895ae2bcf52553462d5fb2ab25657c7c7684c97d9002197b` |
| Virtual callback wrapper | `0x63CA1BAA` | `0x30` | `ed2f6e741d2ccb6005f10452b3e41a12343c0af8c958b7185130b831413727ed` |
| Setter wrapper thunk | `0x63C84A26` | `0x08` | `41b1b875424eb9b92c1326d6247baa7374a18d705f4ef7102abc5d22c4d41176` |
| CODEC-V context setter | `0x63C844E4` | `0x50` | `9a465f95d262ff4a3764c571cd82bf614c2a630155d264348048a1434d75218b` |

This remains static reverse engineering of the stock 2.03 image. No camera-side test or firmware modification was performed.


## 26. Setter-dispatch preconditions and callback copy semantics

A focused re-read of the exact Thumb instructions around the dispatcher and callback wrapper refines Section 25. The setter call is behind several independent gates; the virtual callback wrapper also has conditional copy behavior that should not be confused with the callback's own result production.

### 26.1 Dispatcher gate before the virtual callback

At dispatcher VA `0x636B4770`:

1. It reads the dispatch object's state word at `[r0+0x24C]`. The special callback path is taken only when this value equals `7`. Other values branch to a separate path beginning at `0x636B47F0`.
2. It reads two 32-bit words from the incoming request at offsets `+0x10` and `+0x14`. Both are bitwise inverted and ORed. If both original words are `0xFFFFFFFF`, the dispatcher takes an early helper/error path and returns without entering the callback/selector dispatch. If either word differs from `0xFFFFFFFF`, it continues.
3. It loads the callback/configuration object pointer from `[dispatch-object+0x248]`, passes the request subobject at `request+0x08), and supplies a stack result buffer at `sp+0x18) to the virtual callback wrapper at `0x63CA1BAA`.
4. After that callback returns, it reads the selector again from `[request+0x08]`, rejects values above `6`, and dispatches through the TBB table. The table's case 6 reaches handler `0x63CA1B16`.

This establishes that the setter path is reached only under a state-7 dispatcher condition, a non-sentinel request pair, and a post-callback selector value of 6. It does not decode what state 7 or selector 6 mean in camera/UI terms.

### 26.2 What the virtual callback wrapper actually does

The wrapper at `0x63CA1BAA` is a small virtual-method trampoline:

- It loads the callback object's vtable pointer and invokes the method at vtable byte offset `+0x18`.
- It retains the request-subobject pointer and, after the virtual method returns, checks the first word at that request subobject.
- Only if that word equals `1` does the wrapper copy three words from the supplied stack result buffer into the callback object's inline storage at `object+0x08`.
- It then returns to the dispatcher.

Therefore, the wrapper itself does not construct the three-word result. That work, if any, belongs to the dynamically selected vtable method at slot `+0x18`. The earlier Section 25 wording that the virtual callback “populates” the result should be read as the overall virtual-callback sequence; the exact division is now clarified here. The concrete vtable target and the producer of the stack result values remain unidentified.

### 26.3 Setter handler's final guard

At handler VA `0x63CA1B16`, the first instruction dereferences the pointer stored at `[r1]`. If that pointer is null, the handler returns immediately and does not call the setter. If non-null, it:

- stores that pointer at handler-parent `+0x41C`;
- loads the setter owner pointer from handler-parent `+0x0C`;
- calls wrapper `0x63C84A26`, which adds `0x408) before entering setter `0x63C844E4`.

The complete static precondition chain is consequently:

`dispatch-object+0x24C == 7` → request words at `+0x10/+0x14) are not both `0xFFFFFFFF` → virtual callback runs → post-callback selector is `6` → callback result pointer at `[r1]` is non-null → setter receives `[handler-parent+0x0C]+0x408`.

The request subobject and handler's small result structure are related through the callback, but their field meanings and the identity of the dynamic callback target are not yet known. In particular, selector 6 must not be labeled as 4K, HD, 24p, 60p, 4:2:2, or 10-bit without finding its producer or obtaining a read-only runtime observation.

### 26.4 Updated next trace

The most useful next static target is now the callback object's vtable slot `+0x18` and the producer of the callback object's `+0x248) parent pointer. That should reveal who supplies the three-word result and how the request selector can become 6. In parallel, trace the handler-parent `+0x0C` owner back to its construction site; this remains the only proven input to the setter wrapper.

No firmware bytes or camera state were changed. This is an exact-image static control-flow refinement only.


## 27. State-7 gate is a shared callback-success state, not a camera mode identifier

The dispatcher gate at `[object+0x24C] == 7` can be interpreted more carefully after examining neighboring routines that write this field. Multiple sibling handlers in the same `0x636B2xxx–0x636B3xxx` code region assign the value 7 after a callback reports a nonzero status byte; when the callback reports zero, they call a fallback/helper and store a different state value.

Observed examples:

- In the routine around `0x636B261A–0x636B2694`, the code calls virtual wrapper `0x63CA1B96` with the object at `[r4+0x248]`. It tests the returned structure's first byte. A zero result calls helper `0x63CA1848` and selects state 6; a nonzero result selects state 7. The selected value is stored at `[r4+0x24C]`.
- In the routine around `0x636B27A0–0x636B2814`, the same pattern uses wrapper `0x63CA1BA0`; zero selects state 6 through helper `0x63CA186C`, while nonzero selects state 7.
- In the routine around `0x636B3318–0x636B3352`, wrapper `0x63CA1B68) is called with the object at `[r4+0x248]`. The first byte of its result selects either helper `0x636B3158` plus state 6, or state 7.
- In the routine around `0x636B3444–0x636B3476`, wrapper `0x63CA1E2C` is used; a zero first-byte result selects state 4, while a nonzero result selects state 7.

These are distinct callback methods and distinct request/result structures, but they share the same object fields `+0x248` (callback/configuration object) and `+0x24C` (result/state). This strongly supports treating 7 as a generic “callback accepted / success-like” state in this subsystem, not as a recording resolution, frame rate, chroma format, or bit-depth value.

Consequently, Section 26's `state == 7` precondition should be read as an operation-state gate. The remaining mode discriminator is the post-callback selector at request-subobject `+0x08), which becomes 6 for the setter handler. Its producer and meaning remain unknown.

Pinned producer windows (file offset = VA - `0x635C6000`):

| Callback/state producer window | VA | Length | SHA-256 |
|---|---:|---:|---|
| First sibling state producer | `0x636B25F0` | `0xB0` | `a6080220014fe72662fadbfd14b117e93dea7549dfcccf675c61b803f067790c` |
| Second sibling state producer | `0x636B27A0` | `0x80` | `2f9820b16678004a197a0f9312e1a301d494c4966c5e9f7a38033d2cab7c4980` |
| Third sibling state producer | `0x636B32F0` | `0x66` | `cca9a4a51efdae1a799b9126fd283eea16a49763c75b99521d32b9807a6fb79d` |
| Fourth sibling state producer | `0x636B3444` | `0x30` | `370c715b114b8ee513aa9f5c05609d7fab44e6cc46fd10daa01a63ea4380f301` |

This narrows the next trace: identify the dynamic vtable implementation behind callback slot `+0x18` and the producer of request selector 6. It is not sufficient to continue interpreting the state-7 value itself as a format or mode. No camera-side testing is needed for this static step.


## 28. Timing-list member and CODEC-V context identity linked

A second pass over the exact 2.03 class vtable resolves the earlier uncertainty about the two `+0x270` addresses. The method at `0x636B3DAC` was previously described as if its `this` pointer were the nested callback object at dispatcher-parent `+0x248`. That was an incorrect object attribution. The method is an entry in the `sfmc_enc_timing` vtable, whose RTTI name is `N8sfmc_enc15sfmc_enc_timingE`; the same vtable also contains the type-6 dispatcher and lifecycle methods used below.

### 28.1 The vector is a member of the sfmc_enc_timing object

The vtable address point is `0x64576138` (type-info at `0x64576134`). Relevant slots are:

| Vtable offset | Target | Observed role |
|---:|---:|---|
| `+0x08` | `0x636B3DAC` | Builds/appends timing entries |
| `+0x28` | `0x636B43F4` | Initializes the vector at `this+0x270` |
| `+0x38` | `0x636B4464` | Lifecycle/encode-start path |
| `+0x40` | `0x636B476C` | Dispatcher containing type-6 case |

The initializer at `0x636B43F4` receives the class object in r0, forms `this+0x270`, and passes that address to vector initializer `0x63C6188A`.

The builder at `0x636B3DAC` also receives the class object in r0. It uses `this+0x270` as the destination vector. When the descriptor pointer from input-record `+0x04` has byte `+0x42 == 0x0F`, it creates a 36-byte record and appends it through `0x63C95074`. The stored record contains the original input-record words at offsets `+0x00` through `+0x1C), followed by the additional argument at entry `+0x20). In particular, the descriptor pointer is preserved at entry `+0x04`.

The type-6 dispatcher at `0x636B476C` receives the same class-object layout and iterates `this+0x270`. Its handler `0x63CA1B16` uses the vector iterator helpers and passes each entry to `0x63CA1764`; that path calls `0x63C84A78`, which invokes `0x6368AE88` with the entry pointer. The latter follows entry `+0x04` to the descriptor and sets context byte `+0x63D9` to 1 exactly when descriptor byte `+0x42` equals `0x0F`.

Consequently, for records appended by this builder, the later `+0x63D9` write is deterministically 1: the builder filters on the same descriptor-byte equality before insertion. This still does not reveal the semantic name of descriptor byte `+0x42` or CODEC-V register `0x657`. The nested callback object at parent `+0x248` remains a different object and is not the vector.

### 28.2 Setter and VideoEncode_Start use the same owner field

The important pointer identity is now supported by two methods in the same `sfmc_enc_timing` class:

1. The lifecycle method at `0x636B4464` calls helper `0x636B22F8` with the original `this` pointer. That helper loads `[this+0x0C]` and passes it to VideoEncode_Start wrapper `0x63C848A0`. The wrapper adds `0x408` and branches to `0x6368B914`, whose writer setup later calls CODEC-V writer `0x6368A6DC`.
2. The type-6 dispatcher at `0x636B476C` calls handler `0x63CA1B16` with the same class-object `this`. The handler loads the same `[this+0x0C]` field and passes it to setter wrapper `0x63C84A26`. That wrapper also adds `0x408` before entering setter `0x63C844E4`.

For a given `sfmc_enc_timing` instance, both paths therefore address the same context base: `[this+0x0C] + 0x408`. This resolves the previous concern that the setter's context might be unrelated to the VideoEncode_Start context.

The writer's existing dataflow then gives the following connection:

| Shared context field | VideoEncode writer parameter | CODEC-V register |
|---|---:|---:|
| `+0xD9` (byte) | params[4] | `0x657` (low byte) |
| `+0xCC` (word) | params[5] | `0x659` |
| `+0xD0` (word) | params[6] | `0x65B` |

The type-6 setter computes `+0xCC` from its descriptor input and `+0xD0` from its descriptor/list aggregation; the per-entry path sets `+0xD9` as described above. Thus the setter/list path is now connected to actual CODEC-V writes, not merely a nearby configuration structure.

### 28.3 What this establishes, and what remains unknown

Established statically on the exact stock ZV-E10 2.03 image:

- the timing-entry vector is at `sfmc_enc_timing.this+0x270`;
- the type-6 handler iterates that member vector;
- the descriptor pointer is retained at entry `+0x04`;
- the per-entry descriptor equality controls the byte written at context `+0x63D9`;
- the setter and VideoEncode_Start use the same `[this+0x0C]+0x408` context for a given `sfmc_enc_timing` object;
- the affected context fields feed CODEC-V registers `0x657`, `0x659`, and `0x65B`.

Still unresolved:

- semantic meaning and units of descriptor byte `+0x42), descriptor word fields feeding `+0x63CC` and the list values feeding `+0x63D0`;
- how these values map to the encoder-open fields `input_image_bit_depth`, `input_image_compress`, and `input_image_chroma`;
- actual source pixel packing/chroma layout and whether the source is 8-bit or 10-bit;
- which user-visible recording modes select the request selector value 6 and this timing-list path;
- physical camera success.

This closes a major static pointer/dataflow gap, but it does not yet justify a Cine422 patch. No camera, firmware, SD card, RAM, or runtime state was modified.

Pinned code windows (file offset = VA - `0x635C6000`):

| Code/data window | VA | Length | SHA-256 |
|---|---:|---:|---|
| `sfmc_enc_timing` vtable | `0x64576134` | `0x4C` | `bd8e5e86d544a41aa07b279df925902f29ba18a02a7319265cbe5824004e281b` |
| Timing vector builder | `0x636B3DAC` | `0x4C8` | `de2570535dd240e656dc0d15e66edd5956dbe0e23227c8178541c7bcb482afe0` |
| Timing vector initializer | `0x636B43F4` | `0x70` | `fbb64b2b5cb6f2c050e7b321678e46a9351fc01e7eb0c15a53097144feb36fed` |
| Lifecycle/encode-start method | `0x636B4464` | `0x2C0` | `6c00b5ab40df20e395f9626c5cc6bfedcef4dcb7380732c3f39d8f48fb91094e` |
| Type-6 dispatcher | `0x636B476C` | `0xC4` | `515ba55bce8a19ac25f797b75f74b291d976a589c66d4c4ca4b21348f56e11da` |
| VideoEncode_Start wrapper | `0x63C848A0` | `0x2A` | `185949e6f0dabc39029237b9f204ce990c07da201ff82f29c60ffe9f5219eaee` |
| Setter wrapper | `0x63C84A26` | `0x08` | `41b1b875424eb9b92c1326d6247baa7374a18d705f4ef7102abc5d22c4d41176` |
| Setter handler | `0x63CA1B16` | `0x42` | `9faa5fb7d2d91e3ab3ebb4172d6925d38b1292073ad836974c52cd5655a28892` |
| CODEC-V writer caller | `0x6368B914` | `0xA8` | `22892302bf49d373fed91b31559600329113f3447ee951ac169bff451da9bd4e` |
| CODEC-V writer | `0x6368A6DC` | `0x110` | `51c0b510ec798b16e8be6946082fe448325259390c9e4ad7812f01e52579054f` |


## 28. Raw TBB byte order correction — setter handler is selector 5

This section supersedes the selector-number statements in Sections 25 and 26 and the intermediate correction that called it selector 4. Recalculation from the exact raw bytes shows that the handler at VA `0x63CA1B16` is reached by selector **5**.

The TBB instruction is at VA `0x636B47A8`. Its table begins at `0x636B47AC` (the instruction's aligned PC base) and the eight bytes are:

```
04 09 0E 13 18 1D 0E 00
```

The selector's branch destination is `table_base + 2 × table[selector]`. For the accepted selector values 0–6, the destinations and first calls are:

| Selector | TBB byte | Destination | First call / path |
|---:|---:|---:|---|
| 0 | `0x04` | `0x636B47B4` | `0x63CA1AFA` |
| 1 | `0x09` | `0x636B47BE` | `0x636B3158` |
| 2 | `0x0E` | `0x636B47C8` | `0x636B3518` |
| 3 | `0x13` | `0x636B47D2` | `0x63CA1848` |
| 4 | `0x18` | `0x636B47DC` | `0x63CA186C` |
| 5 | `0x1D` | `0x636B47E6` | **`0x63CA1B16`** |
| 6 | `0x0E` | `0x636B47C8` | `0x636B3518` |

Therefore selector 4 calls `0x63CA186C`, selector 6 shares selector 2's branch, and only selector 5 calls the setter handler `0x63CA1B16`. The handler's null-result guard, parent `+0x0C` owner load, wrapper `0x63C84A26`, and final setter `0x63C844E4` findings remain valid; only the selector label is corrected.

Raw table location: VA `0x636B47AC`, file offset `0x000EE7AC`, 8-byte SHA-256 `d93b7645bf42f65e11c8bc8d9cd2cd20b32474862b8fd10fb3f26045df1a0560`.

Corrected dispatcher window: VA `0x636B476C`, length `0xC4`, SHA-256 `515ba55bce8a19ac25f797b75f74b291d976a589c66d4c4ca4b21348f56e11da`.

## 29. Virtual callback target candidate and descriptor-driven nested-object selection

The callback trampoline at VA `0x63CA1BAA` loads the callback object's vtable pointer from `[object]`, reads the function pointer at vtable offset `+0x18`, and invokes it with `blx`. A matching function-pointer word exists at VA `0x64576140): its value is `0x636B3DAD`, the Thumb entry for function `0x636B3DAC`. This word is exactly at offset `+0x18` from the candidate table base `0x64576128`. The vtable-to-runtime-object pointer identity is not yet independently observed, so `0x636B3DAC` is recorded as a strong static target candidate, not as a fully proven runtime target.

The candidate callback body is consistent with the trampoline's three inputs:

- `r0`: callback object / `this`;
- `r1`: request subobject (the original dispatch request plus `0x08`);
- `r2`: caller-provided result buffer.

It loads the descriptor pointer from `[r1+0x04]` (original request offset `+0x0C`) and copies `0x5C` bytes beginning at descriptor `+0x04` into the callback object at `+0x318`. It then derives three table coordinates and calls the nested-object selector at `0x63CA187E`. That helper clears a `0x7E0)-byte, 504-entry local pointer table, installs pointers to subobjects of `this`, and selects one pointer using:

```
index = 63 × r6 + 7 × r7 + r8
```

The selected pointer is stored at callback-object `+0x248`. The populated table contains pointers to multiple embedded subobjects (for example offsets `+0x14`, `+0x44`, `+0x5C`, `+0x8C`, `+0xBC`, `+0xF4`, `+0x110`, `+0x128`, `+0x140`, `+0x158`, `+0x1E8`, `+0x200`, `+0x218), while unassigned cells remain null from the initial clear.

The coordinates are derived from concrete descriptor/request fields, but their camera-menu meanings are not yet known:

- `r6) is normalized using descriptor offsets `+0x34`, `+0x48`, `+0x5C`, `+0x52), and in one branch `+0x4E`; special conditions also involve descriptor `+0x47/+0x42` and request-subobject `+0x14`.
- `r7) is normalized primarily from request-subobject `+0x14` (original request `+0x1C)); several literal input values map to coordinate values 0–5, while other values use a helper result.
- `r8) is selected from descriptor `+0x48/+0x49) and, in some cases, compared against the descriptor halfword at `+0x4E`.

Do not identify these coordinates as resolution, frame rate, bit depth, or chroma until their descriptor producer is traced.

### 29.1 Relation to the existing input-format producer

The callback body branches on descriptor byte `+0x42`. When it is not `0x0F`, it calls `0x63CA1764` with `(this, request, result_buffer)`. That helper loads the owner pointer from callback-object `+0x0C` and calls `0x63C84A78`. The wrapper at `0x63C84A78):

1. stores the request byte at `request+0x14` into owner offset `+0x67F8`;
2. calls `0x6368E848` to prepare its configuration structure;
3. calls `0x6368AE88` with owner context `[callback-object+0x0C] + 0x408` and the request descriptor.

This is a concrete route from the callback's request descriptor to the previously identified `0x6368AE88` producer of the CODEC-V context byte at `+0x63D9). It narrows the producer path, but it still does not prove that `[callback-object+0x0C]+0x408` is the same context instance consumed by the separate VideoEncode_Start writer, nor does it assign 4:2:0/4:2:2 semantics to the thresholded byte.

When descriptor byte `+0x42` equals `0x0F`, this callback takes a separate path through `0x63C94FA2`, `0x63C95074), and `0x63CA1844`; this branch should not be conflated with the `0x63CA1764 → 0x63C84A78 → 0x6368AE88` path.

Pinned exact-image windows (file offset = VA - `0x635C6000`):

| Window | VA | Length | SHA-256 |
|---|---:|---:|---|
| Candidate virtual callback body | `0x636B3DAC` | `0x92` | `e9a16bd5ffb0cb74ac24013f4454d4584eefebbc05daa27542dec4b8ca754a33` |
| Nested-object selector | `0x63CA187E` | `0x232` | `e68eef3c0205142e7ffd706423a5d2ebbe226a5c6fdc868f8871cc59bbb06493` |
| Callback-to-preconfiguration helper | `0x63CA1764` | `0x2A` | `20525e33ffb501a947f951c35ec3a804e7a015fa823d13afdb1c0840b860bf68` |
| Preconfiguration wrapper | `0x63C84A78` | `0x52` | `4297bcf3b1d29b6242a85777cdd0e2c2d99a45973b1f873207ef614b3ae81163` |
| Candidate vtable slot word | `0x64576140` | `0x04` | `5c9616516307f9341ccb10016a18daae27a192affb19d3761ff68e456cd525b4` |
| Callback trampoline | `0x63CA1BAA` | `0x30` | `ed2f6e741d2ccb6005f10452b3e41a12343c0af8c958b7185130b831413727ed` |

The next target is to prove the runtime vptr/object identity and trace the producer that creates the request descriptor and its selector byte. The existing setter context `+0xCC/+0xD0` and the callback producer `+0xD9` must remain separate until the pointer relationship is established. No camera testing or firmware modification is justified by this static progress alone.


## 30. Correction: the +0x18 virtual callback target is 0x636B3C7C, not 0x636B3DAC

This section supersedes the vtable-target interpretation in Section 29. The prior analysis used the address of a function-pointer word as though it were the vtable address point. Under the Itanium C++ ABI layout, the vtable address point follows the two-word preamble (offset-to-top and RTTI pointer). Reconstructing that preamble and the full table gives the correct slot mapping.

### 30.1 RTTI and vtable address point

At VA `0x64576130`, the vtable preamble contains:

- offset-to-top = zero;
- RTTI pointer = `0x645ADEE0`.

The RTTI object identifies the class name through the string at VA `0x63F39899):

```
N8sfmc_enc15sfmc_enc_timingE
```

That is the mangled name for `sfmc_enc::sfmc_enc_timing`. The Itanium ABI vtable address point is therefore VA `0x64576138`, immediately after the two preamble words.

The function-pointer entries from that address point are:

| Vtable byte offset | Stored Thumb pointer | Function entry |
|---:|---:|---:|
| `+0x00` | `0x6364F429` | `0x6364F428` |
| `+0x04` | `0x63C61879` | `0x63C61878` |
| `+0x08` | `0x636B3DAD` | `0x636B3DAC` |
| `+0x0C` | `0x636B2299` | `0x636B2298` |
| `+0x10` | `0x636B2239` | `0x636B2238` |
| `+0x14` | `0x636B4275` | `0x636B4274` |
| `+0x18` | `0x636B3C7D` | **`0x636B3C7C`** |
| `+0x40` | `0x636B476D` | `0x636B476C` |

The +0x40 entry points to the dispatcher whose body contains the callback invocation at `0x63CA1BAA`. This is strong class-table corroboration for the vtable reconstruction. The vtable window at `0x64576138`, length `0x44`, has SHA-256 `bb1162af31eb38cc6e7d7d0c50efcb327eef791fd58bd97f3535dea4475fe03a`.

### 30.2 What the dispatcher trampoline actually calls

The wrapper at `0x63CA1BAA` loads the vptr from its callback-object argument, loads the function pointer at vtable offset `+0x18`, and invokes that function through `blx`. For an object using the `sfmc_enc::sfmc_enc_timing` vtable above, that target is `0x636B3C7C`.

The earlier Section 29 claim that this +0x18 call reached `0x636B3DAC` is withdrawn. `0x636B3DAC` is the +0x08 method in this same vtable, not the +0x18 method. The method at +0x08 is independently invoked by wrapper `0x63CA1B68`; its descriptor processing, nested-object selection through `0x63CA187E`, and route through `0x63CA1764 → 0x63C84A78 → 0x6368AE88` remain valid findings for that separate +0x08 callback path only. They must not be attributed to the direct +0x18 call at `0x63CA1BAA`.

One pointer-identity boundary remains: the dispatcher object's vtable entry for the dispatcher method is identified, while the exact vptr value of the nested callback object loaded from `[dispatcher-this+0x248]` has not been observed at runtime. Thus `0x636B3C7C` is the target for the matching `sfmc_enc::sfmc_enc_timing` vtable, and is the static callback target indicated by the class's own table; the nested object's runtime vptr should still be marked as not directly observed.

### 30.3 Actual +0x18 callback behavior

The function at VA `0x636B3C7C` (length `0x118`) receives:

- `r0`: callback object (`this`);
- `r1`: request subobject;
- `r2`: caller-provided result buffer.

Its observed control flow is materially different from the +0x08 method:

1. It reads callback-object state at `+0x24C). States 8 and 9 take a dedicated branch.
2. Outside that branch, it checks callback-object byte `+0x36A`. When this equals 1 and the state is 7, it calls helper `0x636B3A10` with arguments `(this, 1, 0)`.
3. Otherwise it reads callback-object byte `+0x35A`. A value other than `0x0F` enters a validation branch that checks a byte in the request descriptor (request-subobject `+0x07)) against 1 and chooses helper/error paths accordingly.
4. When `+0x35A == 0x0F`, it invokes helper `0x63C86358` using the object at `this+0x10`, then branches based on that helper's result.

For state 8 or 9, the callback first calls wrapper `0x63C848CA` with `([this+0x0C], request, result)`, then tail-calls `0x63C88CC4` with `([this+0x08], request, result)`.

The first wrapper adds 8 to its first pointer, calls `0x63C84B16` (a `bx lr` no-op), adds `0x408), and branches to `0x63C84492` (also a `bx lr` no-op). On the observed instructions this is not an active format-field setter.

The second wrapper proceeds through global-owner lookup and helpers `0x63C88B44`, `0x63C8D848`, `0x63C8B6DC`, and `0x6369A908`. The result is converted to a boolean-like return. Its precise semantic meaning is not yet established. In particular, this +0x18 method does not directly establish the earlier `+0xD9) input-format byte or the `+0xCC/+0xD0` CODEC-V context values.

Pinned windows (file offset = VA - `0x635C6000`):

| Window | VA | Length | SHA-256 |
|---|---:|---:|---|
| RTTI class-name string | `0x63F39899` | `0x1D` | `8e69e6d5534576501a14794174bddeb443bc6f4f1fe2639cadcff38b24a55fa4` |
| Vtable preamble offset-to-top | `0x64576130` | `0x04` | `df3f619804a92fdb4057192dc43dd748ea778adc52bc498ce80524c014b81119` |
| Vtable RTTI pointer | `0x64576134` | `0x04` | `2081543cb85c5b2c025dc300de0318e26882fe1976ade1d3142f93463d1e090a` |
| Vtable address point | `0x64576138` | `0x44` | `bb1162af31eb38cc6e7d7d0c50efcb327eef791fd58bd97f3535dea4475fe03a` |
| +0x18 callback slot word | `0x64576150` | `0x04` | `3aeb94f7499d9cd3a6da2d5fae305196cac0ebe1349033ccd907250bc38505a0` |
| +0x40 dispatcher slot word | `0x64576178` | `0x04` | `dc5add8232346dedda57b7d02d7065526bc4be6892043663e35922c6e4dee062` |
| +0x18 callback implementation | `0x636B3C7C` | `0x118` | `b1af3d62b2a9fef8044e57c7499d12221bec99ace87c905daea983d8751bf56b` |
| +0x08 callback implementation | `0x636B3DAC` | `0x92` | `e9a16bd5ffb0cb74ac24013f4454d4584eefebbc05daa27542dec4b8ca754a33` |

The next blocker is no longer the +0x18 vtable slot arithmetic. It is tracing the dynamic object's vptr/owner construction and the producer of the original dispatch request's selector byte (the value 5 on the setter-handler path), then mapping the request descriptor fields to actual camera operation semantics. No camera-side operation is warranted at this stage.


## 31. Same timing-object vtable exposes the +0x08 and +0x3C state-update paths

The corrected vtable from Section 30 also contains two methods that clarify how the callback object is reached and how state 7 is assigned. Raw function-pointer entries in the same `sfmc_enc::sfmc_enc_timing` table identify:

- slot `+0x08` → `0x636B3DAC` (Thumb pointer `0x636B3DAD`);
- slot `+0x18` → `0x636B3C7C` (Thumb pointer `0x636B3C7D`);
- slot `+0x38` → `0x636B4464` (Thumb pointer `0x636B4465`);
- slot `+0x3C` → `0x636B3B74` (Thumb pointer `0x636B3B75`);
- slot `+0x40` → `0x636B476C` (Thumb pointer `0x636B476D`, the dispatcher).

The entries at `+0x38) and `+0x3C) are not arbitrary code references: they are method pointers in the same RTTI-qualified table. Their behavior shows that the timing object has multiple event/state-update methods which converge on the helper at `0x636B3204`.

### 31.1 The +0x08 callback is invoked from a specific state-update helper

A direct call scan of the exact image finds the wrapper `0x63CA1B68` called from `0x636B3336` in the function beginning at `0x636B3204`. The wrapper invokes vtable slot `+0x08` on the callback object pointer loaded from parent `+0x248). Thus the descriptor/nested-object path of `0x636B3DAC` is a real callback route, but it is the +0x08 route and not the +0x18 route described in Section 30.

The caller builds a temporary request/configuration buffer from the object at `[this+0x10]` using wrapper `0x63C86342`. That wrapper adds 8 and branches to `0x63C86486`. The callee checks flags at its input object's `+0x70` and `+0xB0`; when both are set, it copies `0xD0` bytes beginning at `+0x70` to the caller's buffer and returns 1. Otherwise it returns the zero flag. The local buffer is then passed to the +0x08 callback with result storage at the caller's stack `+0x180).

Within `0x636B3DAC`, the callback reads a descriptor pointer from request-subobject `+0x04`, copies `0x5C` bytes from that descriptor into callback-object `+0x318`, and derives its later selector coordinates from descriptor bytes/words and request byte `+0x14`. The existing Section 29 inventory of those coordinate calculations remains valid for this +0x08 method.

### 31.2 State 7 is not proven to mean callback success

A closer look at function `0x636B3204` corrects the broad interpretation in Section 27. At entry it clears a local flag at `sp+0xF8), reads object byte `[this+0x3B7]`, and sets that local flag to 1 only on the branch where the byte equals 1. It later invokes the +0x08 callback. After the callback returns:

- if the local flag at `sp+0xF8` is zero, it calls helper `0x636B3158` and stores state 6 at `[this+0x24C]`;
- if the local flag is nonzero, it stores state 7 at `[this+0x24C]`.

Therefore this concrete state-7 producer uses the preexisting `+0x3B7` condition, not a callback return byte. Other sibling routines may also choose state 7 based on callback status, but the value 7 must be treated as a state-machine value whose precise meaning depends on the path, not as a universal “callback succeeded” semantic.

The vtable method at `+0x3C` (`0x636B3B74`) invokes `0x636B3204` only when the incoming request halfword at `+0x02` equals `0x10F` or `0x111` and the object's current state is 5. The method at vtable slot `+0x38` (`0x636B4464`) also calls `0x636B3204` from a separate branch: its state is 3 and a nested request structure has halfword `0x202`, after which two words are copied into object offsets `+0x408/+0x40C`. These are event/state-machine routes; the numeric event IDs are not mapped to camera menu options or frame rates.

### 31.3 Event-code handling behind the +0x3C method

The `+0x3C` method first calls wrapper `0x63C84ACA` with its owner pointer at `[this+0x0C]` and the incoming request. That wrapper calls `0x6368F15C` on owner subobject `+0x08), then reaches a no-op thunk at `0x63C84492` after calculating owner `+0x408).

The routine `0x6368F15C` switches on the request halfword at `+0x02` over event IDs `0x10D..0x11C`. The two IDs that the `+0x3C` method explicitly handles have these concrete internal effects:

- request code `0x10F` selects a call through the vtable of object `[owner+0x3E0]` with operation argument `0x18` and a zero second argument;
- request code `0x111` selects the same virtual-call site with operation argument `0x1C` and a zero second argument.

This shows the values `0x10F) and `0x111) are event/operation codes in this subsystem. Their application-level meanings remain unknown; neither should be translated into 24p/25p/30p/60p or a pixel-format enum based on the current evidence.

### 31.4 Correction to the previous state-gate wording

Section 27's observation that sibling callbacks often select state 7 after a nonzero callback result is retained as a path-specific observation. It is not a general definition of state 7. Section 31.2 provides a counterexample in which a distinct preexisting object flag controls the state assignment. The dispatcher gate `[this+0x24C] == 7` is consequently only a state precondition; its operation-level semantics remain open.

Pinned windows (file offset = VA - `0x635C6000`):

| Window | VA | Length | SHA-256 |
|---|---:|---:|---|
| Vtable slot +0x38 | `0x64576170` | `0x04` | `1cb51500a581bdd72ad77778168e3250366c7d5d3c9b2511bd252f2ab1ba7c6d` |
| Vtable slot +0x3C | `0x64576174` | `0x04` | `b5e31e2bbdc0fb01777a6581b86096c533cb3e5420b958ad9151097aae015246` |
| +0x08 state-update callback caller | `0x636B3204` | `0x1A6` | `37e5dfa7d30eb734fc5d797e5203c5918dfdcd7640ce675f629db92bdd0f014d` |
| +0x3C event/state handler | `0x636B3B74` | `0xF4` | `ce8e2e7e3f1c6a7cfc3fd2705f8b79903418d49f22df60d640e7e29c7b544f89` |
| +0x38 state handler | `0x636B4464` | `0x2C0` | `6c00b5ab40df20e395f9626c5cc6bfedcef4dcb7380732c3f39d8f48fb91094e` |
| Request-buffer getter thunk | `0x63C86342` | `0x06` | `43ba46f9722780cd28e77ddd2d8e1225cd772af5c2352edc383d4336b4ba7407` |
| Request-buffer copy helper | `0x63C86486` | `0x28` | `d0d607a1a555dcb183e1ea2e49cf716e6ebcade4513c1f983c1ab22e7a906002` |
| Descriptor setup helper | `0x63C86B7C` | `0x62` | `3b36b896c23e58d9ee74f790bfc90bbb486a49505f2314c4fc58fcac3f603394` |
| Event dispatcher | `0x6368F15C` | `0x322` | `8413ea9576635d00529afc9744838e1a5ec7ecf9776bb4a6b970b5bfa71be1f8` |
| Event-owner wrapper | `0x63C84ACA` | `0x18` | `acede9d98a0cada2ca1c9000739352a17f3b54662a65589b08df45b13a8f5fd5` |

The next target is the producer of the descriptor/configuration object behind `[this+0x10]) and its event-code source. The D9 path and CC/D0 setter still come from different object roots (`[callback-object+0x0C]` versus `[dispatcher-this+0x0C]`); no pointer-identity proof currently joins them. No patch, firmware write, or camera test is justified.


## 28. Adjacent ILCE-7C 2.03 Cine422 port: useful same-version comparison, not a ZV-E10 port

A review of AlphaPrism's ILCE-7C 2.03 Cine422 receipt and shared source adds a useful adjacent-body reference. It is the same firmware release family and SoC family, but it is a different camera target with a different `av-cam.bin`, so its addresses and runtime behavior cannot be transplanted into the ZV-E10.

### 28.1 What the ILCE-7C receipt actually establishes

The ILCE-7C 2.03 package is reported as an 8,156-byte mod with SHA-256 `6e17c0c28fb7c7472fc67b3232905ee9e6df51e95c4dd5e9a71292be5d4d5bc3`. Its exact target addresses include:

- AVC row base PA `0x03EA59A8`.
- 4K create-channel base PA `0x03EAA348`.
- HD create-channel base PA `0x03EAA4D8).
- SSYC sites `0x043E3AF4`, `0x043E3B3C`, `0x043E3B60`.
- APL0 bypass `0x0393C3AA`.
- IMOLA `input_image_chroma` instruction `0x03691ACE`.
- InputBufferWidth ×2 site `0x03A11488).

The shared Cine422 source has a dedicated `TARGET_ILCE7C_203` branch. Its 1080p site group is a nine-site set: three SSYC memory/compression pairs, an APL0 bypass, the IMOLA chroma instruction, and an InputBufferWidth ×2 patch sequence. These are distinct addresses and stock bytes from both the A6400 and the ZV-E10 target. The source's mode label for this route is the same generic “6K->1080p 10b” label used in its A6400-oriented mode UI; that label is not evidence that the ZV-E10 has the same active sensor route.

### 28.2 Qualification and limits

The E0841 receipt explicitly grades the ILCE-7C Cine422 work as offline verification (Unicorn and QEMU integration). It explicitly says physical ILCE-7C testing remains unverified. The test suite replays the 7C mod against the exact 7C 2.03 image hash `0c77df5708ce672306a431ec26f4bce41765598b487402fe32eb887f3169c3b9`, including mode transitions and bit-exact OFF restoration. This is stronger than a source-only port, but it is still not camera-recording evidence.

For the ZV-E10, this comparison is useful in three limited ways:

1. It confirms that another CXD90045 body on firmware 2.03 has a Cine422 port with separately mapped AVC, create-channel, SSYC, APL0, IMOLA and input-buffer sites.
2. It gives a concrete example of the additional 1080p path work beyond editing AVC profile rows; the 7C implementation has several independent YC/SSYC and encoder-side dependencies.
3. It reinforces that same firmware version and shared SoC do not imply same physical addresses, stock instruction bytes, selected rows, or safe patch behavior.

It does **not** close any ZV-E10 gate. No 7C address or patch byte is approved for the ZV-E10, no 7C physical hardware result was reported, and no 7C value should be substituted for the exact 2.03 ZV-E10 values pinned in this audit.

References:
- [E0841 — ILCE-7C 2.03 Cine422 offline port receipt](https://github.com/AlphaPrism-dev/prism-research/blob/475d1fb3384a9ee57b8efc64e042c1422a447ead/docs/evidence/0841-a7c-203-cine422-silent-wifisync-and-qemu-e2e.md)
- [Shared Cine422 source and target-specific branches](https://github.com/AlphaPrism-dev/prism-research/blob/475d1fb3384a9ee57b8efc64e042c1422a447ead/mods/cine422/cine422.c)
- [Shared Cine422 target tests](https://github.com/AlphaPrism-dev/prism-research/blob/475d1fb3384a9ee57b8efc64e042c1422a447ead/tests/test_cine422_mod.py)

This cross-body comparison is documentation/reference research only. It does not change the ZV-E10 firmware image or candidate patch set.
