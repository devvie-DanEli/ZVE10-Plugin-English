# Cine422 4K encoder table trace — ZV-E10 FW 2.03

**Status: exact-target stock data inventory verified; Cine422 mode behavior and table consumers are not yet proven.**

Target image:
- File: `av-cam.bin`
- Size: 17,289,388 bytes
- SHA-256: `bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa`
- Address conversion: `VA = PA + 0x60000000`; file offset = `PA - 0x035C6000`.

No camera connection, live-memory write, firmware write, reboot, or deployment was performed.

## 1. Six native 4K AVC rows are present

The target AVC row table begins at PA `0x03E8A620` (VA `0x63E8A620`) with a `0x64)-byte stride. Rows 0–5 all have:
- row type: `4`;
- raster word: `0x08700F00`, corresponding to 3840×2160;
- stock six-byte profile at row offset `+0x25): `64 33 01 00 05 07`.

The exact 600-byte stock row region (rows 0–5) has SHA-256:

`59030ef69feb6b3f51d23b70eb396c39538c8812ae0c8dd558d15bcb63cb5234`

The six profile bytes match the stock 4K profile used by the upstream Cine422 reference implementation (`PROF_4K_STK`). This establishes a structurally compatible stock profile field in the ZV-E10 image. It does not establish that changing it alone produces a valid 4:2:2 recording.

## 2. Six matching create-channel records are present

The candidate 4K create-channel table begins at PA `0x03E8EFC0` (VA `0x63E8EFC0`) with a `0x28)-byte stride. Each of its six records begins with the stock six-byte sequence:

`00 01 01 03 05 07`

The exact 240-byte region (six records) has SHA-256:

`139897bd6b8ac31348d55bbe453e676d80764ca897e0933023ef9373189c2ac1`

That six-byte stock sequence matches the upstream Cine422 reference's `CH_STK`. The address, count, stride, and record signature are now checked by the exact-image validator.

**Important boundary:** the six-record block is still a create-channel *candidate*. Its ZV-E10 callsites have not yet been traced to prove that it is the create-channel table consumed alongside AVC rows 0–5. The structural match is encouraging but is not a complete call-path proof.

## 2.1 Create-channel geometry cross-check

A deeper byte-level inspection of the six-record create-channel candidate at PA `0x03E8EFC0` found that its `+0x24` geometry word is not uniform: records 0–4 are `0x08700F00` (3840×2160), while record 5 is `0x04380780` (1920×1080). The separate five-record HD candidate at `0x03E8F150` has `0x04380780` in all five records.

The AlphaPrism reference explicitly pairs six AVC rows with six create-channel records by index, and its target builds use the same `+0x49A0` relative table offset. This strengthens the six-entry block as the candidate to investigate, but does not prove the ZV-E10 consumer path. Record 5's 1080p geometry could be an auxiliary channel associated with the sixth AVC row; that remains a hypothesis. Keep record 5 in the analysis rather than omitting it, and map its actual consumer before writing any values. See [CREATE_CH_GEOMETRY_TRACE.md](CREATE_CH_GEOMETRY_TRACE.md) and [UPSTREAM_REFERENCE_MATRIX.md](UPSTREAM_REFERENCE_MATRIX.md). The read-only validator checks the geometry sequence as well as signatures and hashes.

## 3. What the upstream Cine422 4K modes would change

The reference implementation defines these six-byte parameter sets:

| Mode family | AVC profile bytes | create-channel bytes |
|---|---|---|
| 4K 10-bit 4:2:0 | `6E 33 01 01 04 06` | `01 01 01 01 04 06` |
| 4K 10-bit 4:2:2 All-Intra | `7A 33 02 01 06 06` | `01 02 01 00 06 06` |
| 4K 8-bit 4:2:2 | `7A 33 02 00 05 07` | `00 02 01 01 05 07` |
| 4K 10-bit 4:2:2 (long-GOP) | `7A 33 02 01 04 06` | `01 02 01 03 04 06` |

These are reference values, **not proposed ZV-E10 patch values**. Before any are considered for this target, the next work is to prove the table consumers and confirm that the target's encoder accepts these parameter combinations.

## 4. Relationship to the HD / 6K-to-1080 path

The target's HD rows 10–14 are a separate set of 1920×1080 AVC records. The upstream Cine422 implementation changes those rows for its 10-bit 4:2:2 modes. The optional 6K-to-1080p mode also requires a separate set of HD pipeline changes involving YC/SSYC, APL0, and IMOLA.

The ZV-E10 target already has a high-confidence IMOLA `input_image_chroma` setter at VA `0x6368C976), but its SSYC source fields and APL0 bypass are not yet fully mapped. Separately, native receiver-profile evidence does not show a 6K-class active rectangle at 59.94 fps. Therefore, the current 6K-to-1080p60 route remains blocked by stronger evidence than the 4K encoder-table route.

This means the 6K limitation should not be used to dismiss the 4K 4:2:2 modes. They are separate paths and must be assessed independently.

## 5. Next gates for the 4K Cine422 path

1. Trace every code reference/consumer of the AVC row table and candidate create-channel table in the exact ZV-E10 2.03 image.
2. Confirm that AVC rows 0–5 and the six create-channel records are selected together for native 4K recording.
3. Compare the target's encoder field handling against the upstream Cine422 4K profile changes, including GOP and bitrate fields.
4. Build an offline target-specific replay/model for stock → each candidate profile → stock restoration, with fail-closed byte checks.
5. Only after these gates pass, assess whether a controlled camera test is justified.

## 6. Validator coverage

`audit_avcam.py` now checks:
- all six 4K AVC rows have type 4 and 3840×2160 raster;
- all six stock profile fields equal `64 33 01 00 05 07`;
- all six create-channel candidate records begin with `00 01 01 03 05 07`;
- the 600-byte AVC row-region hash and 240-byte create-channel-region hash match this exact firmware image.

These checks independently passed against the re-materialized `av-cam.bin` in the analysis environment. The full audit script has not yet been run end-to-end. The checks verify target bytes and table layout; they do not emulate firmware or establish successful recording.

Reference implementation: https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/cine422/cine422.c

## 2.2 Exact-target GOP baseline matches the reference arrays

The six target AVC rows' stock M/N words are exactly:

`0x000F0003, 0x000C0003, 0x000F0003, 0x000C0003, 0x000C0003, 0x000C0003`.

Their stock IDR/SL words are exactly:

`0x0800001E, 0x08000018, 0x0800001E, 0x08000018, 0x08000018, 0x08000018`.

All twelve values were independently compared with the arrays used by the AlphaPrism reference and matched row-for-row in the pinned ZV-E10 2.03 firmware. The read-only validator now checks both arrays. See [NATIVE_4K_CANDIDATE_PROFILE_MAP.md](NATIVE_4K_CANDIDATE_PROFILE_MAP.md) for the mode-specific reference values and scope.
