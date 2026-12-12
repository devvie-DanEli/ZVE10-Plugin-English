# ZV-E10 FW 2.03 Cine422 static audit (av-cam.bin)

**Status: partial static map; not a port and not deployable.**  
**Target image:** 17,289,388 bytes, SHA-256 `bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa`.  
**ORIL:** version 4, data VA `0x64560700`, data size `0x000D7A20`.  
**Address conversion for this image:** file offset = VA - `0x635C6000`; physical address = `0x035C6000` + file offset.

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

Every one has packed raster word `0x04380780` (1920×1080), quality 13. Row 10 confirms the encoder already has a 1080p59.94 record. It does **not** prove that the sensor/YC path feeding that encoder is 6K oversampled at 59.94p.

## 2. create_ch tables

The following bases are strong structural candidates, not yet considered final until their consumers are cross-referenced:

- 4K table candidate: PA `0x03E8EFC0`, six records at stride `0x28`.
- HD table candidate: PA `0x03E8F150`, five records at stride `0x28`.

Both have the same six-byte channel signature `00 01 01 03 05 07` in every expected record. Their offsets from the row table (`+0x49A0` and `+0x4B30`) match the established A6400 and A7C Cine422 layouts exactly. Still required: confirm the ZV-E10 call sites consume these exact tables.

## 3. IMOLA input-format and stride candidates

### Input chroma — high-confidence static candidate

- Function VA: `0x6368C924`.
- Instruction VA / PA: `0x6368C976` / `0x0368C976`.
- Stock bytes: `00 23 e3 61`.
- The two-byte instruction at function offset `+0x52` is `movs r3, #0`, immediately followed by `str r3, [r4, #0x1c]`.
- The same function maps the incoming input depth field at `[r1,#0x36]` into the destination input-info structure. The fixed zero at `[r4,#0x1c]` is the same chroma field site as the A7M3 reference, which also sits at function offset `+0x52`.
- Candidate instruction change seen on the reference ports: `00 23` → `01 23`.

This is a high-confidence static mapping of the input-image-chroma write, but it still needs an offline instruction-level test before it can be used in a port.

### InputBufferWidth x2 — high-confidence static candidate

- VA / PA: `0x639FA568` / `0x039FA568`.
- The exact 26-byte stock sequence used by the A6400/A7C ports occurs **once** in the ZV-E10 image.
- The surrounding code reads a width-like field from `[r5,#0x798]`, writes it into the IMOLA input structure at `[r4,#0x1c]`, and branches on a separate state field at `[r5,#0x7b0]`.
- The reference patch sequence is recorded in the audit script. The function identity and full conditional behaviour still need to be checked by an instruction-level replay.

### APL0 bypass — medium-confidence candidate

- VA / PA: `0x639253AC` / `0x039253AC`.
- Stock bytes: `01 3b 04 2b 1a d8 e6 4b`.
- This exact 8-byte sequence appears **once** in the ZV-E10 image and is byte-for-byte the A6400 APL0 stock signature. The A7C uses the same branch shape with a different final literal-pool byte.
- Disassembly shows the sequence is part of a mode-selection/control-flow routine that reads and updates a state at `[r4,#0xe60]`. The A6400/A7C reference documents this byte patch as the APL0 bypass into the `0x2d9` path; whether the ZV-E10 routine has the same semantic role remains unproven.
- Candidate replacement is `00 2b 1b d0 01 23 17 e0`.

This remains a candidate until the ZV-E10 function's call chain and data-flow are mapped to the actual movie/YC APL0 path.

## 4. Unresolved SSYC runtime state

The 6K-to-1080 Cine422 implementation on A6400/A7C changes three live SSYC memory-type words from `0x295` to `0x2d9` and clears each paired compression flag from 1 to 0. Those are runtime state addresses, not three ordinary text patch sites.

The ZV-E10 research tree has independent live-YC evidence showing a 1920×1080 source descriptor using memory type `0x295` with `yc_compress=1`. That is useful context, but it is from the LiveView/YC capture path and cannot be assumed to be the movie-recording SSYC state. Static occurrences of `0x295` or `0x2d9` inside firmware tables are not sufficient to identify the three runtime SSYC words and their flags.

**The three ZV-E10 SSYC locations remain open.** They must be identified from exact ZV-E10 runtime/BSS layout evidence or a demonstrably equivalent offline data-flow analysis. Do not substitute A6400/A7C addresses.

## 5. 1080p60 / sensor-readout qualification

The firmware contains a 59.94p HD encoder row. Separate ZV-E10 sensor-pipeline research documents 6000×4000 active sensor geometry and a 60000/1001 timing configuration in the DFE/LiveView path. Neither item, alone or together, proves a 6000×4000 full-sensor movie readout feeding the 1080p encoder at 59.94p. The exact movie-mode sensor scan, YC producer format, and end-to-end frame rate remain unverified.

## 6. Next offline gates

1. Resolve the ZV-E10 runtime SSYC memory and compression fields without borrowing other-body addresses.
2. Cross-reference the create_ch table candidates and the APL0 candidate through their actual consumers/call paths.
3. Build a small target-locked Unicorn/ARM replay for the chroma, width, and APL0 candidates; test original and patched paths plus byte-exact restoration.
4. Prove the 6K sensor-to-1080p59.94 producer path and its frame timing from the target movie-mode code/data.
5. Only after the above, consider a separate review of any live test. No mod binary or deployment instructions belong in this research checkpoint.

## References

- AlphaPrism A6400 retail port: https://github.com/AlphaPrism-dev/prism-research/blob/main/docs/evidence/0837-cine422-port-a6400-8257.md
- AlphaPrism A7C FW 2.03 port: https://github.com/AlphaPrism-dev/prism-research/blob/main/docs/evidence/0841-a7c-203-cine422-silent-wifisync-and-qemu-e2e.md
- AlphaPrism Cine422 source: https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/cine422/cine422.c
- ZV-E10 YC subsystem findings: https://github.com/AlphaPrism-dev/prism-research/blob/main/research/zve10/docs/usb/uvc_yc_subsystem_and_codex_findings.md
- ZV-E10 sensor pipeline: https://github.com/AlphaPrism-dev/prism-research/blob/main/research/zve10/docs/hardware/SENSOR_PIPELINE.md
