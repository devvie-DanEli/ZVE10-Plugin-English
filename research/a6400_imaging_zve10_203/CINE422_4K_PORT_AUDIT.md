# Cine422 — ZV-E10 2.03 4K path audit

**Status: exact-target stock anchors are independently verified; recording-mode changes remain unproven. No patch is approved by this note.**

## 1. Target image and stock rows

Target `av-cam.bin`:

- Size: `17,289,388` bytes
- SHA-256: `bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa`
- PA image base: `0x035C6000`

The six AVC rows for the native 4K modes begin at PA `0x03E8A620`, stride `0x64`. Independent offline extraction from the supplied image confirmed for each row:

- row type = `4`;
- raster word = `0x08700F00` (3840×2160);
- stock profile field at row offset `+0x25` = `64 33 01 00 05 07`.

SHA-256 of the full six-row, 600-byte region:

`59030ef69feb6b3f51d23b70eb396c39538c8812ae0c8dd558d15bcb63cb5234`

The six-record create-channel candidate starts at PA `0x03E8EFC0`, stride `0x28`. Each record begins with `00 01 01 03 05 07`. SHA-256 of the 240-byte region:

`139897bd6b8ac31348d55bbe453e676d80764ca897e0933023ef9373189c2ac1`

Both hashes match the existing exact-target trace. The create-channel table remains a candidate until its ZV-E10 callsites prove that these six records are consumed alongside AVC rows 0–5.

## 2. A6400 parameter sets are references, not ZV-E10 patch values

AlphaPrism's A6400 Cine422 implementation uses these profile combinations:

| Mode idea | AVC profile bytes | create-channel bytes |
|---|---|---|
| 4K 10-bit 4:2:0 | `6E 33 01 01 04 06` | `01 01 01 01 04 06` |
| 4K 10-bit 4:2:2 All-Intra | `7A 33 02 01 06 06` | `01 02 01 00 06 06` |
| 4K 8-bit 4:2:2 | `7A 33 02 00 05 07` | `00 02 01 01 05 07` |
| 4K 10-bit 4:2:2 long-GOP | `7A 33 02 01 04 06` | `01 02 01 03 04 06` |

The ZV-E10 stock fields are structurally similar, but that does not prove these values are accepted by its firmware or that they produce valid 4:2:2 footage. Do not write them into the camera on the basis of the table signature alone.

## 3. Encoder path gates

### Gate A — AVC row consumer

Prove that the target 4K recorder looks up the AVC row group at `0x03E8A620`, and establish which fields govern profile, bit depth, chroma, GOP and rate control. The six rows being structurally valid does not by itself prove the caller's mode selection or profile acceptance.

### Gate B — create-channel consumers

Cross-reference the candidate region at `0x03E8EFC0` to the actual create-channel object or function. Its six-byte signature and stride match the reference layout, but no call-path proof has been recorded.

### Gate C — encoder handoff

The IMOLA helper at VA `0x6368C924` contains a high-confidence `input_image_chroma` setter:

- instruction VA / PA: `0x6368C976` / `0x0368C976`;
- stock instruction bytes: `00 23` (`movs r3,#0`);
- reference-style candidate: `01 23` (`movs r3,#1`).

The caller/diagnostic trace ties the helper's stored request field at `+0x58` to `input_image_chroma`. This makes the field identity high-confidence static evidence, but the candidate change has not yet been emulated or checked against recorded output.

Other 4:2:2/10-bit dependencies are not ready:

- IMOLA InputBufferWidth ×2 candidate `0x039FA568`: surrounding width-like logic is found, but function identity/caller chain and target replay remain open.
- APL0 bypass candidate `0x039253AC`: signature resembles the A6400 path, but the ZV-E10 function and movie APL0 data flow are not established.
- SSYC serializer at VA `0x6374AE88`: output fields are traced to per-mode source structures, but stable backing field addresses and their producer values remain unresolved.

## 4. Next implementation milestone

1. Identify and trace both AVC-row and create-channel table consumers.
2. Prove that the same selected 4K mode indexes both tables.
3. Emulate the target-specific profile swap and restoration, with exact stock/patched byte checks.
4. Validate the target IMOLA request field and the actual YC/SSYC producer's bit-depth/chroma metadata.
5. Only then build a standalone target-specific test mod and consider a controlled camera trial.

Until these gates pass, the current result is a target-specific research map, not a Cine422 port and not a recording-ready package.

## References

- A6400 Cine422 source: https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/cine422/cine422.c
- A6400 Cine422 hardware/offline evidence: https://github.com/AlphaPrism-dev/prism-research/blob/main/docs/evidence/0837-cine422-port-a6400-8257.md
- Exact ZV-E10 2.03 static inventory: ../cine422_zve10_203/CINE422_4K_ENCODER_TRACE.md
- Exact ZV-E10 2.03 IMOLA/SSYC inventory: ../cine422_zve10_203/AVCAM_STATIC_AUDIT.md


## 5. AVC table consumer located (exact-target static call/dataflow)

A routine in the ZV-E10 `enc/imola_enc_param.cpp` code path contains PC-relative references that resolve to the AVC table base at VA `0x63E8A620` (PA `0x03E8A620`).

Key instructions:

- VA `0x639FB0B2`: loads a literal-pool offset; `0x639FB0B8` adds PC, resolving the base to `0x63E8A620`.
- The routine walks candidate records using the `0x64` stride.
- VA `0x639FB140` loads the same table base, sets stride `0x64`, calculates `base + 0x64 × index`, and stores the selected record pointer at `[r4 + 0x7E0]`.
- The same routine has PC-relative references to the firmware strings `[IMLENCPRM] overwrite config_start_param_avc !`, `found config_start_param_avc index:%d`, and `found config_start_param_avc index:%d ->fixed`.

This proves the ZV-E10 encoder-parameter path consumes the table address and uses its record stride to derive a selected AVC parameter-record pointer. It closes the earlier uncertainty that the 4K AVC region was only a coincidental matching data layout.

**Remaining distinction:** this static trace has not yet demonstrated which exact table indices are selected for the ZV-E10 4K 24p/25p recording states. The table contains 23+ records with multiple raster families; the 4K candidates are indices 0–5. The active mode-to-index selection conditions must be traced before changing those six profile fields. This evidence also does not prove that the separate create-channel candidate table at `0x63E8EFC0` is the matching create-channel consumer.

