# ZV-E10 FW 2.03 IMX284 sensor-mode trace

**Status: native provider timing and receiver geometry cross-referenced; the stock 23-key matrix has no 6K-class 59.94-fps profile. User-menu-to-final-key mapping, physical capture, and the YC/SSYC-to-IMOLA path remain unresolved.**

**Target image:** exact uploaded ZV-E10 2.03 av-cam.bin, size 17,289,388 bytes, SHA-256 bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa.

All work described here is offline analysis of the firmware image. No camera connection, RAM write, firmware write, reboot, plugin injection, or deployment was performed.

## 1. IMX284 controller object

The firmware contains a native controller identified by RTTI as:

Camera::Imager::IMX284::C_ImagerCtrl_IMX284

| Item | Target address |
|---|---:|
| Controller global slot | VA 0x6463E068 |
| Getter | VA 0x637AAC18 |
| Constructor | VA 0x637ABBE4 |
| Vtable | VA 0x64588E88 |

The following vtable slots were read from the target image and resolved as Thumb function pointers:

| Vtable offset | Function VA | Observed role |
|---:|---:|---|
| +0x28 | 0x637ACD98 | Native mode setter |
| +0x3C | 0x637ACA24 | Image read request |
| +0x44 | 0x637AD06C | Controller method |
| +0x48 | 0x637AB588 | Controller method |
| +0x6C | 0x637ACEE8 | Stream control |
| +0x98 | 0x637AD310 | Wake |

The vtable entries are target-specific and are now checked by audit_avcam.py against the pinned binary.

## 2. Capture-side wrapper and mode setter

The capture-side wrapper at 0x6390B8FC is ImagerSetMode. It calls 0x637AADD8 and then dispatches through controller vtable offset +0x28 to the native setter at 0x637ACD98.

One observed caller sequence is:

1. 0x638F51B8 builds a capture descriptor through 0x638D02A8.
2. 0x638F51C6 calls the wrapper 0x6390B8FC.
3. The wrapper reaches the IMX284 controller's +0x28 method.

At 0x637ACD98, the setter reads the internal mode ID from descriptor[0]. It rejects zero and IDs above 0xDA. It stores the requested ID at controller object +0x11C. The option byte at descriptor +4 is clamped to 0 or 1 and stored at controller +0x258.

The setter uses helper 0x63D2ABF0 for a table lookup with a 0x17-entry count. That helper linearly scans 32-bit table entries for the requested key and returns an index, or 0xFF if it does not find one. The selected index is stored at controller +0x128, and 0xFF is treated as a lookup failure. The setter then continues through controller and sensor-state routines.

There is a separate special path for internal mode ID 0x11 when a global gate is enabled. It dispatches through a handler at controller vtable +0x100. A target reset routine at 0x63D2B6EE performs ordered receiver-lane / PHY clearing writes for this transition. This marks ID 0x11 as a special controller mode, not as the HD encoder's 59.94p row.

The exact 23-key request table used by this setter is at VA 0x63E784E8. The PC-relative reference at 0x637ACED8 resolves to that address. The search helper 0x63D2ABF0 compares 32-bit request keys and returns the matching zero-based index, or 0xFF when no key is found.

| Index | Accepted key | Index | Accepted key | Index | Accepted key |
|---:|---:|---:|---:|---:|---:|
| 0 | 0x0B | 8 | 0x0A | 16 | 0x1F |
| 1 | 0x37 | 9 | 0x03 | 17 | 0x89 |
| 2 | 0x68 | 10 | 0x44 | 18 | 0x2F |
| 3 | 0x4E | 11 | 0x05 | 19 | 0xB2 |
| 4 | 0x01 | 12 | 0x07 | 20 | 0xB3 |
| 5 | 0x12 | 13 | 0x46 | 21 | 0xB4 |
| 6 | 0x08 | 14 | 0x0F | 22 | 0xB5 |
| 7 | 0x66 | 15 | 0x13 | | |

The key 0xA6 is absent. The setter stores the lookup index at controller +0x128. A missing key is detected as 0xFF and takes the setter's failure return path (return value 2). This means the setter's accepted key set is narrower than its preliminary numeric range check (1..0xDA).

The setter's existence and its lookup behavior are established. The actual mapping from each internal ID to a sensor register profile and physical readout geometry is not yet established.

## 3. Capture-side selector: context+0x790 produces descriptor codes

The helper at 0x6390B4F8 reads selector field context +0x790 and, depending on that selector and related context fields, computes a code that it stores at context +0x504. It also calls 0x638CF8B0 and stores a derived value at context +0x788. The code written to +0x504 is later used as the first word of a separate capture descriptor; it must not automatically be called an IMX284 mode ID.

In the ordinary selector-switch path (the global byte gate at the start of the function is clear), examples from the disassembly include:

| Capture selector at +0x790 | Value selected for context +0x504 |
|---:|---:|
| 1 | 0x52 |
| 2 | 0xA6 |
| 3 | Context-dependent values, including 0xA0, 0x8C, 0x90, 0xB1 and 0x6F |
| Other branches | Include 0xC0 and additional values |

The selector's numeric outputs are therefore capture descriptor codes until their consumer semantics are proven. The critical check below shows that 0xA6 is not one of the 23 keys accepted by the IMX284 profile lookup used by the observed downstream descriptor path. It is not established as a valid IMX284 sensor mode ID, register-profile index, readout geometry or frame-rate setting.

The helper may have additional gate-dependent behavior: when its global byte gate is nonzero, it follows a separate special branch that checks selector value 7. The table above describes the ordinary switch branch, not every possible execution mode.

## 4. ImageParamCapture sync-branch producer

The routine at 0x638DA894 is identified as an ImageParamCapture sync-branch path from its diagnostic strings and code behavior. It reads a branch/state value from context +0x314.

One branch, where the value is 3, selects constant 2 and stores it at context +0x790. The store is at 0x638DA9EE. In the same routine, a field from context +0x1B0 is copied to +0x504 and the derived +0x788 field is updated.

This proves one producer of selector value 2. The caller at 0x638F65FE invokes the selector helper, then loads the resulting context +0x504 value into r11. It passes r11 as descriptor word 0 to 0x638D02A8, then obtains the IMX284 controller and invokes wrapper 0x637AACA8, which dispatches through vtable +0x2C. The descriptor builder at 0x638D02A8 stores its first argument directly at descriptor +0.

The +0x2C method target is 0x63D2B012. It reads descriptor word 0 as a key, retrieves a provider object at controller +0x284, obtains its table pointer and count, and calls the same 23-key search helper 0x63D2ABF0. If the key is not found, the function branches to 0x63D2B19C, which returns 2. Thus, when this caller supplies the selector-derived code 0xA6, the observed +0x2C route misses the 23-key table and takes that failure return. This is a static control-flow result; it is not a claim that a live camera was tested or that every recording mode uses this exact path.

The meaning of Sony ImageRecordSetting value 3 is still unresolved, as are the producer(s) of +0x314 and the full recording-setting call chain. The branch does not by itself prove that it represents stock HD60 recording.

## 5. Readout dispatcher and profile-byte consumers

The target's readout dispatcher helper at 0x63D2A758 selects between two IMX284 virtual methods based on its second argument:
- zero selects controller vtable +0x48 (target function 0x637AB588);
- nonzero selects controller vtable +0x44 (target function 0x637AD06C).

The function signature at 0x63D2A758 is checked byte-for-byte by the read-only validator.

The +0x44 method at 0x637AD06C advances mode state. The requested key is held at object +0x11C; the current mode is stored at +0x120 and the previous mode at +0x124. The setter's table lookup index is stored at +0x128, and the transition copies that profile byte to +0x129. The profile byte is therefore distinct from the requested key.

The controller constructor at 0x637ABBE4 initializes a provider subobject at controller +0x3C4, then stores its address in controller +0x284. It passes a count of 0x17 and the key table address 0x63E784E8 to the provider initializer. The provider's vtable at 0x64588FB0 has these indexed record accessors:

| Provider vtable offset | Function | Provider object base pointer | Record stride | Record kind |
|---:|---:|---:|---:|---|
| +0x14 | 0x637AD4C8 | +0x10 | 0x30 | Header record |
| +0x18 | 0x637AD4F0 | +0x14 | 0x78 | Timing record |
| +0x1C | 0x637AD518 | +0x18 | 0x38 | Geometry record |
| +0x20 | 0x637AD540 | +0x1C | 0x14 | Auxiliary record |
| +0x24 | 0x637AD568 | +0x20 | 0x08 | Auxiliary record |

The methods check the requested index against provider +4 (count) and can return a null/empty-record fallback when the index is out of range or the optional argument requests it. Their entry signatures and the provider vtable slots are now checked by the read-only validator.

The consumers at 0x637AC228, 0x637AC314 and 0x637AC3B4 call provider vtable +0x14, so they read the 0x30-byte **header** records, not the timing or geometry records. For example, 0x637AC3B4 reads header byte +0x1B and uses values 0x0B, 0x0C and 0x0E to set controller flag +0x41B based on its separate numeric argument. This is a header-record consumer; it does not by itself identify a sensor crop or output raster.

The +0x2C descriptor builder at 0x63D2B012 uses the same provider's +8 key-table pointer and +4 count to resolve a descriptor key to an index. The +0x28 setter also uses the 23-key table. These are distinct controller APIs, and neither API alone proves that the request key numerically identifies a specific entry in the separate sensor register arrays at 0x645BC738 / 0x645BC804.

## 6. Native IMX284 register-profile arrays and packed pool

The target image contains two mode-pointer array structures:
- first array at VA 0x645BC738;
- second array at VA 0x645BC804.

The first four 32-bit values in the target are:

| Array | Entry 0 | Entry 1 | Entry 2 | Entry 3 |
|---|---:|---:|---:|---:|
| 0x645BC738 | 0x646187DE | 0x646187DE | 0x646186FA | 0x64618642 |
| 0x645BC804 | 0x6449ACE8 | 0x6461879A | 0x646188B2 | 0x6461879E |

The first array's values point into the native register-data region. The second array begins with 0x6449ACE8, so its entries must not be assumed to be a uniform list of pointers into the same pool without tracing its consumer and representation.

The related packed register-write pool is identified in the upstream ZV-E10 sensor analysis as (u16 register, u16 value) records spanning VA 0x6461861E through 0x64618916. The first 16 bytes in the target at 0x6461861E are:

1a 00 00 00 2e 00 0a 00 11 00 18 00 76 09 04 00

The mode-pointer array and pool anchors are now checked directly against the pinned ZV-E10 2.03 binary. Their use as IMX284 register resources is also described in the ZV-E10 sensor-pipeline research references listed below.

Additional Mode-1 evidence is available in the upstream ZV-E10 sensor-pipeline work: array 0x645BC738 is used for a frame-synchronous Mode-1 sequence; it references 0x646187DE twice and then 0x646186FA for the third 0x0832 stream-latch write. The separate Mode-1 live-view setup is documented as a 1996x1122 active crop with 2016-pixel stride. That describes the Mode-1 live-view path only. It does not resolve the selector-derived code 0xA6, which fails the observed 23-key descriptor lookup when supplied by the 0x638F65FE caller.

### What this does and does not prove

The mode arrays and packed register pool are real target resources. The profile-byte consumers show how the IMX284 controller routes a profile index through a provider object. The +0x28 path now has a mapped 23-key lookup, and the +0x2C descriptor path is shown to reject 0xA6 when passed by the observed caller. The chain from a valid accepted key, through the resulting profile byte/provider object, to a specific sensor-register array and physical readout geometry is still not mapped end-to-end.

No evidence connects selector-derived descriptor code 0xA6 to:
- 6000-pixel-wide or 6000x4000 sensor readout;
- a 16:9 full-width sensor scan;
- 1920x1080 at 59.94p;
- a 10-bit 4:2:2 output mode; or
- the YC/SSYC/IMOLA input configuration modified by Cine422.

The separate 60000/1001 timing observed in DFE/LiveView material must not be treated as proof of movie-recording sensor timing.

## 7. Native provider construction and timing cross-check

A separate ZV-E10 reverse-engineering reference executes the original firmware's concrete IMX284 constructor and provider initializer in an offline ARM/Unicorn harness. This provides stronger evidence about the per-key records than reading the static ROM templates alone.

The harness sequence is:
1. Run concrete driver constructor 0x637ABBE4.
2. Confirm provider object at driver +0x284 (the provider subobject is constructed at driver +0x3C4), with vtable 0x64588FB0, count 0x17, and key list 0x63E784E8.
3. Call native provider initializer 0x63D2B564 with InitParam at driver +0x134. The upstream report explicitly corrects an earlier fixture mistake: driver +0x28C is a different record and is not the valid initializer input.
4. The provider initializer iterates 23 entries through 0x63D2B532 and per-entry constructor 0x637AE700. Native getters return the 0x30-byte header, 0x78-byte timing record, and 0x38-byte geometry record for each key.

The provider object words recorded by the upstream harness include these important fields:

| Provider offset | Value | Observed use |
|---:|---:|---|
| +0x00 | 0x64588FB0 | Provider vtable |
| +0x04 | 23 | Entry count |
| +0x08 | 0x63E784E8 | 23-key request/sensor-mode list |
| +0x10 | 0x6426B804 | Writable 0x30-byte header records |
| +0x14 | 0x6426BC54 | Writable 0x78-byte timing records |
| +0x18 | 0x6426C71C | Writable 0x38-byte geometry records |
| +0x24 | 0x63EB3D4C | Common clock record (divisor value 72 at +2) |
| +0x30 | 0x63E77968 | ROM source table used during per-entry construction |
| +0x34 | 0x63E77E14 | Separate ROM source table used during per-entry construction |
| +0x38 | 0x63E78880 | 23-entry native H-period source, 0x18-byte stride |

This offset table is cross-checked against the provider words in the upstream native execution log. In particular, 0x63E77E14 is provider +0x34, not +0x30. The provider has additional source fields at +0x1C/+0x20/+0x28/+0x2C/+0x3C and derived fields at +0x40/+0x44/+0x48; their semantics are not needed to read the timing summary below and should not be guessed from the pointer values alone.

### Native timing results for the 23 accepted keys

The upstream verifier calls the native fractional-H helper 0x63D2B4BA, combines its result with native V and the header's VDNum, and derives a frame period. Time units are interpreted as microseconds; that interpretation is cross-checked against standard NTSC/PAL-like rates, but no physical frame cadence was measured.

| Key | Drive mode | Native packet bits | H | V | VDNum | Derived rate |
|---:|---:|---:|---:|---:|---:|---:|
| 0x0B | 0x16 | 14 | 1260 | 4148 | 1 | 13.776 fps |
| 0x37 | 0x2B | 14 | 1260 | 4148 | 1 | 13.776 fps |
| 0x68 | 0x58 | 8 | 831 | 4148 | 1 | 20.888 fps |
| 0x4E | 0x47 | 8 | 831 | 4148 | 1 | 20.888 fps |
| 0x01 | 0x15 | 12 | 619 | 1940 | 1 | 59.940 fps |
| 0x12 | 0x1B | 12 | 619 | 970 | 1 | 119.880 fps |
| 0x08 | 0x3F | 12 | 546 | 550 | 1 | 239.760 fps |
| 0x66 | 0x56 | 12 | 546 | 550 | 1 | 239.760 fps |
| 0x0A | 0x1A | 12 | 546 | 550 | 1 | 239.760 fps |
| 0x03 | 0x1E | 12 | 619 | 1940 | 1 | 59.940 fps |
| 0x44 | 0x38 | 12 | 619 | 1940 | 1 | 59.940 fps |
| 0x05 | 0x17 | 12 | 840 | 1430 | 1 | 59.940 fps |
| 0x07 | 0x18 | 12 | 858 | 1750 | 1 | 47.952 fps |
| 0x46 | 0x3A | 12 | 546 | 1100 | 1 | 119.880 fps |
| 0x0F | 0x1C | 12 | 1232 | 975 | 1 | 59.940 fps |
| 0x13 | 0x00 | 8 | 840 | 1430 | 2 | 29.970 fps |
| 0x1F | 0x04 | 8 | 862 | 1740 | 2 | 23.976 fps |
| 0x89 | 0x68 | 8 | 827 | 1740 | 2 | 25.000 fps |
| 0x2F | 0x1D | 14 | 1260 | 4835 | 1 | 11.819 fps |
| 0xB2 | 0x91 | 12 | 938 | 1280 | 1 | 59.940 fps |
| 0xB3 | 0x92 | 12 | 1173 | 1280 | 1 | 47.952 fps |
| 0xB4 | 0x93 | 8 | 840 | 1430 | 2 | 29.970 fps |
| 0xB5 | 0x94 | 8 | 1050 | 1430 | 2 | 23.976 fps |

“Native packet bits” is the output of the separate MIPI packet-type decoder in the reference analysis. It must not be renamed sensor ADC precision or bit depth without further evidence. H/V and the derived timing are per-key values; identical frame rate does not mean the entries use identical sensor configuration.

### What this establishes for the 1080p59.94 question

There are several accepted provider keys whose native timing calculation is 59.940 fps: 0x01, 0x03, 0x44, 0x05, 0x0F and 0xB2. This is a meaningful candidate set, but the native provider test does not say which key is selected by the stock ZV-E10 1920x1080 59.94p movie setting. It also does not establish the active image dimensions, whether the readout is full width, or whether the output is oversampled.

The same upstream sensor-mode normalization/resource test examines input IDs 1..0xDA. For code 0xA6, the value remains 0xA6 after normalization, converts to drive mode 0x80, and the default resource lookup returns zero. A non-null family lookup can be a fallback and is not a supported-mode test. This is independent corroboration that 0xA6 does not resolve to a default sensor/DFE resource in that path. It does not rule out runtime overrides or a different caller path.

The native provider test is static ARM execution with logger and atexit boundaries intercepted and memcpy/memset implemented by the harness. It performs no sensor transfers and measures no physical cadence. The upstream result artifacts are useful cross-checks, but I have not independently re-run that harness against the pinned SHA-256 image in this isolated Cine422 branch. The local branch validator still checks the exact uploaded image's 23-key table and IMX284 code/data anchors.

References:
- Provider verifier: https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/firmware/zve10-session-2026-11/movie-bayer-audit/verify_imager_provider.py
- Provider results: https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/firmware/zve10-session-2026-11/movie-bayer-audit/imager-provider-results.json
- Provider log: https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/firmware/zve10-session-2026-11/movie-bayer-audit/imager-provider-log.txt
- Sensor-mode/resource verifier: https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/firmware/zve10-session-2026-11/movie-bayer-audit/verify_sensor_mode_map.py
- Sensor-mode results: https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/firmware/zve10-session-2026-11/movie-bayer-audit/sensor-mode-results.json

## 8. Capture-context mode-key producers and later recalculation

The previous selector investigation focused on 0x6390B4F8, but the general capture setup has a separate key-initialization path. Its direct caller is 0x638FFEAE:

1. The caller performs setup and, on some branches, consults context +0x200 / +0x208 and helper 0x638D1F14.
2. It calls 0x6390B214 to initialize context +0x504.
3. It then calls 0x6390C760 with the same context and a flag.
4. During that later routine, 0x6390B29C is called at 0x6390C89E and can recalculate context +0x504 again.

Therefore, the value produced by 0x6390B214 is not necessarily the final key used by subsequent sensor setup. The later recalculation must be included when tracing a selected capture/movie mode.

### Initial key selection at 0x6390B214

The function reads context +0x6844 and then follows these paths:

- If context +0x6844 equals 7, it writes key 0x2F directly.
- Otherwise it calls 0x63D8A0A4. If that helper reports no status-backed override, 0x6395B074 derives a key from context +0x208, +0x794 and +0x9F0.
- If a status-backed path is active, it calls 0x637B5904 to classify the global state word at VA 0x6426EBEC.

The classifier's exact code-level result is:

| Global word at 0x6426EBEC | Return from 0x637B5904 |
|---|---:|
| 0x01 | 3 |
| 0x09 or 0xBB | 2 |
| 0x31..0x37 | 1 |
| 0xEE, 0xEF or 0xBC | 1 |
| 0xFD..0xFF | 1 |
| Other values | 0 |

When the classifier returns 3 (the observed case for global word 0x01), 0x6390B214 selects key 0x01. When it returns 1 or 2, it calls 0x637B5970, which may translate the global word to a key through a separate controller-owned lookup table. A failed translation writes zero; other unsupported states take a diagnostic/default path. The status categories are observed values only; the semantic name of the global state has not been established.

The secondary translation path is structurally mapped:
- 0x63D2B92E obtains the IMX284 controller and calls vtable +0x94 (target 0x637AB004).
- The returned table object contains a count at +0x08 and a pointer to 0x18-byte records at +0x0C.
- 0x637B2B40 scans those records for the global state code at record +0x04.
- 0x63D2B92E reads the translated sensor-key value from the matching record +0x14.

The vtable +0x94 getter resolves a pointer through VA 0x6464553E. That pointer slot is outside the byte extent of the supplied av-cam.bin (the image ends at VA 0x646430AC), so the actual runtime table records are not present in this static image. The global-state-to-key mapping therefore remains unresolved without the separately loaded data object or another legitimate static source. No camera/runtime memory was accessed to fill this gap.

If 0x63D8A0A4 reports the status-free fallback, 0x6395B074 uses context +0x208, +0x794 and +0x9F0. Its directly observed returns include:
- context +0x208 == 0x1B -> key 0x35;
- +0x208 == 0x21 -> key 0x6F;
- +0x208 == 5 -> key 0x0C;
- if +0x9F0 == 2: +0x794 == 0 -> 0x4E; +0x794 == 1 -> 0x4F; otherwise it logs and falls back to 0x4E;
- otherwise: +0x794 == 1 -> 0x35; +0x794 == 2 -> 0x17; other values -> 0x0B.

An optional override is then read from a separate object referenced through GOT slot 0x6463CC24; byte object +0x86, when nonzero, replaces context +0x504. The object's semantic identity is not resolved here. Finally, 0x6390B214 normalizes the selected value through 0x638CF8B0 and stores the result at context +0x788.

### Secondary key selection at 0x6390B29C

The routine 0x6390B29C switches on context +0x208 using a 34-entry Thumb jump table at VA 0x6390B2C0. The table groups are:

| Context +0x208 values | Branch | Observed behavior |
|---|---|---|
| 0, 3, 23, 28 | 0x6390B304 | Special branch; may assign keys based on context +0x6844, +0x6474, +0x6488 and +0x9F0 |
| 1, 2, 7, 8, 9, 19, 20, 24, 26, 27, 31, 32, 33 | 0x6390B3AE | May replace current key 0x0B / 0x35 with 0x68 / 0x69 after support query |
| 4, 6, 10..18, 21, 22, 29, 30 | 0x6390B3F2 | Diagnostic/error path (code 0x122) |
| 5, 25 | 0x6390B436 | Return without changing key |

The special 0x6390B304 branch has a key-0x01 case: when context +0x6844 is nonzero, context +0x6474 equals 0xC2, and byte context +0x6488 equals 3, it writes key 0x01 to context +0x504. Other subcases can choose 0x37, 0x4E, 0x68 or 0x0B depending on +0x6488, +0x9F0 and the 0x63D2A620 support query. The 0x68/0x69 adaptation branch also uses 0x63D2A620 to check availability before storing its proposed key.

The 0xA6 code is also written in a separate branch when the current key is 0xA4 and specific guards on context +0x812 and +0x6858 are clear. It remains a special descriptor code without a matching entry in the 23-key provider table or a default resource in the separate native sensor-mode map; it must not be interpreted as a proven HD or full-sensor mode.

### Source of the +0x6474 / +0x6488 fields: structured copy is now mapped

The earlier read sites are not the only evidence for these fields. A capture-setup routine beginning at 0x638D8EC4 copies a parameter block into the capture context through helper 0x63D74318.

The call path is:
1. At 0x638D8F16, the setup routine calls 0x6394FA78. This small accessor returns the address 0x643D85EC, derived from its PC-relative literal at 0x6394FA80 (word 0x00A88B6E).
2. The returned address is retained in r5.
3. At 0x638D8F6E, it prepares destination r0 = context + 0x6400 + 0x74 (context + 0x6474), with r1 = r5.
4. It calls 0x63D74318.
5. The helper reads a pointer from [r1 + 0x5C], then copies multiple source fields into the destination record.

The two fields relevant to the key-selection condition are copied as follows:

| Destination | Helper operation | Source |
|---|---|---|
| context +0x6474 | 32-bit store at destination +0 | 32-bit word at source_record +0x00 |
| context +0x6488 | byte store at destination +0x14 | byte at source_record +0x5E |
| context +0x6489 | byte store at destination +0x15 | byte at source_record +0x5F |

Here source_record = *(pointer *)(0x643D85EC + 0x5C). Therefore, context +0x6474 is the first word of this indirect settings record, and context +0x6488 is its byte at +0x5E. The adjacent byte +0x6489 comes from source_record +0x5F and is used by another nearby branch.

This directly explains how the values are populated into the context object. It does not yet identify the class/name of the source record or which user-facing setting writes its contents. The pointer slot at address 0x643D8648 (global object +0x5C) is all zero in the supplied av-cam.bin image, so the pointed-to record is not recoverable from this static image alone. No live camera RAM was read to obtain it.

The key-0x01 special branch in 0x6390B29C specifically requires:
- context +0x6474 == 0xC2; and
- byte context +0x6488 == 3.

This branch then writes key 0x01 to context +0x504. The fields are now known to be copied from a structured record, but their recording-setting semantics are still unconfirmed. This strengthens the provenance of the key-selection condition without proving that the condition corresponds to stock HD59.94.

### Why key 0x01 is now a candidate, not a conclusion

The upstream native provider execution calculates 59.940 fps for accepted key 0x01 (H=619, V=1940, VDNum=1). The target firmware shows two routes that can select that key: the initial status branch when the global word at 0x6426EBEC equals 0x01, and the later +0x208 special branch when +0x6474=0xC2 and +0x6488=3.

This is stronger than a mere timing-table coincidence, but the fields +0x208, +0x6474, +0x6488 and the global status word have not been semantically tied to the user-facing 1920x1080 59.94p recording option. Also, 0x6390C760 invokes the secondary key routine after the initial 0x6390B214 path, so a later branch can overwrite the first key. Key 0x01 is therefore a **59.94-fps sensor-profile candidate**, not a confirmed stock HD59.94 selection.

The context-field writer is now mapped to the structured copy helper 0x63D74318 and its source pointer slot at 0x643D8648. The next offline gate is to identify who initializes that source pointer/record and recover the separate global-state-to-key lookup records. Only then can the candidate key be associated with the stock HD59.94 encoder row.



## 9. Native receiver geometry cross-check: stock 59.94 profiles are not 6K

I found a ZV-E10-specific native receiver-profile test that executes the original CamCore lookup at 0x6377F690 and the original GetArcFrame routine at 0x637714D0. The test was run against the same av-cam.bin build: its report MD5 is cdcae9d4fdbf66a33704a4c7564e346d, which independently matches the uploaded image used by this branch (SHA-256 bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa).

The upstream verifier executes 736 native profile lookups (23 initialized sensor-mode keys × 32 format selectors) and 46 original GetArcFrame calls (split flag 0/1 for every key). Its result marks mocks=[], cadence_measured=false and pixel_buffers_identified=false. The split-frame path expands rectangles using 0x63D07026 and merges them using 0x63D06F98. This is native software/geometry evidence, not a sensor capture or pixel-buffer test.

### Local byte-level cross-check against the uploaded image

On 2026-12-13, I reloaded the uploaded 17,289,388-byte av-cam.bin and independently rechecked its SHA-256 (bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa). I also verified the four receiver code-entry signatures at 0x6377F690, 0x637714D0, 0x63D06F98 and 0x63D07026, plus the SHA-256 of each 0x100-byte receiver-profile block listed in audit_avcam.py. All 4 code signatures and all 9 profile-block hashes matched the expected values.

This confirms that the upstream receiver-profile evidence refers to the exact uploaded firmware bytes, rather than a similarly named or nearby firmware build. It is a byte-level check only: I did not independently rerun the upstream Unicorn harness, so the timing/geometry rows above remain cross-referenced native-emulation results, not a new execution performed in this branch.

### Every 59.94-fps provider candidate

The provider timing calculation identifies six accepted keys at 59.940 fps. The native GetArcFrame results for each are:

| Key | Active rectangle | Split=0 | Split=1 |
|---:|---:|---|---|
| 0x01 | 1996 × 570 | success | status 11 |
| 0x03 | 1996 × 800 | success | status 11 |
| 0x44 | 1996 × 1332 | success | status 11 |
| 0x05 | 1996 × 1122 | success | status 11 |
| 0x0F | 1024 × 684 | success | status 11 |
| 0xB2 | 1996 × 1122 | success | status 11 |

All six use the nonsplit receiver path. None returns a 6000-pixel-wide geometry, and none succeeds through the split profile request in this test. Key 0x05 is additionally included in the separate native movie-parameter query: that query returns compress_type=0 and VDNum=1 for key 0x05. This makes it an especially relevant movie-path candidate, but the result does not label it as the user-facing 1920×1080 59.94p menu setting.

### Native Mwrap movie-output configuration cross-check

The same upstream ZV-E10 research also executes the original movie Mwrap constructor (0x637A2608), header-application routine (0x63D24FC8), script executor (0x637A6C24), and report getters. It covers five explicit sensor/drive-mode test cases, with two counter sentinels each; only logging is mocked. The script tests show that key 0x05 is accepted by a native movie-output configuration path, although they do not identify which user-facing recording menu option selected it on a physical camera.

| Sensor key | Drive mode | Mwrap script table | Extent field | Pitch field | +0x64 setting | +0x68 | +0x6C | +0x70 |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 0x05 | 0x17 | 0x63E72740 | 0x909C8 | 0x1FC | 0x2C | 0x7F0 | 0 | 1 |
| 0x07 | 0x18 | 0x63E72740 | 0x909C8 | 0x1FC | 0x2C | 0x7F0 | 0 | 1 |
| 0x0F | 0x1C | 0x63E71264 | 0x11AC50 | 0x5F8 | 0x2C | 0x17E0 | 0 | 1 |
| 0x1F | 0x04 | native script from owner+0x38 | 0x27F060 | 0x2F8 | 0x31 | 0x17C0 | 1 | 0 |
| 0xB5 | 0x94 | native script from owner+0x38 | 0x20CBA0 | 0x2F8 | 0x31 | 0x17C0 | 1 | 0 |

For the 0x05 / 0x07 pair, the native script is 0x63E72740. For 0x0F it is 0x63E71264. The 0x2C setting is the same Mwrap setting associated in the source analysis with the 12-bit imager configuration; the slower split-profile 0x1F / 0xB5 cases use 0x31. These values are Mwrap/transfer configuration fields, not direct proof of ADC precision or decoded pixel packing.

The Mwrap test expressly treats +0x44/+0x54 as transfer counters (tcnt), not frame addresses. Counter values are supplied as sentinels. No DDR pixel buffer, frame content or physical cadence is recovered. This is evidence of a native movie-output configuration path, not a verified movie capture.

Reference:
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/firmware/zve10-session-2026-11/movie-bayer-audit/verify_movie_mwrap_scripts.py
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/firmware/zve10-session-2026-11/movie-bayer-audit/REPORT.md

### Where the high-resolution profiles appear

The same test resolves the larger active rectangles on other, slower keys:

| Key | Provider-derived rate | Active rectangle | Split path |
|---:|---:|---:|---|
| 0x1F | 23.976 fps | 6000 × 3376 | split=1 |
| 0x89 | 25.000 fps | 6000 × 3376 | split=1 |
| 0x13 | 29.970 fps | 4896 × 2760 | split=1 |
| 0xB4 | 29.970 fps | 4896 × 2760 | split=1 |
| 0xB5 | 23.976 fps | 4896 × 2760 | split=1 |

The separate native movie-parameter query also returns compress_type=3 and VDNum=2 for keys 0x1F, 0x89, 0x13, 0xB4 and 0xB5; keys 0x05, 0x07 and 0x0F return compress_type=0 and VDNum=1. These are literal native record fields, not conclusions about ADC precision or final encoded output format.

### What this changes for Cine422

This is the strongest evidence so far against the requested stock 6K-to-1080p59.94 path. In the recovered native provider/receiver configuration, every 59.94-fps key resolves to an active rectangle no wider than 1996 pixels (the 0x0F case is 1024 pixels). The 6000 × 3376 split rectangle appears at 23.976 or 25 fps, while the 4896 × 2760 split rectangle appears at 29.970 fps.

Therefore, the existing Cine422-style encoder input changes alone cannot create a 6K sensor/receiver stream at 59.94 fps. A 6K60 port would need an additional, presently unidentified sensor/receiver/DFE mode configuration and a valid throughput path. This result does not prove that a custom sensor mode is physically impossible, but it does mean the stock 23-key profile data does not supply one.

The test does not measure real camera cadence, prove that any one key is selected by the stock 1080p59.94 menu, or identify actual pixel buffers. The remaining UI-to-key link is still required before we can definitively label key 0x05 as the stock HD60 sensor profile.

References:
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/firmware/zve10-session-2026-11/movie-bayer-audit/REPORT.md
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/firmware/zve10-session-2026-11/movie-bayer-audit/verify_receiver_profiles.py
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/firmware/zve10-session-2026-11/movie-bayer-audit/receiver-profile-results.json
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/firmware/zve10-session-2026-11/movie-bayer-audit/verify_movie_native_params.py
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/firmware/zve10-session-2026-11/movie-bayer-audit/movie-native-param-results.json

## 10. AlphaPrism target matrix: the 6K bypass is hardware/path-specific

The current upstream AlphaPrism `mods/cine422/cine422.c` source explicitly describes mode 3 on ILCE-6400 as “6K-oversampled → 1080p” and implements nine target-specific sites:
- three SSYC memory-type/compression field pairs;
- the APL0 bypass branch;
- IMOLA `input_image_chroma`;
- IMOLA InputBufferWidth ×2.

The ILCE-7C 2.03 build also has its own nine-site HD bypass set, with different addresses and stock fingerprints. The source does not merely patch the encoder rows; it changes the YC/SSYC and downstream IMOLA/APL0 path.

The same source deliberately disables this 1080p bypass mode for ILCE-6100 and ILCE-7RM4A (`CINE_NO_HD1080`). Its ILCE-7M3 branch has a different 1080p24/25/30 uncompressed 4:2:2 path and is explicitly not the A6400 6K-to-1080 bypass. This is important precedent: common AVC row/create_ch layouts do not imply that a camera has the same 6K-to-HD bypass pipeline.

For ZV-E10, this branch has one high-confidence IMOLA chroma setter, but the three live SSYC source fields and the APL0 bypass consumer remain unresolved. More importantly, native receiver-profile emulation shows no 59.94-fps 6K-class receiver geometry in the stock 23-key set. Therefore a ZV-E10 port cannot be treated as a straight substitution of A6400/A7C addresses. It would need a separate, proven sensor/receiver/DFE mode path before adapting the Cine422 YC/IMOLA/encoder changes.

This target-matrix comparison is based on the upstream source's comments, compile-time target blocks and per-target HD1080 site tables, not on a physical ZV-E10 test.

Source:
- https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/cine422/cine422.c
- https://github.com/AlphaPrism-dev/prism-research/blob/main/docs/evidence/0837-cine422-port-a6400-8257.md
- https://github.com/AlphaPrism-dev/prism-research/blob/main/docs/evidence/0841-a7c-203-cine422-silent-wifisync-and-qemu-e2e.md


## 11. Relationship to the AVC encoder table

The independent HD encoder table contains row 10 for 1920x1080 59.94p. That confirms the presence of a native HD59.94 encoder parameter record. It does not tell us which IMX284 internal mode feeds the row, what sensor dimensions are read, or whether a full-sensor oversampled input is available at that frame rate.

Keep these two layers separate:

- IMX284 selector/controller: chooses a sensor-side internal mode and controller profile.
- AVC encoder row: describes output encoding parameters for a raster/frame-rate record.

A matching nominal frame rate at the encoder does not establish an upstream 6K sensor mode.

## 12. Current findings and next offline gates

Established:
- The exact target contains the IMX284 native mode controller and the capture-side selector.
- Selector value 2 produces descriptor code 0xA6 in the ordinary selector branch; this is not established as a valid IMX284 mode key.
- The general capture-context initializer 0x6390B214 and later recalculator 0x6390B29C can select accepted keys independently of the 0xA6 selector-query route.
- Key 0x01 is a native 59.940-fps profile candidate, and two context-dependent branches can select it; its relationship to the stock HD59.94 UI choice remains unproven.
- The ImageParamCapture sync-branch routine can write selector value 2.
- The sensor setter accepts internal IDs 1 through 0xDA and resolves them through a target-side lookup.
- The native HD encoder table separately contains a 1080p59.94 record.

Unresolved:
- The meaning of branch/state value 3 at context +0x314.
- The semantic meaning of global state word 0x6426EBEC, context +0x208, and the source-record fields copied into context +0x6474/+0x6488.
- The runtime entries of the separate global-state-to-key table returned through IMX284 vtable +0x94.
- Whether key 0x01 (or another 59.94-fps key) is the final key selected by stock 1080p59.94 recording after the later 0x6390B29C recalculation.
- The mapping from accepted IMX284 keys to provider profile records, sensor-register arrays and readout dimensions.
- Whether that selected sensor output feeds the YC/SSYC/IMOLA path used by Cine422.
- Whether the complete sensor-to-encoder path sustains 59.94 frames per second.

Next offline work:
1. Trace the source-record owner and initialization path behind global object 0x643D85EC +0x5C, and identify the semantics of the +0x6474/+0x6488 source fields; also resolve context +0x314 and +0x208.
2. Recover the global-state-to-key table returned by IMX284 vtable +0x94 from a legitimate static source, if available.
3. Determine which final accepted key is selected by each stock movie setting, especially HD59.94 and HD50.
4. Decode the geometry records returned by provider vtable +0x1C and connect them to actual sensor readout dimensions.
5. Cross-reference the selected sensor profile with YC/SSYC serializer inputs and the IMOLA open-parameter producer.
6. Only after those links are proven, consider target-specific instruction replay of candidate Cine422 patches.

## References and scope

This trace is target-specific to the uploaded ZV-E10 2.03 av-cam.bin. The IMX284 sensor implementation references and sensor DMA notes in the upstream ZV-E10 reverse-engineering research are useful context, but values from other Sony camera models must not be transplanted.

This document is static research only. It does not claim that a Cine422 port is functional, and it is not an installation guide.


## References for IMX284 register resources

The following ZV-E10-specific reverse-engineering notes document the mode-pointer arrays, packed register pool, native readout dispatch, and Mode-1 trace. The target bytes and addresses were independently cross-checked against the pinned av-cam.bin for this audit:
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/docs/hardware/SENSOR_DMA.md
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/docs/hardware/SENSOR_PIPELINE.md
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/device/zve10_ram_boot/imx284_sensor.h
