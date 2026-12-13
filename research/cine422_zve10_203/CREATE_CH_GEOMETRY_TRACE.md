# ZV-E10 2.03 create_ch geometry cross-check

**Target:** `av-cam.bin`, 17,289,388 bytes, SHA-256
`bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa`.

**Scope:** offline byte inspection only. No camera was connected and no live memory or firmware was written.

## Finding

The six-record `create_ch` candidate at PA `0x03E8EFC0`, stride `0x28`, does contain the repeated stock six-byte signature `00 01 01 03 05 07` in every record. However, the 32-bit geometry word at record offset `+0x24` is not uniform:

| Record | PA | Geometry word at +0x24 | Decoded dimensions |
|---:|---:|---:|---:|
| 0 | `0x03E8EFC0` | `0x08700F00` | 3840 × 2160 |
| 1 | `0x03E8EFE8` | `0x08700F00` | 3840 × 2160 |
| 2 | `0x03E8F010` | `0x08700F00` | 3840 × 2160 |
| 3 | `0x03E8F038` | `0x08700F00` | 3840 × 2160 |
| 4 | `0x03E8F060` | `0x08700F00` | 3840 × 2160 |
| 5 | `0x03E8F088` | `0x04380780` | 1920 × 1080 |

The word decodes as two little-endian 16-bit dimensions: width in the low half and height in the high half. The first five therefore represent 3840×2160 records; the sixth is 1920×1080.

A separate five-record HD candidate begins at PA `0x03E8F150`, also with stride `0x28`. All five records in that block carry the `0x04380780` (1920×1080) geometry word.

## Interpretation for the port

The geometry difference is real, but it is not by itself evidence that the six-record candidate is wrong or that record 5 should be skipped.

The current AlphaPrism reference implementation explicitly iterates six native 4K AVC rows and pairs each row index `r` with create-channel record index `r` using the two table strides. Its target-specific 4K create-channel base is consistently at AVC row base + `0x49A0`, the same relative offset as this ZV-E10 candidate. The reference therefore supports index-aligned six-entry pairing as the working hypothesis.

The sixth ZV-E10 record's 1920×1080 geometry still needs an explanation. It could represent a secondary/auxiliary channel associated with the sixth AVC row, but that is only a hypothesis. The exact ZV-E10 code that selects and consumes the table has not been traced yet, so the reference's pairing convention is not proof of the ZV-E10 call path.

The separate five-record HD candidate at `0x03E8F150` has `0x04380780` in all five records and is consistent with the HD row group.

The practical decision is: retain all six candidate records in the analysis, investigate record 5 rather than omitting it, and do not write any profile values until the ZV-E10 consumer and input-format path are understood. The comparison is documented further in [UPSTREAM_REFERENCE_MATRIX.md](UPSTREAM_REFERENCE_MATRIX.md).

## Reproduction

The geometry word for each record can be checked directly in the pinned file at:

- 4K candidate: PA `0x03E8EFC0 + index * 0x28 + 0x24`, index 0–5.
- HD candidate: PA `0x03E8F150 + index * 0x28 + 0x24`, index 0–4.

The 240-byte six-record region SHA-256 is
`139897bd6b8ac31348d55bbe453e676d80764ca897e0933023ef9373189c2ac1`.
The 200-byte five-record HD region was inspected in the same pinned image; its record geometry values were all `0x04380780`.

## Next offline gate

Trace the code that selects and consumes the `create_ch` records and correlate the selected record fields with the AVC row configuration for each native 4K recording setting. Only after that mapping is established should an emulator exercise the candidate 4K 4:2:2 combinations and byte-exact OFF restoration.
