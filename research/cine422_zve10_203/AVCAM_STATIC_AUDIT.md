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

The stock profile bytes decode to the same level split used by the AlphaPrism HD reference: rows 10–11 are L4.2 (`64 2A 01 00 05 07`), and rows 12–14 are L4.1 (`64 29 01 00 05 07`). Their stock M/N and IDR/SL words also match the reference's five HD-row baseline values exactly. The current audit checks these bytes and GOP words independently.

This establishes a useful second encoder profile family for native 1080p. It does **not** establish which user-facing recording modes select rows 10–14, nor that replacing their profile bytes alone yields 4:2:2 input samples or a valid recorded stream. The separate candidate and remaining requirements are documented in [NATIVE_1080_CANDIDATE_PROFILE_MAP.md](NATIVE_1080_CANDIDATE_PROFILE_MAP.md).

## 2. create_ch table consumer — verified

The full `config_create_ch_param` table starts at PA `0x03E8EFA4` (file offset `0x008C8FA4`), with 168 records at stride `0x28`.

Its table base is resolved by the ZV-E10 consumer at file offset `0x004377CC`:
- `LDR r7,[PC,#0x2D8]` at `0x00437824` loads the literal at `0x00437B00` (`0x00491768`).
- `ADD r7,PC` at `0x00437838` uses PC `0x0043783C`.
- The resolved file target is `0x00491768 + 0x0043783C = 0x008C8FA4`, matching the exact full table base.
- The loop at `0x00437980` advances by `0x28` and terminates at `0xA8` (168) records.

Each full record stores width/height at `+0x18/+0x1A` and the six-byte profile at `+0x1C`. Thus:
- 4K profile-field address PA `0x03E8EFC0` is full record 0 + `0x1C`.
- HD profile-field address PA `0x03E8F150` is full record 10 + `0x1C`.

Rows 0–5 in the AVC table each have a unique static six-field content-key match to full create-channel records 0–5 across all 168 records. All six records are 3840×2160. HD AVC rows 10–14 likewise have unique static content-key matches to create-channel records 10–14; records 6–9 are a separate 1080p profile family. These are static field correlations, not proof that the runtime caller constructs the incoming `config_create_ch_param` object from those AVC rows. The caller/object-construction path remains open. The earlier claim that 4K record 5 had 1080p geometry was an offset error: it treated the profile-field address as a full-record base and read the next record's width/height.

Hashes for the exact full-record regions and the field-by-field consumer map are documented in [CREATE_CH_GEOMETRY_TRACE.md](CREATE_CH_GEOMETRY_TRACE.md). The read-only validator now checks the LDR/ADD-PC target, consumer loop, dimensions, signatures, and unique static content-key matches.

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

### 4.1 Actual out_pin0_send producer path and accessor distinction

Upstream native-source recovery identifies `out_pin0_send` as an inline block in `VDF::SystemCmdSysv::Execute`, with the embedded source label at 0x6374C55A. It is not a standalone function entry. The block extracts the native YUVInfo property from the MsgAccessor through key 0x11 / helper 0x63CE259A, calls the serializer at 0x6374AE88 for source slots 1 and 2, invokes the VDF ownership manager's share method, and sends the SDS through output registration index 2. A later slot-2 serializer call is followed by registration index 3 send. The serializer's source record has a 0x40-byte per-slot stride; its type/handle words are read from source +0x24/+0x28 and its common data offset from +0x2c. The compression byte comes from a separate 12-byte-stride geometry table.

This distinguishes the actual producer from the separate VDF input-command builders at 0x63729328 and 0x63730590. Their +0xB80/+0xB88/+0xB90 calls are not evidence for the source of the producer's key-0x11 property. The concrete `VDF::SubsystemAccessor` vtable identified earlier belongs to those separate builder paths; the runtime dynamic class of the producer's accessor is not established by that result.

The local read-only validator now checks ten producer/serializer/accessor code signatures against the exact uploaded av-cam.bin. This validates the code anchors, not the runtime values of the native YUVInfo fields or the identity of the three SSYC patch words.

### 4.2 VEF YC attachment type reaches the native allocator

The upstream ZV-E10 producer trace follows the VEF table-record field at +0x28 into both the ImageSizeInfo `unit_type` field and the native RDV allocator. Relevant sites are 0x6374CDD8/0x6374CDE0 (metadata type write), 0x6374D08E/0x6374D09C/0x6374D0A2 (allocator argument/call), 0x637545EC (allocator entry), 0x6375462A/0x6375463C (DMM request setup), 0x63754662/0x63754666 (returned handle), and 0x6374D0CE/0x6374D0D0 (handle attached to ImageSizeInfo). The allocator routes through DMM queue 0x0061003C with command 12.

The upstream native-instruction replay reports that the exercised 1920×1080 and 1280×720 geometry records use `unit_type=0x295`, `yc_compress=1`, and `strip_width=64`; 640×480 uses the same type with compression 0. The exercised builder does not assign the YC bit-depth byte. These are native metadata/allocator results, not evidence of actual pixel packing or a 10/12-bit producer. They also do not identify the three Cine422 SSYC runtime words: the producer's table-record source and the selected record for each stock movie mode still need to be mapped.

The local validator now checks eight VEF/allocator code signatures in addition to the out_pin0_send serializer/share/send path. This independently confirms the code anchors in the exact uploaded image; it does not replay the allocator or prove live table selections.

### 4.3 VEF mode selector and the 11-record table

The native VEF selector at 0x63761E68 chooses a table pointer and record count; the lookup at 0x63761DCC searches records using a selected pair of 16-bit fields. For the lookup argument value 2, the compared dimensions are record offsets +0x0C and +0x0E. The producer's unit type is at record +0x28.

The two internal selector cases below independently compute the same table pointer and count:

| Internal selector argument | Global table-pointer slot | Resulting table | Count slot | Count |
|---:|---:|---:|---:|---:|
| 3 | 0x6425961C | 0x645B580C | 0x6449A782 | 11 |
| 4 | 0x6425961C | 0x645B580C | 0x6449A782 | 11 |

The table is 11 records × 56 bytes. The relevant fields in the exact uploaded image are:

| Row | Lookup dimensions (+0x0C/+0x0E) | Valid dimensions (+0x14/+0x16) | Canvas (+0x18/+0x1A) | Unit type (+0x28) |
|---:|---:|---:|---:|---:|
| 0 | 1920×1080 | 1920×1080 | 1920×1080 | 0x295 |
| 1 | 1920×1080 | 1440×1080 | 1472×1080 | 0x295 |
| 2 | 1440×920 | 1440×920 | 1472×920 | 0x295 |
| 3 | 1440×1080 | 1440×1080 | 1472×1080 | 0x295 |
| 4 | 1280×720 | 1280×720 | 1280×720 | 0x295 |
| 5 | 640×480 | 640×480 | 640×480 | 0x295 |
| 6 | 1920×540 | 1920×540 | 1920×540 | 0x294 |
| 7 | 1920×540 | 1440×540 | 1472×540 | 0x294 |
| 8 | 1440×540 | 1440×540 | 1472×540 | 0x294 |
| 9 | 720×240 | 720×240 | 768×240 | 0x294 |
| 10 | 720×288 | 720×288 | 768×288 | 0x294 |

No lookup geometry above 1920×1080 appears in this particular 11-row table. This is a bounded negative for the table selected by internal selector arguments 3/4 only; it does not establish that every VEF table or every sensor/recording path is limited to 1920×1080.

The internal selector arguments must not be equated with camera menu modes. A vtable slot at 0x64586298 points to VEF::PathManager method 0x63D04114. That method reads a dynamic selector value from its object field at +0x14F4 and passes it to 0x63761E68. The local trace also found direct selector calls using argument 7 at 0x6374E408 and argument 11 at 0x63750F02. The source that assigns the live nonzero value to the PathManager +0x14F4 field, and the mapping from that field to user-facing movie settings, remain unresolved. We therefore cannot yet say whether a stock 1080p59.94 movie setup reaches selector case 3 or 4.

The exact uploaded image's table bytes were checked locally: 616-byte table SHA-256 805e695cdd22ac3af9a532bee58b1881639afa4441368c083e0af0b27262ab31. The updated static validator checks the selector code signatures, reconstructs the mode-3/mode-4 PC-relative table assignments, checks all 11 record field tuples, and verifies the table hash. These are static checks, not a new execution of the upstream Unicorn harness or a physical capture.

### 4.4 PathManager's dynamic selector is supplied by a PathProcessPrms payload

The PathManager vtable at 0x64586280 has its +0x18 entry at 0x63D04114. That method calls the supplied parameter object's vtable +0x08 getter, then reads the first little-endian u16 from the returned payload. It stores that key in the PathManager object at +0x14F4, uses the same key to index the PathProcess object array at `this+0x04`, and eventually passes the key to the VEF selector at 0x63761E68.

The concrete payload wrapper is RTTI-identified as `VEF::PathProcessPrms`:
- RTTI name: `N3VEF15PathProcessPrmsE` at 0x63F5A063.
- Typeinfo record: 0x645B490C.
- Vtable address point: 0x645863C8.
- Vtable +0x08: 0x63D04260, returns `[this+0x0C]` (payload pointer).
- Vtable +0x14: 0x63D04264, stores the supplied pointer at `[this+0x0C]`.

This closes the immediate selector-input question: it is not derived directly from a sensor mode key or from the VEF table index. It comes from the first u16 in a `PathProcessPrms` payload supplied to PathManager. The VEF SetPath command that consumes this parameter is now identified below, but the code that constructs/populates the payload and the meaning of its first-u16 values at the user-facing movie-setting level are still open. Values 3/4, 7, and 11 must continue to be treated as internal VEF selector keys, not as camera menu setting numbers.

The read-only validator now checks the PathProcessPrms RTTI name, vtable typeinfo pointer and getter/setter slots, both getter/setter function bodies, the PathManager vtable +0x18 pointer, and the PathManager instructions that read the payload pointer and copy the first u16 to +0x14F4. Those signatures were added against the exact uploaded av-cam.bin. No full execution of the validator script is claimed yet.

### 4.4.1 VefPathCmdSetPath is the caller of this selector path

The immediate caller chain is now mapped statically:

- RTTI identifies `VEF::VefPathCmdSetPath` as `N3VEF17VefPathCmdSetPathE` at VA 0x63F59D04. Its typeinfo record is at 0x645B4728 and its vtable address point is 0x64585C70.
- Its vtable +0x14 entry at 0x64585C84 is Thumb pointer 0x6375E569, targeting method 0x6375E568.
- That method preserves its incoming r1 parameter object and calls wrapper 0x63D01E14 at 0x6375E658.
- The wrapper obtains the PathManager object through 0x63D0420A, then dispatches PathManager vtable +0x18 (0x63D04114), passing the original r1 parameter object through unchanged.
- PathManager +0x18 calls that object's vtable +0x08 getter, reads the first u16 at the returned payload pointer, writes it to `PathManager+0x14F4`, uses it to index the PathProcess object array, and passes the same key to the VEF selector 0x63761E68.

This confirms the internal selector key is supplied through the `PathProcessPrms`-style parameter of the VEF `SetPath` command. It is therefore a VEF path-selection key, not a sensor-provider key and not a camera-menu movie-setting number by itself. The selected PathProcess implementation and the code that constructs/populates the payload's first u16 are still unresolved. In particular, this path alone does not prove which selector table is used by stock 1080p59.94 movie recording.

The read-only validator now checks the `VefPathCmdSetPath` RTTI name/typeinfo/vtable entry and method callsite, wrapper's virtual +0x18 dispatch, PathManager RTTI/vtable entry, PathProcessPrms getter path, selector-field store, and final call to 0x63761E68. The signatures were independently checked against the exact uploaded av-cam.bin; the complete validator script has still not been executed end-to-end.

### 4.4.2 Selector 7 and selector 11 are owned by distinct PathProcess classes

The direct selector calls now have target-side RTTI/vtable owners:

| Internal selector | Owning class | Method VA | Callsite | Selection table |
|---:|---|---:|---:|---|
| 7 | `VEF::PathProcessDowncon` | 0x6374E3B8 | 0x6374E406 | One of four 10-record SD-output tables |
| 11 | `VEF::PathProcessMapDownconHd` | 0x63750ECC | 0x63750F00 | 8-record HD-output table at 0x645B492C |

For selector 7, RTTI name `N3VEF18PathProcessDownconE` is at 0x63F597C4, the typeinfo record is 0x645B40B4, and the method pointer is in the vtable at 0x645855F0. For selector 11, RTTI name `N3VEF23PathProcessMapDownconHdE` is at 0x63F5987B, the typeinfo record is 0x645B4128, and the method pointer is in the vtable at 0x64585788. The selector calls are embedded directly in those methods.

**Selector 7 is a downconversion-to-SD path in the structures it selects.** Its four branch-dependent tables contain the same 10 source lookup geometries:
1920×1080, 1440×1080, 1280×720, 640×480, 1920×540, 1440×540, 640×240, 720×240, 720×288, and a 0×0 fallback row. Their output valid sizes are 720×576 or 720×480; their canvas sizes are 768×576 or 768×480. The allocation type is 0x187 or 0x1B0 depending on the selector's other two arguments. This matches the PathProcessDowncon class identity and strongly indicates an SD-output mapping path. It is not a 1080p Cine422 target path by geometry alone.

| Selector-7 branch | Table VA | Valid output | Canvas | Unit type |
|---|---:|---:|---:|---:|
| r3=1, r1=1 | 0x645B53AC | 720×576 | 768×576 | 0x187 |
| r3=1, r1=2 | 0x645B55DC | 720×576 | 768×576 | 0x1B0 |
| r3≠1, r1=1 | 0x645B5A74 | 720×480 | 768×480 | 0x187 |
| r3≠1, r1=2 | 0x645B4B24 | 720×480 | 768×480 | 0x1B0 |

The selector-7 owner method at 0x6374E3B8 takes the selected VEF record, calls the native RDV allocator using its +0x28 type value, and copies the chosen valid/canvas geometry into its output ImageSizeInfo-like record. That is stronger than an interpretation based solely on class naming. It still does not establish the actual pixel format or which runtime situations invoke this PathProcess.

**Selector 11 is a separate HD mapping path.** Its owner method at 0x63750ECC chooses among the eight records at 0x645B492C. This table includes a 1920×1080 output allocation with type 0x3FE and several 1280×720 outputs with type 0x294. The method also builds additional path/geometry state and updates mode/flag fields, but the precise semantic meaning of those fields and its runtime caller remain unresolved. Its name and data are consistent with an HD downconversion/mapping process; they do not prove it is used for stock movie capture.

The read-only validator now checks the RTTI names, typeinfo links, vtable method pointers, method prologues and selector callsites for both classes. It also checks all 10 geometry/type rows in each of the four selector-7 tables. Individual signatures and row contents were checked against the exact uploaded binary. The full validator script has not yet been executed end-to-end.

The two classes are also instantiated by the VEF process-registration routine at 0x63761068:
- It calls the PathProcessDowncon constructor at 0x63760E3C from callsite 0x63761128, then invokes the shared registration thunk 0x63AE1BA4 at 0x63761138.
- It calls the PathProcessMapDownconHd constructor at 0x63760F44 from callsite 0x63761180, then invokes the same registration thunk at 0x63761190.
- The thunk at 0x63AE1BA4 swaps the first two arguments and tail-calls the common registration helper at 0x63AE6754.
- The helper allocates a 16-byte registration node, stores the registration token at node+0x04, the process object at +0x08, and the owner/context pointer at +0x0C, then links the node into the global registration list headed at 0x64560440.

This goes beyond RTTI: both process objects are actually constructed and registered by the VEF initializer. The token values supplied to the registration helper are function-pointer-like values and their semantic mapping to the PathManager's u16 ProcessPrms keys is not yet recovered. Therefore, this still does not tell us which process key corresponds to either class, or whether either is active during stock movie capture. The validator now checks both constructor callsites, the registration-thunk and helper signatures, and the node-field stores.




### 4.5 Selector 11 has a separate eight-record allocation table

Selector argument 11 (the TBB case reached after the selector subtracts two) selects table 0x645B492C, with eight records of 56 bytes, and stores the count 8 in global count slot 0x6449A782. The table SHA-256 is `57e485dec54a731a8e188d2de9913975f738aa0e5128944b88edb67931e6910b`.

| Row | Lookup dimensions | Valid dimensions | Canvas dimensions | Unit type |
|---:|---:|---:|---:|---:|
| 0 | 1920×1080 | 1920×1080 | 1920×1080 | 0x3FE |
| 1 | 1920×1080 | 1280×720 | 1280×720 | 0x294 |
| 2 | 1440×1080 | 1280×720 | 1280×720 | 0x294 |
| 3 | 1280×720 | 1280×720 | 1280×720 | 0x294 |
| 4 | 1920×540 | 1920×1080 | 1920×1080 | 0x3FE |
| 5 | 1920×540 | 1280×720 | 1280×720 | 0x294 |
| 6 | 1440×540 | 1280×720 | 1280×720 | 0x294 |
| 7 | 0×0 | 1280×720 | 1280×720 | 0x294 |

This table contains a 1920×1080 allocation record of type 0x3FE and HD resize records of type 0x294. This is a new candidate allocation path to understand, not proof that 0x3FE is a movie buffer, that it supports 6K input, or that Cine422 uses it. The direct selector-11 caller at 0x63750F02 is statically identifiable, but its user-facing setting and upstream payload meaning are not yet mapped.

### 4.6 VEF selector table inventory and bounded scope

All 11 table regions currently identified from the VEF selector switch have been SHA-256 checked against the uploaded firmware:

| Selector branch | Table VA | Record count | Notes |
|---|---:|---:|---|
| 2 | 0x645B4E6C | 4 | Separate small table |
| 3 / 4 | 0x645B580C | 11 | Includes 0x295 HD and 0x294 half-height rows |
| 5 | 0x645B4D54 | 5 | Separate table |
| 6, r3=1; 7, r3=1/r1=2 | 0x645B4F4C | 10 | Shared table |
| 6, r3≠1; 7, r3≠1/r1=2 | 0x645B517C | 10 | Shared table |
| 7, r3=1/r1=1 | 0x645B53AC | 10 | Separate table |
| 7, r3≠1/r1=1 | 0x645B5A74 | 10 | Separate table |
| 11 | 0x645B492C | 8 | Includes type 0x3FE 1920×1080 row |
| 8–10 fallback | 0x645B4AEC | 56 | Generic fallback table |

Selectors 6 and 7 choose among tables depending on their other arguments. The listed table set is the current static inventory for this VEF selector implementation; it is not evidence that the whole camera firmware has no other high-resolution path. Likewise, the maximum 1920×1080 lookup dimensions in these tables do not replace the independent IMX284 receiver/profile analysis. The connection from the PathProcessPrms payload key to actual stock recording modes remains the highest-priority missing link.

### 4.7 PathManager's static key table resolves keys 7 and 11 to their actual objects

The PathManager vtable's +0x08 method at 0x63760B04 loads a static 16-entry object table at 0x645B4898 and stores its address in `PathManager+0x04`. The later `PathManager+0x18` SetPath handler reads the first u16 of the `PathProcessPrms` payload and indexes this table directly. The table contains object addresses, not addresses of pointer slots.

The exact 16-entry table has SHA-256:
`d715f444f3878f74a1ac063d4ba54cb6d5faf87ee9a85ff916274f6cefcccdc6`.

Relevant entries:
- Key 7 -> static object address 0x6425762C. The VEF initializer at 0x63761068 invokes the `PathProcessDowncon` constructor 0x63760E3C on this object, then registers it through 0x63AE1BA4.
- Key 11 -> static object address 0x642572AC. The same initializer invokes the `PathProcessMapDownconHd` constructor 0x63760F44 on this object, then registers it through 0x63AE1BA4.
- Key 15 aliases key 0 at object address 0x642572A8.

This closes the static key-to-class mapping for the two previously identified paths. It is stronger than merely observing the classes' selector calls: the PathManager's actual key-indexed table points to the same global objects that the VEF initializer constructs and registers. Thus ProcessPrms key 7 selects the registered `PathProcessDowncon`, and key 11 selects the registered `PathProcessMapDownconHd`.

The validator now checks the PathManager +0x08 table-install method, resolves its PC-relative table address, verifies all 16 table entries and table hash, resolves the key-7 and key-11 object addresses from the VEF initializer's own PC-relative loads, and checks the associated constructor and registration callsites. These are byte/table checks against the exact uploaded firmware. The complete validator is still not reported as executed end-to-end.

### 4.8 Complete static PathManager key-to-PathProcess map (keys 0–14)

The same 16-entry `PathManager+0x04` table at 0x645B4898 resolves all 15 distinct process objects. For each entry, the VEF initializer constructs the object at the listed global address; each constructor sets the vtable whose RTTI name and `SetPath` virtual method are shown below.

| Key | PathProcess class | Static object | Constructor | SetPath vtable +0x0C |
|---:|---|---:|---:|---:|
| 0 | `PathProcessIdle` | 0x642572A8 | 0x63760CD4 | 0x63CFC502 |
| 1 | `PathProcessNoMem` | 0x64257E7C | 0x63760CF4 | 0x63CFD63A |
| 2 | `PathProcessDaterec` | 0x64257630 | 0x63760D14 | 0x6374E1F8 |
| 3 | `PathProcessColorbar` | 0x64257E84 | 0x63760D34 | 0x6374CC1C |
| 4 | `PathProcessNoRec` | 0x642592AC | 0x63760D54 | 0x63751284 |
| 5 | `PathProcessMap` | 0x64256F2C | 0x63760DC8 | 0x6374EAC0 |
| 6 | `PathProcessMapDowncon` | 0x64257A40 | 0x63760E1C | 0x63750380 |
| 7 | `PathProcessDowncon` | 0x6425762C | 0x63760E3C | 0x6374E324 |
| 8 | `PathProcessScroll` | 0x64257E74 | 0x63760E5C | 0x63CFE67E |
| 9 | `PathProcessZoom` | 0x64258914 | 0x63760E7C | 0x63753360 |
| 10 | `PathProcessCompressScroll` | 0x64256590 | 0x63760EE0 | 0x6374D27C |
| 11 | `PathProcessMapDownconHd` | 0x642572AC | 0x63760F44 | 0x63750ECC |
| 12 | `PathProcessExtVinDvCam` | 0x64257628 | 0x63760F84 | 0x63D03610 |
| 13 | `PathProcessExtVinResize` | 0x64257E80 | 0x63760FA4 | 0x63D03610 |
| 14 | `PathProcessExtVoutDvCam` | 0x64256F28 | 0x63760FC4 | 0x63D03610 |
| 15 | alias of key 0 | 0x642572A8 | — | — |

The class identities are read from the actual vtable RTTI links, not inferred from the constructor names. For the three non-simple constructors at keys 4, 9 and 10, their primary vtable stores were separately followed through their PC-relative literal references; all three resolve to the vtables shown by the table. The remaining constructors use the same base-constructor/vtable-slot pattern and their computed slots resolve to the corresponding RTTI-backed vtables.

Keys 12–14 are the external DvCam input/resize/output process classes. Their `SetPath` virtual slot +0x0C points to the shared function 0x63D03610, whose body returns zero immediately. This statement is limited to that virtual slot; it does not establish that these classes are globally inert or lack other functionality. Key 13 is constructed with four additional integer arguments (10, 11, 12, 13); key 12 receives argument 9; key 14 receives arguments 7 and 8. Those values are constructor configuration arguments, not demonstrated menu-setting identifiers.

The validator now checks, for keys 0–14, the initializer's constructor BL instruction, constructor prologue, constructor's vtable slot value, RTTI typeinfo link/name, vtable +0x0C method pointer, and PathManager table entry. It also checks key 15's alias to key 0. The complete validator is still not claimed as executed end-to-end.

**Relevance to Cine422:** this fully explains the static PathManager dispatch namespace, but the PathProcess key does not equal an IMX284 provider key or a camera-menu movie-mode ID. The code that creates the `PathProcessPrms` first-u16 payload is still not identified. Until that producer and its callers are traced, this complete class inventory cannot determine whether the movie-recording path uses keys 5/6/7/11 or another process. The 0x3FE and 0x294 records in selector 11 remain candidates only, not proof of a normal movie recording route.


**What remains unresolved:** the producer of the `PathProcessPrms` payload's first u16 and the mapping from the VEF `SetPath` command to the stock camera's movie-recording state. We can now say what class keys 7 and 11 select, but not which key stock 1080p59.94 recording sends or whether it invokes either path. The mapping to the user-facing recording mode remains the gate.



**Important metadata qualification:** the VEF builder writes strip_width=64 before the branch that sets yc_compress. The uncompressed 640×480 record also receives strip_width=64. Consequently, strip_width=64 is not evidence of 64-byte compressed blocks or a specific packet/tile layout. The builder also leaves the YC bit-depth byte untouched, so it still does not establish 10-bit or 12-bit output.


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
3. The create_ch consumer and AVC-row mapping are now verified; continue tracing the APL0 candidate through its own consumer and complete the AVC-row caller/request-object path.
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

The +0xB80/+0xB88/+0xB90 slot owner is now identified at the RTTI/vtable level: the target contains `VDF::SubsystemAccessorIf` (vtable 0x6458F570) and a concrete `VDF::SubsystemAccessor` implementation (vtable 0x6458F438). The concrete vtable slots point to 0x63DFE5DE, 0x63DFDCC4 and 0x63AE1AA4. The key-0x11 builder dispatches these slots with three stack output objects. The exact runtime dynamic type and the semantic type of each output object remain unresolved. The actual source object for the out_pin0_send key-0x11 property, and its relationship (if any) to the 0x84-byte ADF stocker records, also remain unresolved.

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

The capture-side helper at 0x6390B4F8 reads context +0x790 and computes a value stored at context +0x504. In its ordinary selector-switch branch (global byte gate clear), selector 1 yields 0x52, selector 2 yields 0xA6, and selector 3 follows context-dependent branches yielding values including 0xA0, 0x8C, 0x90, 0xB1 and 0x6F. These are capture descriptor codes until their consumer semantics are established, not proven IMX284 mode IDs.

The caller at 0x638F65FE invokes this helper, loads context +0x504 into r11, and supplies r11 as descriptor word 0 to the descriptor writer at 0x638D02A8. It then calls wrapper 0x637AACA8, which dispatches through IMX284 vtable +0x2C to 0x63D2B012. This API looks up descriptor word 0 in the controller provider's 23-key table. If no key is found, it branches to 0x63D2B19C and returns 2.

The table pointer is VA 0x63E784E8 and its 23 keys are:
0x0B, 0x37, 0x68, 0x4E, 0x01, 0x12, 0x08, 0x66, 0x0A, 0x03, 0x44, 0x05, 0x07, 0x46, 0x0F, 0x13, 0x1F, 0x89, 0x2F, 0xB2, 0xB3, 0xB4, 0xB5.
The selector code 0xA6 is absent. Therefore, when the observed caller passes 0xA6, the +0x2C API misses the key table and returns 2. This is a statically established lookup outcome, not a runtime camera test and not proof that all recording modes use this same caller.

### ImageParamCapture sync branch

The routine at 0x638DA894 reads context +0x314. One branch where that value is 3 stores selector value 2 at context +0x790 (store at 0x638DA9EE), and copies context +0x1B0 to +0x504 before the selector helper later calculates its own descriptor code. The semantic meaning of branch value 3 remains unresolved; it is not established as the stock HD60 movie-setting selection.

### 23-key lookup on the native +0x28 setter

The separate +0x28 setter at 0x637ACD98 also calls 0x63D2ABF0 with count 0x17 and the table at 0x63E784E8. The accepted key list above is the concrete request-key set, despite the setter's preliminary numeric range check of 1..0xDA. Unknown keys return lookup index 0xFF and take the setter's failure return path (return 2).

### Sensor register-profile gap

The controller constructor initializes a provider subobject at controller +0x3C4 and stores its pointer at controller +0x284. It passes count 0x17 and key table 0x63E784E8 to the provider initializer. The provider vtable at 0x64588FB0 exposes these indexed accessors:

| Vtable offset | Function | Provider base pointer | Stride | Record |
|---:|---:|---:|---:|---|
| +0x14 | 0x637AD4C8 | +0x10 | 0x30 | Header |
| +0x18 | 0x637AD4F0 | +0x14 | 0x78 | Timing |
| +0x1C | 0x637AD518 | +0x18 | 0x38 | Geometry |
| +0x20 | 0x637AD540 | +0x1C | 0x14 | Auxiliary |
| +0x24 | 0x637AD568 | +0x20 | 0x08 | Auxiliary |

The consumers at 0x637AC228, 0x637AC314 and 0x637AC3B4 call vtable +0x14, so they read the 0x30-byte header records, not the timing or geometry records. Their use of header fields is a target-specific code fact; it does not decode sensor readout geometry. The accessors' entry signatures and vtable words are checked by the current read-only validator.

The relationship between the timing/geometry records and the two sensor register arrays at 0x645BC738 / 0x645BC804 still needs to be completed. In particular, having a geometry record for a key is not yet proof of the actual active pixel dimensions or sensor crop.

The observed selector code 0xA6 is not in the 23-key table, and the +0x2C API returns 2 for that miss in the 0x638F65FE caller. This means the prior assumption that code 0xA6 directly selects a sensor profile is not supported. The actual accepted key used by the stock movie modes and its profile-to-readout mapping remain unknown. The 60000/1001 timing noted in separate DFE/LiveView material is not evidence of movie recording sensor scan timing.

### Interpretation and next gates

What is now established:
- ZV-E10 2.03 has a native IMX284 mode controller and a capture-side internal-mode selector.
- Selector value 2 produces descriptor code 0xA6 in the ordinary branch; it is not an accepted profile key.
- An ImageParamCapture branch can write selector value 2.
- The controller setter accepts IDs 1 through 0xDA and performs a target-specific mode lookup.
- The native HD encoder table independently contains a 1920x1080 59.94p record.

What remains unproven:
- What user-facing movie setting creates the observed branch value 3.
- Whether selector value 2 is used by stock 1080p59.94 recording, and why the observed +0x2C call then supplies the rejected code 0xA6.
- Which accepted request key/profile selects the relevant sensor register sequence and crop/scan geometry.
- Whether that sensor output is connected to the YC/SSYC/IMOLA input path used by the Cine422 modification.
- Whether the end-to-end path sustains 59.94 frames per second.

Next offline work should explain the selector-code-0xA6 lookup miss, decode the provider constructor's profile arrays, and map the accepted stock movie-mode keys to register sequences before any candidate patch is considered. No ID mapping is to be guessed from the numeric value or copied from A6400/A7C firmware.



## 10. IMX284 readout dispatcher and register-profile resources

The exact target also contains a readout dispatcher at VA 0x63D2A758. It chooses controller vtable +0x48 (0x637AB588) for a zero second argument and +0x44 (0x637AD06C) for a nonzero argument. The +0x44 method updates mode-transition state using requested mode object +0x11C, current/prior fields +0x120/+0x124, and copies a profile byte from +0x128 to +0x129.

Two functions, 0x637AC228 and 0x637AC314, consume that profile byte through a provider object at controller +0x284: they call its vtable +0x14 with the byte at controller +0x128 and use the returned profile object. This shows a profile-provider stage between the stored byte and downstream configuration, but does not yet identify the selected profile for the accepted stock recording-mode keys; selector-derived code 0xA6 is rejected by the observed +0x2C key lookup.

Two target-side mode/profile array structures were checked:
- VA 0x645BC738: first four words 0x646187DE, 0x646187DE, 0x646186FA, 0x64618642.
- VA 0x645BC804: first four words 0x6449ACE8, 0x6461879A, 0x646188B2, 0x6461879E.

The target's first array entries point into the packed IMX284 (u16 register,u16 value) resource area documented at 0x6461861E..0x64618916. The 16-byte pool prefix at 0x6461861E is 1a 00 00 00 2e 00 0a 00 11 00 18 00 76 09 04 00. The second array starts with 0x6449ACE8, so its representation must not be assumed identical without tracing its consumer.

The ZV-E10-specific sensor-pipeline reference documents 0x645BC738 as the frame-synchronous Mode-1 table; it references 0x646187DE twice and then 0x646186FA for the third 0x0832 stream-latch write. The corresponding Mode-1 live-view geometry in the reference code is 1996x1122 active crop with 2016-pixel stride. This is Mode-1 live-view evidence, not proof about selector-derived descriptor code 0xA6, the accepted key used by the movie path, or a 6K movie mode.

The validator now checks the dispatcher and the two profile-consumer entry signatures, both arrays' first four words, and the register-pool prefix. The mapping from mode ID to profile byte to chosen array/resource remains unresolved.




## 11. IMX284 provider records: native execution cross-check and timing candidates

A separate ZV-E10 reverse-engineering reference executed the original concrete IMX284 constructor 0x637ABBE4 and provider initializer 0x63D2B564 in an offline ARM/Unicorn harness. The valid initializer input is driver +0x134 (InitParam), not driver +0x28C. The provider object is at driver +0x284 / subobject +0x3C4, with vtable 0x64588FB0, count 23, and key list 0x63E784E8. It runs the original per-entry initializer for all 23 keys and calls the native header/timing/geometry getters. The harness intercepts logging and atexit and supplies memcpy/memset memory helpers; no sensor transfer or physical cadence is represented.

The upstream provider words identify runtime output records at:
- provider +0x10: 0x6426B804, 23 records of 0x30 bytes (header);
- provider +0x14: 0x6426BC54, 23 records of 0x78 bytes (timing);
- provider +0x18: 0x6426C71C, 23 records of 0x38 bytes (geometry);
- provider +0x24: common clock record 0x63EB3D4C, divisor value 72 at record +2;
- provider +0x30: ROM source table 0x63E77968;
- provider +0x34: separate ROM source table 0x63E77E14;
- provider +0x38: native H-period source 0x63E78880, 0x18-byte stride.

The 0x63E77E14 source is provider +0x34, not +0x30. This offset is taken from the upstream native provider log and corrects the earlier tentative field label.

The native verifier uses helper 0x63D2B4BA to calculate fractional H period, then derives frame period from H period × V × header VDNum. The microsecond interpretation is inferred from the native arithmetic and its NTSC/PAL-like rates, not physically measured. Selected results:

| Accepted key | Drive mode | MIPI packet bits | H | V | VDNum | Derived rate |
|---:|---:|---:|---:|---:|---:|---:|
| 0x01 | 0x15 | 12 | 619 | 1940 | 1 | 59.940 fps |
| 0x03 | 0x1E | 12 | 619 | 1940 | 1 | 59.940 fps |
| 0x44 | 0x38 | 12 | 619 | 1940 | 1 | 59.940 fps |
| 0x05 | 0x17 | 12 | 840 | 1430 | 1 | 59.940 fps |
| 0x0F | 0x1C | 12 | 1232 | 975 | 1 | 59.940 fps |
| 0xB2 | 0x91 | 12 | 938 | 1280 | 1 | 59.940 fps |
| 0x07 | 0x18 | 12 | 858 | 1750 | 1 | 47.952 fps |
| 0xB3 | 0x92 | 12 | 1173 | 1280 | 1 | 47.952 fps |
| 0x13 | 0x00 | 8 | 840 | 1430 | 2 | 29.970 fps |
| 0xB4 | 0x93 | 8 | 840 | 1430 | 2 | 29.970 fps |
| 0x1F | 0x04 | 8 | 862 | 1740 | 2 | 23.976 fps |
| 0xB5 | 0x94 | 8 | 1050 | 1430 | 2 | 23.976 fps |
| 0x89 | 0x68 | 8 | 827 | 1740 | 2 | 25.000 fps |

The native packet bit count is returned by a separate MIPI packet-type decoder; it is not proof of ADC precision. Distinct provider keys can share a derived frame rate while having different H/V timing, headers and geometry records.

The separate native sensor-mode/resource test runs input IDs 1..0xDA through normalization 0x638CF8B0, drive-mode conversion 0x638CE894, and default resource lookup 0x637A6D78. For input 0xA6, normalization leaves the code unchanged, conversion yields drive mode 0x80, and the default resource lookup returns zero. The family lookup has a non-null fallback even for unsupported drive mode 0xBA, so its pointer cannot be used as a support indicator. This corroborates the existing 23-key miss: selector-derived 0xA6 is not present in the provider key list and has no default DFE resource in the separate lookup path. Runtime overrides and alternative caller paths remain open.

These upstream native execution artifacts are cross-reference evidence for the ZV-E10 reverse-engineering work. I have not independently rerun that harness against the pinned SHA-256 image in this isolated branch. Consequently, the candidate 59.94 keys are not yet assigned to stock 1080p59.94 movie recording, and they do not prove full-width/6K readout or oversampling.

Reference scripts/results:
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/firmware/zve10-session-2026-11/movie-bayer-audit/verify_imager_provider.py
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/firmware/zve10-session-2026-11/movie-bayer-audit/imager-provider-results.json
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/firmware/zve10-session-2026-11/movie-bayer-audit/verify_sensor_mode_map.py
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/firmware/zve10-session-2026-11/movie-bayer-audit/sensor-mode-results.json




## 12. Capture-context mode-key producers and 59.94-fps candidate

The earlier selector analysis at 0x6390B4F8 is not the only source of context +0x504. The general capture setup caller at 0x638FFEAE invokes 0x6390B214 to initialize the key, then calls 0x6390C760. That later routine calls 0x6390B29C at 0x6390C89E, so the second routine may recalculate or replace the first value before later sensor setup.

### Initial key at 0x6390B214

Function 0x6390B214 reads context +0x6844:
- value 7 selects key 0x2F directly;
- otherwise it calls 0x63D8A0A4 to decide whether a global-state-backed path is active;
- the active path classifies global word VA 0x6426EBEC through 0x637B5904.

The classifier maps:
- global word 0x01 -> return 3;
- 0x09 or 0xBB -> return 2;
- 0x31..0x37, 0xEE, 0xEF, 0xBC, and 0xFD..0xFF -> return 1;
- other values -> return 0.

When the classifier returns 3 (global word 0x01), 0x6390B214 writes key 0x01 to context +0x504. For classification results 1 or 2, it calls 0x637B5970, which may translate the raw global word to a key. The helper uses a separate key-to-mode provider lookup; it does not use the 23-key provider's direct index as the global-state code. The semantic label for global word 0x6426EBEC is still unknown.

When the global path is inactive, 0x6390B214 calls 0x6395B074 with context +0x208, +0x794 and +0x9F0. Observed key returns include 0x35 for +0x208=0x1B, 0x6F for +0x208=0x21, 0x0C for +0x208=5, and combinations of +0x794/+0x9F0 yielding 0x4E, 0x4F, 0x35, 0x17 or 0x0B. A later nonzero byte at object +0x86, read through the global object at GOT slot 0x6463CC24, overrides context +0x504. The selected value is normalized by 0x638CF8B0 into context +0x788.

### Global-state-to-key provider is not in the supplied image

The translator 0x63D2B92E obtains the IMX284 controller, calls vtable +0x94 (target 0x637AB004), then uses a table object with:
- entry count at object +0x08;
- records pointer at object +0x0C;
- 0x18-byte record stride;
- global-state lookup key at record +0x04;
- translated sensor key at record +0x14.

The search helper 0x637B2B40 performs the record scan. However, the vtable +0x94 getter loads its table-object pointer through VA 0x6464553E. That pointer slot lies beyond the uploaded av-cam.bin extent (image end VA 0x646430AC). Its runtime table contents therefore cannot be recovered from the supplied binary alone. No runtime camera state was read to fill this gap. The global-state-to-key mapping remains unresolved.

### Recalculation at 0x6390B29C

The routine 0x6390B29C switches on context +0x208 using a 34-entry Thumb jump table at VA 0x6390B2C0.

| Values at context +0x208 | Branch | Result |
|---|---|---|
| 0, 3, 23, 28 | 0x6390B304 | Special context-state path |
| 1, 2, 7, 8, 9, 19, 20, 24, 26, 27, 31, 32, 33 | 0x6390B3AE | May adapt current key 0x0B/0x35 to 0x68/0x69 after a support query |
| 4, 6, 10..18, 21, 22, 29, 30 | 0x6390B3F2 | Diagnostic/error path, code 0x122 |
| 5, 25 | 0x6390B436 | Return without changing the key |

The special branch 0x6390B304 can select key 0x01 when context +0x6844 is nonzero, context +0x6474 equals 0xC2, and byte context +0x6488 equals 3. Its other cases can select 0x37, 0x4E, 0x68 or 0x0B depending on +0x6488/+0x9F0 and the 0x63D2A620 support query. Another guarded branch can write descriptor code 0xA6 when the current value is 0xA4 and specific checks at +0x812 and +0x6858 are clear; that does not make 0xA6 a valid key in the 23-entry provider table.

### Assessment

The upstream native provider test calculates 59.940 fps for accepted key 0x01 (H=619, V=1940, VDNum=1). The actual firmware contains at least two ways to select 0x01: the initial branch when global word 0x6426EBEC equals 0x01, and the later +0x208 branch when +0x6474=0xC2 and +0x6488=3.

This elevates 0x01 from a timing-only candidate to a real capture-context selection candidate. It still does not prove that either condition corresponds to the user-facing 1920x1080 59.94p movie setting. The semantic owners of those context/global fields remain unknown, and 0x6390C760 calls the second key routine after the first initialization. The final key used by stock HD59.94 recording is not yet confirmed.

The next offline gate is to identify the context-field writers/owners and recover the separate global-state-to-key table from a legitimate static source. Then the final accepted key can be tied to the AVC HD59.94 row and its geometry record.




## 13. Provenance of capture-context +0x6474 and +0x6488

The writer for these fields is now statically identified. Capture setup routine 0x638D8EC4:
- calls 0x6394FA78 at 0x638D8F16, which returns global object address 0x643D85EC (PC-relative literal at 0x6394FA80 is 0x00A88B6E);
- retains that object pointer in r5;
- at 0x638D8F6E forms destination r0 = context +0x6474 and passes r1 = r5;
- calls 0x63D74318 at 0x638D8F74.

The helper 0x63D74318 loads source_record = *(pointer *)(r1 +0x5C) and copies a packed parameter block into the output destination. The specific field mapping is:
- output +0x00 (capture context +0x6474) <- source_record +0x00, 32-bit;
- output +0x14 (capture context +0x6488) <- source_record +0x5E, byte;
- output +0x15 (capture context +0x6489) <- source_record +0x5F, byte.

The surrounding helper also copies source fields at +0x08/+0x10/+0x54/+0x58/+0x64/+0xBC/+0xC0/+0xC4/+0xC8/+0xCC..+0xD1/+0xB1..+0xB7 to other offsets in the capture-context subrecord. Thus, +0x6474/+0x6488 are part of a structured copied record, not isolated immediate assignments.

The global object returned by 0x6394FA78 resolves to VA 0x643D85EC. Its +0x5C pointer slot at VA 0x643D8648 contains zero in the supplied av-cam.bin bytes. The pointed-to parameter record is consequently not present/resolved in this static image. No live RAM read was performed. Other callers use the same 0x6394FA78 base accessor for different fields, but the current trace has not identified the code that initializes this particular +0x5C pointer slot.

The later key recalculator 0x6390B29C requires the copied word at context +0x6474 to equal 0xC2 and byte +0x6488 to equal 3 before selecting key 0x01. A separate observer at 0x6390C760 reads the same pair, and 0x63911E3A also tests the word at +0x6474. The logger/helper at 0x63E2023A passes bytes +0x6488 and +0x6489 as separate arguments to 0x63B95474.

This maps field provenance but not semantics. Until the +0x5C pointer and source-record values can be resolved from a legitimate static artifact, we cannot say that the C2/3 combination denotes stock HD59.94 or any particular movie UI selection.




## 14. Native receiver geometry cross-check: no 6K-class profile at 59.94

A separate ZV-E10 native software test executed the original CamCore profile lookup at 0x6377F690 and GetArcFrame at 0x637714D0 for all 23 initialized sensor-mode keys. The test covered 736 profile lookups (23 × 32 format selectors) and 46 GetArcFrame calls (split=0/1 per key). The result records mocks=[], cadence_measured=false and pixel_buffers_identified=false. The associated report MD5 cdcae9d4fdbf66a33704a4c7564e346d matches the MD5 of the exact uploaded av-cam.bin in this branch.

The 59.940-fps accepted provider keys all resolve to nonsplit active rectangles:

| Key | Active rectangle | split=0 | split=1 |
|---:|---:|---|---|
| 0x01 | 1996 × 570 | success | status 11 |
| 0x03 | 1996 × 800 | success | status 11 |
| 0x44 | 1996 × 1332 | success | status 11 |
| 0x05 | 1996 × 1122 | success | status 11 |
| 0x0F | 1024 × 684 | success | status 11 |
| 0xB2 | 1996 × 1122 | success | status 11 |

The larger receiver geometries appear on slower profiles:
- 0x1F at 23.976 fps: split geometry 6000 × 3376.
- 0x89 at 25.000 fps: split geometry 6000 × 3376.
- 0x13 and 0xB4 at 29.970 fps: split geometry 4896 × 2760.
- 0xB5 at 23.976 fps: split geometry 4896 × 2760.

The separate native movie-parameter query reports compress_type=3 and VDNum=2 for 0x1F, 0x89, 0x13, 0xB4 and 0xB5; it reports compress_type=0 and VDNum=1 for 0x05, 0x07 and 0x0F. These fields are reported verbatim and are not relabeled as ADC bit depth.

This is strong negative evidence for the requested 6K-to-1080p59.94 path within the stock native sensor/receiver profile set: every provider key that calculates to 59.94 fps uses an active rectangle no wider than 1996 pixels, while the 6000 × 3376 split geometry appears at 23.976/25 fps and the 4896 × 2760 split geometry at 29.970 fps. A Cine422-style encoder-format patch alone cannot create the missing 6K receiver profile. A custom sensor/receiver/DFE configuration would be an additional engineering project, not an offset substitution already supported by current evidence.

The result does not establish physical cadence, pixel-buffer ownership/layout, or which sensor key the stock 1080p59.94 menu selects. Key 0x05 is especially relevant because it appears in the native movie-parameter query and returns 1996 × 1122 at a derived 59.94 fps, but its user-facing menu label remains unproven. This is the current boundary of the claim.



### Native movie Mwrap configuration check

The upstream ZV-E10 verifier also executes the original Mwrap constructor, header application, and script executor for five explicit sensor/drive-mode cases. Key 0x05 (drive 0x17) is accepted and applies a native movie Mwrap configuration with extent 0x909C8, pitch 0x1FC, +0x64 setting 0x2C, +0x68=0x7F0, +0x6C=0 and +0x70=1. Key 0x07 uses the same setting; key 0x0F uses another Mwrap script and the same +0x64=0x2C. The slower split keys 0x1F/0xB5 use +0x64=0x31.

This makes key 0x05 a stronger stock movie-path candidate than timing arithmetic alone, but the verifier explicitly uses test-selected sensor keys. It does not prove that the user-facing 1080p59.94 setting selects 0x05. The Mwrap +0x44/+0x54 getters are transfer counters, not recovered buffer addresses; the test uses counter sentinels and does not recover a frame buffer or pixel content. The Mwrap path therefore strengthens mode-configuration provenance, not physical capture verification.


Reference verifier/results:
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/firmware/zve10-session-2026-11/movie-bayer-audit/verify_receiver_profiles.py
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/firmware/zve10-session-2026-11/movie-bayer-audit/receiver-profile-results.json
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/firmware/zve10-session-2026-11/movie-bayer-audit/verify_movie_native_params.py
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/firmware/zve10-session-2026-11/movie-bayer-audit/movie-native-param-results.json


### AlphaPrism source comparison: no generic 6K-HD bypass

The upstream AlphaPrism source implements the 6K-oversampled-to-1080p mode as a target-specific pipeline change, not an encoder-row-only patch. Its ILCE-6400 and ILCE-7C builds carry nine per-target HD bypass sites covering SSYC memory/compression fields, APL0 bypass and IMOLA chroma/input width. The ILCE-6100 and ILCE-7RM4A branches explicitly compile with `CINE_NO_HD1080`; the ILCE-7M3 has a separate 1080p24/25/30 uncompressed 4:2:2 pipeline rather than the A6400 6K-to-1080 path.

This comparison reinforces the remaining ZV-E10-specific pipeline blocker: although the native 4K AVC/create_ch consumer mapping is now verified, the runtime SSYC fields, APL0 role, and native YC input format are not fully mapped. The native 59.94 receiver profiles also do not contain a 6K-class rectangle. Do not transplant A6400 or A7C addresses, and do not treat the A6100 branch as proof of ZV-E10 behavior.

Source: https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/cine422/cine422.c






## 7. VEF command and PathProcess parameter flow

The follow-up trace in [VEF_COMMAND_FLOW_TRACE.md](VEF_COMMAND_FLOW_TRACE.md) distinguishes `PathProcessPrmAccessor` from `PathProcessPrms`, verifies the accessor singleton/initializer and the `VefPathCmdSetPath` constructor/registration path, and maps the additional `PathProcessPrms` metadata methods invoked by the SetPath adapter.

Important distinctions:
- `0x63761854` is the `PathProcessPrmAccessor` constructor; `0x63761828` is the `PathProcessPrms` destructor. The `PathProcessPrms` constructor is still not located.
- `0x6375E9F0` is the `VefPathCmdSetPath` constructor; `0x63D01D40` is its deleting-destructor wrapper.
- The SetPath handler passes its incoming `PathProcessPrms` argument to adapter `0x63D01E14`, which queries additional virtual methods on that object. The setter caller for `PathProcessPrms.this+0x0c` and the runtime value of the payload's first `u16` remain unresolved.

The validator now checks the new RTTI, vtable, initializer, constructor, registration and adapter anchors. The added VEF-specific byte/vtable assertions were independently executed against the pinned 2.03 image and passed; end-to-end validator execution is still pending.


## 8. Concrete PathProcessPrms constructor and array owner

The VEF parameter wrapper's concrete constructor is now mapped:
- `0x63761AE0` installs the `PathProcessPrms` vtable at address point `0x645863C8` after setting up the `PathProcessPrmsIf` base vtable.
- The base interface RTTI/vtable is `0x645B48E4` / `0x64586318`; the concrete wrapper RTTI/vtable is `0x645B490C` / `0x645863C8`.
- VEF helper `0x63760FE4` constructs six wrappers in an array beginning at context+0x08, using a `0x2F8`-byte stride. The top-level VEF initializer at `0x63761068` calls this helper.
- `0x63761828` remains the destructor; `0x63761854` remains the separate accessor constructor.

The new validator assertions check both RTTI/vtable chains, the constructor's base/concrete vptr setup, the six-iteration loop, constructor call and array stride. These checks were manually executed against the pinned firmware image and passed. They do not identify the caller that fills `PathProcessPrms.this+0x0c`, nor which of the six instances corresponds to a stock movie-recording mode. The full validator has not yet been run end-to-end.
