# A6400 verified-mod audit for ZV-E10 firmware 2.03

**Status: offline research / partial target port. Nothing in this branch is installed or enabled on the camera.**

This branch compares the A6400 mods with the first-generation ZV-E10 firmware 2.03 and adds a host-only binary/table audit. It does not copy A6400 absolute addresses, package A6400 mod binaries, or assume that the A6400 Mod Loader is qualified on the ZV-E10.

## Result by feature

| A6400 mod / feature | A6400 evidence | ZV-E10 2.03 decision |
|---|---|---|
| MenuTouchFull | Physical A6400 testing | **Already covered.** This project already implements native MENU/Fn/playback touch handling with ZV-E10-specific offsets, original-byte guards and uninstall restoration. Do not install the A6400 touch mod alongside it. |
| Arrivederci / ARRI looks | Physical A6400 testing; newer live preset selector | **Functionally overlaps; no A6400 binary port.** This project already has its own ZV-E10 gamma/colour pipeline, ARRI bundles and Live View processing. The A6400 B8 matrix is saved by Sony at power-off, so copying that write would add a persistence hazard. A ZV-E10-native ARRI Classic preset can be compared/refit separately. |
| FilmSimulations / FilmPost | Physical A6400 and ILCE-7C tests for documented subsets | **No duplicate binary port.** The existing ZV-E10 look/LUT pipeline overlaps much of this feature class. Exact preset parity and FilmPost effects are not established by this audit. |
| SilentShutterUnlock | Physical A6400 v5 tests covered Picture Profile (+ sub-items), Picture Effect, Auto HDR/DRO, Multi Frame NR and Auto mode. Later flash/strobe additions are not part of that physical-test receipt. | **Target-specific non-flash table audit completed; runtime hook not approved.** ZV-E10 2.03 DefInh contains 225 selected non-flash inhibition bits plus all 80 Auto/SCN/Panorama mode bits. A unique libObj evaluator-shaped candidate exists at RVA 0x00C8E8EC with target-specific selector 0xC030. It still needs execution validation before a runtime hook is enabled. |
| ISO Auto Minimum Shutter Speed | Not an A6400 mod in this port list | **Separate ZV-E10 result.** The upstream project records a ZV-E10 2.02/2.03 verification claim. Keep this distinct from the A6400 port effort. |

### A6400 mods not ported as verified camera features

OpenGate32/OpenGateSensor, BitrateBoost, MovieNR, DcvSoft, SLog3Ext, RearLcd60fps, ModsTabLook, Remote Keypad v3 and LVQ+ do not have physical recording proof in the cited support matrix, or their results are emulator-only / synthetic / still pending. They are not copied into this branch. WiFiSync has camera-profile work and earlier A6400 runs, but documented physical throughput remains pending.

## Exact target firmware inputs

The firmware was extracted offline from the user-supplied Update_ZVE10V203.exe; the Sony updater was not run.

| File | Size | SHA-256 |
|---|---:|---|
| av-cam.bin | 17,289,388 | bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa |
| libObj.so | 21,305,528 | cfdc59b94fa56116e9d99154ca03a2c1aaf6039dd272679b78b0b76e21c722ac |
| libSysDef.so | 3,267,652 | 50cadff0a497b23bef47b39e4fa9d39b78444a8d7003465939e148e3422766c6 |

The audit expects the two extracted shared libraries as local files. They are not committed to this repository.

## SilentShutterUnlock: exact ZV-E10 findings

### DefInh table

The dynamic symbol DefInh::sm_refTbl is at RVA 0x00022534, file offset 0x1A534, size 0x303180. Its geometry is 200 32-bit words per feature. Target getter functions return:

- GetFeatureIdMax() = 0xF66
- GetFactorIdMax() = 0x18FD
- GetFactorTblMax() = 0xC8 (200 words)

The table has 3,948 rows of 200 words. This target geometry must not be replaced by the A6400's 160-word layout.

The A6400 physically tested non-flash FeatureIds are:
- 0x00B6
- 0x00B8–0x00C4
- 0x036D–0x0376
- 0x0379
- 0x037B–0x0387
- 0x03E8–0x03E9
- 0x041B–0x041F
- 0x0509–0x050A
- 0x07A2–0x07B7

Five Silent Shooting factor IDs are 0x0A83, 0x0DE2, 0x114F, 0x1296 and 0x13BB. The target table has 225 of these 345 feature/factor bits set.

For Silent Shooting FeatureId 0x0832, all 80 Auto/Superior Auto/SCN/Panorama factors are set:
- 0x094B–0x0962
- 0x0967–0x0968
- 0x0B1F–0x0B4B
- 0x0B8B and 0x0B8D
- 0x0CDB–0x0CE1

The non-flash menu-inhibition change therefore affects 305 bits in this target. Feature 0x0146 and 0x051B retain all five sentinel bits; 0x0118 has none set. The host audit checks these.

The flash FeatureIds 0x0180–0x0182, 0x0184–0x0187, 0x0769 and 0x076B are intentionally excluded. The later A6400 flash/strobe work is not in the earlier A6400 physical-test receipt.

### libObj exclusion-evaluator candidate

A unique Thumb prologue match occurs at libObj.so RVA 0x00C8E8EC:

    2d e9 f0 41 04 46 4c f2 30 00 00 af

It begins with push.w {r4-r8,lr}, mov r4,r0, movw r0,#0xC030, add r7,sp,#0, then compares r1. This resembles the A7C 2.03 evaluator entry but is not byte-identical: the selector is 0xC030, not the A7C's 0xC03A, and the ZV-E10 RVA differs.

This is a **static candidate**, not a proven hook. The caller/consumer chain and injected hook ABI/resume behavior have not been validated by execution. The next gate is a target-specific execution harness using the exact ZV-E10 instructions and arguments. Do not enable a runtime hook before that passes.

## Safety boundary

- No camera was connected or modified for this work.
- No internal flash, bootloader, updater, Backup.bin or persistent camera setting was written.
- The audit script is host-only and does not write either library or the camera.
- No A6400 .mod binary is assumed compatible. Do not copy A6400 mod files to the ZV-E10.
- This branch is not an installation package. Existing ZV-E10 preflight and ABI checks still apply.

## Run the offline audit

    uv run python tools/audit_silent_unlock_zve10_203.py --lib-obj PATH_TO_LIBOBJ_SO --lib-sysdef PATH_TO_LIBSYSDEF_SO

Expected: exact input hashes pass; the candidate signature is unique at 0x00C8E8EC; DefInh geometry and selected bit counts pass; a simulated ON/OFF operation restores the full table byte-for-byte. This validates the static data-table port only, not the runtime hook.
