# AVC start-parameter selection path — ZV-E10 FW 2.03

**Status:** the ZV-E10's native AVC row selector is now mapped statically, and its call from IMOLA's `action_open_command()` is confirmed. The upstream AVC row → UI-mode/state-field mapping and the YC source format are still open. No camera writes or recording tests were performed.

**Exact target:** `av-cam.bin`, 17,289,388 bytes, SHA-256
`bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa`.

## 1. Selector function and AVC table address

The selector is in the `enc/imola_enc_param.cpp` code region. Its function entry is file offset `0x00435080` (runtime VA `0x639FB080`), with prologue:

```
2D E9 F0 43 04 46 00 F5 DC 60 89 B0
```

Its nearby diagnostic strings include:
- `overwrite config_start_param_avc !`
- `found config_start_param_avc index:%d`
- `found fixed_start_param_avc index:%d`

The primary table base is resolved from the function's own instructions:

1. LDR.W at file offset `0x004350B2` reads the literal at `0x004359B8`.
2. Literal value: `0x0048F564`.
3. ADD r5,PC at `0x004350B8` uses PC `0x004350BC`.
4. Resolved file offset: `0x0048F564 + 0x004350BC = 0x008C4620`.
5. This is the same table base as PA `0x03E8A620` after converting PA to file offset.
6. The function then advances the working pointer by `0x18` and uses negative offsets to read fields from each row.

The function's stride is `0x64` bytes: it uses `MOVS r2,#0x64` at `0x00435140`, the pointer increment `ADDS r5,#0x64` at `0x004351CC`, and the same increment in its fallback loop.

## 2. Primary row-match fields

The function compares the candidate row against state held in the encoder object (`r4`). Since its working pointer is row base + `0x18`, the corresponding table fields are read at negative offsets:

| AVC row field | Encoder-state field | Operation in selector |
|---|---|---|
| `+0x00` | `this+0x6F8` | 32-bit equality |
| `+0x06` | `this+0x6EE` | 16-bit equality |
| `+0x04` | `this+0x6EC` | 16-bit equality |
| `+0x0C` | `this+0x704` | 32-bit equality |
| `+0x10` | `this+0x700` | 32-bit equality |
| `+0x14` | `this+0x718` | 32-bit equality |
| `+0x08` | `this+0x6FC` when non-sentinel | sentinel/value branch |

The first six checks are direct code comparisons, not field-name guesses. The `+0x08` word has special handling: `0xFFFFFFFF` takes a sentinel branch; other values are compared with state `+0x6FC`. The selector logs both overwrite and found-row diagnostics and stores a selected row pointer into encoder state `this+0x7E0`.

**Important limitation:** this maps which state fields are read and what comparisons are made. It does not yet identify the upstream writer that populates all of `this+0x6F8/+0x6EE/+0x6EC/+0x704/+0x700/+0x718/+0x6FC`, or attach their numeric values to a named camera menu setting.

## 3. A second, reduced-key fallback scan uses the same table

After the first pass reaches its sentinel, a second path handles the `fixed_start_param_avc` fallback.

It independently resolves the same table base:
- LDR.W at file offset `0x00435224` reads the literal at `0x004359E4`.
- Literal value: `0x0048F3F4`.
- ADD r6,PC at `0x00435228` uses PC `0x0043522C`.
- Resolved file offset: `0x0048F3F4 + 0x0043522C = 0x008C4620`.

This fallback loop scans the same 148-entry, `0x64)-stride AVC table. It compares a reduced key:
- AVC row `+0x00` with encoder state `this+0x6F8`;
- AVC row `+0x06` with encoder state `this+0x6EE).

When a fallback row matches, it stores that row's pointer into `this+0x7E0). This matters because the selector has a fallback selection path as well as the more detailed primary comparison; it is not enough to assume every recording mode must satisfy the full primary key.

## 4. The table has 148 rows, not just the six Cine422 rows

The selector's loop reads row `+0x00` and stops when it encounters the sentinel value `0x16`. In the pinned firmware:
- rows `0..147` are data entries;
- row `148` begins with sentinel `0x16`;
- no earlier row has that sentinel value;
- the full table data region is 14,800 bytes;
- SHA-256: `625f04ebc8655c5f65489ea984aa156d7d2f71559ea9cd663edfcbb88d61d840`.

The existing upstream Cine422 reference targets AVC rows 0–5, but the ZV-E10 selector can select among this wider table. We must not treat rows 0–5 as the only 4K profiles present in firmware.

## 5. A second 4K family exists at rows 37–42

Rows 37–42 are another 3840×2160 group in the same selector table. They are not the same row type as the six reference-target rows:

| Row | Row type | Raster | M/N | IDR/SL | Row `+0x60` |
|---:|---:|---:|---:|---:|---:|
| 37 | 5 | 3840×2160 | `0x000F0003` | `0x08004650` | 8 |
| 38 | 5 | 3840×2160 | `0x000F0003` | `0x08004650` | 8 |
| 39 | 5 | 3840×2160 | `0x000C0003` | `0x08003840` | 8 |
| 40 | 5 | 3840×2160 | `0x000C0003` | `0x08003840` | 8 |
| 41 | 5 | 3840×2160 | `0x000C0003` | `0x08003840` | 8 |
| 42 | 5 | 3840×2160 | `0x000C0003` | `0x08003840` | 8 |

All six carry the same stock profile bytes as rows 0–5 (`64 33 01 00 05 07`). Their static six-field keys each have a unique content match in create-channel records 37–42. Those records also have 3840×2160 geometry and the same stock create-channel signature (`00 01 01 03 05 07`).

Exact region hashes:
- AVC rows 37–42, 600 bytes: `0117cb3b502bab5b3ee6607eed29cc808393a456de60f7ee29e07a851d066a59`.
- Full create-channel records 37–42, 240 bytes: `dfc8e70783304cea8281422e58d17ee3fd35b87bffe7d59710476df929de5f5d`.

The type-5 group differs in row type, GOP/IDR fields, row indexes, and the `+0x60` word. Its real recording-mode role is not yet identified. The current AlphaPrism Cine422 source edits rows 0–5, not rows 37–42. Do **not** copy the profile patch to rows 37–42 until the state fields and user-facing selection are understood.

## 6. action_open_command() invokes the AVC selector before create-channel lookup

The IMOLA `action_open_command()` entry is file offset `0x004377CC` (VA `0x639FD7CC`). Its call at file offset `0x0043782A` (bytes `FD F7 29 FC`) targets selector entry `0x639FB080`.

The action-open path retains:
- encoder state object in `r4`;
- incoming open request in `r5).

It invokes the AVC start-parameter selector, then proceeds through the open-command work that scans the full create-channel table and builds the descriptor. This confirms the AVC row selector and create-channel lookup are part of the same IMOLA open-command path. It still does not prove how the incoming request object is constructed from a selected AVC row, or which encoder-state values were set by the active recording mode before action-open begins.

The existing validator now checks:
- selector entry/prologue;
- primary table LDR/ADD-PC target;
- primary 0x64-byte stride and compare signatures;
- state `+0x7E0` selected-row pointer store;
- action-open BL callsite;
- secondary fallback table reference and reduced-key loop;
- table sentinel position, full table hash, and the type-5 4K row/create-channel inventory.

## 7. Remaining work

1. Trace the setters/writers for the selector state fields, especially `this+0x6F8`, `+0x6EE`, `+0x6EC`, `+0x704`, `+0x700`, `+0x718`, and `+0x6FC`. Tie their values to the stock recording-mode configuration.
2. Determine what differentiates the type-4 and type-5 4K families and whether row 37–42 participates in any native 4:2:2 or 4:2:0 menu mode.
3. Trace how the incoming create-channel request object is built from the AVC/start-parameter selection.
4. Independently establish native YC sample precision, chroma sampling, and buffer packing; encoder profile bytes cannot create 10-bit source samples by themselves.
5. Run target-specific instruction replay, then consider a controlled recording test only when the offline path is coherent.

No camera test is requested yet. No firmware or camera memory has been modified.
