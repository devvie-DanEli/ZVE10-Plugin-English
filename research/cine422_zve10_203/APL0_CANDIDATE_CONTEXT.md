# APL0 candidate instruction context — ZV-E10 FW 2.03

**Target:** exact pinned `av-cam.bin`, SHA-256
`bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa`.

**Scope:** offline Thumb-2 disassembly and byte inspection only. No camera access, RAM write, firmware write, or deployment.

## Site and containing routine

The existing APL0 candidate is at VA `0x639253AC` / PA `0x039253AC`, stock bytes:

```
01 3B 04 2B 1A D8 E6 4B
```

It is inside a larger context-setup routine whose observed entry is VA `0x63924BD4`. At the entry, `r4` is assigned from the first argument (`r0`). The routine initializes many fields on that object, including `+0xE60`, `+0xE64`, and `+0xE7C`. The C++ class owner and the user-facing recording-setting meaning of these fields have not been established.

## Stock behavior at the candidate

The instructions around the site are:

```asm
0x639253A8  ldr.w  r3, [r4, #0xE60]
0x639253AC  subs   r3, #1
0x639253AE  cmp    r3, #4
0x639253B0  bhi    0x639253E8
0x639253B2  ldr    r3, [pc, #...]
0x639253B4  ldr    r3, [r6, r3]
0x639253B6  ldrb.w r3, [r3, #0x3C]
0x639253BA  and    r3, r3, #0xF
0x639253BE  subs   r3, #1
0x639253C0  cmp    r3, #5
0x639253C2  bhi    0x639253E8
0x639253C4  tbb    [pc, r3]
...
0x639253E4  str.w  r3, [r4, #0xE60]
0x639253E8  ...
```

In plain terms, the stock path checks whether the current `+0xE60` value is in 1–5. For those values it reads a second selector from a global object at offset `+0x3C`, masks that selector to its low nibble, and maps accepted values through a six-way branch table before writing the result back to `+0xE60`.

## Effect of the currently documented candidate replacement

The proposed eight bytes are:

```
00 2B 1B D0 01 23 17 E0
```

Disassembling those exact bytes at the same address gives:

```asm
0x639253AC  cmp    r3, #0
0x639253AE  beq    0x639253E8
0x639253B0  movs   r3, #1
0x639253B2  b      0x639253E4
```

Because the preceding load at `0x639253A8` is unchanged, this replacement leaves `+0xE60` unchanged when its input is zero, but forces every nonzero input to `1` before the common store. It bypasses the stock validation and secondary six-way mapping logic.

This is a concrete instruction-level description of the candidate's effect. It is **not** proof that `+0xE60` is an APL0 selector, that value `1` is the correct bypass mode for every recording format, or that the patch is appropriate for native 4K Cine422.

## Porting decision

- Keep this site classified as an **unconfirmed APL0 candidate** until the routine's class/caller chain and the semantics of `+0xE60` are recovered.
- Do not include this candidate in a new native 4K Cine422 patch based only on the A6400/A7C signature.
- Treat its use by the existing `zvp_hires` 4.9K-to-1080p path as a separate implementation that requires its own behavior evidence.

The new native 4K path should first establish whether its input remains on the stock compressed 4K pipeline. If so, it may not need the uncompressed-HD APL0 bypass at all.
