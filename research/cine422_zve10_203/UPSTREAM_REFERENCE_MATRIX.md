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

## Six-row AVC / create-channel pairing used by the reference

In the reference's `preflight_video` and patch loops, the 4K path iterates row indices 0–5 and computes:

- AVC row: `CINE_ROW_BASE_PA + r * 0x64`.
- 4K create-channel record: `CINE_CH_4K_BASE_PA + r * 0x28`.

The reference source therefore uses index-aligned six-entry AVC/create-channel pairs for its supported target builds. Its target constants consistently place the candidate 4K create-channel base at AVC row base + `0x49A0`. The ZV-E10 candidate base has the same relative offset, and its six rows have matching stock profile signatures and exact pinned-image hashes.

This strengthens the ZV-E10 six-entry candidate as the correct block to investigate. The ZV-E10 record 5 having 1920×1080 geometry at `+0x24` is a real difference to explain, not by itself a reason to discard record 5 or break the reference's index pairing. A secondary/auxiliary channel is one possible explanation, but that remains a hypothesis until the ZV-E10 consumer is traced.

## Input-format caution from a separate hardware report

AlphaPrism issue #1310 documents an A6400-specific case where switching between compressed 4K and an uncompressed HD 4:2:2 bypass could leave the IMOLA chroma setting in the wrong state, producing corrupted 4K footage. The proposed correction conditions the IMOLA input-chroma flag on the compression state: compressed 4K stays on the stock chroma setting, while the uncompressed HD bypass uses the alternate value.

Reference issue: https://github.com/AlphaPrism-dev/prism-research/issues/1310

This is a warning from another body, not proof of identical ZV-E10 behavior. It supports keeping native compressed 4K and uncompressed HD bypass changes separate until the ZV-E10's own producer/consumer path is mapped.

## ZV-E10 porting boundary

What is verified in the ZV-E10 2.03 image:

- Six 4K AVC rows have the stock profile bytes expected by the reference.
- Six create-channel candidate records have the stock six-byte signature.
- The six-record block begins at AVC row base + `0x49A0`.
- The pinned-image validator checks the exact table hashes and per-record geometry.

What is still missing:

- The ZV-E10 code path that selects each AVC row.
- The ZV-E10 consumer relationship between AVC row `r` and create-channel record `r`.
- Confirmation that the 4K input path should retain the stock compressed chroma setting.
- Target-specific offline replay of each supported 4K mode, including byte-exact restoration.

No A6400/A7C instruction addresses or patch values should be copied into the ZV-E10 binary without target-specific identity and replay.
