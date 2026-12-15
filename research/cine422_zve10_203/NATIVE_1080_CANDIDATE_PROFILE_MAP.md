# Native 1080p Cine422 companion-profile map — ZV-E10 FW 2.03

**Status:** reference-derived HD companion-profile candidate. Not a deployable ZV-E10 patch and not proof of a working 1080p 4:2:2 recording.

## 1. Exact-target HD encoder rows

The target AVC table begins at PA `0x03E8A620`, with stride `0x64). Rows 10–14 are native 1920×1080 encoder records:

| AVC row | Native frame-rate family | Stock profile bytes | Stock M/N | Stock IDR/SL | Level family |
|---:|---|---|---|---|---|
| 10 | 59.94p | `64 2A 01 00 05 07` | `0x001E0003` | `0x0400003C` | L4.2 |
| 11 | 50p | `64 2A 01 00 05 07` | `0x00180003` | `0x04000030` | L4.2 |
| 12 | 29.97p | `64 29 01 00 05 07` | `0x000F0003` | `0x0400001E` | L4.1 |
| 13 | 25p | `64 29 01 00 05 07` | `0x000C0003` | `0x04000018` | L4.1 |
| 14 | 23.976p | `64 29 01 00 05 07` | `0x000C0003` | `0x04000018` | L4.1 |

The raster word for all five rows is `0x04380780` (1920×1080). The row values above are recorded in [AVCAM_STATIC_AUDIT.md](AVCAM_STATIC_AUDIT.md). The updated read-only validator now checks the six-byte profile bytes and both GOP words for all five HD rows.

## 2. Matching full create-channel records

The ZV-E10 full create-channel table begins at PA `0x03E8EFA4), stride `0x28), with 168 entries. Its record geometry lives at `+0x18/+0x1A), and the six-byte profile field at `+0x1C).

HD records 10–14 are 1920×1080 and currently carry stock profile:

`00 01 01 03 05 07`.

The AVC rows 10–14 each have a unique static six-field content-key match in full create-channel records 10–14 across all 168 table entries. This is a static data correlation, not yet proof that the live recording caller builds the incoming `config_create_ch_param` request from those AVC rows. See [CREATE_CH_GEOMETRY_TRACE.md](CREATE_CH_GEOMETRY_TRACE.md).

## 3. Reference 10-bit 4:2:2 HD companion profile

The current AlphaPrism source uses level-specific AVC profiles for the HD row family:

| AVC row(s) | Reference 10-bit 4:2:2 AVC profile | Reference create-channel profile |
|---|---|---|
| 10–11 (L4.2) | `7A 2A 02 01 04 06` | `01 02 01 03 04 06` |
| 12–14 (L4.1) | `7A 29 02 01 04 06` | `01 02 01 03 04 06` |

In the source's `CINE_NO_HD1080` builds (including ILCE-6100 and ILCE-7RM4A), `want_hd_10b` is true for native 4K Cine422 modes 0–2. The implementation applies these level-specific profiles to HD rows 10–14 and the matching create-channel profile to records 10–14. This occurs even though the separate 6K-to-1080p bypass is compiled out.

This is useful evidence that the reference treats native 4K profile edits and the special 6K-to-1080p bypass as separate code paths. It is **not** a stand-alone 1080p Cine422 menu implementation: in the source, the HD-row changes are companion changes made while a native 4K Cine422 mode is enabled. A target-side 1080p mode-to-row selection trace is still required before claiming independent 1080p operation on the ZV-E10.

## 4. Offline-only candidate model

The shared [model_native_4k_candidates.py](model_native_4k_candidates.py) now includes a separate `1080p-10b-422` in-memory candidate:

- Changes AVC profile bytes only for rows 10–14.
- Changes create-channel profile bytes only for records 10–14.
- Leaves M/N and IDR/SL words stock.
- Leaves target bitrate, peak bitrate, and CPB fields stock.
- Restores only the fields changed by this candidate and checks for byte-for-byte whole-image recovery.

This model is a reference-table simulation. An independent in-memory cross-check against the exact local firmware image changed 45 bytes across AVC rows 10–14 and create-channel records 10–14, then restored those fields to recover the full image byte-for-byte. The repository CLI model was updated for this case, but the complete script has not been executed end-to-end in this session. Neither the cross-check nor the script emulates the native encoder, ISP/YC input, output bit depth, chroma sampling, or final bitstream.

## 5. Offline cross-check result

The exact pinned image passed the HD stock baseline checks for all five profile bytes, M/N values, IDR/SL words, create-channel dimensions, and stock signatures. The separate 10-bit 4:2:2 companion candidate altered 45 bytes in an in-memory copy; restoring only the approved profile-field ranges returned the entire 17,289,388-byte image to the stock SHA-256. No binary or modified firmware file was written.

## 6. Remaining requirements

1. Trace the runtime caller that maps the selected movie recording mode to AVC rows 10–14 and populates the create-channel request.
2. Determine whether the stock ZV-E10 1080p YC producer provides the format expected by the 10-bit 4:2:2 encoder candidate.
3. Validate the HD profile and create-channel field semantics against the exact ZV-E10 encoder path, not just the AlphaPrism reference.
4. Resolve GOP and bitrate/peak/CPB limits for the HD modes before changing any of those fields. The model intentionally leaves them stock.
5. Only after those offline checks should a controlled 1080p camera test be considered.

No camera test or user action is needed yet.
