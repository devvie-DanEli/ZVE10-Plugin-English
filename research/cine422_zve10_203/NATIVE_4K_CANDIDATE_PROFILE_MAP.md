# Native 4K Cine422 candidate profile map — ZV-E10 FW 2.03

**Status:** reference-derived candidate values only. This is not a ZV-E10 patch table, not a deployable binary, and not proof of valid 4:2:2 footage.

## Exact-target baseline

Target `av-cam.bin`:

- Size: 17,289,388 bytes.
- SHA-256: `bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa`.
- AVC row base PA: `0x03E8A620`, stride `0x64`.
- Full create-channel table base PA: `0x03E8EFA4`, 168 records at stride `0x28`.
- Each full record stores width/height at `+0x18/+0x1A` and its six-byte profile at `+0x1C`.
- Native 4K profile-field base PA: `0x03E8EFC0` (full record 0 + `0x1C`).

The six AVC rows are type 4 / 3840×2160. All six carry stock profile `64 33 01 00 05 07`. All six stock `M/N` and `IDR/SL` words exactly match the reference arrays:

| AVC row | Stock M/N | Stock IDR/SL | Target / bitrate family |
|---:|---:|---:|---|
| 0 | `0x000F0003` | `0x0800001E` | 100M family |
| 1 | `0x000C0003` | `0x08000018` | 100M family |
| 2 | `0x000F0003` | `0x0800001E` | 50M family |
| 3 | `0x000C0003` | `0x08000018` | 50M family |
| 4 | `0x000C0003` | `0x08000018` | 100M family |
| 5 | `0x000C0003` | `0x08000018` | 50M family |

The exact six-row equality was independently checked against the pinned firmware. The ZV-E10 `config_create_ch_param` consumer resolves and scans the full 168-entry table. A six-field key derived from AVC rows 0–5 has a unique content match in create-channel records 0–5; HD rows 10–14 likewise match records 10–14. This is a strong static correlation, but the runtime caller that populates the consumer's incoming parameter object from the AVC mode selection is still untraced.

## Reference-derived native 4K modes

The following six-byte fields are copied from the current AlphaPrism Cine422 reference source. They are *candidate reference values*, not values yet approved for writing to this camera.

| Native 4K mode | AVC profile bytes | Create-channel bytes | Reference role |
|---|---|---|---|
| 10-bit 4:2:0 | `6E 33 01 01 04 06` | `01 01 01 01 04 06` | Predictive / stock-like 4:2:0 path |
| 10-bit 4:2:2 All-Intra | `7A 33 02 01 06 06` | `01 02 01 00 06 06` | Native 4K 4:2:2, All-Intra |
| 8-bit 4:2:2 | `7A 33 02 00 05 07` | `00 02 01 01 05 07` | Native 4K 4:2:2, predictive |

The reference uses these profile pairs for its native 4K menu modes. **Do not change the ZV-E10 bitrate fields yet.** The current AlphaPrism README says 10-bit 4:2:2 All-Intra is clamped to 200 Mbps, while the current C source header and mode-selection code appear to clamp modes 1 and 2 to tier index 0. The README and source therefore disagree on the current 10-bit All-Intra tier. Preserve the ZV-E10's stock target/peak/CPB values until this reference discrepancy is resolved against a matching source commit/build and the ZV-E10's encoder consumer path.

The source also contains a 10-bit 4:2:2 long-GOP profile. In the A6400 implementation it is tied to the combined mode that also enables the HD 6K-to-1080p bypass. The A6100 and A7RM4A variants disable that HD bypass and expose only the native modes above. For the ZV-E10 first pass, the safest reference-derived scope is therefore the independent native 4K 8-bit 4:2:2 and 10-bit 4:2:2 All-Intra candidates, not the combined long-GOP/HD-bypass mode.

## All-Intra GOP transformation in the reference

For the 10-bit 4:2:2 All-Intra candidate, the reference sets the six AVC rows as follows:

- M/N word: `0x00010001` for every row.
- IDR/SL word: preserve the original row's upper 16 bits and set the lower 16 bits to `0x0001`.

For this target's verified baseline, the six resulting IDR/SL words would therefore all be `0x08000001`. This is a reference-derived expected state, not an applied patch.

The 8-bit 4:2:2 reference mode keeps predictive GOP semantics and uses the row's original timing-dependent values unless a separate GOP option is deliberately enabled.

## What must be resolved before any patch

1. Trace the caller that populates `config_create_ch_param`'s incoming parameter object from the selected AVC mode; the table base, record layout, consumer, and static field-key correlations are verified, but direct runtime pairing is not.
2. Recover the public meaning and menu caller for stream-type ID 5 (the second 4K family at rows 37–42); keep it separate from the reference-targeted type-4 rows 0–5. Then establish whether native 4K 4:2:2 uses the stock compressed 4K input/YC path. Do not apply the existing 4.9K-to-1080p VFX, APL0, IMOLA width, or chroma changes to native 4K by assumption.
3. Recover the native YC producer's actual sample precision, chroma sampling, and buffer layout, then verify target-specific encoder profile selection, bit depth, chroma order, GOP, and 4K bitrate constraints.
4. Build an offline target-locked instruction replay for request selection, encoder start-segment construction, candidate profile transitions, and byte-exact OFF restoration.
5. Only after these checks pass should a separate hardware-test plan be prepared.

## References

- AlphaPrism reference implementation: https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/cine422/cine422.c
- ZV-E10 exact-target audit: [AVCAM_STATIC_AUDIT.md](AVCAM_STATIC_AUDIT.md)
- Encoder table inventory: [CINE422_4K_ENCODER_TRACE.md](CINE422_4K_ENCODER_TRACE.md)
- Create-channel geometry and interpretation: [CREATE_CH_GEOMETRY_TRACE.md](CREATE_CH_GEOMETRY_TRACE.md)
- Reference model comparison: [UPSTREAM_REFERENCE_MATRIX.md](UPSTREAM_REFERENCE_MATRIX.md)

## Offline candidate-model result (2026-12-14)

A reference-only model was added as [model_native_4k_candidates.py](model_native_4k_candidates.py). It verifies the pinned image identity, all six baseline AVC profile/GOP records, the six create-channel stock signatures and geometry, then applies each profile to an in-memory copy only. No firmware image is written and no camera is contacted.

The profile transformations were independently reproduced in memory against the exact uploaded `av-cam.bin`:

| Candidate model | Bytes changed in the in-memory copy | OFF restoration |
|---|---:|---|
| 4K 10-bit 4:2:0 | 48 | Byte-exact PASS |
| 4K 10-bit 4:2:2 All-Intra | 78 | Byte-exact PASS |
| 4K 8-bit 4:2:2 | 24 | Byte-exact PASS |

The byte counts report differences from stock, not the number of bytes written to a device. This is a table-state and restoration model only. It does not emulate the ZV-E10's native encoder, YC/SSYC data producer, input-buffer format, sensor cadence, or an H.264 bitstream. The next hard gates are the incoming request-object/caller mapping, native YC bit-depth and chroma producer, and target-specific ARM instruction replay. See [MPR_RECORD_DEPTH_AND_YC_INPUT_LIMITS.md](MPR_RECORD_DEPTH_AND_YC_INPUT_LIMITS.md) for the MPR depth path and its evidence limits.

## Separate 1080p companion-profile candidate

The five HD encoder rows 10–14 are documented separately in [NATIVE_1080_CANDIDATE_PROFILE_MAP.md](NATIVE_1080_CANDIDATE_PROFILE_MAP.md). The AlphaPrism `CINE_NO_HD1080` source changes those HD rows for its native 4K Cine422 modes even when the 6K-to-1080p bypass is disabled. This supports investigating the 1080p profile family separately, but it is not proof of a stand-alone 1080p menu mode or valid ZV-E10 4:2:2 footage. The updated offline model has an HD profile candidate, which has not yet been executed in this session.

The same independent run also checked the separate HD companion-profile case: 45 bytes changed across rows 10–14 and create-channel records 10–14, and whole-image OFF restoration was byte-exact. Details are in [NATIVE_1080_CANDIDATE_PROFILE_MAP.md](NATIVE_1080_CANDIDATE_PROFILE_MAP.md). The repository script now contains this HD candidate path, but the full CLI script has not been executed end-to-end here.
