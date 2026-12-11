# AlphaPrism OpenGate Path A: ZV-E10 Gen 1 port research

**Status: research scaffold only. There is no ZV-E10 Path A binary in this branch.**

This is an isolated research path for the method in AlphaPrism's OpenGate v3 porting guide. It does not replace or modify this repository's existing \`include/zvp_opengate.h\` and \`src/zvp_opengate.c\` implementation, plugin UI, build configuration, or deployment scripts.

## What Path A changes

The A6400 OpenGate v3 method leaves the stock encoder canvas and upstream \`fe_rec\` / \`RSZ6K\` processing path intact. Its 4K 3:2 framing is applied downstream by changing one \`SyncRCCalc\` Thumb-2 TBB halfword from \`0x1612\` to \`0x160C\`. A separate \`libmpr.so\` hook temporarily changes the MP4 \`tkhd\` display-height metadata from 2160 to 2560 (16.16 fixed point), then restores the original descriptor value. The encoded raster remains 3840×2160; this is not native 3840×2560 recording.

AlphaPrism's current \`PORTING.md\` names ZV-E10 firmware 2.02 (CE Linux 8.2.7.6, IMX284) as an intended and relatively simple port: one \`SyncRCCalc\` site plus one \`libmpr.so\` serializer hook. However, the release's A6400 \`build_v2_wsl.sh\` accepts only A6400 targets and rejects ZV-E10.

## Firmware identity and evidence boundary

The available research does not establish a complete ZV-E10 Path A port on either firmware revision:

- **2.02 / CE Linux 8.2.7.6:** AlphaPrism's ZV-E10 WiFiSync profile identifies a \`libmpr.so\` SHA-256 of \`68f426bf362783de9e548f5b84d3ba9093097b87de84ff4f94643994f5389a37\`. The Path A guide names this firmware as its ZV-E10 target, but no ZV-E10 OpenGate binary or physical recording verification is provided.
- **2.03:** AlphaPrism research evidence E0867 identifies a ZV-E10 \`libmpr.so\` dump with SHA-256 \`e68436d1c7b5387c96cec4c126e482f52a4da8626b211dc4e9317a988a89674a\`. It establishes useful cross-body MP4 encoder and tkhd caller-chain research, but does not prove that the A6400 prologue is the ZV-E10 tkhd serializer or establish a safe ZV-E10 hook/trampoline.
- The existing ZV-E10 plugin's 21-site Open Gate implementation uses a different pipeline strategy (ExlHelper aspect selection, Mode 10 routing, and timing changes). Its site table must not be combined with AlphaPrism Path A.

## First offline task

Run the read-only scanner against \`av-cam.bin\` and \`libmpr.so\` extracted from the **same exact camera firmware image**:

\`\`\`bash
python tools/scan_opengate_path_a_target.py \\
  --avcam /path/to/zve10/av-cam.bin \\
  --libmpr /path/to/zve10/libmpr.so \\
  --output opengate-path-a-scan.json
\`\`\`

The scanner:

1. checks the ORIL v4 identity fields against the values pinned in the existing ZV-E10 Open Gate table;
2. searches for the exact AlphaPrism \`SyncRCCalc\` TBB byte context and reports the candidate halfword only when the signature is unique;
3. parses the \`libmpr.so\` ELF32/ARM program headers and reports the A6400 \`tkhd\` serializer prologue only when a unique match lies inside an executable load segment;
4. reports the input hashes and known ZV-E10 \`libmpr.so\` firmware profile, where recognized.

A unique signature is a candidate, not proof of function identity. The next work must disassemble the ZV-E10 candidate and verify the TBB semantics, address translation, target \`tkhd\` function and descriptor layout, calling convention, displaced-instruction replay, trampoline return, and runtime relocation. A ZV-E10-specific offline Cortex-A5 Unicorn harness must then prove fail-closed mismatch handling, OFF restoration, switching, and MP4 metadata behavior.

The scanner deliberately keeps \`buildable\` and \`installable\` false. It does not generate patch tables or a camera package, and it contains no camera deployment command.

## Evidence references

- AlphaPrism A6400 release: https://github.com/AlphaPrism-dev/prism-mods/releases/tag/ilce6400-mods-2026-12-11
- AlphaPrism Path A guide: https://github.com/AlphaPrism-dev/prism-mods/blob/main/mods/opengate_v3/PORTING.md
- AlphaPrism OpenGate v3 source: https://github.com/AlphaPrism-dev/prism-mods/tree/main/mods/opengate_v3
- AlphaPrism ZV-E10 2.02 profile: https://github.com/AlphaPrism-dev/prism-mods/blob/main/mods/wifisync/camera_profiles/zve10-fw202-8276.json
- AlphaPrism ZV-E10 2.03 libmpr analysis: https://github.com/AlphaPrism-dev/prism-research/blob/main/docs/evidence/0867-libmpr-zve10-5th-body-m2d-gate6-and-tkhd-caller-trace.md

## Safety boundary

There is no camera-side action in this scaffold. Do not turn candidate offsets into a live write table merely because signatures match. Incorrect crop or serializer hooks can corrupt footage, stall the encoder, or crash the camera process. Any later live validation must be separately reviewed, reversible, and read-first against the exact target firmware.
