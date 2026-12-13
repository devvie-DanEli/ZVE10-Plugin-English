# VEF command and PathProcess parameter flow (ZV-E10 FW 2.03)

**Scope:** offline static analysis of the pinned ZV-E10 2.03 `av-cam.bin` only. No camera session, live-memory access, firmware write, or deployable patch is part of this trace.

## 1. Keep the accessor and payload classes separate

Two adjacent VEF classes were previously easy to conflate:

| Class | RTTI name | RTTI record | Vtable address point | What is established |
|---|---|---:|---:|---|
| `PathProcessPrmAccessor` | `N3VEF22PathProcessPrmAccessorE` | `0x645B48F4` | `0x645863B0` | Accessor object with a pointer at `this+0x04`; virtual getters expose that pointer and its `+0x6c` subview. |
| `PathProcessPrms` | `N3VEF15PathProcessPrmsE` | `0x645B490C` | `0x645863C8` | Parameter wrapper with a payload pointer at `this+0x0c`, plus additional metadata/state virtual methods. |

The actual `PathProcessPrmAccessor` vtable is installed through the GOT slot at `0x6463A5C8`, which contains `0x645863A8` (the vtable header, eight bytes before the address point). Its static pointer slot at `0x64642850` contains `0x64259438`.

The accessor's constructor is **`0x63761854`**, not the nearby `0x63761828` function. The constructor calls base constructor `0x637617F8`, installs the `PathProcessPrmAccessor` vtable, and clears the pointer at `this+0x04`. The static initializer at `0x63761B94` loads the object pointer from `0x64642850`, calls that constructor at `0x63761BA0`, then branches to the common VEF registration helper `0x63AE1BA4` at `0x63761BB2`.

Its virtual accessors are simple and have distinct meanings at the machine-code level:
- Vtable `+0x08` → `0x63D0420E`: returns the 32-bit value at `this+0x04`.
- Vtable `+0x0c` → `0x63D04212`: returns the value at `this+0x04`, plus `0x6c`.

The semantic role of the pointed-to object and its `+0x6c` subview is not yet established. In particular, the static singleton's existence does not itself prove that it owns the stock movie-mode setting.

## 2. PathProcessPrms payload property and metadata methods

The `PathProcessPrms` vtable confirms:
- `+0x08` → `0x63D04260`: load the pointer at `this+0x0c`.
- `+0x14` → `0x63D04264`: store the supplied pointer at `this+0x0c`.

This is the concrete getter/setter used by the previously traced `PathManager` path. The PathManager SetPath handler obtains the payload through the input object's virtual `+0x08`, reads the first `u16` of that payload, and uses it as an index into its static process-object table at `0x645B4898`.

The SetPath handler/adapter path also consumes additional `PathProcessPrms` vtable methods:
- `+0x54` → `0x63D0423A`: clears the byte at `this+0x24a`.
- `+0x58` → `0x63761CD4`, reached through the tail branch at `0x63D04654`; this is a short PC-relative address-return stub.
- `+0x5c` → `0x6375FC60`, reached through the tail branch at `0x63D04650`.
- `+0x60` → `0x63D04468`, which returns the halfword at `this+0x14` when byte `this+0x245` is zero, otherwise returns `-1`.
- `+0x64` → `0x63D04478`, which writes a byte to `this+0x246`.

These method bodies are verified, but their field names and user-facing meanings are not known. They should be treated as parameter/state plumbing, not as proof that any particular selector key is a movie-recording mode.

The nearby `0x63761828` function is the `PathProcessPrms` destructor: it installs the class vtable, destroys a member at `this+0x2dc`, then calls base destructor `0x63761288`. It is **not** the `PathProcessPrmAccessor` constructor, nor is it evidence that the `PathProcessPrms` constructor has been located. The concrete `PathProcessPrms` constructor is still unresolved.

## 3. VefPathCmdSetPath construction, registration and dispatch

The actual `VefPathCmdSetPath` constructor is **`0x6375E9F0`**. It calls base constructor `0x6375E9D0`, installs the vtable whose address point is `0x64585C70`, and clears its fields at `+0x04` and `+0x08`. Its RTTI is `N3VEF17VefPathCmdSetPathE` at `0x63F59D04`; the RTTI record is `0x645B4728`. The constructor obtains the vtable header through GOT slot `0x646407CC`, which contains `0x64585C68`.

The initializer beginning at `0x6375EAEC` calls that constructor at `0x6375EB12`, then registers the resulting command object through `0x63AE1BA4` at `0x6375EB22`. Its vtable `+0x14` points to handler `0x6375E568`.

Be careful with a nearby address: **`0x63D01D40` is the deleting-destructor wrapper**, which calls destructor body `0x6375E07C` and then the VEF deallocator. It is not the constructor.

The handler at `0x6375E568` keeps the incoming parameter object in `r4`. In the handler's branch containing the call at `0x6375E658`, it passes that same `r4` object as argument 2 to adapter `0x63D01E14`. The adapter queries the parameter object's virtual methods, including the `+0x58`, `+0x5c` and `+0x60` methods above (the handler separately calls the `+0x54` method), and uses the command object's own `+0x04` pointer to reach another object. This is the first clear bridge from the registered SetPath command into the parameter wrapper's metadata interface.

That adapter bridge is separate from the PathManager payload getter/setter path. Although the two paths operate on the same named `PathProcessPrms` class, the static code examined so far does not prove which caller sets `this+0x0c`, what payload object it points to during stock recording, or whether the adapter's metadata fields encode the same `u16` selector later consumed by PathManager.

## 4. Remaining questions

1. Locate the concrete `PathProcessPrms` constructor and the caller(s) of its virtual setter at `0x63D04264`.
2. Determine what object is stored at `PathProcessPrmAccessor.this+0x04`, and why its `+0x6c` view is used.
3. Trace the data/command producer that populates `PathProcessPrms.this+0x0c`, then prove whether its first `u16` is one of the PathManager keys 0–14.
4. Only after that, map the selector to the camera's stock recording settings and compare the selected IMX284 provider/receiver profile with the encoder row.

The existing receiver-profile evidence still argues against stock full-width 6K-class readout at 59.94p: the native profiles calculating to 59.94fps resolve to narrower active rectangles, while the 6000-pixel-wide split geometry appears at lower frame rates. This command-flow work has not changed that conclusion and has not produced a ZV-E10 1080p60 oversampling patch.
