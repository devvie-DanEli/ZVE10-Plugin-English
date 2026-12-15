# AlphaPrism Cine422 reference matrix relevant to ZV-E10 2.03

**Purpose:** record which parts of the A6400/A7C Cine422 implementation are useful references and which are target-specific.

## Native 4K is separate from the 6K-to-1080p bypass

The current AlphaPrism `mods/cine422/cine422.c` source defines distinct video modes:

- Native 4K 10-bit 4:2:0.
- Native 4K 10-bit 4:2:2 All-Intra.
- Native 4K 8-bit 4:2:2.
- A separate 6K-oversampled-to-1080p 10-bit 4:2:2 mode using an HD-specific bypass path.

The source marks ILCE-6100 and ILCE-7RM4A builds with `CINE_NO_HD1080`, because their HD bypass/YC sites were not located. Those builds still include the native 4K modes, bitrate controls, and GOP controls. This is a strong reference that the native 4K Cine422 work need not wait for a 6K-to-1080p sensor path.

Reference source: https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/cine422/cine422.c

## Six-row AVC / create-channel pairing is verified in the ZV-E10 image

The reference's `preflight_video` and patch loops iterate 4K indices 0–5 and address:
- AVC row: `CINE_ROW_BASE_PA + r * 0x64`.
- Six-byte create-channel profile field: `CINE_CH_4K_BASE_PA + r * 0x28`.

In the reference, `CINE_CH_4K_BASE_PA` is the profile-field address, not the start of the full 0x28-byte record. The same distinction applies to the ZV-E10.

The ZV-E10 full create-channel table starts at PA `0x03E8EFA4`, has 168 records at stride `0x28), and stores width/height at `+0x18/+0x1A) and the six-byte profile at `+0x1C). Its `config_create_ch_param` consumer resolves this exact base from a target-side LDR/ADD-PC pair, iterates 168 records, and compares dimensions and configuration fields.

A six-field key built from the inspected AVC-row fields and create-channel record fields finds a unique content match for AVC rows 0–5 at create-channel records 0–5 across the entire 168-record table. The same static correlation holds for HD rows 10–14 and create-channel records 10–14. All six 4K records are 3840×2160; the previous claim that record 5 was 1080p came from reading `+0x24` relative to the profile-field address instead of `+0x18` relative to the full record base.

This verifies the table consumer, record geometry, and static field-key correlation. It does **not** yet prove that the runtime caller builds the consumer's incoming parameter object from those AVC rows. See [CREATE_CH_GEOMETRY_TRACE.md](CREATE_CH_GEOMETRY_TRACE.md) for the literal calculation, comparison fields, and hashes.

## Input-format caution from a separate hardware report

AlphaPrism issue #1310 documents an A6400-specific case where switching between compressed 4K and an uncompressed HD 4:2:2 bypass could leave the IMOLA chroma setting in the wrong state, producing corrupted 4K footage. The proposed correction conditions the IMOLA input-chroma flag on the compression state: compressed 4K stays on the stock chroma setting, while the uncompressed HD bypass uses the alternate value.

Reference issue: https://github.com/AlphaPrism-dev/prism-research/issues/1310

This is a warning from another body, not proof of identical ZV-E10 behavior. It supports keeping native compressed 4K and uncompressed HD bypass changes separate until the ZV-E10's own producer/consumer path is mapped.

## ZV-E10 porting boundary

What is verified in the ZV-E10 2.03 image:

- Six native 4K AVC rows are type 4 / 3840×2160 and carry the expected stock profile and GOP fields.
- The full 168-entry create-channel table is located and consumed by `config_create_ch_param`.
- Full-record geometry and six-byte profile offsets are mapped independently.
- AVC rows 0–5 have unique static six-field key matches in create-channel records 0–5; HD rows 10–14 likewise match records 10–14.
- The exact full-record and signature-field hashes are enforced by the read-only validator.

What is still missing:

- A complete caller trace proving how the selected AVC record is transformed into the incoming parameter object consumed by `config_create_ch_param`.
- Confirmation that the native 4K YC producer/input path supplies the expected precision and chroma format.
- Target-specific validation of the proposed 4:2:2 profile values, GOP, and bitrate limits.
- ARM/Thumb replay for stock → candidate modes → byte-exact OFF restoration.

No A6400/A7C instruction addresses or patch values should be copied into the ZV-E10 binary without target-specific identity and replay.
