# Cine422 native 4K encoder and create-channel trace — ZV-E10 FW 2.03

**Status:** the exact-target AVC table and full create-channel table consumer are mapped; geometry and static field-key correlations are verified. Runtime AVC-row selection and native 4:2:2 encoder/YC output behavior are not yet verified.

Target image:
- File: `av-cam.bin`
- Size: 17,289,388 bytes
- SHA-256: `bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa`
- Address conversion: `VA = PA + 0x60000000`; file offset = `PA - 0x035C6000`.

No camera connection, live-memory write, firmware write, reboot, or deployment was performed.

## 1. Six native 4K AVC rows are present

The target AVC row table begins at PA `0x03E8A620` (VA `0x63E8A620`) with a `0x64)-byte stride. Rows 0–5 all have:
- row type: `4`;
- raster word at `+0x04`: `0x08700F00` (3840×2160);
- stock six-byte profile at row offset `+0x25`: `64 33 01 00 05 07`.

The exact 600-byte stock row region (rows 0–5) has SHA-256:

`59030ef69feb6b3f51d23b70eb396c39538c8812ae0c8dd558d15bcb63cb5234`.

All six stock M/N and IDR/SL words also match the AlphaPrism 4K reference arrays row-for-row; see section 5.

## 2. Full create-channel table and its actual consumer

The full `config_create_ch_param` table begins at PA `0x03E8EFA4` (file offset `0x008C8FA4`) with a `0x28)-byte stride. The target consumer scans `0xA8` (168) records.

The consumer's Thumb entry is file offset `0x004377CC` (VA `0x639FD7CC`). Its table-base reference is resolved directly from the instructions:

- LDR at file offset `0x00437824`, literal pool at `0x00437B00`.
- Literal word: `0x00491768`.
- ADD PC at file offset `0x00437838`, PC value `0x0043783C`.
- Resolved table file offset: `0x00491768 + 0x0043783C = 0x008C8FA4`.

The loop increments the record pointer by `0x28` and compares its index to `0xA8`. It reads dimensions at full-record offsets `+0x18` and `+0x1A`. It also compares table fields `+0x00`, `+0x08`, `+0x0C`, `+0x10`, and dimensions `+0x18/+0x1A` with fields in its incoming parameter object; `+0x04` is checked against `0xFFFFFFFF` in the sentinel branch.

This establishes the full table and a real target-side consumer, not just a stride or signature resemblance.

### 2.1 Record layout and profile-field offsets

For each 0x28-byte record:
- `+0x00`, `+0x04`, `+0x08`, `+0x0C`, `+0x10`: configuration/matching fields used by the consumer.
- `+0x18`: width (u16).
- `+0x1A`: height (u16).
- `+0x1C`: six-byte create-channel profile.
- `+0x22` onward: remaining record bytes; not needed for the six-byte profile edit.

The address `0x03E8EFC0` is therefore the profile field of full record 0 (`0x03E8EFA4 + 0x1C`), not the beginning of a full record. The HD profile-field address `0x03E8F150` is full record 10 (`0x03E8F134`) plus `0x1C`.

### 2.2 Exact 4K and HD record geometry

| Full table index | Full record PA | Raster at +0x18 | Profile field PA | Stock signature |
|---:|---:|---:|---:|---|
| 0 | `0x03E8EFA4` | 3840×2160 | `0x03E8EFC0` | `00 01 01 03 05 07` |
| 1 | `0x03E8EFCC` | 3840×2160 | `0x03E8EFE8` | `00 01 01 03 05 07` |
| 2 | `0x03E8EFF4` | 3840×2160 | `0x03E8F010` | `00 01 01 03 05 07` |
| 3 | `0x03E8F01C` | 3840×2160 | `0x03E8F038` | `00 01 01 03 05 07` |
| 4 | `0x03E8F044` | 3840×2160 | `0x03E8F060` | `00 01 01 03 05 07` |
| 5 | `0x03E8F06C` | 3840×2160 | `0x03E8F088` | `00 01 01 03 05 07` |
| 10 | `0x03E8F134` | 1920×1080 | `0x03E8F150` | `00 01 01 03 05 07` |
| 11 | `0x03E8F15C` | 1920×1080 | `0x03E8F178` | `00 01 01 03 05 07` |
| 12 | `0x03E8F184` | 1920×1080 | `0x03E8F1A0` | `00 01 01 03 05 07` |
| 13 | `0x03E8F1AC` | 1920×1080 | `0x03E8F1C8` | `00 01 01 03 05 07` |
| 14 | `0x03E8F1D4` | 1920×1080 | `0x03E8F1F0` | `00 01 01 03 05 07` |

Records 6–9 are also 1920×1080 but use a different profile signature: `00 01 01 02 01 07`.

### 2.3 Static AVC-row / create_ch-record field correlation

The inspected AVC-row fields and create-channel record fields form an exact six-field content key:

- AVC row offsets: `+0x00, +0x08, +0x0C, +0x10, +0x14, +0x04`.
- create-channel record offsets: `+0x00, +0x04, +0x08, +0x0C, +0x10, +0x18`.

The six-field key derived from each AVC row was compared with all 168 full create-channel records. Each native 4K AVC row has exactly one content match, at the same index:

| AVC row | Unique full create_ch record |
|---:|---:|
| 0 | 0 |
| 1 | 1 |
| 2 | 2 |
| 3 | 3 |
| 4 | 4 |
| 5 | 5 |

The same unique content match holds for HD AVC rows 10–14 and create-channel records 10–14. This is a strong static data correlation and agrees with AlphaPrism's index-pairing convention. It is not yet proof that the runtime caller populates the `config_create_ch_param` input object from those exact AVC rows; that caller/object-construction path remains open.

Hashes for the correctly bounded full records:
- 4K full records 0–5 (240 bytes): `2b05aa2998744f7e51469720130291d8e4b357d82b6556f9b372921b2f7b1c9b`.
- Concatenated 4K signature fields (36 bytes): `538e3d2bf1bef1356216a8835a4835c57e1941a5b099d0112a1c2d2249266241`.
- HD full records 10–14 (200 bytes): `bee610ebc9c56658e7c46da08e5b31b0c8c9563444a41b9c5142d737aac894be`.

The earlier conclusion that 4K record 5 had 1080p geometry was an offset error: it read `+0x24` relative to the profile field at `record+0x1C`, thereby reading the next full record's width/height at `+0x18`. The actual geometry field is `+0x18` relative to the full record base; all six native 4K records are 3840×2160.

See [CREATE_CH_GEOMETRY_TRACE.md](CREATE_CH_GEOMETRY_TRACE.md) for the full instruction and byte evidence.

## 3. Reference-derived 4K profile families

The AlphaPrism reference defines these six-byte parameter sets:

| Mode family | AVC profile bytes | create-channel bytes |
|---|---|---|
| 4K 10-bit 4:2:0 | `6E 33 01 01 04 06` | `01 01 01 01 04 06` |
| 4K 10-bit 4:2:2 All-Intra | `7A 33 02 01 06 06` | `01 02 01 00 06 06` |
| 4K 8-bit 4:2:2 | `7A 33 02 00 05 07` | `00 02 01 01 05 07` |
| 4K 10-bit 4:2:2 (long-GOP) | `7A 33 02 01 04 06` | `01 02 01 03 04 06` |

These are reference values, **not approved ZV-E10 patch values**. Before any are considered for this target, the encoder profile consumer and the YC producer/input-format path must both be verified.

## 4. Relationship to the HD / 6K-to-1080 path

The target's HD AVC rows 10–14 and create-channel records 10–14 form a separate 1920×1080 configuration family. The upstream Cine422 implementation changes those rows for its 10-bit 4:2:2 modes. The optional 6K-to-1080p mode additionally requires HD pipeline changes involving YC/SSYC, APL0, and IMOLA.

The ZV-E10 target already has a high-confidence IMOLA `input_image_chroma` setter at VA `0x6368C976`, but its SSYC source fields and APL0 bypass are not fully mapped. Separately, native receiver-profile evidence does not show a 6K-class active rectangle at 59.94 fps. Therefore, the current 6K-to-1080p60 route remains blocked by stronger evidence than the native 4K encoder-table route.

This means the 6K limitation should not be used to dismiss the 4K 4:2:2 modes. They are separate paths and must be assessed independently.

## 5. Exact-target GOP baseline matches the reference arrays

The six target AVC rows' stock M/N words are:

`0x000F0003, 0x000C0003, 0x000F0003, 0x000C0003, 0x000C0003, 0x000C0003`.

Their stock IDR/SL words are:

`0x0800001E, 0x08000018, 0x0800001E, 0x08000018, 0x08000018, 0x08000018`.

All twelve values match the AlphaPrism reference arrays row-for-row. For the 10-bit 4:2:2 All-Intra candidate, the reference sets M/N to `0x00010001` and preserves each row's upper IDR/SL halfword while setting its lower halfword to `0x0001`. The resulting candidate IDR/SL word is `0x08000001` for all six verified 4K rows.

## 6. Remaining gates before a camera test

1. Trace how the incoming create-channel parameter object is populated from the selected AVC mode and confirm the exact request values are the ones represented by the six-field unique mapping.
2. Trace the ZV-E10's native compressed 4K YC/IMOLA producer path and determine whether it natively supplies 8-bit or 10-bit samples. An encoder profile alone cannot create higher-precision source samples.
3. Resolve the upstream bitrate discrepancy between the current README and C source; keep ZV-E10 bitrate/peak/CPB fields stock until a matching reference build and target limits are established.
4. Build target-specific ARM/Thumb instruction replay for mode selection, profile changes, and byte-exact OFF restoration.
5. Only after those offline gates pass should a controlled camera test plan be prepared.

## 7. Validator coverage

`audit_avcam.py` now checks:
- the 168-entry create-channel table base resolved from the original `config_create_ch_param` LDR/ADD-PC sequence;
- the consumer's `0x28)-byte stride and `0xA8) iteration bound;
- 4K full records 0–5 and HD full records 10–14, including dimensions at `+0x18/+0x1A) and six-byte signatures at `+0x1C);
- unique row-to-record field-key matches across all 168 records;
- exact full-region hashes and the six AVC rows' GOP/profile values.

The validator is a static byte and instruction-identity check. It does not emulate the encoder, prove native 10-bit YC output, or validate recorded footage.

Reference implementation: https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/cine422/cine422.c
