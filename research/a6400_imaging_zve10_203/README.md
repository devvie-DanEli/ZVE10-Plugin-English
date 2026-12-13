# A6400 imaging mods → ZV-E10 2.03

**Research-only branch.** This branch is limited to independent AlphaPrism A6400 imaging-mod references and exact-target ZV-E10 2.03 firmware analysis. It does not port or depend on Nolan's ZV-E10 plugin features or runtime.

## Scope

1. **Arrivederci** — port the ARRI Classic tone curve and colour-matrix behaviour first. Keep the newer A6400 Live-View selector UI separate; its hooks are A6400-specific.
2. **Cine422** — prioritize native 4K encoder profile investigation. Do not assume A6400 parameter bytes work on ZV-E10 until both the AVC and create-channel consumers are proven.
3. **Oversampling** — examine the A6400 5.1K→4K 24p OpenGate route and the separate 6K→1080 path. The ZV-E10's native 59.94p sensor profiles do not show a 6K-class active readout, so 6K→1080p60 is not currently a viable target.

## Current status

| Track | Exact-target evidence | Current gate |
|---|---|---|
| Arrivederci Classic | Upstream ZV-E10 binary inspected; its SMOD v2 header and five target address literals match the ZV-E10 branch. | The published package also has SABIN/RefAdr/CC-bypass actions; build a reduced curve+B8+WB version first. 2.03 loader path is unqualified, no physical test, and colour fit needs ZV-E10 calibration. |
| Cine422 4K | Exact-target AVC resolver and create-channel record builder located. The first six 4K entries align across both table families; the first 93 indices were field-compared. | Map request-state → active row indices and validate target encoder acceptance/YC/SSYC handoff. No patch values are approved. |
| 5.1K→4K OpenGate | ZV-E10 sensor-mode map includes 6000×3376 dual-channel 11-bit readout at 24/25p. The target `RcResize` / `RcResizeCalc` RTTI and vtable groups are identified. The common `+0x1C` method is an input validator; separate `RcResizeCalc` `+0x28/+0x2C` entries are the RC/source register calculators. | The 3:2 TBB candidate passes its read-only validator, but 4K24/25 selector state, `SyncRCCalc` output-object handoff, actual RC0/RC1 geometry, and 2.03 MP4 display-aspect hook remain unproven. |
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


## Latest Cine422 consumer trace

The create-channel table is no longer only a structural candidate. Helper `0x639FD6F4` reads records from VA `0x63E8EFA4` with a `0x28` stride and copies each record's channel-format fields into an output structure. Its wrapper `0x639FD7CC` enumerates candidate configurations and also invokes the AVC resolver at `0x639FB080`. The AVC resolver selects from VA `0x63E8A620` using a `0x64` stride and stores its chosen record pointer at object offset `+0x7E0`.

The first six create-channel rows and AVC rows align on width/height and mode fields, as do the first 93 records overall. This now confirms the two tables are used in the same encoder-parameter construction path, but the exact selected row for each user recording option is still unresolved. See [the updated Cine422 audit](CINE422_4K_PORT_AUDIT.md).


The exact-target Cine422 table audit is also reproducible with [`audit_cine422_zve10_203.py`](audit_cine422_zve10_203.py). It passed against the supplied firmware image and checks immutable target identity, table extents/row pairing, and code-window hashes. It does not approve a patch or substitute for target recording tests.


## Cine422 validator execution

The committed target-locked validator has now been executed against the supplied `av-cam.bin` and exited successfully. See [the captured execution receipt](CINE422_VALIDATION_RUN.md) for the exact output and SHA-256 pins. This is a static structural audit only; it does not approve 4:2:2 profile bytes or prove a valid recording.


## Additional executable audits

- [Cine422 static validation receipt](CINE422_VALIDATION_RUN.md) — exact-target AVC/create-channel structure and code-window checks passed.
- [SyncRCCalc 3:2 candidate validator](audit_syncrc_3to2_candidate.py) — read-only validator for the seven TBB branches and one-byte candidate; its result and limits are recorded in [the candidate trace](SYNCRC_3TO2_CANDIDATE.md).
- [Arrivederci reduced-build audit](ARRIVEDERCI_PORT_AUDIT.md) — source-derived no-SABIN/no-RefAdr build path and the missing ZV-E10-specific Unicorn test requirements.

These are static validation/research artifacts only. None establishes a working camera recording mode or a deployable 2.03 mod.


### Latest OpenGate class-boundary result

The exact-target [SyncRCCalc / RcResize trace](SYNCRC_3TO2_CANDIDATE.md#11-exact-target-rcresize--rcresizecalc-class-and-virtual-method-boundary) identifies both resize class type-info objects and vtable groups. A correction in Section 12 establishes that `0x63A43F48` is the shared `CheckInputImage` validator, while the `RcResizeCalc` register-calculation methods occupy slots `+0x28` and `+0x2C`. Section 13 traces the `RcDriver` sequence-controller dispatches to matching slots, but the dynamic vtable identity and the SyncRCCalc-to-descriptor adapter are still unproven. No camera-side test is needed yet; eventual validation requires a bounded read-only 4K24/25 runtime capture, not a firmware or RAM write.
