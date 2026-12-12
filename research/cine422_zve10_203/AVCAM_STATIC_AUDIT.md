# ZV-E10 FW 2.03 Cine422 static audit (av-cam.bin)

**Status: partial static map; not a port and not deployable.**  
**Target image:** 17,289,388 bytes, SHA-256 `bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa`.  
**ORIL:** version 4, data VA `0x64560700`, data size `0x000D7A20`.  
**Address conversion:** file offset = VA - `0x635C6000`; PA = `0x035C6000` + file offset.

All findings below came from offline analysis of the uploaded firmware binary. No camera connection or write was performed.

## 1. HD encoder rows

The target's AVC row table starts at PA `0x03E8A620`, stride `0x64`. Rows 10–14 are native 1920×1080 encoder records:

| Row | Mode | Frame code | Profile word | M/N word | IDR/SL word |
|---:|---|---:|---:|---:|---:|
| 10 | 59.94p | 0 | `0x012A6401` | `0x001E0003` | `0x0400003C` |
| 11 | 50p | 1 | `0x012A6401` | `0x00180003` | `0x04000030` |
| 12 | 29.97p | 2 | `0x01296401` | `0x000F0003` | `0x0400001E` |
| 13 | 25p | 3 | `0x01296401` | `0x000C0003` | `0x04000018` |
| 14 | 23.98p | 5 | `0x01296401` | `0x000C0003` | `0x04000018` |

Every one has raster word `0x04380780` (1920×1080), quality 13. Row 10 confirms the encoder has a native 1080p59.94 record. It does **not** prove that the sensor/YC path feeding it is 6K oversampled at 59.94p.

## 2. create_ch table candidates

The following bases have the expected six-byte record signature `00 01 01 03 05 07` in every expected record:

- 4K candidate: PA `0x03E8EFC0`, six records, stride `0x28`.
- HD candidate: PA `0x03E8F150`, five records, stride `0x28`.

Their offsets from the AVC row table (`+0x49A0` and `+0x4B30`) match the established A6400/A7C layouts. They remain candidates until their ZV-E10 call sites are cross-referenced to the corresponding row groups.

## 3. Candidate code sites and an important correction

### IMOLA InputBufferWidth ×2 — high-confidence structural candidate

- VA / PA: `0x639FA568` / `0x039FA568`.
- The exact 26-byte stock sequence used by the A6400/A7C/A7M3 implementations occurs once in this image.
- The surrounding function reads a width-like value from `[r5,#0x798]`, stores it at `[r4,#0x1c]`, and branches on a separate state at `[r5,#0x7b0]`.
- This resembles the reference conditional width-doubling patch for an uncompressed input. The precise ZV-E10 function identity, its caller chain into IMOLA start, and an instruction-level replay are still required.

### The earlier chroma candidate at 0x0368C976 is rejected

The previous report incorrectly classified VA `0x6368C976` / PA `0x0368C976` as the IMOLA `input_image_chroma` site because its `movs r3,#0` instruction sits at the same relative offset as the A7M3 reference.

The actual ZV-E10 code at `0x6368C924` shows a different operation:

- It reads a metadata byte from `[r1,#0x36]`.
- It normalizes that byte to a Boolean and writes it to `[r4,#0x14]`.
- It then executes `movs r3,#0` and writes zero to `[r4,#0x1c]`.

This is a metadata-to-processing-parameter conversion, not proof of the encoder's chroma-format field. **Do not patch this address as an IMOLA chroma switch.** The actual ZV-E10 equivalent of `sfmc_enc_codec_video`'s hard-coded chroma assignment remains to be located.

### APL0 bypass — unconfirmed candidate only

- VA / PA: `0x639253AC` / `0x039253AC`.
- Stock bytes: `01 3b 04 2b 1a d8 e6 4b`, unique in the image.
- The instruction sequence reads a value at `[r4,#0xe60]`, subtracts one, compares it to four, and branches.
- Its bytes resemble the A6400 APL0 bypass signature. However, its function identity and caller/data-flow have not yet been tied to the ZV-E10 movie APL0 path. The A6400/A7C replacement bytes must not be applied here on signature alone.

## 4. ZV-E10 SSYC serialization path located; source addresses still open

A key function is present at VA `0x6374AE88`. It serializes a 0x36-byte ImageSizeInfo-like output record from a per-mode source object:

| Output field | Source read |
|---|---|
| output `+0x04` | `[r1 + index*0x40 + 0x24]` (32-bit value) |
| output `+0x08` | `[r1 + index*0x40 + 0x28]` (16-bit value) |
| output `+0x0c` | `[r1 + 0x2c]` (32-bit data offset) |
| output `+0x2e` | `[r1 + 0x0a]` (data-transfer byte) |
| output `+0x2f` | byte at a separate geometry table plus `index*12 + 8` (compression flag) |

The function also copies the geometry and auxiliary metadata fields. Its callers include `0x6374C58C` and `0x6374C5B6` with index 1, and `0x6374C8C6` with index 2. In the caller, a temporary property object is built and a record keyed by `0x11` is looked up before these rows are serialized.

This is the correct target-side path to pursue for the three SSYC memory-type/compression fields. The dynamic source object and the three concrete backing fields have **not** yet been mapped to stable firmware/BSS addresses. The A6400/A7C SSYC addresses must not be transplanted.

## 5. Liro mode configuration: what the 0x2d9 match actually proves

The ZV-E10 has a Liro startup path at `0x6391AE58`, which calls a mode-record builder at `0x6391B21C`. That routine uses helper `0x63D8DD46` to write 0x24-byte mode descriptors.

The disassembly shows:

- A 3840×2160 descriptor at context offset `+0x94`, with `0x2d7` at descriptor `+0x04` and `0x2d9` at descriptor `+0x10`.
- Multiple 1920×1080 descriptors, including one at context offset `+0x148`, with `0x297` at `+0x04` and `0x295` at `+0x10`; another related descriptor uses `0x294` at `+0x10`.

This establishes that `0x2d9` and `0x295` are actively supplied as fields in ZV-E10 Liro image-pipeline mode descriptors. It does **not** establish that descriptor `+0x10` is the SSYC/DMM unit type, nor that this 4K descriptor is the Cine422 6K-to-1080p route. The descriptor consumers and field semantics remain to be traced.

## 6. 1080p60 / sensor-readout qualification

Separate ZV-E10 sensor-pipeline work documents 6000×4000 active sensor geometry and a 60000/1001 timing configuration in the DFE/LiveView path. That, plus encoder row 10, is not enough to prove full-sensor movie readout followed by 1080p59.94 encoding. The exact movie-mode sensor scan, its YC producer configuration, and end-to-end frame timing remain unverified.

## 7. Next offline gates

1. Trace the source object passed to `0x6374AE88` and resolve its backing records for the three serialized SSYC indices.
2. Locate the real ZV-E10 `sfmc_enc_codec_video` input-chroma assignment and trace its caller into IMOLA start.
3. Cross-reference the create_ch candidate tables and the APL0 candidate through their actual consumers.
4. Build target-locked Unicorn/ARM replays for each confirmed code patch, including stock → ON → OFF restoration and firmware-mismatch refusal.
5. Prove the movie-mode 6K-to-1080p59.94 sensor/YC route and frame timing. Only then consider a separate live-validation review.

No Cine422 mod binary or installation instructions are produced by this audit.

## References

- AlphaPrism A6400 retail port: https://github.com/AlphaPrism-dev/prism-research/blob/main/docs/evidence/0837-cine422-port-a6400-8257.md
- AlphaPrism A7C FW 2.03 port: https://github.com/AlphaPrism-dev/prism-research/blob/main/docs/evidence/0841-a7c-203-cine422-silent-wifisync-and-qemu-e2e.md
- AlphaPrism Cine422 source: https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/cine422/cine422.c
- ZV-E10 YC subsystem findings: https://github.com/AlphaPrism-dev/prism-research/blob/main/research/zve10/docs/usb/uvc_yc_subsystem_and_codex_findings.md
- ZV-E10 sensor pipeline: https://github.com/AlphaPrism-dev/prism-research/blob/main/research/zve10/docs/hardware/SENSOR_PIPELINE.md
