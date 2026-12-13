# Cine422 validator execution receipt — ZV-E10 2.03

**Result: PASS (read-only static audit).** This records an actual execution of the committed validator against the supplied target image, rather than a manual review of its checks.

## Input image

- File: `av-cam.bin`
- Size: `17,289,388` bytes
- SHA-256: `bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa`
- Target: Sony ZV-E10 firmware 2.03 image used by this research branch.

## Invocation

```sh
python3 audit_cine422_zve10_203.py /path/to/av-cam.bin
```

The file path above is a placeholder for the local copy of the supplied image. The committed script itself was executed with that image as its positional argument. Process exit code: `0`.

## Captured output

```text
PASS: exact ZV-E10 2.03 av-cam.bin identity
PASS: AVC rows 0-5 are 3840x2160/type 4; sentinel at row 148
PASS: create-channel table has 168 records; first six are the 4K format prefix
PASS: first 93 indices align across AVC and create-channel table fields
PASS: exact-target AVC resolver, channel helper, and wrapper code windows
LIMIT: menu-state-to-row mapping and actual 4:2:2 recording remain unverified.
LIMIT: read-only offline audit; no camera or firmware data was modified.
```

## Pinned regions independently checked

| Region | Address | Size | SHA-256 |
|---|---:|---:|---|
| AVC rows 0–5 | PA `0x03E8A620` | 600 B | `59030ef69feb6b3f51d23b70eb396c39538c8812ae0c8dd558d15bcb63cb5234` |
| create-channel 4K prefix | PA `0x03E8EFC0` | 240 B | `139897bd6b8ac31348d55bbe453e676d80764ca897e0933023ef9373189c2ac1` |
| create-channel full table | PA `0x03E8EFA4` | 6,720 B | `46e943ea674f87c60eb944615ddb8b8c13f83dc2ae55ffe4c7cac61ba28b814d` |
| AVC resolver | VA `0x639FB080` | 208 B | `23733948c4e0d89bab70f82c30e927ae9101c1089db80680e8fb8b39f8156efe` |
| create-channel helper | VA `0x639FD6F4` | 200 B | `12c8dd49b28954ba0b3626d45c6192f516181e3ccd7708064de03e7861a296f2` |
| create-channel wrapper | VA `0x639FD7CC` | 656 B | `a30e207a78cd93de77074ad7172793f5f7f442ce4a0a471f8d496fe9ae8defbd` |

The audit also checks the type-`0x16` AVC sentinel at row 148, all six 4K record dimensions/signatures, and all seven cross-table field comparisons for rows 0–92.

## What this proves

The script is executable and its current target pins match the supplied ZV-E10 2.03 image. It validates stock table structure and the selected consumer-code windows. The helper and wrapper disassembly independently show the create-channel record builder is used alongside the AVC row resolver in the same encoder-parameter path.

## What this does not prove

- Which user-facing 4K recording settings select AVC/create-channel rows 0–5.
- Whether A6400 4:2:2 profile bytes are valid on ZV-E10.
- Whether the YC/SSYC producer supplies the expected chroma/bit-depth representation.
- Whether a modified configuration records a valid clip.

This is not a patch, camera test, or installation package. No camera connection, RAM write, firmware write, reboot, or deployment occurred.
