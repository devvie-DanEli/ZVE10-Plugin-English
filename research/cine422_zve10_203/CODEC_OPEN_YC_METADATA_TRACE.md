# ZV-E10 2.03 codec-open YC metadata trace

**Status:** exact target code now connects the incoming `PIN_YC_IMAGE_SIZE_INFO` object to the video encoder's open-message fields. The depth-labelled field is populated as a boolean, not as an 8/10/12/14 numeric depth. This does not prove the precision of the actual YC samples.

**Firmware:** pinned ZV-E10 FW 2.03 `av-cam.bin`, SHA-256
`bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa`.

No camera access, live-memory write, firmware write, or deployment was performed.

## 1. Encoder open path

The demangled method at file offset `0x00C8848` is:

```
sfmc_enc_codec_video::open(
    const McIf::PRM_AVSC_CMD&,
    const DataflowInfra_StdYc::PIN_YC_IMAGE_SIZE_INFO&,
    DataflowInfra_StdYc::PIN_YC_CAPTURE_GAMMA,
    DataflowInfra_StdYc::PIN_YC_COLORIMETRY)
```

The open routine builds a `resource_video_enc_open_param_t`-shaped object beginning at stack offset `sp+0x20), fills its image-info subrecord at `sp+0x5C), runs the parameter logger at `0x00C6FFC`, and sends the open resource message through `send_resource_msg<... id 256 ...>` at `0x00C8780` (callsite `0x00C89AC`).

At `0x00C8968..0x00C8970`, it passes:
- `r1 = r8`: the `PIN_YC_IMAGE_SIZE_INFO` input;
- `r3 = sp+0x5C`: the output image-info subrecord within the open parameter;
- and calls helper `0x00C6924`.

The open parameter begins at `sp+0x20`, so the subrecord begins at open-parameter offset `+0x3C`.

## 2. Source metadata copied into the open parameter

The helper at file offset `0x00C6924` reads the following fields from the incoming `PIN_YC_IMAGE_SIZE_INFO`:

| Source field | Copied to output subrecord |
|---|---|
| `+0x18` | `+0x00` |
| `+0x1A` | `+0x02` |
| `+0x1C` | `+0x04` |
| `+0x1E` | `+0x06` |
| `+0x20` | `+0x08` |
| `+0x22` | `+0x0A` |
| `+0x24` | `+0x0C` |
| `+0x26` | `+0x0E` |
| `+0x28` | `+0x10` |
| `+0x2A` | `+0x12` |

The same helper normalizes source compression metadata:
- It reads byte `PIN_YC_IMAGE_SIZE_INFO+0x2F`.
- Values `1`, `2`, and `3` are retained.
- Other values are changed to `0`.
- The result is stored at output-subrecord `+0x18`.

The most important depth-related behavior is:

```asm
0x00C696C  ldrb.w r3, [r1, #0x36]
0x00C6970  cbz    r3, 0x00C6974
0x00C6972  movs   r3, #1
0x00C6974  str    r3, [r4, #0x14]
```

In effect, source byte `+0x36) becomes:
- output `+0x14 = 0` if the source byte is zero;
- output `+0x14 = 1` for **any nonzero** source byte.

The helper then writes zero to output `+0x1C`.

## 3. The output fields' codec labels

A separate diagnostic routine prints fields from the same open-parameter object. The exact strings and corresponding field loads are:

| Open-parameter offset | Diagnostic label | Code field load |
|---:|---|---|
| `+0x50` | `input_image_bit_depth` | `[r4,#0x50]` at `0x00C7614` |
| `+0x54` | `input_image_compress` | `[r4,#0x54]` at `0x00C7646` |
| `+0x58` | `input_image_chroma` | `[r4,#0x58]` at `0x00C7678` |

Because the subrecord starts at open-parameter offset `+0x3C`, those fields correspond exactly to output subrecord offsets `+0x14`, `+0x18), and `+0x1C`.

That confirms the critical interpretation:
- The field named `input_image_bit_depth` receives a **0/1 flag** derived from source byte `+0x36), not a numeric 8/10/12/14 depth.
- The field named `input_image_compress` receives the normalized compression value from source byte `+0x2F).
- The `input_image_chroma` field in this codec-open parameter is set to zero by this helper.

Do not confuse this codec-open structure with the separate IMOLA input-parameter object, which also has a field named `input_image_chroma`. Similar labels at different pipeline layers do not make the structures or their producer contracts interchangeable.

## 4. What this does and does not establish

**Verified in the ZV-E10 firmware:**
- The encoder open method accepts a `PIN_YC_IMAGE_SIZE_INFO` object.
- It forwards dimensions, offsets, compression metadata, and a depth-related presence flag to its resource open parameter.
- The resource field labelled `input_image_bit_depth` is only a boolean in this conversion.
- A separate codec depth-name mapper elsewhere maps values `0/1/2/3` to `DEPTH_8/10/12/14`, but no bridge from that numeric enum to this `PIN_YC_IMAGE_SIZE_INFO+0x36` byte has been established.

**Not established:**
- Who populates `PIN_YC_IMAGE_SIZE_INFO+0x36`.
- Whether a nonzero value means 10-bit, 12-bit, or simply that depth metadata is present.
- The native sample packing, chroma order, or whether the YC producer really supplies 4:2:2.
- Whether changing the AVC/create-channel profile will alter the YC producer or only configure the encoder to expect a different input.

Therefore no 10-bit Cine422 mode should be described as proven from the encoder profile bytes. The next offline task is to trace the producer that constructs the exact `PIN_YC_IMAGE_SIZE_INFO` instance supplied to `sfmc_enc_codec_video::open` and `start`, including the writer of byte `+0x36`. This producer trace must be completed before a native-depth claim or camera test.

## 5. Reproducible instruction anchors

The read-only static validator now checks:
- open entry `0x00C8848` and the call to `0x00C6924`;
- helper entry `0x00C6924`;
- source compression normalization at `0x00C6958);
- source depth-flag normalization and chroma zeroing at `0x00C696C);
- diagnostic names and the three open-parameter field offsets at `0x00C760A), `0x00C763C), and `0x00C766E`.

No values are written to the firmware by this audit.
