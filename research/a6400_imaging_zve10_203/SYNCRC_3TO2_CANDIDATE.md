# ZV-E10 2.03 — SyncRCCalc 3:2 aspect path candidate

**Status: strong exact-target function match and RC-update call-path evidence; candidate patch identified, but not yet validated on the 4K recording path.** Offline static disassembly only.

## Target identity

- `av-cam.bin` SHA-256: `bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa`
- VA base: `0x635C6000`; PA base: `0x035C6000`
- Firmware: Sony ZV-E10 2.03, exact binary hash supplied by the user.

## 1. Function identification

A seven-case Thumb-2 `TBB [pc,r3]` appears inside function entry VA `0x6394DCAC`.

The function obtains an aspect selector from:

```asm
ldr  r2, [r5, #0x0c]
ldr  r3, [r2, #0x80]
cmp  r3, #6
tbb  [pc, r3]
```

A relative string reference resolved from the function's error path points to `SyncRCCalc.cpp` at VA `0x63F8CA1C`. This identifies the function's source unit from the firmware's own diagnostic strings.

The direct caller is VA `0x63952BC6`, inside a routine at `0x63952B48` whose diagnostic strings resolve to `RC_Updt S` and `RC_Updt E`. In the caller, the `r5 == 2` branch invokes `0x6394DCAC`. This is evidence that the aspect calculation participates in an RC update path, not just a menu-setting helper.

## 2. Exact target aspect table (correct byte ordering)

The TBB instruction is at VA `0x6394DE4A`. Its table begins at VA `0x6394DE4E` (PA `0x0394DE4E`, file offset `0x00387E4E`).

The raw bytes in the exact firmware image are:

```
0A 13 04 19 20 28 31 00
```

The table's SHA-256 is `33d441ecf87c8b0e3fee8524ef27dc5f934c719a030e0fd029673bca719c7011`.

Each TBB entry is one byte; the table must be read byte-by-byte, not as little-endian 16-bit values. Disassembly of the seven destinations shows:

| Selector | Table byte | Branch target | Ratio written |
|---:|---:|---:|---:|
| 0 | `0x0A` | `0x6394DE62` | 16:9 |
| 1 | `0x13` | `0x6394DE74` | 4:3 |
| 2 | `0x04` | `0x6394DE56` | 3:2 |
| 3 | `0x19` | `0x6394DE80` | 16:6 |
| 4 | `0x20` | `0x6394DE8E` | 1:1 |
| 5 | `0x28` | `0x6394DE9E` | 15:9 |
| 6 | `0x31` | `0x6394DEB0` | 256:135 |

**This logical selector order matches the A6400 SyncRCCalc aspect switch:** selector 0 is 16:9, selector 1 is 4:3, selector 2 is 3:2, followed by the wider/square alternatives. The initial interpretation that the ZV-E10 order differed was caused by reading the halfword disassembly display as paired table entries; raw byte extraction resolves the order unambiguously.

## 3. Candidate equivalent of A6400's 3:2 redirect

The A6400 OpenGate 4K 24p reference redirects its stock 16:9 selector (case 0) to the 3:2 calculation case (case 2). The ZV-E10 function has the same logical table ordering, but its own target address and byte values.

**ZV-E10 2.03 candidate:**

- Site: VA `0x6394DE4E` / PA `0x0394DE4E`
- Current byte: `0x0A` (selector 0 branches to the 16:9 case at `0x6394DE62`)
- Candidate byte: `0x04` (selector 0 branches to the 3:2 case at `0x6394DE56`)
- This changes exactly one byte in the eight-byte table.
- The stock table SHA-256 above changes to `3845e88d69a6689880bce8578f16b57c4209485915040b6973355d29f6812d11` in an offline one-byte candidate copy.

This is a much stronger A6400-equivalent patch-site match than the previous signature-only hypothesis. **It is still not approved for camera deployment.** Before treating it as the OpenGate port, the remaining proof obligations are:

1. Confirm that the active ZV-E10 4K 24p and 25p recording states pass selector 0 to this function.
2. Follow the returned parameter structure from `RC_Updt` into the active left/right horizontal-resize setup.
3. Prove crop dimensions, input/output steps, phase, and left/right seam using the ZV-E10's actual 4K 24p/25p sensor profiles.
4. Check the matching MP4 `tkhd` display-aspect handling in the exact ZV-E10 2.03 library set.

## 4. Hardware block evidence

The ZV-E10 image contains register-base literals `0xF3880000` and `0xF3980000`. A status routine at VA `0x63772E68` reads the two blocks at base offsets `+0x2000`, `+0x3000`, and `+0x6000`, and its diagnostic strings explicitly name `RC%d_HV`, `RC%d_H`, and `RC%d_V`.

This supports the presence of dual RC register blocks with horizontal-resizer regions at `0xF3883000` and `0xF3983000`. The routine inspected here is a status reader/logger; it does **not** by itself prove that the `SyncRCCalc` output reaches those MMIO registers on the 4K recording path.

## 5. Interpretation and current decision

The combination of (a) a firmware-identified `SyncRCCalc.cpp` function, (b) a direct call from an `RC_Updt` routine, (c) the same 16:9→3:2 selector mapping used by the A6400 reference, and (d) dual RC horizontal-resizer register regions makes this the strongest ZV-E10 OpenGate candidate found so far.

The next step is not to blindly write the candidate byte. It is to prove the selected input dimensions and downstream RC0/RC1 resize parameters for the 4K 24/25p sensor modes, and then test stock→candidate→stock in an offline target model. Do not copy the A6400 absolute address or its two-byte instruction encoding; only the high-level table redirect is equivalent.

## A6400 reference

- A6400 OpenGate architecture and evidence: https://github.com/AlphaPrism-dev/prism-research/blob/main/docs/avcam-map/og-4k-camcore-3to2-spec.md
- ZV-E10 2.03 source-unit string and code addresses above were resolved from the exact target `av-cam.bin`, not copied from the A6400.


## 6. Caller and output-structure trace (additional static evidence)

The function at `0x6394DCAC` is called by the ZV-E10 `RC_Updt` helper at `0x63952B48`:

- The helper receives an update-type argument in `r0`.
- When that argument equals `2`, it builds a local argument set, loads an object pointer from the RC state at global-context offset `+0x4968), and calls `0x6394DCAC`.
- The aspect-calculation function receives that object as `r0` and the output/parameter structure as `r1`.
- Its own prologue preserves `r0` as the context and `r1` as the output structure. It reads the selector from `[[r0] + 0x0C] + 0x80`; the TBB mapping described above determines which ratio fields it writes into the output structure.
- The caller at `0x63953254` requests update type `2` only after three state bytes at context offsets `+0xA3`, `+0x5F8`, and `+0x551` are all nonzero.

This is a direct call and data-structure relationship, not just matching source strings. However, those three state bytes have not yet been semantically named, and the runtime aspect selector at `context+0x80` has not been observed during 4K 24p/25p recording. Therefore the specific assumption that selector 0 is active for the normal 4K recording path remains unproven.

The output parameter structure is written through the caller-provided `r1` pointer (the function stores aspect and derived geometry fields into it), but the subsequent consumer that transfers those fields into RC0/RC1 horizontal-resizer configuration has not yet been fully identified. The separate RC status reader confirms the RC blocks and their register regions exist; it does not close this final handoff.

## 7. Revised port gate

Before the one-byte candidate at PA `0x0394DE4E` can be used:

1. Identify the owner/type of the context pointer loaded from the RC global state at `+0x4968`.
2. Trace the producer of `context+0x80` and prove its value for the ZV-E10's 4K 24p and 25p recording states.
3. Trace the output structure pointer passed as `r1` into the RC0/RC1 update path.
4. Verify the generated RC dimensions, Q-step, phase, stripe boundary, and seam against stock 6000×3376 readout geometry.
5. Verify the MP4 `tkhd` dimensions using the exact ZV-E10 2.03 `libmpr.so` before claiming an OpenGate result in edited footage or NLEs.

Until all five items are satisfied, this remains a static patch candidate rather than a deployable mod.


## 8. Exact-target caller state and RC class boundary

A further read-only call-chain pass closed the direct caller and clarified what is still missing:

- `RC_Updt` helper: VA `0x63952B48`; its update-type-2 branch calls `SyncRCCalc` at VA `0x6394DCAC` from callsite `0x63952BC6`.
- In that branch, the calculator's context argument is the literal-resolved pointer `0x643D85EC`; the output argument is loaded from `[*0x643D88C8 + 0x4968]`. Both are BSS/runtime pointer slots in the static image, so their live targets are not recoverable from the raw firmware file alone.
- The only direct caller that passes update type 2 is VA `0x63953254`. It is gated by three nonzero bytes in the context object at offsets `+0xA3`, `+0x5F8`, and `+0x551`. A second direct caller at `0x63953BDA` selects update type 0 or 3 from bits 14–16 of `context+0x6A4`; that path does not call `SyncRCCalc`.
- Inside `SyncRCCalc`, the aspect selector load is `[[context+0x0C]+0x80]`. It is a runtime field, not a fixed constant in the firmware image.
- Existing ZV-E10 capture-profile traces show `RC_Updt S/E` during both Live View and a 4K24 recording session. Those traces only establish that the routine executes in those sessions; they do not dump the selector or output structure.

The same firmware contains C++ RTTI/type-name records for `RcResize` and `RcResizeCalc`. Their type-info objects are at VA `0x645E5A3C` and `0x645E5A44`, and both vtable groups share the input validator `CheckInputImage` at VA `0x63A43F48` (slot `+0x1C`). **Correction:** this method validates image descriptors; it is not the hardware-configuration endpoint. The actual `RcResizeCalc` register-calculation methods are separate virtual entries at slots `+0x28` (`CalcRegisterRc`, VA `0x63A47384`) and `+0x2C` (`CalcRegisterSrc`, VA `0x63A46FD0`), as detailed in Section 12. The relationship between the `SyncRCCalc` output object and the descriptor passed to those methods remains unproven.

**Next proof required:** resolve the runtime object behind `[*0x643D88C8 + 0x4968]`, identify the producer of `[[context+0x0C]+0x80]`, and trace the geometry object to the `RcResize` call/dispatch. Until then, the 16:9→3:2 one-byte TBB edit remains a candidate only.


## 9. PC-relative address correction and BSS boundary

A second exact-instruction calculation of the PC-relative literals in the update-type-2 branch at `0x63952BB6–0x63952BC6` corrects the two global addresses printed in the earlier Section 8 note. The correct values are:

- Context object address passed in `r0`: `0x643D85EC`.
- Global pointer slot used to obtain the output owner: `0x643D88C8`.
- The code then loads the output pointer from `[*0x643D88C8 + 0x4968]` (after dereferencing the slot), and passes it in `r1`.

The image bytes at both addresses are zero-filled. `0x643D85EC` is the BSS context-object region passed directly as `r0`; `0x643D88C8` is the BSS pointer slot dereferenced by the caller to find the output owner. Their live contents and the resulting output-object address cannot be recovered from the static firmware file.

This corrects the prior `0x644D...` transcription by `0x10000`; the TBB table address and one-byte candidate are unchanged. No patch was applied.


## 10. Executable static validator

A read-only validator is now committed at [`audit_syncrc_3to2_candidate.py`](audit_syncrc_3to2_candidate.py). It was executed against the supplied exact-target `av-cam.bin` and passed all target identity, stock-table hash, seven TBB destination, and in-memory candidate checks.

Captured pass summary:

```text
PASS: exact ZV-E10 2.03 av-cam.bin identity
PASS: stock TBB table at VA 0x6394DE4E / PA 0x0394DE4E
PASS: all seven stock selector destinations match the disassembly
PASS: in-memory candidate changes only selector 0 from 16:9 case to 3:2 case
PASS: stock table SHA-256     33d441ecf87c8b0e3fee8524ef27dc5f934c719a030e0fd029673bca719c7011
PASS: candidate table SHA-256 3845e88d69a6689880bce8578f16b57c4209485915040b6973355d29f6812d11
CANDIDATE ONLY: PA 0x0394DE4E, byte 0x0A -> 0x04
LIMIT: this does not prove selector 0 is active during 4K24/25 recording.
LIMIT: no downstream RC0/RC1 geometry or MP4 display-aspect result is validated.
LIMIT: read-only audit; no firmware file was written or modified.
```

This verifies the exact candidate table transformation, not the OpenGate recording pipeline. The target selector's runtime value, resize-object handoff, and 2.03 MP4 `tkhd` behavior remain open.


## 11. Exact-target RcResize / RcResizeCalc class and virtual-method boundary

A new raw-image disassembly pass now identifies the target's resize classes directly from the supplied ZV-E10 2.03 image, rather than relying on A6400 class addresses.

### Source-unit string references

The exact image contains:
- `src/RcResize.cpp` at VA `0x63FD2FDA`.
- `src/RcResizeCalc.cpp` at VA `0x63FD318C`.

The PC-relative LDR/ADD references resolve to these strings in the target image:
- `RcResize.cpp`: 45 reference pairs were found, including the block beginning at `0x63A43BE6` and the code around the common virtual method `0x63A43F48`.
- `RcResizeCalc.cpp`: 6 reference pairs were found at `0x63A46EAE`, `0x63A47132`, `0x63A47194`, `0x63A474F0`, `0x63A47592`, and `0x63A4762E`.

### RTTI and vtable association

The exact target RTTI structures identify:
- `RcResize` type-info object at VA `0x645E5A3C`, whose name pointer resolves to `0x63FD38C4` (`8RcResize`).
- `RcResizeCalc` type-info object at VA `0x645E5A44`, whose name pointer resolves to `0x63FD3981` (`12RcResizeCalc`).

The vtable groups have the corresponding type-info pointers immediately before their function arrays:
- `RcResize`: type-info pointer at `0x6458D7AC`, function array begins at `0x6458D7B0`.
- `RcResizeCalc`: type-info pointer at `0x6458D7E4`, function array begins at `0x6458D7E8`.

Both function arrays contain the Thumb pointer `0x63A43F49` at vtable offset `+0x1C`, i.e. the same shared virtual method entry VA `0x63A43F48`. This is the `CheckInputImage` validator, not the register-calculation endpoint. It validates input image descriptors and rejects unsupported image type/format or alignment/geometry conditions. The actual calculation methods occupy separate `RcResizeCalc` slots `+0x28` and `+0x2C`; see Section 12.

### What remains unproven

The update-type-2 `RC_Updt` branch still passes a runtime output pointer loaded via `[*0x643D88C8 + 0x4968]` into `SyncRCCalc`. The pointer slot and context region are BSS-backed, so the resulting object identity cannot be recovered from the static image. No complete data-flow edge from that output pointer to the `RcResize` / `RcResizeCalc` parameter object has yet been proven. The aspect selector's live value during 4K24/25 recording also remains unknown.

**Current interpretation:** the target's resize classes and a shared hardware-configuration virtual method are now independently identified. This materially narrows the OpenGate handoff search, but the one-byte TBB edit remains a candidate only; do not deploy it until the runtime object handoff, recording selector, geometry, and MP4 display-aspect behavior are verified.


## 12. Corrected RcResizeCalc vtable and register-calculation methods

A closer disassembly of the exact ZV-E10 2.03 vtable entries corrects the earlier interpretation of the shared `+0x1C` method and identifies the actual resize-calculation slots.

### 12.1 Shared validator is not a register writer

The method at VA `0x63A43F48`, stored at `+0x1C` in both the `RcResize` and `RcResizeCalc` vtable groups, is `CheckInputImage`. It validates input-image descriptors; among the checks are image type/format and pixel/strip alignment. The surrounding RC diagnostics include messages such as `Not RC_IP_TYPE_IP: 8byte alignment` and `canvas x %d (64 pixels alignment)`. This method is not the code that calculates or submits the RC resize register parameters.

The relevant exact-target vtable entries are:

| Class vtable | Slot | Thumb target | Interpretation |
|---|---:|---:|---|
| `RcResize` (`0x6458D7B0`) | `+0x1C` | `0x63A43F49` | `CheckInputImage` |
| `RcResize` (`0x6458D7B0`) | `+0x20` | `0x63A43C65` | `CheckOutputImage` |
| `RcResize` (`0x6458D7B0`) | `+0x24` | `0x63A43BB9` | `CheckOutputImageType` |
| `RcResize` (`0x6458D7B0`) | `+0x28` | `0x63A45431` | body not independently named here |
| `RcResize` (`0x6458D7B0`) | `+0x2C` | `0x63A457BD` | body not independently named here |
| `RcResizeCalc` (`0x6458D7E8`) | `+0x1C` | `0x63A43F49` | `CheckInputImage` |
| `RcResizeCalc` (`0x6458D7E8`) | `+0x20` | `0x63A43C65` | `CheckOutputImage` |
| `RcResizeCalc` (`0x6458D7E8`) | `+0x24` | `0x63A43BB9` | `CheckOutputImageType` |
| `RcResizeCalc` (`0x6458D7E8`) | `+0x28` | `0x63A47385` | `CalcRegisterRc` |
| `RcResizeCalc` (`0x6458D7E8`) | `+0x2C` | `0x63A46FD1` | `CalcRegisterSrc` |

The low bit in each listed function pointer marks Thumb entry; subtract one to get the code VA.

### 12.2 The actual calculation methods

Exact-target source-string references and disassembly identify:

- `RcResizeCalc::CalcRegisterRc`: code VA `0x63A47384`, vtable slot `+0x28`.
- `RcResizeCalc::CalcRegisterSrc`: code VA `0x63A46FD0`, vtable slot `+0x2C`.

Both receive the calculation object in `r2` (copied to `r4`) and an additional descriptor argument in `r3`. They construct scratch register/configuration records, use image dimensions and fixed-point parameters, and call the RC packet helpers `0x63A427A8` and `0x63A42820`. The RC-side calculation also copies generated blocks into per-instance working regions. These are the actual resize-calculation methods, unlike the shared `CheckInputImage` validator.

The source-side calculator reads, among other fields, `[r4+0x98]`, `[r4+0xD0]`, `[r4+0xE4]`, `[r4+0xE8]`, `[r4+0xEC]`, and `[r4+0xF0]`. It dereferences the value at `r4+0xD0` and consumes nested descriptor values at offsets including `+0x90`, `+0x94`, `+0x98`, `+0x9C`, `+0xA8`, and `+0xAA`. The RC-side calculator follows a related descriptor convention and produces its own register packets and bookkeeping data.

### 12.3 Pointer-layout mismatch: the SyncRCCalc output is not yet the same proven descriptor

Inside `SyncRCCalc` at `0x6394DCAC`, the output argument is preserved as `r4`. The function fills fields in that output object and builds an **inline** geometry sub-structure at `r4+0xD0`. Calls through `0x63D93036` / `0x63D93072` reach `0x63962288`, which writes geometry values into the destination passed in `r2` (the `r4+0xD0` region), including fields within the first `0x34` bytes of that sub-structure.

By contrast, `CalcRegisterRc` and `CalcRegisterSrc` load `[r4+0xD0]` and then dereference it as a pointer to another descriptor (for example, reading `[pointer+0x90]` and `[pointer+0x94]`). Matching field offsets elsewhere do **not** establish object identity: the `SyncRCCalc` output object currently traced has an inline sub-structure at `+0xD0`, while the calculation methods expect a pointer at `+0xD0`.

There may be an adapter, copied descriptor, alternate object instance, or another output owner in the intervening RC update sequence, but the static trace has not identified it. Do not pass the `SyncRCCalc` output pointer directly to either calculator on the basis of the current evidence.

### 12.4 Next static proof

The next offline target is the `RcDriver` setup/update path that invokes the `RcResizeCalc` virtual slots and supplies their descriptor arguments. Existing `InitHSeqCt` / `InitVSeqCt` paths contain virtual calls through slots `+0x20) and `+0x2C); these are useful call-chain anchors, but the dynamic class identity and descriptor producer still need to be proven. The remaining static search should follow the object passed as `r2`/ `r3` into those methods, rather than assume the SyncRCCalc output is passed unchanged.

After the static object path is narrowed, camera-side **read-only** observation will be needed to confirm the live aspect selector and geometry/pointer values during 4K24 and 4K25. That test is not yet needed now.

**Current decision:** this correction identifies the real `RcResizeCalc` register-calculation methods and removes a false validator-to-register-writer link. It does not close the `SyncRCCalc` → `RcResizeCalc` handoff, prove the target RC0/RC1 geometry, or validate a recording. The one-byte TBB edit remains candidate-only and must not be deployed.


## 13. RcDriver sequence-controller call sites (static, exact target)

A further disassembly pass followed the resize sequence controller routines in the same ZV-E10 2.03 image. The source-unit string `src/RcDriver.cpp` resolves at VA `0x63FD2DBB`; the diagnostic string `ResizeCalcSeqCt` resolves at `0x63FD3519`, and its six PC-relative references fall inside the routine region beginning at `0x63A3DD30).

### 13.1 The driver does reach the calculator-shaped virtual slot

Inside the `ResizeCalcSeqCt` path:

1. It obtains the RC object manager through `0x63A4A6B4).
2. It calls `0x63DC4BE6` with the manager and a caller-supplied key/reference. That helper walks the manager's linked list beginning at `[manager+0x0C]), compares each node's `[node+0x88]` field to the key, and returns the matching node or null.
3. The driver treats the returned node as a polymorphic object: its first word is loaded as the vtable pointer.
4. On the fallback path at `0x63A3DFAC`, it loads function pointer `[vtable+0x28]` and calls it with `BLX`. The returned pointer is then used in the subsequent resize-sequence setup.

The same driver file has `InitHSeqCt` references at `0x63A3E798` / `0x63A3E7FC` and `InitVSeqCt` references at `0x63A3E8F0` / `0x63A3E954`. Those routines also retrieve manager nodes using `0x63DC4BE6`, then dispatch through vtable offsets `+0x20` and `+0x2C` (call sites `0x63A3E856` / `0x63A3E860` and `0x63A3E9AE` / `0x63A3E9BC`).

### 13.2 Relationship to the RcResizeCalc vtable

The exact-target `RcResizeCalc` vtable at `0x6458D7E8` has:
- slot `+0x28` → Thumb pointer `0x63A47385`, `CalcRegisterRc`;
- slot `+0x2C` → Thumb pointer `0x63A46FD1`, `CalcRegisterSrc`.

This slot-level agreement is consistent with the `ResizeCalcSeqCt` driver path invoking the RC-side calculator and the `InitHSeqCt` / `InitVSeqCt` paths invoking the source-side calculator. It is stronger than simply observing that the class and driver both exist in the same firmware.

**Limit:** this does not yet prove the live vtable address of the objects returned by `0x63DC4BE6`. Static scanning did not find a direct absolute reference or ordinary 16-bit LDR/ADD PC-relative reference to the `RcResizeCalc` vtable address point. The manager lookup establishes that these are polymorphic RC sequence objects, but dynamic class identity is not closed. A different subclass could expose compatible slots.

### 13.3 Descriptor/service path is still an adapter boundary

Before the `+0x28` virtual call, the driver can call `0x63DC1A82` with the sequence node and an intermediate descriptor object. That helper reads the node's `+0x118` service/owner pointer and calls `0x63A43954` to resolve or obtain an associated object. The returned pointer is then passed through the RC resize setup.

This provides a concrete adapter/lookup boundary between the driver sequence object and its resize inputs, but the exact returned-object type and its field mapping still need to be proven. In particular, it does not eliminate the pointer-layout discrepancy in Section 12.3: the inline `SyncRCCalc` output geometry at `+0xD0` has not yet been mapped to the pointer-based descriptor consumed by `RcResizeCalc`.

### 13.4 Camera-side test gate

A camera-side observation will be useful only after we have a bounded, read-only capture script. The eventual comparison should capture stock 4K24 and 4K25 separately and record:

- the live aspect selector loaded by `SyncRCCalc` from `[[context+0x0C]+0x80]`;
- the runtime output pointer supplied to `SyncRCCalc`, including its `+0xD0) geometry data;
- the sequence object vtable pointer and the arguments/descriptors at the `ResizeCalcSeqCt` and `InitHSeqCt` / `InitVSeqCt` dispatch points;
- the resulting RC0/RC1 horizontal-resizer state, with particular attention to crop start, horizontal step, stripe origin, and seam;
- the stock MP4 track-header/display dimensions for the corresponding recording.

That capture should be read-only: no writes to memory, files, settings, firmware, or the SD card, and no candidate table byte should be changed. **No camera-side test is required at this point**; the offline driver/object trace can be pushed further first. The runtime capture becomes necessary before claiming the selector's active value or approving the 3:2 redirect.

**Current decision:** the RC driver call sites now align with the `RcResizeCalc` calculator slots, but the dynamic vtable identity and descriptor bridge remain unproven. The one-byte `0x0A → 0x04` TBB edit remains a static candidate only.


## 14. Descriptor-bridge lead checked and rejected

A follow-up trace tested whether the media/image descriptor builder around `0x636EC69C` could explain the `+0xD0` pointer consumed by `RcResizeCalc`. It cannot be used as that proof.

### 14.1 What this path actually does

The path is:

`0x636D3624` → `0x636EC69C` → `0x63CC648A` (source-to-temporary descriptor copy) → `0x636EC62C` → `0x63A4BF04` (RC driver descriptor normalization) → `0x63A3DD30` (`ResizeCalcSeqCt`).

The `0x63CC648A` copy helper sends the source field at `+0x120) to `0x63CC62A0`, which checks that the pointed-to 32-bit value is either 0 or 1 and copies that scalar to the destination's `+0xD0` field. It does **not** copy a pointer to a geometry structure. The resulting descriptor `+0xD0` is therefore a scalar flag in this path.

This differs from the `RcResizeCalc::CalcRegisterRc` / `CalcRegisterSrc` receiver layout, where `[this+0xD0]` is loaded as a pointer and then dereferenced at descriptor offsets `+0x90`, `+0x94), and others. Consequently, this path cannot be used to bridge the inline `SyncRCCalc` geometry at output `+0xD0) to the pointer expected by those calculator methods.

### 14.2 Relationship to the driver

The normalizer `0x63A4BF04` aligns and adjusts an input image descriptor (including its base/offset and dimension-related fields), then calls `ResizeCalcSeqCt` at `0x63A3DD30`. The sequence controller retrieves a polymorphic node from an object manager using the caller's key. Depending on the lookup and service-result branches, it either calls a node virtual method at slot `+0x28` or builds an internal parameter block through `0x63A46D0C` and related helpers.

These are genuine RC resize-driver paths. However, the input to `0x63A4BF04` is supplied by the `0x636EC69C` media/image descriptor chain, and no data-flow edge from the `SyncRCCalc` output owner loaded by `RC_Updt` has been established. Shared use of the generic RC subsystem is not proof that the two structures are the same object.

### 14.3 Correction to the earlier lead

An earlier exploratory interpretation described this temporary descriptor as copying geometry and format fields into the pointer-based resize descriptor. The `+0xD0` check above disproves the specific pointer-bridge interpretation. This note supersedes that lead: the `0x636EC69C` chain is **not** evidence of a `SyncRCCalc` → `RcResizeCalc` handoff.

### 14.4 What remains necessary

The static handoff remains open. The next useful static work is to identify the runtime object referenced by the `RC_Updt` output owner at `[*0x643D88C8 + 0x4968]` and enumerate its consumers, then compare those consumers with the `RcDriver` descriptor/sequence-controller chain. If static references cannot expose the BSS-backed object relationship, a bounded **read-only** camera snapshot will be required.

No camera-side test is required yet. Before asking for one, the capture must be prepared to read only (no memory writes, settings changes, firmware/SD writes, or candidate patch application). The eventual snapshot must compare stock 4K24 and 4K25 separately, capture the live aspect selector and the output object's geometry, and capture the downstream resize object/RC0/RC1 state. The candidate TBB byte must remain untouched.

**Current decision:** the temporary descriptor path is ruled out as the missing pointer bridge. The OpenGate one-byte candidate remains a static candidate and is not safe to deploy.


## 15. Shared RC_Updt dispatcher lead checked: event-error logging, not resize consumption

The three-way dispatch in `RC_Updt` at `0x63952B48` initially looked like a possible link between `SyncRCCalc` output and the RC resize sequence controller. A closer trace shows the common helper `0x6396E830` is an event-driver error-reporting path, not the resize calculator or register writer.

### 15.1 Exact call arguments

For updateType 2, `RC_Updt` loads the BSS-backed output pointer from the global object at `+0x4968) and calls `SyncRCCalc` at `0x6394DCAC`.

The other branches also load the same field and pass that pointer into thin wrappers such as `0x6394FB88` / `0x6394FBC0`. Those wrappers rearrange their arguments and tail-call `0x6396E830`. In `0x6396E830`, the pointer is preserved as an argument value and passed onward to the general formatter/logger `0x6396F8C4`; it is not traversed as an image descriptor.

### 15.2 String evidence and no descriptor dereference

The exact firmware string associated with this path is:

`EvtDrvnTsk) Send Err tid:%d->%d, func:%08x, arg:%x, %x`

The formatter receives scalar/pointer arguments for the event-driver diagnostic record. The `SyncRCCalc` output address therefore appears in this call chain as a formatted argument value. The logger path does not read the output object's width, height, crop rectangle, aspect selector, or `+0xD0` geometry substructure, and it does not call `RcResizeCalc::CalcRegisterRc` / `CalcRegisterSrc`.

This rules out the common event-dispatch helper as the missing `SyncRCCalc` → `RcResizeCalc` adapter. The same pointer being present in both update paths is not sufficient to establish a resize-engine consumer.

### 15.3 Updated handoff assessment

The exact-target evidence now separates three things that must not be conflated:

1. `SyncRCCalc` reads the aspect selector and calculates a geometry structure into its output object.
2. `RcDriver` has real resize descriptor normalization and sequence-controller dispatch paths that can reach calculator-shaped virtual slots.
3. The shared `RC_Updt` event-error helper carries the SyncRCCalc output address as a logged argument, but does not bridge that output into the RcDriver descriptor path.

The actual producer/adapter that populates the pointer-based descriptor consumed by `RcResizeCalc` remains unidentified. The class vtable identity for the manager nodes returned by `0x63DC4BE6` also remains unproven.

**Next static target:** enumerate constructors/initializers and manager registration paths for the sequence-controller objects used by `ResizeCalcSeqCt`, then trace the descriptor producer that populates the pointer at `[this+0xD0]`. If no static edge is present because the owner/descriptor is BSS- or runtime-populated, the next required evidence is a bounded read-only camera snapshot. No camera test is required yet; no code or firmware change is approved.

## 16. RcResizeCalc parameter builder tied to the separate media-descriptor route

The +0xD0 pointer expected by RcResizeCalc is concretely populated by a parameter-builder routine, but the call chain currently found feeds that builder from the generic media/image descriptor route, not from SyncRCCalc.

### 16.1 Builder and parameter storage

ResizeCalcSeqCt at VA 0x63A3DD30 calls a builder at VA 0x63A46D0C (callsite 0x63A3DEE8). The builder prepares a parameter block using a PC-relative base literal:

- literal VA: 0x63A46FB8;
- literal value: 0x00BF1400;
- PC-relative base at the corresponding ADD: 0x63A46D20;
- resulting parameter-block base: 0x64638120.

On its successful path, the builder stores its input descriptor pointer r5 into [0x64638120 + 0xD0]. This is a pointer field, not an inline structure. That shape is consistent with the pointer dereference performed by the RcResizeCalc calculation routines, which load [r4+0xD0] and access the nested descriptor.

The same builder copies/derives additional image parameters into this block and calls virtual/property helpers on its receiver. This gives us a real example of how the pointer-at-+0xD0 layout is produced.

### 16.2 Proven input source for the traced call path

ResizeCalcSeqCt has direct callers at 0x63A4BE8E and 0x63A4BFB4; the relevant normalizer is 0x63A4BF04. That normalizer is called from 0x636EC62C, itself reached by the media descriptor preparation routine 0x636EC69C.

The argument forwarded as ResizeCalcSeqCt's descriptor input originates in the 0x636EC69C stack temporary populated by 0x63CC648A. This matches the descriptor chain already analysed in Section 14. It does not come from the RC_Updt / SyncRCCalc output pointer loaded at [*0x643D88C8 + 0x4968].

Thus the pointer-layout mismatch is explained for this separate path: the media descriptor builder explicitly places a pointer into the internal parameter block. It still does not bridge SyncRCCalc's inline geometry object into that block.

### 16.3 What this adds and what it does not

This confirms that the firmware has a real parameter-block construction path used by the RC resize calculations, rather than relying only on matching vtable slots. However:

- the object passed into the ResizeCalcSeqCt path is manager/service-derived and its dynamic vtable identity is still not fully proved;
- the parameter block at 0x64638120 is built from the media/image descriptor arguments in this call path;
- no instruction chain or shared runtime object proves that the 4K aspect-calculation output from SyncRCCalc is the source of this descriptor;
- it does not prove that the 3:2 selector TBB edit changes the active 4K24/25 RC0/RC1 registers.

Next static target: trace other producers/consumers of the 0x64638120-style RC parameter block and identify whether a second producer takes the SyncRCCalc output as its descriptor input. Also continue resolving the manager node's runtime class. If these are only runtime/BSS-linked, we will need the planned read-only 4K24/25 camera snapshot after preparing a safe capture tool.

Camera test decision: no camera test is needed yet. No changes to the camera, RAM, firmware, settings, or SD card are requested or authorized. Keep the candidate TBB byte untouched.
