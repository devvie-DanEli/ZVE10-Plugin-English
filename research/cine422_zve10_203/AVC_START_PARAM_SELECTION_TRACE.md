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



## 2.1 The selector's state fields are a direct copy of the IMOLA request

The earlier open question about how the selector fields are populated is now resolved at this boundary. At selector entry:

- `r4 = r0` is the IMOLA encoder object.
- `r8 = r1` retains the incoming open request pointer.
- `r0 = r4 + 0x6E0 + 4 = r4 + 0x6E4`.
- `r2 = 0x88`.
- The routine calls the firmware's `memcpy(dst, src, size)` at `0x63AE83EC`.

Therefore, request bytes are copied verbatim to encoder-object offset `+0x6E4` before row selection. The selector fields are not populated by the separate deep parameter builder at `0x63BCE7F0`; that was a different context and should not be conflated with this request-copy path.

The six direct compare fields now map to exact incoming request fields:

| AVC row field | Encoder object field | Copied request field | Meaning evidenced by the matching IMOLA test fixture |
|---|---|---|---|
| `+0x00` | `this+0x6F8` | request `+0x14` | stream-type ID |
| `+0x04` | `this+0x6EC` | request `+0x08` | width (u16) |
| `+0x06` | `this+0x6EE` | request `+0x0A` | height (u16) |
| `+0x08` | `this+0x6FC` | request `+0x18` | recording-format ID; `0xFFFFFFFF` means wildcard |
| `+0x0C` | `this+0x704` | request `+0x20` | frame-rate enum |
| `+0x10` | `this+0x700` | request `+0x1C` | progressive flag |
| `+0x14` | `this+0x718` | request `+0x34` | quality enum |

This is an exact structural mapping: destination base `+0x6E4) plus each request offset equals the state field compared by the selector. The code also initializes `this+0x7E0/+0x7E4/+0x7E8` to zero before searching.

## 2.2 A second routine copies the selected row into the encoder start segment

After selection, `create_imola_enc_start_segment` begins at VA `0x639FA7C0` (file offset `0x004347C0`). It:

1. Calls the same stream-type family helper and refuses to proceed if the current stream type is not accepted by this AVC-start path.
2. Reads the selected row pointer from encoder object `+0x7E0` and rejects a null selection.
3. Copies the selected row's profile/GOP/quality-control fields into the encoder start segment at output offsets `+0x94) onward.

The first copied fields include:
- row `+0x1C` → segment `+0x94` (profile ID byte);
- row `+0x1E` → segment `+0x98` (M/N-related halfword);
- row `+0x20` → segment `+0x9A` (IDR/short-length halfword portion);
- row `+0x22..+0x2D` → segment `+0x9C..+0xA7` (profile/level/slice and associated fields);
- row `+0x30) and packed row `+0x34/+0x38` values → segment `+0xA8/+0xAC`;
- additional packed values from row `+0x3C/+0x40` and `+0x44/+0x48` → segment `+0xB0/+0xB4`.

This confirms that the selected row is used to construct the encoder's start-parameter segment, not merely retained as a diagnostic pointer. The exact field labels beyond those confirmed by the existing upstream encoder tests are intentionally not guessed here.

## 2.3 Known XAVC S request patterns and the type-5 4K family

The matching ZV-E10 firmware test fixture in the upstream reverse-engineering repository constructs requests with the following common fields:
- request `+0x14 = 4` (the fixture identifies this as XAVC S stream type);
- request `+0x18 = -1` (any recording-format ID);
- request `+0x1C = 0` (progressive);
- width/height at `+0x08/+0x0A);
- frame-rate enum at `+0x20`;
- quality enum at `+0x34`.

Its Sony-code Unicorn test defines the 1080p requests as rows 10–14 at frame-rate enum values 0, 1, 2, 3, and 5 with quality 13. It defines the 4K requests it exercises as rows 0, 1, and 4 at frame-rate enum values 2, 3, and 5 with quality 11. These values match the corresponding row fields in this pinned image. The test file is a reference fixture and was not executed locally in this session because Unicorn is not installed in the available Python runtime.

The type-5 4K rows 37–42 duplicate the 4K raster/frame/quality combinations across stream-type ID 5 rather than ID 4:

| Type-5 row | Width × height | Frame enum | Quality enum | Stock IDR/SL |
|---:|---:|---:|---:|---:|
| 37 | 3840×2160 | 2 | 11 | `0x08004650` |
| 38 | 3840×2160 | 2 | 12 | `0x08004650` |
| 39 | 3840×2160 | 3 | 11 | `0x08003840` |
| 40 | 3840×2160 | 3 | 12 | `0x08003840` |
| 41 | 3840×2160 | 5 | 11 | `0x08003840` |
| 42 | 3840×2160 | 5 | 12 | `0x08003840` |

Each has a unique static key match to create-channel records 37–42. The selector's stream-type field is copied from request `+0x14`, so row groups 0–5 and 37–42 are separated by the request's stream-type value. The RTOS then checks the stream type with three separate helpers at VA `0x63DAA89A` (AVC), `0x63DAA8CC` (HEVC), and `0x63DAA882` (MPEG-2). In the exact target image, stream type ID 5 takes an explicit success branch in the AVC helper and returns false through the HEVC and MPEG-2 helpers. This establishes that type 5 belongs to the RTOS AVC-accepted family; it is **not** evidence that it is HEVC/XAVC-HS.

The exact user-facing Sony format/container label for stream type 5 remains unresolved, as does which movie-menu setting emits it. Keep rows 37–42 outside the Cine422 patch model until the user-facing mode and its native producer path are recovered.

Reference test source: `qn06142/zv-e10-re/mods/bitrate_boost/test_mod_v2_unicorn.py` at commit `dd362bbd514527d1148d330ee7ee811d00dfc469`. Its `AVCAM_SHA` matches the exact pinned image hash used by this branch. The fixture's local Unicorn execution remains to be repeated in this environment.



### 2.4 Stream-type class guards distinguish AVC from HEVC/MPEG-2

The RTOS classifier functions are checked against the pinned image by the validator. The upstream emulator fixture also identifies these addresses as the AVC, HEVC, and MPEG-2 guards. Their exact behavior for request stream-type ID 5 is:

- AVC guard at `0x63DAA89A`: explicit `cmp r0,#5; beq success` path, returns 1.
- HEVC guard at `0x63DAA8CC`: type 5 reaches the arithmetic default path and returns 0.
- MPEG-2 guard at `0x63DAA882`: type 5 reaches the arithmetic default path and returns 0.

Both the AVC selector and the encoder start-segment routine call the AVC guard. This narrows the second 4K family to the RTOS AVC-class path. It does not identify a Sony UI/menu name or prove a particular codec profile/container.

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

The type-5 group differs in stream-type ID, IDR/short-length fields, row indexes, and the `+0x60` word. Under the selector's direct request-copy mapping, these rows require request stream-type ID 5 rather than ID 4. The public Sony codec/menu label and the user-facing recording setting that emits ID 5 are not yet identified. The current AlphaPrism Cine422 source edits rows 0–5, not rows 37–42. Do **not** copy the profile patch to rows 37–42 until the public meaning and native producer path for stream type 5 are established.

## 6. action_open_command() invokes the AVC selector before create-channel lookup

The IMOLA `action_open_command()` entry is file offset `0x004377CC` (VA `0x639FD7CC`). Its call at file offset `0x0043782A` (bytes `FD F7 29 FC`) targets selector entry `0x639FB080`.

The action-open path retains:
- encoder state object in `r4`;
- incoming open request in `r5).

It invokes the AVC start-parameter selector, then proceeds through the open-command work that scans the full create-channel table and builds the descriptor. This confirms the AVC row selector and create-channel lookup are part of the same IMOLA open-command path. The selector's inputs are now known: the open request is copied verbatim to encoder-object+0x6E4 before comparison, and the chosen row pointer is then consumed by create_imola_enc_start_segment(). The remaining upstream gap is the caller that chooses the request's stream-type, frame-rate, and quality values from the user-facing movie mode.

The existing validator now checks:
- selector entry and its 0x88-byte request memcpy to object+0x6E4;
- primary table LDR/ADD-PC target and 0x64-byte stride;
- all seven incoming request fields used by the row matcher;
- selected-row pointer storage at object+0x7E0;
- action-open callsite and start-segment consumption of the selected row;
- secondary fallback table reference and reduced-key loop;
- table sentinel position, full table hash, and type-5 4K row/create-channel inventory;
- 17 static request-key cases covering 4K stream IDs 4 and 5 and 1080p stream ID 4.

## 7. Remaining work

1. Trace the higher-level caller that selects the request's stream-type, frame-rate, and quality values from each user-facing movie mode. The selector and its request-field mapping are now verified.
2. Recover the public Sony meaning of stream-type ID 5 and identify which menu/recording path selects rows 37–42. Keep that family separate until its format is established.
3. Confirm the relationship between the selected AVC row and the incoming create_ch request fields at the higher-level caller. The table consumer and descriptor builder are mapped; the exact upstream mode-to-request builder remains open.
4. Independently establish native YC sample precision, chroma sampling, and buffer packing; encoder profile bytes cannot create 10-bit source samples by themselves.
5. Complete target-specific instruction replay for the selected rows and their profile changes, then consider a controlled recording test only when the offline path is coherent.


No camera test is requested yet. No firmware or camera memory has been modified.
