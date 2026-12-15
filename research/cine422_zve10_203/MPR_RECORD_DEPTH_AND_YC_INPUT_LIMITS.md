# Recording-depth and YC input-format evidence — ZV-E10 2.03 Cine422

**Purpose:** keep the Linux recording-depth configuration path separate from proof of the native RTOS YC producer format. This evidence informs whether a 10-bit Cine422 option may be possible, but it does not approve a target patch.

**Sources:** the matching ZV-E10 research repository's original-instruction Unicorn reports under `research/firmware/raw_frame_source/verified_yc/evidence/producer-depth-20261030/` and `high-depth-review-20261030/`. Those tests were offline, with controlled memory/service fixtures; no camera IPC, sensor/ISP execution, or recorded pixel capture was performed in those tests.

## 1. Linux-side recording-depth API is real, but it caches a setting

The matching `libmpr.so` artifact is 13,021,036 bytes with SHA-256:

`68f426bf362783de9e548f5b84d3ba9093097b87de84ff4f94643994f5389a37`.

The MPR API path is:

| Component | ELF-relative address | Established behavior |
|---|---:|---|
| `MprIf::SetRecVideoBitDepth` | `0x8AEE08` | Forwards a channel/depth pair |
| `FeaIf::SetRecVideoBitDepth` | `0x5549A4` | Converts the enum and forwards to FeaCore |
| `FeaCore::SetRecVideoBitDepth` | `0x5420DC` | Accepts depth enum 0, 1, or 2 in allowed states |
| `MprMonCtrl::CnvVideoBitDepth` | `0x899774` | Names 0=8-bit, 1=10-bit, 2=12-bit; 3=unknown |

The FeaCore setter stores the requested enum at:

`object + channel * 0x108 + 0x176C`.

Original-instruction tests exercised valid values 0/1/2 and error cases for invalid depth or disallowed state. This proves an MPR recording-depth setting/cache exists. It does not set an ISP register or prove the sample precision of a live YC buffer.

## 2. The record-start chain carries the selected depth into MovieRecParam

`FeaCore::RecStart` at `libmpr.so+0x543324` reads the channel's cached depth and copies it to `MovieRecParam +0x6C`. Twelve controlled original-instruction slices covered all four channel indices and depth values 0/1/2.

`MovieRecorder::ConvMovieRecParam` at `0x3F6370` reads color/depth from offsets `+0x68/+0x6C` and passes them to a virtual picture-quality converter. The exported MovieRecorder converter at `0x3F6282` forwards to `PubUtil::ConvertPictureQualityMpr2Pub` at `0x737FBC`.

The exact runtime virtual-table binding was not executed in the cited fixture. The chain is a credible recording-parameter route, not an observed camera recording.

## 3. The downstream quality map supports some 10-bit identifiers, not 12-bit evidence

The original `PubUtil::ConvertPictureQualityMpr2Pub` was executed in 504 controlled cases (42 quality enum values × 2 color enums × 2 boolean values × 3 depth enums).

- Depth enum 1 (named 10-bit) selects a different public quality identifier for some input combinations.
- Depth enum 2 (named 12-bit) returns exactly the same public quality identifier as depth enum 0 (named 8-bit) in all 168 quality/color/boolean combinations.
- A second `MprLibCore::GetPictureQualityForCodecDrv` helper was exercised in 252 cases; depth 2 likewise matched depth 0 in all 84 quality/color cases. No direct Thumb BL caller to that overload was found, so it must not be assumed to be the live record-start consumer.

Examples from the public-quality conversion fixture:

| MPR quality | Color enum | depth 0 | depth 1 | depth 2 |
|---:|---:|---:|---:|---:|
| 8 | 0 | 24 | 67 | 24 |
| 12 | 0 | 49 | 80 | 49 |
| 13 | 0 | 48 | 84 | 48 |
| 14 | 0 | 52 | 73 | 52 |
| 18 | 0 | 54 | 69 | 54 |
| 36 | 0 | 255 (rejected) | 82 | 255 (rejected) |

These are software quality identifiers, not pixel-depth measurements. The tests show a distinct 10-bit configuration route for some qualities; they do not demonstrate that the active image producer supplies genuine 10-bit samples or that the ZV-E10's six native 4K AVC rows select those identifiers.

## 4. The ImageSizeInfo -> encoder open-param helper carries only a binary depth flag

In the RTOS image, the `sfmc_enc_codec_video::open` caller at VA `0x6368E848` calls a helper at `0x6368C924` with a YC ImageSizeInfo pointer and an output substructure at request offset `+0x3C). The same caller passes the request base to a separate open-param diagnostic at `0x6368CFFC).

The helper copies geometry from native ImageSizeInfo offsets `+0x18/+0x1A/+0x20/+0x22`, normalizes source compression byte `+0x2F` to a small 0..3 range, and reads source byte `+0x36`. For the output request substructure:
- source `+0x36 == 0` writes output `+0x14 = 0`;
- any nonzero source `+0x36` writes output `+0x14 = 1`;
- output `+0x18) receives the normalized compression value;
- output `+0x1C) (the request's `input_image_chroma` field at request `+0x58`) is set to 0.

The open-param diagnostic at `0x6368CFFC` independently labels request offsets:
- request `+0x50`: `input_image_bit_depth`;
- request `+0x54`: `input_image_compress`;
- request `+0x58`: `input_image_chroma`.

**Critical boundary:** this proves that a metadata byte is collapsed to a 0/1 request flag. It does not connect that flag to the MPR 0/1/2 depth enum, establish that nonzero means exactly 10-bit, or prove that `input_image_chroma=0` means 4:2:2. The diagnostic only reads and labels the existing request; it does not configure the producer.

## 5. Two earlier shortcuts are explicitly rejected

### Imola "capacity" constants are not pixel-buffer byte sizes

The block at VA `0x639F506E` uses width × height arithmetic and compares the pixel-count result against `0x1FA400`, `0x4F1A00`, and `0x7E9000`. Twelve controlled original-instruction tests show that the same width/height selects the same bucket for depth 0 and depth 1. These constants select internal identifiers; they do not establish packed 10-bit (2.5 B/pixel), padded 10-bit (4 B/pixel), plane layout, row stride, or buffer allocation capacity.

### A record-copy/pointer-adjustment branch is not a pixel-plane bypass

At VA `0x639E953E), a flag at object `+0x4BB0) enables a 64-byte record copy and pointer mapping/offset adjustment. Its value 0 or 2 skips that operation. Tests with mocked copy/mapping services do not establish that it bypasses an 8-bit pixel-plane copy or selects high-depth input.

## 6. Implication for the native 4K Cine422 port

The native 4K encoder/profile table investigation remains independent of the 6K-to-1080p bypass.

- The 4K 8-bit 4:2:2 profile and create-channel values remain the most conservative reference candidate to validate first.
- The 10-bit 4:2:2 All-Intra profile has a plausible software recording-depth path, but the real YC producer precision and format still have to be proved.
- Do not transplant the HD-bypass IMOLA/SSYC/APL0 changes into native 4K merely because they appear in the same upstream project.
- Keep the ZV-E10's bitrate/peak/CPB fields stock until the target-specific row consumer and current upstream source/README bitrate discrepancy are resolved.
- Do not prepare or install a binary from the MPR enum, the ImageSizeInfo flag, or capacity constants alone.

## 7. Remaining proof needed

1. Establish the actual call path that selects the six native 4K AVC records and transforms the selected encoder mode into the create-channel request object.
2. Identify the native 4K YC producer's hardware format/precision source, not only metadata setters/getters.
3. Associate the producer's live allocation and buffer layout with that mode: real bit depth, chroma subsampling, packing, planes, per-row stride, capacity, completion, ownership and cache coherency.
4. Reconcile the encoder's `input_image_chroma` value with the ZV-E10's actual 4:2:2 source format.
5. Run an exact-target instruction replay of stock → candidate → OFF restoration before deciding whether any live test is justified.

No camera test is requested by this research stage. No camera firmware, RAM, settings, or plugin behavior was changed.
