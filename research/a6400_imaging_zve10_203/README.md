# A6400 imaging mods → ZV-E10 2.03

**Research-only branch.** This branch is limited to independent AlphaPrism A6400 imaging-mod references and exact-target ZV-E10 2.03 firmware analysis. It does not port or depend on Nolan's ZV-E10 plugin features or runtime.

## Scope

1. **Arrivederci** — port the ARRI Classic tone curve and colour-matrix behaviour first. Keep the newer A6400 Live-View selector UI separate; its hooks are A6400-specific.
2. **Cine422** — prioritize native 4K encoder profile investigation. Do not assume A6400 parameter bytes work on ZV-E10 until both the AVC and create-channel consumers are proven.
3. **Oversampling** — examine the A6400 5.1K→4K 24p OpenGate route and the separate 6K→1080 path. The ZV-E10's native 59.94p sensor profiles do not show a 6K-class active readout, so 6K→1080p60 is not currently a viable target.

## Current status

| Track | Exact-target evidence | Current gate |
|---|---|---|
| Arrivederci Classic | Upstream AlphaPrism has a ZV-E10 target build with the same `av-cam.bin` SHA-256 as the supplied ZV-E10 2.03 image; upstream reports offline Unicorn 10/10. | No physical ZV-E10 verification. Colour-matrix coefficients are still A6400-fitted and need ZV-E10 calibration. Runtime loader compatibility is not claimed. |
| Cine422 4K | Six native 4K AVC rows and a structurally matching six-record create-channel candidate reproduce the exact expected hashes in the supplied 2.03 image. | The create-channel consumer relationship and target encoder behaviour are not proven. No patch values are approved. |
| 5.1K→4K OpenGate | ZV-E10 sensor-mode map includes 6000×3376 dual-channel 11-bit readout at 24/25p. | ZV-E10 `SyncRCCalc` / downstream resize equivalence and container metadata hook remain unmapped. |
| 6K→1080 | ZV-E10 has native 1080p59.94 AVC row, but the sensor-mode inventory has no 6K-class 59.94p profile. | Do not port the A6400 6K→1080p60 route without discovering another valid high-resolution 59.94p input. The separate 24/25p route still needs YC/SSYC/IMOLA tracing. |

## Target identity

The uploaded firmware image was rechecked offline:

- File: `av-cam.bin`
- Size: `17,289,388` bytes
- SHA-256: `bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa`
- ORIL data VA: `0x64560700`
- ORIL data size: `0x000D7A20`
- Image VA base: `0x635C6000`; physical base: `0x035C6000`

The upstream ZV-E10 package directory labels its target package set 2.02, but its `av-cam.bin` hash is identical to this image. Upstream evidence E0812 identifies this image hash as the ZV-E10 2.03 dump. The binary identity is stronger than the directory label; the runtime loader is a separate compatibility question.

## References

- AlphaPrism Arrivederci source: https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/arri_isp/arrivederci/arrivederci.c
- AlphaPrism Arrivederci target notes: https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/zv_e10_202/README.md
- AlphaPrism A6400 Cine422 reference: https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/cine422/cine422.c
- AlphaPrism A6400 OpenGate reference: https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/opengate_v3/README.md
- Existing exact-target Cine422 inventory: ../cine422_zve10_203/CINE422_4K_ENCODER_TRACE.md
- Existing exact-target IMX284 inventory: ../cine422_zve10_203/IMX284_MODE_TRACE.md

## Safety boundary

All current work is offline. No camera connection, RAM write, firmware write, reboot, or deployment was performed. This branch contains research notes only; it does not add or alter a camera runtime or loader.


## Latest oversampling trace

A target-specific `SyncRCCalc.cpp` function has been identified at VA `0x6394DCAC`, called from an `RC_Updt` routine. Raw TBB byte extraction confirms the A6400-equivalent order: selector 0 maps to 16:9 and selector 2 maps to 3:2. An analogous ZV-E10 redirect is now documented as a **conditional one-byte candidate**, not a validated patch:

- [SyncRCCalc 3:2 candidate trace](SYNCRC_3TO2_CANDIDATE.md)
- [Oversampling feasibility and remaining gates](OVERSAMPLING_FEASIBILITY.md)

The next gate is to prove the selector value and follow the generated parameters into the active 4K 24/25p RC0/RC1 horizontal-resizer writes.
