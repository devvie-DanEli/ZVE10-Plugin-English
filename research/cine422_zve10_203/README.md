# Cine422 port research: ZV-E10 FW 2.03

**Status: exact-target 4K AVC table structure is now verified and is the primary porting path. The optional 6K-to-1080p59.94 path remains unproven and has strong negative sensor/receiver evidence; no ZV-E10 2.03 patch table or binary exists.**

This work is isolated from the existing ZV-E10 OpenGate implementation and from the separate AlphaPrism OpenGate Path A research branch. It is offline-only. No camera access, live memory writes, firmware writes, or deployment commands are included.

## Reference implementation

AlphaPrism's Cine422 implementation now has:
- ILCE-6400 FW 2.00 and retail 8.2.5.7 builds, including the 6K-to-1080p 10-bit mode.
- ILCE-7C FW 2.03 port with target-specific encoder, SSYC, APL0, and IMOLA sites.
- ILCE-7C FW 2.03 offline Unicorn verification, with a physical camera session reporting that Cine422 loaded and toggled cleanly. This is not proof that every recording mode produced valid footage.

Relevant reference:
- Source: https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/cine422/cine422.c
- A7C 2.03 evidence: https://github.com/AlphaPrism-dev/prism-research/blob/main/docs/evidence/0841-a7c-203-cine422-silent-wifisync-and-qemu-e2e.md
- A6400 retail evidence: https://github.com/AlphaPrism-dev/prism-research/blob/main/docs/evidence/0837-cine422-port-a6400-8257.md

## ZV-E10 2.03 evidence already known

- AlphaPrism research identifies a ZV-E10 2.03 `libmpr.so` dump with SHA-256 `e68436d1c7b5387c96cec4c126e482f52a4da8626b211dc4e9317a988a89674a` (E0867).
- This is not the `av-cam.bin` image required to identify Cine422's encoder rows, SSYC state, APL0 bypass, and IMOLA input format/stride sites.
- The existing OpenGate scanner's pinned ORIL header values are not a validated ZV-E10 2.03 Cine422 profile and must not be reused as one.
- The A7C 2.03 addresses are reference leads only. ZV-E10 2.03 must be independently identified and guarded against its own exact firmware image.

## Required exact-target inputs

Provide these files from the same ZV-E10 FW 2.03 firmware extraction:

1. `av-cam.bin` — required to identify the ORIL header, encoder parameter rows, create-channel rows, and all candidate HD pipeline sites.
2. The extracted DCV files, if the port is to include DCV Soft: `dcv_psf_table_movie.bin`, `dcv_psf_table_movie_4k.bin`, and `dcv_psf_table_movie_bayer.bin`. Alternatively, provide the firmware partition/image containing them (the source research extracted these from `nflasha15`).

The known 2.03 `libmpr.so` hash can be compared locally if the matching file is available, but it is not a substitute for `av-cam.bin`.

## Port sequence

1. Verify exact firmware identity and hashes. Fail closed on any mismatch.
2. Map AVC rows 0..14 and their create-channel counterparts; establish stock bytes and PAL/NTSC variants.
3. Identify the ZV-E10 2.03 equivalents of the A7C 2.03 6K-1080 sites: SSYC state, APL0 bypass, IMOLA chroma/input stride, and any additional target-specific producer/consumer sites.
4. Verify that the relevant sensor readout and pipeline can sustain the requested 59.94p/50p mode. Do not infer frame-rate support from the 6K-to-1080 label alone.
5. Identify and hash the DCV tables if DCV support is included.
6. Build a target-specific Unicorn model using the exact ZV-E10 2.03 image. Test every mode transition, mismatch refusal, OFF restoration, and byte-for-byte restoration.
7. Only after all offline checks pass, prepare a separate review of any possible live validation. This research branch itself must remain non-deployable until then.

## Current boundary

No ZV-E10 2.03 patch offsets, mod binary, or installation instructions are provided by this research scaffold. Do not transplant A6400 or A7C addresses into the ZV-E10. The 6K-to-1080p pipeline is not established for ZV-E10 until the exact target image has been analyzed and its frame-rate path verified.


## Latest static audit

The uploaded ZV-E10 2.03 `av-cam.bin` has now been inspected offline. The partial findings, target-specific candidate addresses, and unresolved gates are recorded in [AVCAM_STATIC_AUDIT.md](AVCAM_STATIC_AUDIT.md). A read-only validator for the exact pinned firmware image is in [audit_avcam.py](audit_avcam.py).

Current status remains **not deployable**: the three ZV-E10 runtime SSYC fields are not yet identified, and the full-sensor 6K-to-1080p59.94 movie path is not yet proven. The candidate code sites must still pass target-specific instruction-level replay and call-path checks.


## ADF YC stocker follow-up

A target-specific static trace now identifies the ProcPinCtrlYc vtable, PinStockerInit / StockEntry paths, GetYcRecordingState, and the ten-entry 0x84-byte stocker ring. See [ADF_STOCKER_TRACE.md](ADF_STOCKER_TRACE.md). The ring is a source-owner lead, not yet proven to be the three Cine422 SSYC source fields. The actual out_pin0_send producer is now identified as an inline block in SystemCmdSysv::Execute: it retrieves native YUVInfo under property key 0x11 and serializes slots 1 and 2, but the source record's backing values and the three Cine422 SSYC patch words remain unresolved.

The ZV-E10 IMOLA input_image_chroma setter is now high-confidence mapped at PA 0x0368C976. Its caller proves the output-buffer offset (request +0x3c), and the open-parameter diagnostic confirms that the store lands at input_image_chroma (request +0x58). The stock instruction forces zero; the reference-style candidate changes it to one. Target-specific replay and recording validation are still outstanding. The 1080p59.94 encoder row is confirmed, but the full-sensor 6K-to-1080p59.94 producer path is not.


## Latest IMOLA data-flow correction

The actual target call path is documented in [AVCAM_STATIC_AUDIT.md](AVCAM_STATIC_AUDIT.md). In brief, 0x6368E848 builds the IMOLA open parameters, calls 0x6368C924 with an output record at request +0x3c, and later passes that same request base to the diagnostic at 0x6368CFFC. The helper's store at 0x6368C978 therefore writes request +0x58, which the diagnostic identifies as input_image_chroma. The instruction at 0x6368C976 currently sets zero. This is a real target-specific chroma setter, not merely a matching offset signature.

The matching IMOLA InputBufferWidth ×2 site remains a candidate pending full function/caller replay. The APL0 site remains an unconfirmed signature candidate. The 0x120-byte VDF key-0x11 input-command properties built through +0xB80/+0xB88/+0xB90 are separate paths and are not the producer's out_pin0_send property source. The actual producer-side key-0x11 retrieval and serializer callsites are now documented and signature-checked; the backing fields and their connection to the ADF YC stocker remain open.


## Exact target inputs: current state

The exact ZV-E10 2.03 av-cam.bin has now been supplied and pinned:
- Size: 17,289,388 bytes.
- SHA-256: bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa.
- ORIL version 4; data VA 0x64560700; data size 0x000D7A20.

The earlier av-cam.bin prerequisite is therefore satisfied for the static Cine422 audit. The three DCV movie-table files remain outstanding if DCV Soft is to be included; they are not required to continue the AVC/IMOLA/sensor-path mapping.

## IMX284 sensor-mode dispatch follow-up

The IMX284 capture-side selector and native sensor-controller setter are now statically mapped. See [IMX284_MODE_TRACE.md](IMX284_MODE_TRACE.md). In particular, selector value 2 produces descriptor code 0xA6 in the ordinary selector branch, and the ImageParamCapture sync branch can set the selector field to 2. The observed downstream +0x2C descriptor API searches a 23-key table that does not include 0xA6, so that caller takes its return-2 miss path. The selector's real-world recording-setting meaning and the reason for this mismatch are unresolved. This must not be described as proof that Cine422 can use a 6K readout at 1080p59.94.

A read-only validator now checks the relevant function signatures and IMX284 vtable entries against the pinned firmware. This adds target-identity protection; it is not an instruction emulator or a proof of runtime recording behavior.


## IMX284 register-profile resources

The follow-up trace now maps the readout-dispatch helper, profile-byte consumers, and target-side register-profile resources at 0x645BC738 / 0x645BC804 plus the packed register pool at 0x6461861E. The Mode-1 array's known live-view use is documented separately from the unresolved ID-0xA6 path. See [IMX284_MODE_TRACE.md](IMX284_MODE_TRACE.md) and the additional section in [AVCAM_STATIC_AUDIT.md](AVCAM_STATIC_AUDIT.md). The validator checks the new target signatures and table anchors. The connection from accepted request keys to provider profile records and actual readout geometry is still open; selector code 0xA6 is not an accepted key in the observed call path.


## IMX284 native provider timing cross-check

An upstream ZV-E10 offline ARM/Unicorn verifier executes the original IMX284 provider construction and returns timing records for all 23 accepted keys. Multiple keys calculate to 59.940 fps, including 0x01, 0x03, 0x44, 0x05, 0x0F and 0xB2, but the reference explicitly does not measure physical cadence or identify which key is used by stock 1080p59.94 movie recording. Its separate sensor-mode/resource check maps selector code 0xA6 to drive mode 0x80 with no default resource. See the cross-reference and limitations in [IMX284_MODE_TRACE.md](IMX284_MODE_TRACE.md). These upstream results have not yet been independently re-run against this branch's pinned SHA-256 image.


## Capture-context mode-key trace

The general capture setup has a distinct key producer at 0x6390B214 and a later recalculator at 0x6390B29C. Both can write context +0x504; the latter is called after the former by 0x6390C760, so the initial result is not necessarily final. Key 0x01 can be selected through two branches and its native provider timing calculates to 59.940 fps, making it a stronger candidate for the stock HD59.94 path. However, the fields that trigger those branches have not yet been tied to Sony's user-facing movie-recording options. The separate global-state-to-key table is also held outside the supplied av-cam.bin extent. See [IMX284_MODE_TRACE.md](IMX284_MODE_TRACE.md) and [AVCAM_STATIC_AUDIT.md](AVCAM_STATIC_AUDIT.md).

The provider accessor map has also been corrected: vtable +0x14 returns 0x30-byte header records, +0x18 returns 0x78-byte timing records, and +0x1C returns 0x38-byte geometry records. Earlier consumers at 0x637AC228 / 0x637AC314 / 0x637AC3B4 call +0x14 and therefore read header records, not timing or geometry.


## Capture parameter-record provenance

The condition behind the candidate key-0x01 branch is now traced to a structured parameter copy. Setup routine 0x638D8EC4 calls 0x63D74318 to copy a record into context+0x6474. The word at +0x6474 comes from source-record+0, and byte +0x6488 comes from source-record+0x5e. The source-record pointer is held at global object 0x643D85EC+0x5c, whose slot is zero in the supplied static av-cam.bin image. The copy helper and field readers are now part of the read-only validator. The source pointer's runtime initializer and the meaning of the record fields remain unresolved, so the C2/3 combination still cannot be labeled as the stock HD59.94 setting. See [IMX284_MODE_TRACE.md](IMX284_MODE_TRACE.md).


## Native receiver-profile result changes the 6K60 assessment

A native CamCore/GetArcFrame test for the exact same firmware build checked all 23 accepted IMX284 keys. Every provider key with a 59.94-fps timing calculation resolves to a nonsplit active rectangle no wider than 1996 pixels: 0x01 (1996×570), 0x03 (1996×800), 0x44 (1996×1332), 0x05 (1996×1122), 0x0F (1024×684) and 0xB2 (1996×1122). The full 6000×3376 split geometry instead appears for key 0x1F at 23.976 fps and key 0x89 at 25 fps; 4896×2760 appears for other 23.976/29.97 keys.

This is strong evidence that the stock native provider/receiver profile set does not contain 6K-class readout at 59.94 fps. It does not identify which key the user-facing HD60 setting selects, measure physical cadence or prove pixel-buffer contents. The new section in [IMX284_MODE_TRACE.md](IMX284_MODE_TRACE.md) records the full caveats and sources; the validator now checks the receiver function signatures and hashes of the corresponding 0x100-byte firmware profile records.


## Native Mwrap path adds evidence for key 0x05

A separate native Mwrap test explicitly constructs movie-output configuration for sensor key 0x05 (drive 0x17), as well as keys 0x07/0x0F and slower 6K-class keys 0x1F/0xB5. Key 0x05 uses Mwrap +0x64 setting 0x2C and resolves to 1996×1122 at the native 59.94-fps timing calculation. This makes it a stronger candidate for the stock HD59.94 path, but the test selected the key as an input and does not identify the physical camera menu choice. The test's +0x44/+0x54 fields are transfer counters, not recovered frame addresses; no pixels or real cadence were measured. The exact target Mwrap routines and script table anchors are now checked by the read-only validator.


## AlphaPrism source comparison

The upstream Cine422 source treats 6K-to-1080p as a camera-specific pipeline mode. A6400 and A7C have their own SSYC/APL0/IMOLA bypass sites; A6100 and A7RM4A explicitly disable the 1080p bypass mode, while A7M3 uses a different uncompressed 1080p path. This reinforces why the ZV-E10 needs its own confirmed sensor/receiver/SSYC/IMOLA path rather than transplanted offsets or encoder-table similarity. See the [upstream implementation](https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/cine422/cine422.c) and the new comparison in [IMX284_MODE_TRACE.md](IMX284_MODE_TRACE.md).


## Local verification of receiver-profile evidence

On 2026-12-13, the uploaded av-cam.bin SHA-256 was rechecked and matched the upstream ZV-E10 sensor-research image. Four native receiver/GetArcFrame code signatures and nine 0x100-byte receiver-profile hashes also matched the pinned image. This independently confirms the firmware identity and static data anchors. It does not rerun the upstream Unicorn mode/geometry tests or establish physical cadence. The native results still indicate that the 59.94-fps profile candidates are at most 1996 pixels wide, while 6000x3376 geometry appears only on slower profiles. See [IMX284_MODE_TRACE.md](IMX284_MODE_TRACE.md).


## SSYC key-0x11 property accessor ownership

The previously unknown owner of the +0xB80/+0xB88/+0xB90 virtual slots used by the VDF key-0x11 payload builder is now identified at the RTTI/vtable level: the target contains a concrete `VDF::SubsystemAccessor` vtable at 0x6458F438 implementing those slots. The slot targets are 0x63DFE5DE, 0x63DFDCC4 and 0x63AE1AA4. The read-only validator now checks the RTTI names, vtable slots, callsites and target signatures. This still does not prove that this VDF payload is the same property map consumed by the separate out_pin0_send SSYC serializer; see [ADF_STOCKER_TRACE.md](ADF_STOCKER_TRACE.md).


## Actual producer-side SSYC source path

The inline `out_pin0_send` block in `VDF::SystemCmdSysv::Execute` is now distinguished from the separate input-command property builders. The producer reads native YUVInfo through MsgAccessor key 0x11 / helper 0x63CE259A, serializes source slots 1 and 2 with 0x6374AE88, and sends via output registration indices 2 and 3. The local validator checks ten corresponding code signatures against the exact uploaded firmware. This establishes code path and callsites, not the live values of the source records or the three Cine422 SSYC patch fields. The +0xB80/+0xB88/+0xB90 SubsystemAccessor vtable finding applies to the separate input-command builders only. See [ADF_STOCKER_TRACE.md](ADF_STOCKER_TRACE.md) and [AVCAM_STATIC_AUDIT.md](AVCAM_STATIC_AUDIT.md).


## VEF YC attachment allocation provenance

The producer-side trace now follows the VEF table-record `+0x28` field into both ImageSizeInfo.unit_type and the native RDV DMM allocator (queue 0x0061003C, command 12). The exercised 1920×1080 and 1280×720 records use unit type 0x295, yc_compress=1 and strip_width=64; the exercised 640×480 record uses 0x295 with compression 0. The metadata builder does not assign the YC bit-depth byte, so these findings do not prove high-bit-depth pixels. Eight VEF/allocator code signatures were added to the read-only validator and checked against the uploaded firmware. The selected source-table record for each stock movie mode remains to be mapped. See [AVCAM_STATIC_AUDIT.md](AVCAM_STATIC_AUDIT.md).


## VEF mode-table selection follow-up

The internal VEF selector values 3 and 4 both resolve to the same 11-record table at 0x645B580C (56-byte stride). Its largest lookup dimensions are 1920×1080; the remaining entries include HD crop variants, 1280×720, 640×480, and 0x294 half-height records. This is a bounded result for this selector table only, not a statement about all VEF tables or all sensor modes.

The VEF::PathManager virtual method at 0x63D04114 passes a dynamic selector read from object+0x14F4 to the selector function. The live writer of that field, and its relationship to camera menu/movie modes, remain unresolved. Static direct selector calls found so far pass 7 and 11; no direct static call with 3 or 4 was identified. Therefore the 3/4 table cannot yet be attributed to the stock 1080p59.94 movie path.

The 11 table records and all selector code/table anchors are now checked by the local read-only validator, including the exact 616-byte table SHA-256. The VEF builder sets strip_width=64 before its compression branch, so even the uncompressed VGA record has that value; it does not establish compressed block size. The builder leaves the YC bit-depth byte untouched. See [AVCAM_STATIC_AUDIT.md](AVCAM_STATIC_AUDIT.md) for the full record map and limits.


## PathProcessPrms: immediate source of the VEF selector key

PathManager's virtual method at 0x63D04114 obtains a payload pointer from a `VEF::PathProcessPrms` object through vtable +0x08, reads the first u16 of that payload, and stores it into PathManager+0x14F4 before calling the VEF table selector. The concrete wrapper's payload pointer is held at object+0x0C; its virtual +0x14 setter writes that pointer. The validator checks the PathProcessPrms RTTI/vtable/getter/setter, the PathManager read/store instructions, and the PathManager vtable entry. This resolves the immediate selector source, but who populates the payload and how its first-u16 keys map to camera menu movie settings are still unknown. Treat selector IDs 3/4, 7 and 11 as internal keys, not UI mode numbers.

## Selector 11 allocation table

A separate selector-11 branch selects an eight-record table at 0x645B492C. It contains a 1920×1080 row with allocation type 0x3FE and HD resize rows using 0x294. This is a useful new candidate to trace, but its semantic purpose and whether any stock movie mode selects it are unresolved. It is not proof of a 6K readout or a Cine422-compatible allocation.

## Static VEF table inventory

The read-only validator now verifies SHA-256 hashes for all eleven selector-table regions identified in this VEF switch, including the conditional tables selected by arguments in modes 6 and 7 and the generic modes-8-to-10 fallback. This is a bounded inventory of this VEF selector, not a claim that the entire firmware has no additional high-resolution path. The maximum lookup geometry across the inventory is 1920×1080. For the selector-3/4 11-record table and selector-11 eight-record table, all key geometry/type fields are also checked. The table inventory does not reveal which record is active in stock movie recording.


## VEF SetPath command now traced into PathManager

The selector key has a caller chain, not just a setter/getter:
- RTTI identifies `VEF::VefPathCmdSetPath`; its vtable method at 0x6375E568 invokes wrapper 0x63D01E14.
- That wrapper dispatches PathManager vtable +0x18 (0x63D04114), passing through the PathProcessPrms-style argument.
- PathManager calls the argument's virtual +0x08 getter, reads the first u16 of its payload, stores the key at `this+0x14F4`, uses it to select a PathProcess object, and passes it to VEF selector 0x63761E68.

This narrows the selector values to internal VEF PathProcess selection keys. It does not turn selectors 3/4/7/11 into movie-menu setting numbers. The payload's producer/populator and mapping to stock movie recording remain unresolved. The validator now checks the command RTTI/vtable/method, wrapper dispatch, PathManager vtable and selector call chain against the uploaded firmware. The full script has not yet been executed end-to-end.


## Selector 7 / 11 PathProcess owners identified

The VEF selector calls are now tied to concrete RTTI/vtable owners:
- Internal selector 7 is emitted by `VEF::PathProcessDowncon` at method 0x6374E3B8. Its four selector-branch tables map HD and SD source lookup sizes to 720×576 or 720×480 valid outputs on 768-pixel canvases, using unit types 0x187 or 0x1B0. This is consistent with an SD downconversion path, not the target 1080p Cine422 path.
- Internal selector 11 is emitted by `VEF::PathProcessMapDownconHd` at method 0x63750ECC. Its eight-record table maps to 1920×1080/type 0x3FE or 1280×720/type 0x294 outputs. This is a separate HD mapping path, but its runtime purpose and whether stock movie recording invokes it are still unresolved.

The validator now checks RTTI/vtable/method/callsite anchors for both classes and all 10 geometry/type rows in the four selector-7 tables. The full script still has not been executed end-to-end. See [AVCAM_STATIC_AUDIT.md](AVCAM_STATIC_AUDIT.md) for record details and evidence limits.


## PathProcess objects are constructed and registered

The VEF initializer at 0x63761068 constructs `PathProcessDowncon` and `PathProcessMapDownconHd`, then passes both objects through the common registration helper (thunk 0x63AE1BA4 → helper 0x63AE6754). The helper stores a registration token, process-object pointer and owner/context pointer in a linked-list node. This confirms both classes are registered parts of the VEF path subsystem, rather than only RTTI/vtable remnants.

The registration token values and their mapping to the u16 `PathProcessPrms` key are still unresolved. Therefore, we still cannot say which path key selects either class, whether either one runs for stock movie recording, or whether selector 11's 0x3FE allocation is movie-related. The read-only validator now checks both constructor callsites, registration calls and helper structure. It remains unexecuted end-to-end.


## PathManager key table now maps keys 7 and 11 to their registered classes

The PathManager +0x08 method installs a static 16-entry object table at 0x645B4898 into `PathManager+0x04`. The SetPath method indexes it using the first u16 in `PathProcessPrms`.

The table and VEF initializer establish:
- Key 7 → object 0x6425762C → `PathProcessDowncon` constructor 0x63760E3C.
- Key 11 → object 0x642572AC → `PathProcessMapDownconHd` constructor 0x63760F44.
- Key 15 aliases key 0 / object 0x642572A8.

This directly connects the PathProcessPrms key to the previously identified classes. It still does not identify which key stock movie recording sends, since the producer of the PathProcessPrms payload and its mapping to camera menu recording modes are unresolved. The validator now verifies the entire 16-entry lookup table hash, both object-address loads, constructor calls and registration callsites. The full script remains unexecuted end-to-end. See [AVCAM_STATIC_AUDIT.md](AVCAM_STATIC_AUDIT.md).


## VEF command flow and PathProcess parameter classes

The SetPath command's construction and adapter path are now traced separately from the PathManager payload lookup. The research distinguishes the `PathProcessPrmAccessor` singleton from the `PathProcessPrms` parameter wrapper, identifies the actual `VefPathCmdSetPath` constructor and registration call, and maps the additional `PathProcessPrms` metadata vtable methods used by its handler. The first setter calls are now classified: four Connect/Disconnect handlers in the VEF and NS_SCALAR_INFRA namespaces write the literal `1` into the wrapper field as a state-transition step. They are not the original producer of a usable mode payload. That producer and the user-facing movie-mode mapping remain open. See [VEF_COMMAND_FLOW_TRACE.md](VEF_COMMAND_FLOW_TRACE.md), [VEF_SETTER_CALLSITE_TRACE.md](VEF_SETTER_CALLSITE_TRACE.md), and the checks in `audit_avcam.py`.

This narrows the command-flow investigation but does not change the 1080p60 conclusion: encoder row 10 exists, but stock 59.94-fps receiver profiles do not show the full-width 6K-class active geometry. No deployable 1080p60 patch is claimed.


The newly added VEF byte/vtable assertions were independently executed against the pinned 2.03 image and passed. The complete validator script has not yet been run end-to-end.


## Concrete PathProcessPrms constructor recovered

The concrete `VEF::PathProcessPrms` constructor is `0x63761AE0`, distinct from the accessor constructor and destructor previously nearby. Its VEF initializer constructs six instances in an array with `0x2F8-byte stride. The new read-only checks cover the base/concrete RTTI and vtables, constructor call, six-count loop and stride. This resolves the constructor gap but not the setter caller or the runtime payload-to-recording-mode mapping. Details: [VEF_COMMAND_FLOW_TRACE.md](VEF_COMMAND_FLOW_TRACE.md).


## PathProcessPrms setter callsites classified

The exact firmware audit identifies four matching Connect/Disconnect call sequences that invoke the PathProcessPrms-shaped vtable slots and store literal `1` through the setter. Their owning command RTTI/vtables and all four byte sequences are now guarded by the read-only validator. These are command-state update paths, not the producer of the mode payload whose first `u16` PathManager reads.

The original payload initializer and its mapping to the stock movie-recording options remain unresolved. Full details: [VEF_SETTER_CALLSITE_TRACE.md](VEF_SETTER_CALLSITE_TRACE.md).


## 4K Cine422 path: exact-target table consumer now mapped

The exact ZV-E10 2.03 image SHA-256 remains pinned. The native 4K AVC rows and the full create-channel table are now mapped to their target-side consumer.

Verified against the pinned image:
- AVC rows 0–5 are type 4, 3840×2160, and carry the stock profile expected by the upstream Cine422 reference.
- The full create-channel table begins at PA `0x03E8EFA4`, has 168 records at stride `0x28), and is directly resolved by the ZV-E10 `config_create_ch_param` code at file offset `0x004377CC`.
- Width/height live at full-record offsets `+0x18/+0x1A`; the six-byte create-channel profile lives at `+0x1C`.
- AVC rows 0–5 each have one unique static six-field content match in create-channel records 0–5 across the 168-entry table. HD rows 10–14 likewise match records 10–14. The runtime caller that builds `config_create_ch_param`'s incoming request from the selected AVC row is still open.
- The 4K records are all 3840×2160. The previous claim that record 5 was 1080p was an offset error and has been corrected in both the documentation and read-only validators.

The detailed instruction trace, record field mapping, hashes, and correction are in [CREATE_CH_GEOMETRY_TRACE.md](CREATE_CH_GEOMETRY_TRACE.md) and [CINE422_4K_ENCODER_TRACE.md](CINE422_4K_ENCODER_TRACE.md).

This closes the main static table-mapping gap. It does **not** prove that reference 4:2:2 values produce correct ZV-E10 recordings. Native YC sample precision, input format/chroma ownership, bitrate safety, and target-specific ARM/Thumb replay remain open. No deployable patch or binary has been prepared, and no camera-side changes were made.

## Existing hires feature vs native 4K Cine422

The repository's existing `zvp_hires` 11-site mode is the separate 4.9K-to-1080p uncompressed UYVY 4:2:2 path. Its `49K_4K_150M` option retains stock 4K 8-bit 4:2:0 and changes bitrate only. Neither is the native 3840×2160 Cine422 mode now under investigation. A separate cross-check verifies all 11 existing hires stock fingerprints against the pinned firmware; this confirms byte identity, not recorded output. See [EXISTING_HIRES_VS_NATIVE_4K_CINE422.md](EXISTING_HIRES_VS_NATIVE_4K_CINE422.md).

## APL0 candidate instruction context

The existing APL0 candidate at `0x639253AC` is now disassembled with its replacement bytes. The proposed replacement forces every nonzero `context+0xE60` selector to `1` and leaves zero unchanged, bypassing the stock secondary six-way selector mapping. Its semantic owner is unresolved, so this remains an unconfirmed candidate and is excluded from any new native 4K Cine422 patch proposal. See [APL0_CANDIDATE_CONTEXT.md](APL0_CANDIDATE_CONTEXT.md).

## Upstream native 4K reference update

The AlphaPrism source pairs six AVC rows and six create-channel records by index for its 4K modes. The ZV-E10's own `config_create_ch_param` table consumer is mapped; its six-record 4K block has unique static key matches to AVC rows 0–5, and its HD block has unique static key matches to rows 10–14. The runtime request-object caller chain is still not proven. The A6100 and A7RM4A variants also retain native 4K Cine422 modes while disabling the separate 6K-to-1080p bypass. See [UPSTREAM_REFERENCE_MATRIX.md](UPSTREAM_REFERENCE_MATRIX.md) and [CREATE_CH_GEOMETRY_TRACE.md](CREATE_CH_GEOMETRY_TRACE.md).

## Native 4K profile candidates and offline model

The six ZV-E10 2.03 AVC rows' stock M/N and IDR/SL arrays now also match the AlphaPrism reference row-for-row. A separate candidate map records the reference-derived 10-bit 4:2:2 All-Intra and 8-bit 4:2:2 profile/channel bytes, with explicit non-deployable boundaries. The reference-only in-memory model reports byte-exact restoration for its three candidate modes; it does not emulate encoder behavior or validate recorded footage. See [NATIVE_4K_CANDIDATE_PROFILE_MAP.md](NATIVE_4K_CANDIDATE_PROFILE_MAP.md) and [model_native_4k_candidates.py](model_native_4k_candidates.py).

## Recording-depth path and YC-format limits

The matching Linux-side MPR library accepts recording-depth enum values named 8-bit/10-bit/12-bit and RecStart copies the selected value into MovieRecParam. Original-instruction tests show that the downstream quality converter selects distinct public identifiers for 10-bit on some quality/color combinations, but 12-bit maps to the same identifiers as 8-bit in all tested cases. This is a configuration-path lead, not proof of true 10-bit YC samples.

The RTOS YC metadata helper maps its source byte +0x36 to a binary 0/1 open-param flag, normalizes compression, and sets input_image_chroma to 0. The matching open-param diagnostic labels those fields but does not define physical pixel layout or prove that 0 means 4:2:2. Earlier Imola capacity values are pixel-count buckets, not packed/padded byte counts. See [MPR_RECORD_DEPTH_AND_YC_INPUT_LIMITS.md](MPR_RECORD_DEPTH_AND_YC_INPUT_LIMITS.md).

## Separate 1080p Cine422 companion-profile investigation

The five native HD encoder rows 10–14 are now checked for their stock L4.2/L4.1 profile bytes and GOP fields. Their matching create-channel records 10–14 are 1920×1080 and have the expected stock signature. The AlphaPrism `CINE_NO_HD1080` builds update these five HD rows to level-specific 10-bit 4:2:2 companion profiles while keeping the separate 6K-to-1080p bypass disabled. This confirms a distinct HD profile family in the reference, but not an independently selectable or working 1080p Cine422 mode on the ZV-E10. A separate reference-only HD candidate is now in [NATIVE_1080_CANDIDATE_PROFILE_MAP.md](NATIVE_1080_CANDIDATE_PROFILE_MAP.md); the in-memory HD model was added but has not been executed in this session.

## AVC request selector and start-segment path mapped

The selector at VA `0x639FB080` now has a direct request-field map: it copies the 0x88-byte IMOLA open request to encoder-object+0x6E4 and compares the copied stream type, dimensions, recording-format ID, progressive flag, frame-rate enum, and quality enum against each AVC table row. The selected row pointer at object+0x7E0 is then consumed by `create_imola_enc_start_segment` at VA `0x639FA7C0`, which copies the chosen row's profile/GOP/control words into the encoder start segment.

A static request-key model against the exact pinned 148-row table produces 17 unique cases: type-4 4K quality 11 selects rows 0/1/4, type-4 4K quality 12 selects rows 2/3/5, type-5 4K quality 11/12 selects rows 37–42, and type-4 1080p quality 13 selects rows 10–14. This verifies the selector key logic against the pinned data; it is not a live camera recording test and the public meaning of stream-type ID 5 remains unresolved. Details and reference fixture provenance are in [AVC_START_PARAM_SELECTION_TRACE.md](AVC_START_PARAM_SELECTION_TRACE.md).

## Candidate table simulations updated

The reference-derived native 4K 10-bit 4:2:0, 10-bit 4:2:2 All-Intra, and 8-bit 4:2:2 profile transformations were independently reproduced in memory against the pinned image. The byte deltas were 48, 78, and 24 respectively; the separate 1080p 10-bit 4:2:2 companion profile changed 45 bytes. In all four cases only the designated profile/GOP fields changed and restoring them recovered the whole image byte-for-byte. These simulations do not execute the RTOS encoder or produce a bitstream. The 1080p result is documented in [NATIVE_1080_CANDIDATE_PROFILE_MAP.md](NATIVE_1080_CANDIDATE_PROFILE_MAP.md).
