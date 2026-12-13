# Arrivederci Classic — ZV-E10 2.03 target audit

**Status: target-specific offline binary inspected; its address branch is confirmed, but the full package includes additional SABIN/3D-LUT actions and the ZV-E10 2.03 loader path is not qualified.** The safer first milestone is a reduced ARRI Classic curve + matrix build. Physical ZV-E10 behaviour is not verified.

## 1. Exact target match

The supplied ZV-E10 2.03 `av-cam.bin` is:

- Size: `17,289,388` bytes
- SHA-256: `bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa`

AlphaPrism's ZV-E10 Arrivederci target notes reference the same `av-cam.bin` digest. Although the package directory is named `zv_e10_202`, upstream evidence E0812 identifies this digest as the ZV-E10 2.03 firmware image.

The upstream `Arrivederci.mod` entry is listed as 129,728 bytes, SHA-256 `c495480b008583bab7ff036c7851aca2a4b4ff77c856d3d4ea4e3d721652cbc7`, with an upstream offline Unicorn result of 10/10. This is **not** a live ZV-E10 camera test, and this audit has not independently rerun that Unicorn suite.

## 2. ZV-E10-specific memory targets

The upstream AlphaPrism source has a dedicated `TARGET_ZVE10` branch:

| Layer | ZV-E10 PA | Data |
|---|---:|---|
| S-Log3 EC record 31 | `0x03EA7A18` | 96 × 32-bit curve words |
| B8 colour matrix | `0x044B6F96` | 9 × int16 |
| 3-WB interpolation matrices | `0x044B6138` | 27 × int16 |
| CC tuning structure | `0x044B5F5E` | runtime CC state |
| RefAdr[0] | `0x0451C6D1` | 3D-LUT reference area |

These are ZV-E10 target addresses, not A6400 offsets transplanted into the camera.

The ZV-E10's Matrix calc path at VA `0x63B01A28` selects the 3-WB interpolation matrix when `[CC_STRUCT + 0x3F8] == 1`. The upstream ZV-E10 implementation therefore handles both the B8 matrix and the 27-int16 white-balance interpolation matrix, restoring the corresponding stock data on OFF.

The exact target stock coefficient values embedded by upstream include:

```c
ZVE10_B8_STOCK = {
  1355, -326, -5,
  -31, 1096, -41,
  46, -218, 1196
};

ZVE10_WB_STOCK = {
  1178, -51, -102, -205, 1346, -117, 122, -556, 1458,
  1204, -102, -77, -210, 1490, -256, 75, -374, 1323,
  1229, -102, -102, -256, 1328, -48, 7, -211, 1227
};
```

The static `av-cam.bin` has zeros at the B8/WB runtime addresses; that is consistent with runtime-initialized state and is not treated as evidence that those addresses are wrong. Live contents still require a legitimate runtime read or a fully grounded emulator model before deployment.

## 3. What is inherited from A6400, and what is target-specific

**A6400-derived look design:** the 96-knot ARRI Classic tone curve and fitted Q10 colour matrix were developed against the A6400's S-Log3 / S-Gamut3.Cine pipeline. A6400 evidence E0555/E0556 records camera testing of that Classic baseline.

**ZV-E10-specific porting:** the upstream source selects ZV-E10 curve/matrix/WB addresses and stock coefficients. It also accounts for the ZV-E10's 3-WB matrix interpolation route.

**Still unresolved:** the ARRI colour matrix remains A6400-fitted. The existence of a ZV-E10 target binary and reversible data swap does not prove that the resulting colour response is optimally matched to the ZV-E10 sensor and white-balance pipeline. A proper ZV-E10 calibration requires matched chart captures or other validated camera colour-response data.

## 4. Do not conflate it with Arrivederci Live

The newer A6400 Arrivederci Live selector includes a 60-fps OSD carousel, Live View entry/exit handling, GraphicsEngine hook, and live CC/3D-LUT upload path. Those hooks and library offsets are documented against ILCE-6400 firmware 2.00.

That UI/runtime is **not** covered by the ZV-E10 target branch above. The first port milestone should be the simpler Arrivederci Classic look only. A ZV-E10 selector would need separate OSD surface discovery, event handling, CC commit, and safe menu lifecycle mapping.

## 5. Persistence and safety constraints

Upstream documents that the camera's B8 colour matrix can be saved by Sony's backup synchronisation at power-off. The mod must be OFF before power-off if that backup path is active. The writer is designed to restore stock only when the current contents match known stock or Arrivederci values; foreign contents should be left unchanged.

No ZV-E10 hardware verification is recorded for this build. Do not deploy it until the target-specific runtime loader, live address mapping, stock-value preflight, ON/OFF readback, and power-off restore behaviour are independently verified.

## Upstream evidence

- Source: https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/arri_isp/arrivederci/arrivederci.c
- Target address / stock coefficient notes: https://github.com/AlphaPrism-dev/prism-research/blob/main/mods/zv_e10_202/README.md
- A6400 physical Classic verification: https://github.com/AlphaPrism-dev/prism-research/blob/main/docs/evidence/0556-arrivederci-classic-fitted-matrix.md
- A6400 apply/restore readback: https://github.com/AlphaPrism-dev/prism-research/blob/main/docs/evidence/0555-arrivederci-menu-exit-recompute-and-cc8-refill.md
- ZV-E10 2.03 binary identity: https://github.com/AlphaPrism-dev/prism-research/blob/main/docs/evidence/0812-zve10-plugin-cxd90045-cross-body-contract-verification.md


## 6. Independent raw-image check added

The 96-word ZV-E10 S-Log3 EC record at PA `0x03EA7A18` was independently extracted from the supplied target image during this audit:

- file offset: `0x008E1A18`;
- length: `384` bytes (96 × 32-bit little-endian words);
- SHA-256: `d676e50c5c0eb2829f9e0e918e03a7cc53fed546b72705e229062602470beaf6`;
- all 96 words are nondecreasing; first word `0x1500`, final word `0xC8C0`.

This confirms that the target address resolves to a plausible populated 96-point stock EC curve in the exact 2.03 image. It does not validate the Arrivederci curve replacement's rendered output.

The static firmware bytes at `COLOR_PA`, `COLOR_WB_PA`, `CC_TUNING_PA`, and `REFADR0_PA` are zero in this file. These appear to be runtime/BSS data locations; static-file zeros are not substitutes for live RAM stock-value readback. The stock B8/WB coefficient arrays in the upstream source therefore remain source-derived until they are checked against the exact runtime initialization path.

**No FNV value has been inferred from this check.** The SHA-256 above is the measured identity of the 384-byte curve block only.


## 7. Packaged ZV-E10 binary inspection and scope reduction

The upstream `mods/zv_e10_202/Arrivederci.mod` binary was retrieved and its SMOD v2 header and target literals were inspected independently:

- File size: 129,728 bytes; upstream manifest SHA-256: `c495480b008583bab7ff036c7851aca2a4b4ff77c856d3d4ea4e3d721652cbc7`.
- Header: SMOD magic `0x444F4D53`, version 2, code size 129,660 bytes, BSS 0, lifecycle ON/OFF entries both at Thumb offset 1, and zero code hooks.
- The compiled code contains the five ZV-E10 physical-address literals at file offsets `0x300..0x310`: Gamma `0x03EA7A18`, B8 `0x044B6F96`, WB interpolation `0x044B6138`, RefAdr[0] `0x0451C6D1`, and CC tuning `0x044B5F5E`. The A6400 Gamma/B8 addresses are absent from those target literals.

This confirms that the upstream artifact is genuinely compiled with the ZV-E10 address branch; it is not simply the generic A6400 binary renamed. The upstream README's 10/10 offline Unicorn result remains an upstream-reported result. I have not independently reproduced the full test suite, and it is not a physical-camera result.

### Runtime qualification remains separate

The upstream package notes say the package set was built for ZV-E10 firmware 2.02. They also record that the matching `av-cam.bin` digest is the 2.03 image, but the 2.03 `libObj.so` differs from the 2.02 file required by the checked loader verifier. A reported 2.03 run used the 2.02 loader, but the clip, raw probe output, and loader identity are unavailable. The upstream evidence therefore leaves the 2.03 loader port unqualified. This does **not** prove that Arrivederci's lifecycle code itself is incompatible; it means the combined 2.03 loader/runtime path has not been established.

There is also a build reproducibility gap: the checked-in `build_v3_wsl.sh` does not currently expose a `zve10` target, even though `make_data.py` accepts `--from-v5-mod --zve10` and the published binary contains the corresponding addresses. The upstream package is inspectable, but its one-command target build recipe is not present in that script.

### Reduced first-build target

The published ZV-E10 source branch does more than the requested Classic tone curve + matrix: it does not define `ARRI_NO_SABIN`, and its generated data includes SABIN tables and RefAdr data. With those features compiled in, lifecycle ON/OFF also manages six `/usr/sabin` bind mounts, a RefAdr LUT area, and a CC-tuning bypass word.

For the first standalone ZV-E10 Classic build, the lower-scope option is:

- Keep the 96-word gamma swap, 9-word B8 matrix swap, and 27-word white-balance interpolation matrix swap.
- Compile with `-DARRI_NO_SABIN=1` and generate data with `--no-sabin --no-refadr`, so the first build does not bind SABIN files or touch the RefAdr/CC-bypass targets.
- Keep the exact stock/ARRI/legacy comparisons and byte-preserving OFF behavior from the source.
- Do not add the A6400 Live selector hooks.

This is a build plan, not a deployable package. It still needs an exact-target reproducible build, an independently rerun emulator suite with the ZV-E10 page map, runtime preflight of the B8/WB contents, and confirmation of the 2.03 loader. The ARRI B8 fit and repeated WB matrix are still A6400-derived and need ZV-E10 calibration before a camera-quality claim.


## 8. Reduced-build source audit (additional reproducibility checks)

A direct source inspection of AlphaPrism's current `arrivederci.c`, `make_data.py`, and `build_v3_wsl.sh` found:

1. The `TARGET_ZVE10` address branch defines the gamma, B8, WB, CC-tuning, and RefAdr addresses, but **does not define `ARRI_NO_SABIN`**. By contrast, the other curve-only target branches explicitly define it.
2. `sync_sabin()` has an early compile-time `#ifdef ARRI_NO_SABIN` branch that returns `'n'` without opening paths or issuing bind-mount syscalls.
3. `make_data.py` already accepts `--from-v5-mod --zve10 --no-sabin --no-refadr`. This emits the target stock B8/WB arrays plus the old v5 ARRI B8/WB arrays, while omitting embedded SABIN data and the RefAdr table.
4. The existing `build_v3_wsl.sh` target list does **not** include `zve10`; therefore the data-generation route exists, but the published one-command build script cannot select the ZV-E10 target today.

The reduced source/data configuration is consequently:

```sh
python3 mods/arri_isp/arrivederci/make_data.py \
  /tmp/arrivederci-zve10/arrivederci_data.h \
  --from-v5-mod --zve10 --no-sabin --no-refadr

# Compile the copied source beside the generated header:
arm-linux-gnueabi-gcc -mthumb -mcpu=cortex-a5 -mfloat-abi=softfp \
  -Os -ffreestanding -fno-builtin -nostdlib -nostartfiles \
  -fno-stack-protector -fomit-frame-pointer -Wall -Wextra -Werror \
  -fpie -fvisibility=hidden -DTARGET_ZVE10=1 -DARRI_NO_SABIN=1 \
  -I/tmp/arrivederci-zve10 -c \
  /tmp/arrivederci-zve10/arrivederci.c \
  -o /tmp/arrivederci-zve10/arrivederci.o
```

The object then still needs the repository's Mod Loader v2 linker script and packer, relocation inspection, and a target-specific Unicorn harness. These commands are a **source-derived build recipe**, not a successful compile or a generated `.mod` package.

### Required test-harness correction

The upstream `test_mod_v2_unicorn.py` currently identifies A6400, A6400A, A7M3 and A6400 8.2.5.7 builds, then treats any other image as the default A6400 target. It does not have a ZV-E10 address branch or a third white-balance matrix assertion. It is therefore **not safe to run unchanged** on a ZV-E10 build: it would map A6400 pages and omit the second matrix write.

A ZV-E10-specific harness must recognize the `0x03EA7A18` gamma literal, map gamma page `0x03EA7000` and the shared B8/WB page `0x044B6000`, and separately verify both ranges:
- B8: `0x044B6F96`, 18 bytes;
- WB: `0x044B6138`, 54 bytes.

The two matrices share one 4 KiB page, but `arri_life()` performs two independent `swap()` calls. Test ON/OFF, legacy recognition, repeated ON/OFF, foreign B8, foreign WB, foreign gamma, and preservation of every byte outside those three data ranges. Also assert that the reduced build maps no CC-tuning or RefAdr page and performs no SABIN file/mount syscalls.

### Build and calibration decision

The reduced build must not silently imply that the A6400-fitted matrix is colour-calibrated for the ZV-E10. The gamma-only action can be evaluated independently; B8 and WB writes should remain gated on exact-target runtime stock-value confirmation and ZV-E10 colour calibration. The ZV-E10 2.03 runtime loader also remains unqualified because the available package notes identify a 2.02 loader profile and a differing 2.03 `libObj.so`.

**Environment boundary for this research pass:** the available analysis runtime has Clang and `ld.lld`, but not `arm-linux-gnueabi-gcc`, `arm-none-eabi-gcc`, or the Python `unicorn` module. No compile, Mod Loader v2 pack, or Unicorn execution is claimed here. The source-level gates above are documented so the correct harness/build can be run in an environment with those dependencies, rather than presenting an untested binary.
