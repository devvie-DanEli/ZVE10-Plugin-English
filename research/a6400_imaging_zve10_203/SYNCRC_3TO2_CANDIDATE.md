# ZV-E10 2.03 — SyncRCCalc 3:2 aspect path candidate

**Status: strong exact-target function match and RC-update call-path evidence; not a validated OpenGate patch.** Offline static disassembly only.

## Target identity

- `av-cam.bin` SHA-256: `bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa`
- VA base: `0x635C6000`; PA base: `0x035C6000`
- Firmware: Sony ZV-E10 2.03, exact binary hash supplied by the user.

## 1. Function identification

A seven-case Thumb-2 `TBB [pc,r3]` appears inside function entry VA `0x6394DCAC`.

The function obtains a selector from:

```asm
ldr  r2, [r5, #0x0c]
ldr  r3, [r2, #0x80]
cmp  r3, #6
tbb  [pc, r3]
```

A relative string reference resolved from the function's error path points to `SyncRCCalc.cpp` at VA `0x63F8CA1C`. This identifies the function's source unit from the firmware's own diagnostic strings.

The direct caller is VA `0x63952BC6`, inside a routine at `0x63952B48` whose diagnostic strings resolve to `RC_Updt S` and `RC_Updt E`. In the caller, the `r5 == 2` branch invokes `0x6394DCAC`. This is evidence that the aspect calculation participates in an RC update path, not just a menu-setting helper.

## 2. Exact target aspect table

The TBB instruction is at VA `0x6394DE4A`; its table begins at VA `0x6394DE4E` (PA `0x0394DE4E`, file offset `0x00389E4E`).

Stock bytes:

```
13 0A 19 04 28 20 31 00
```

The first seven entries are selected after a range check for indices 0–6. Disassembly of each target shows the following width/height ratio values written into the parameter structure:

| Selector | Table byte | Ratio written |
|---:|---:|---:|
| 0 | `0x13` | 4:3 |
| 1 | `0x0A` | 16:9 |
| 2 | `0x19` | 16:6 |
| 3 | `0x04` | 3:2 |
| 4 | `0x28` | 15:9 |
| 5 | `0x20` | 1:1 |
| 6 | `0x31` | 256:135 |

This ordering differs from the A6400 table. In particular, ZV-E10 selector 1 maps to 16:9, while selector 3 maps to 3:2.

## 3. Candidate equivalent of A6400's 3:2 redirect

A6400 OpenGate 4K 24p changes the jump-table entry used for its 16:9 selection so it takes the 3:2 calculation case. The ZV-E10 function has the same high-level pattern but a different table ordering and address.

**Hypothesis for a ZV-E10 equivalent, conditional on the active 4K path supplying selector 1 for its stock 16:9 mode:**

- Site: VA `0x6394DE4F` / PA `0x0394DE4F`
- Current byte: `0x0A` (branches to the 16:9 case at `0x6394DE62`)
- Candidate byte: `0x04` (branches to the 3:2 case at `0x6394DE56`)

This is a **one-byte research candidate only**. It is not approved for camera deployment. Before treating it as the A6400 equivalent, the remaining proof obligations are:

1. Confirm the selector value supplied during the exact ZV-E10 4K 24p and 25p recording states.
2. Follow the returned parameter structure from `RC_Updt` into the active left/right horizontal resize setup.
3. Prove the crop dimensions, input/output steps, phase, and left/right seam using the ZV-E10's actual 4K 24p/25p sensor profiles.
4. Check the matching MP4 `tkhd` display-aspect handling in the exact ZV-E10 2.03 library set.

## 4. Hardware block evidence

The ZV-E10 image contains register-base literals `0xF3880000` and `0xF3980000`. A status routine at VA `0x63772E68` reads the two blocks at base offsets `+0x2000`, `+0x3000`, and `+0x6000`, and its diagnostic strings explicitly name `RC%d_HV`, `RC%d_H`, and `RC%d_V`.

This supports the presence of dual RC register blocks with horizontal-resizer regions at `0xF3883000` and `0xF3983000`. The routine inspected here is a status reader/logger; it does **not** by itself prove that the `SyncRCCalc` output reaches those MMIO registers on the 4K recording path.

## 5. Interpretation and current decision

The combination of (a) a firmware-identified `SyncRCCalc.cpp` function, (b) a direct call from an `RC_Updt` routine, (c) an exact 3:2 calculation case, and (d) dual RC horizontal-resizer register regions is a substantial advance over a signature-only match.

It is not yet enough to produce a safe OpenGate patch. The exact caller selector in 4K 24p/25p and the dataflow from the output parameter structure to RC0/RC1 remain the critical gates. Do not copy the A6400's two-byte halfword or its absolute address; the candidate ZV-E10 edit is structurally different and must be validated independently.

## A6400 reference

- A6400 OpenGate architecture and evidence: https://github.com/AlphaPrism-dev/prism-research/blob/main/docs/avcam-map/og-4k-camcore-3to2-spec.md
- ZV-E10 2.03 source-unit string and code addresses above were resolved from the exact target `av-cam.bin`, not copied from the A6400.
