# Arrivederci Classic — ZV-E10 2.03 target audit

**Status: target-specific offline build exists upstream; physical ZV-E10 behaviour is not verified.** This is the classic ARRI tone-curve + matrix path, not the A6400-only Live-View preset selector.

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
