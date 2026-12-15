# ZV-E10 2.03 create_ch consumer and geometry — corrected

**Target:** pinned `av-cam.bin`, 17,289,388 bytes, SHA-256
`bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa`.

**Scope:** offline byte inspection and original Thumb instruction disassembly only. No camera access, RAM writes, firmware writes, or deployment.

## Correct full-record table

The full create-channel table begins at:

- PA: `0x03E8EFA4`
- File offset: `0x008C8FA4`
- Record stride: `0x28`
- Record count scanned by the consumer: `0xA8` (168)
- Width/height: u16 at record offsets `+0x18` and `+0x1A`
- Six-byte create-channel profile: record offset `+0x1C`

The earlier constants `0x03E8EFC0` and `0x03E8F150` are **not full-record bases**. They point to the six-byte profile fields at `record + 0x1C`:

- 4K profile field PA: `0x03E8EFC0` = full record 0 profile field.
- HD profile field PA: `0x03E8F150` = full record 10 profile field.

## Direct ZV-E10 consumer trace

The consumer is the target's `config_create_ch_param` path, whose Thumb entry is file offset `0x004377CC` (runtime VA `0x639FD7CC`). Its table base is recovered directly from its own instructions:

1. At file offset `0x00437824`, `LDR r7, [PC, #0x2D8]` reads the literal at `0x00437B00`.
2. The literal word is `0x00491768`.
3. At file offset `0x00437838`, `ADD r7, PC` uses PC `0x0043783C`.
4. The resolved file target is `0x00491768 + 0x0043783C = 0x008C8FA4`, exactly the full table base above.

The consumer then iterates records with a `0x28` increment and an index limit of `0xA8` (168). The verified loop bytes at `0x00437980` include the index increment, `add r6, #0x28`, compare against `0xA8`, and branch back.

During the match loop, the code reads these table fields and compares them with its incoming parameter object:

| Full record field | Incoming parameter field |
|---|---|
| `+0x00` | `+0x14` |
| `+0x08` | `+0x20` |
| `+0x0C` | `+0x1C` |
| `+0x10` | `+0x34` |
| `+0x18` width | `+0x08` |
| `+0x1A` height | `+0x0A` |
| `+0x04` | checked against `0xFFFFFFFF` in the sentinel branch |

This is an actual table consumer, not merely a matching stride or byte-pattern hypothesis.

## Native 4K and HD records

The full record's geometry is at `+0x18`, **before** the six-byte profile at `+0x1C`.

| Table index | Full record PA | Raster at +0x18 | Profile field at +0x1C | Signature |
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

Records 6–9 are also 1920×1080, but carry the separate signature `00 01 01 02 01 07`.

## Static AVC-row / create_ch-record field correlation

The six native 4K AVC rows match the first six full create-channel records by a six-field key. Across all 168 create-channel records, each AVC row's key has exactly one match, and it is the same index:

| AVC row | Matched create_ch record | Unique match across all 168 |
|---:|---:|---|
| 0 | 0 | PASS |
| 1 | 1 | PASS |
| 2 | 2 | PASS |
| 3 | 3 | PASS |
| 4 | 4 | PASS |
| 5 | 5 | PASS |

The same check maps AVC HD rows 10–14 uniquely to create-channel records 10–14.

For the 4K full six-record region, SHA-256 is
`2b05aa2998744f7e51469720130291d8e4b357d82b6556f9b372921b2f7b1c9b`.
The concatenated six signature fields hash to
`538e3d2bf1bef1356216a8835a4835c57e1941a5b099d0112a1c2d2249266241`.

For the HD full records 10–14, SHA-256 is
`bee610ebc9c56658e7c46da08e5b31b0c8c9563444a41b9c5142d737aac894be`.

## Record-to-descriptor builder: confirmed second consumer

The table lookup does not stop after identifying a matching row. The selected record index is passed to a second helper at file offset `0x004376F4` (`config_create_ch_param` calls it from four branches at `0x00437906`, `0x0043794C`, `0x004379B4`, and `0x00437A14`).

The helper independently resolves the same full table base:
- LDR at `0x00437736` reads the literal at `0x004377C4`, value `0x00491866`.
- ADD r3,PC at `0x0043773A` uses Thumb PC = instruction address + 4, `0x0043773E`.
- The result is `0x00491866 + 0x0043773E = 0x008C8FA4`, the same full create-channel table base.
- It multiplies the selected index by `0x28`, then reads geometry at full-record offset `+0x18).

This matters because the index found by `config_create_ch_param` is reused to build the next 16-byte descriptor from that exact full record. It is not merely a diagnostic lookup.

### Fields used to construct the 16-byte descriptor

The helper receives:
- the incoming parameter object in `r6`;
- the selected create-channel record index in `r5`;
- the output descriptor in `r4`.

Its geometry-selection logic is directly visible:
- When incoming parameter field `+0x14` is 5, 6, or 7, it takes width and height from the selected record's `+0x18/+0x1A`. If incoming field `+0x1C` is nonzero, it doubles the selected height.
- Otherwise, when incoming field `+0x20` is in 6–9, it supplies 1920×1080.
- For the other values in that branch, it supplies 3840×2160.

The semantic names for those incoming selector fields are not yet recovered, so the numeric ranges above are code facts, not guessed mode labels.

After geometry, the helper copies raw bytes from the selected record into the descriptor:
- record `+0x1C..+0x1F` → descriptor `+0x04..+0x07`;
- record `+0x20..+0x21` → descriptor `+0x08..+0x09`;
- descriptor `+0x0A` is set to zero;
- record `+0x23..+0x25` → descriptor `+0x0B..+0x0D`;
- descriptor `+0x0E) is set to zero. The caller zero-initializes the 16-byte output block before calling this helper.

For example, with the table-derived geometry branch and no height doubling, the six native 4K records produce the same raw descriptor:

`00 0F 70 08 00 01 01 03 05 07 00 01 00 00 00 00`

The five 1080p records 10–14 produce:

`80 07 38 04 00 01 01 03 05 07 00 01 00 00 00 00`

This confirms the full create-channel record is actively transformed into an encoder-side image descriptor. It does not yet prove which user-facing recording option populates the incoming selector fields, or whether changing the descriptor/profile alone yields valid 4:2:2 samples.

The read-only validator now checks both independent table-base references (the lookup function and this descriptor builder), its geometry-load instruction sequence, and all four callsites from the consumer.

## Explicit correction to the earlier analysis

The previous audit treated `0x03E8EFC0` (record 0's `+0x1C` profile field) as if it were the start of a complete `0x28)-byte record, then read geometry at `+0x24`. That read actually landed on the **next full record's** `+0x18) width/height field. This caused the false conclusion that 4K record 5 was 1080p.

The correct geometry read is from the full record base at `0x03E8EFA4 + index * 0x28 + 0x18`. All six native 4K records are 3840×2160. The earlier 240-byte overlapping-region hash `139897bd6b8ac31348d55bbe453e676d80764ca897e0933023ef9373189c2ac1` must not be used as the hash of six complete records.

The read-only validator and candidate dry-run model have been corrected to use the full table base, geometry offset, consumer anchor, and unique AVC-to-create_ch key matches.

## What this does and does not prove

**Now verified:** the ZV-E10 consumer's table base, 0x28-byte stride, 168-entry scan, geometry/profile field locations, stock signatures, and unique static field-key correlations between AVC rows and create-channel records. The actual caller that populates the consumer's incoming request object remains untraced.

**Still unverified:** whether the reference-derived 4:2:2 profile bytes configure the ZV-E10's encoder and YC producer correctly, whether the resulting samples are natively 8-bit or 10-bit, and whether recordings are valid and stable. These remain the hard gates before a deployable mod or camera test.
