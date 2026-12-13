# A6400 oversampling paths — ZV-E10 2.03 feasibility

**Status: 5.1K→4K at 24/25p is worth pursuing; 6K→1080p60 is currently unsupported by the stock sensor-mode evidence.**

The A6400 references are used only to identify architecture and behaviours. None of the A6400 addresses or patch bytes are treated as ZV-E10 values.

## 1. A6400 references to separate

There are two distinct A6400 routes:

1. **Cine422 6K→1080:** changes the HD encoder/pipeline path and uses an APL0 bypass into a special input format. It is not the same modification as OpenGate.
2. **OpenGate 5.1K→4K:** keeps the sensor front end, `fe_rec`, and `RSZ6K` stock, then asks the downstream `SyncRCCalc` / `RC0_H` / `RC1_H` resize path to make a 3:2 crop. A separate `libmpr.so` hook changes MP4 `tkhd` display-aspect metadata.

The A6400 OpenGate reference's final 4K 24p implementation uses a two-byte jump-table edit inside its own `SyncRCCalc`. For A6400 8.2.6.0, the site is VA `0x6392F5AA`, PA `0x0392F5AA`, changing `0x1612 → 0x160C`. This address belongs to the A6400 image only and must not be copied to the ZV-E10.

## 2. ZV-E10 sensor-mode facts

The exact ZV-E10 2.03 IMX284 map includes these relevant profiles:

| Target mode profile | Active Bayer | Bits | Channels | Timing / use |
|---|---:|---:|---:|---|
| 4K 24p profile (index 16) | 6000×3376 | 11-bit | 2 | Full-width dual-channel readout |
| 4K 25p profile (index 17) | 6000×3376 | 11-bit | 2 | Full-width dual-channel readout |
| 4K 30p profile (index 15) | 4896×2760 | 11-bit | 2 | Smaller dual-channel readout |
| Native 1080p59.94 AVC mode | 1920×1080 encoder row | — | — | Encoder row alone does not identify the sensor input |

The sensor-mode inventory does not show a 6000×3376-class 59.94p profile. Other 59.94p sensor profiles are narrow, nonsplit readouts no wider than 1996 pixels. Thus the stock evidence is strongly negative for a full-sensor 6K→1080p60 route.

This does not rule out a lower-resolution or alternative high-rate readout, but no such 6K-class 59.94p source is currently identified.

## 3. 5.1K→4K 24/25p OpenGate: best oversampling candidate

The ZV-E10 does have 6000×3376 full-width, dual-channel 11-bit profiles at 24/25p. This makes the A6400 post-RSZ 3:2 crop architecture a reasonable target for further reverse engineering.

Required ZV-E10-specific work:

- locate the ZV-E10 equivalent of A6400 `SyncRCCalc` and prove its aspect-selection / crop calculation;
- locate the downstream left/right resize structures and confirm a 3:2 crop can be calculated without changing sensor/FE timing;
- determine whether the ZV-E10 MP4 writer has an equivalent `tkhd` payload path in its matching `libmpr.so`;
- use the exact ZV-E10 2.03 shared-library image, not A6400 or ZV-E10 2.02 library offsets;
- prove stock→candidate→stock in an offline target model before considering hardware.

The target 2.03 `libObj.so` differs from the 2.02 body, so library hooks and runtime loading need independent qualification. A 2.03 updater is present in the local research inputs, but its embedded payload has not yet been unpacked to verify the corresponding `libmpr.so` file identity.

## 4. 6K→1080p: separate path, lower priority

The A6400 Cine422 path needs more than changing the HD AVC row:

- the YC/SSYC producer's source format and bit-depth metadata;
- IMOLA `input_image_chroma` and width/stride behaviour;
- APL0 bypass and selected input-format mode;
- HD AVC rows and their create-channel counterparts;
- valid sensor/FE input for the selected frame rate.

ZV-E10-specific discoveries so far:

- IMOLA `input_image_chroma` setter at VA `0x6368C976` is identified from its caller and diagnostic field flow. Its one-instruction 4:2:2 change remains a candidate until replayed.
- InputBufferWidth ×2 candidate at VA `0x639FA568` needs function/caller identity and an instruction-level replay.
- APL0-like candidate at VA `0x639253AC` is unconfirmed; signature similarity alone is insufficient.
- SSYC serialization at VA `0x6374AE88` is mapped, but the backing source fields and their producers are not.

For these reasons, the 6K→1080p path is not ready for a target build. In particular, do not advertise 6K-sampled 1080p60 on ZV-E10: the stock sensor profiles do not currently support that claim.

## 5. Priority order

1. Finish Arrivederci Classic's independent target-specific build/calibration review.
2. Continue Cine422 4K table consumer and encoder handoff tracing.
3. Map the 24/25p OpenGate downstream crop path; keep the sensor front-end stock if the ZV-E10 has the same safe downstream mechanism.
4. Revisit 6K→1080 at 24/25p only after the SSYC/IMOLA/YC chain is grounded. Treat 1080p60 6K oversampling as a no-go unless new sensor-profile evidence appears.

## References

- A6400 OpenGate design and verification: https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/opengate_v3/README.md
- A6400 post-RSZ 3:2 crop specification: https://github.com/AlphaPrism-dev/prism-research/blob/main/docs/avcam-map/og-4k-camcore-3to2-spec.md
- A6400 Cine422 6K→1080 path: https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/cine422/README.md
- ZV-E10 exact IMX284 map: ../cine422_zve10_203/IMX284_MODE_TRACE.md
- ZV-E10 exact Cine422 static inventory: ../cine422_zve10_203/AVCAM_STATIC_AUDIT.md


## 6. New exact-target SyncRCCalc finding (offline static trace)

A promising ZV-E10 counterpart to the A6400 OpenGate aspect calculation has now been identified:

- Function entry: VA `0x6394DCAC`.
- Its error path resolves the firmware diagnostic source string `SyncRCCalc.cpp` at VA `0x63F8CA1C`.
- Direct caller: VA `0x63952BC6`, inside the `RC_Updt S/E` routine at `0x63952B48`; the `r5 == 2` branch calls this function.
- Aspect selector: `[this + 0x0C] + 0x80`.
- TBB at VA `0x6394DE4A`; table VA `0x6394DE4E`, PA `0x0394DE4E`.
- Stock table: `13 0A 19 04 28 20 31 00`.

Target-specific disassembly maps selector 1 to 16:9 and selector 3 to 3:2. Therefore, **if** the active stock 4K path supplies selector 1, the analogous redirect would be a single byte at PA `0x0394DE4F`, changing `0x0A` to `0x04`. This is a research hypothesis, not a patch approval.

The target also contains `0xF3880000` and `0xF3980000` RC block base literals. A static status reader accesses offsets `+0x2000`, `+0x3000`, and `+0x6000` on both blocks, and logs identify `RC%d_HV`, `RC%d_H`, and `RC%d_V`. That confirms the dual horizontal-resizer register regions exist, but the dataflow from this SyncRCCalc output to the live 4K RC0/RC1 writes is still open.

Detailed trace, table decoding, and validation gates: [SYNCRC_3TO2_CANDIDATE.md](SYNCRC_3TO2_CANDIDATE.md).
