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

The nearby `0x63761828` function is the `PathProcessPrms` destructor: it installs the class vtable, destroys a member at `this+0x2dc`, then calls base destructor `0x63761288`. It is **not** the `PathProcessPrmAccessor` constructor. The concrete `PathProcessPrms` constructor is `0x63761AE0`; see the following section.

## 2. Concrete PathProcessPrms constructor and VEF-owned instance array

The earlier uncertainty about the concrete `PathProcessPrms` constructor is now resolved.

### Base and derived vtable chain

- `VEF::PathProcessPrmsIf` RTTI name: `N3VEF17PathProcessPrmsIfE`, string at `0x63F5A028`.
- Its RTTI record is `0x645B48E4`; vtable header is `0x64586310`, with address point `0x64586318`.
- Helper `0x63761810` installs that base-interface vtable using GOT slot `0x6463D3EC`.
- `VEF::PathProcessPrms` RTTI name: `N3VEF15PathProcessPrmsE`, string at `0x63F5A063`.
- Its RTTI record is `0x645B490C`; vtable header is `0x645863C0`, with address point `0x645863C8`.
- The concrete vtable header is obtained through GOT slot `0x6463D354`.

### Constructor

The concrete constructor is **`0x63761AE0`**. Its verified sequence:
1. Calls `0x63761810` to install the `PathProcessPrmsIf` base-interface vtable.
2. Resolves the concrete vtable through GOT slot `0x6463D354`, adds eight bytes to reach its address point, and stores that pointer at `this+0`.
3. Calls `0x637603F0` on the embedded member at `this+0x2DC`.
4. Initializes the concrete object's state fields, including the `+0x245` flag and the internal ranges/metadata later used by its virtual methods.

This is distinct from:
- `0x637617F8`: the `PathProcessPrmAccessorIf` base-interface vtable initializer.
- `0x63761854`: the concrete `PathProcessPrmAccessor` constructor.
- `0x63761828`: the `PathProcessPrms` destructor, not the constructor.

### VEF array owner

The VEF initializer helper **`0x63760FE4`** sets up a six-element array of `PathProcessPrms` objects:
- It sets the loop count to six.
- The first object pointer is the owning context address plus `0x08`.
- Each iteration calls the concrete constructor at `0x63761AE0`.
- It advances the object pointer by `0x2F8` bytes per iteration.
- The VEF top-level initializer at `0x63761068` calls this helper before registering the other PathProcess/VEF objects.

The array layout and constructor anchors are now guarded by the read-only validator. This identifies where the six parameter wrappers are constructed, but does **not** yet identify which wrapper receives the stock movie-mode payload or what payload key is selected at runtime.

## 3. VefPathCmdSetPath construction, registration and dispatch

The actual `VefPathCmdSetPath` constructor is **`0x6375E9F0`**. It calls base constructor `0x6375E9D0`, installs the vtable whose address point is `0x64585C70`, and clears its fields at `+0x04` and `+0x08`. Its RTTI is `N3VEF17VefPathCmdSetPathE` at `0x63F59D04`; the RTTI record is `0x645B4728`. The constructor obtains the vtable header through GOT slot `0x646407CC`, which contains `0x64585C68`.

The initializer beginning at `0x6375EAEC` calls that constructor at `0x6375EB12`, then registers the resulting command object through `0x63AE1BA4` at `0x6375EB22`. Its vtable `+0x14` points to handler `0x6375E568`.

Be careful with a nearby address: **`0x63D01D40` is the deleting-destructor wrapper**, which calls destructor body `0x6375E07C` and then the VEF deallocator. It is not the constructor.

The handler at `0x6375E568` keeps the incoming parameter object in `r4`. In the handler's branch containing the call at `0x6375E658`, it passes that same `r4` object as argument 2 to adapter `0x63D01E14`. The adapter queries the parameter object's virtual methods, including the `+0x58`, `+0x5c` and `+0x60` methods above (the handler separately calls the `+0x54` method), and uses the command object's own `+0x04` pointer to reach another object. This is the first clear bridge from the registered SetPath command into the parameter wrapper's metadata interface.

That adapter bridge is separate from the PathManager payload getter/setter path. Although the two paths operate on the same named `PathProcessPrms` class, the static code examined so far does not prove which caller sets `this+0x0c`, what payload object it points to during stock recording, or whether the adapter's metadata fields encode the same `u16` selector later consumed by PathManager.

## 4. Remaining questions

1. Trace the original producer that initializes `PathProcessPrms.this+0x0C` with a usable payload, determine which of the six wrappers receives it, and distinguish that from the Connect/Disconnect state-update calls documented in section 5.
2. Determine what object is stored at `PathProcessPrmAccessor.this+0x04`, and why its `+0x6c` view is used.
3. Trace the data/command producer that populates `PathProcessPrms.this+0x0c`, then prove whether its first `u16` is one of the PathManager keys 0–14.
4. Only after that, map the selector to the camera's stock recording settings and compare the selected IMX284 provider/receiver profile with the encoder row.

The existing receiver-profile evidence still argues against stock full-width 6K-class readout at 59.94p: the native profiles calculating to 59.94fps resolve to narrower active rectangles, while the 6000-pixel-wide split geometry appears at lower frame rates. This command-flow work has not changed that conclusion and has not produced a ZV-E10 1080p60 oversampling patch.


## 5. Connect/Disconnect calls to the PathProcessPrms setter

The exact-image audit found four matching instruction sequences that call the incoming object's virtual slots `+0x54`, `+0x5C`, `+0x0C`, and `+0x14`. Their command owners are:

- VEF `SystemCmdPinRequestConnect`, method `0x63763CDC`, sequence at `0x63763D26`.
- VEF `SystemCmdPinRequestDisconnect`, method `0x63763DEC`, sequence at `0x63763E36`.
- `NS_SCALAR_INFRA::SystemCmdPinRequestConnect`, method `0x63ABE0E0`, sequence at `0x63ABE12E`.
- `NS_SCALAR_INFRA::SystemCmdPinRequestDisconnect`, method `0x63ABE204`, sequence at `0x63ABE252`.

The command classes' RTTI and vtable ownership are checked independently. Each success branch sets `r1=1`, calls the `+0x5C` and `+0x0C` methods, then calls the `+0x14` setter. In the VEF PathProcessPrms vtable, that setter is `0x63D04264`, which stores the literal `1` at `this+0x0C`. The command then passes the preserved masked value and wrapper return value to its Connect/Disconnect helper.

This proves the four known call paths are state-transition/cleanup operations that overwrite the field with the integer `1`; they do not reveal the first producer of a usable mode payload. The interpretation of `1` as an invalidation or sentinel value is plausible from the surrounding flow, but its formal semantic name is not recovered. The two NS_SCALAR_INFRA methods use the same incoming-object slot pattern, but their parameter's dynamic concrete type is not established independently by this static trace.

The exact instruction pattern occurs at these four sites in the pinned firmware and is now checked by `audit_avcam.py`. The detailed RTTI/vtable and byte-level results are in [VEF_SETTER_CALLSITE_TRACE.md](VEF_SETTER_CALLSITE_TRACE.md).

**Updated remaining gap:** the actual producer of the `PathProcessPrms` payload is still unknown. The four setter callsites above must not be treated as evidence of that producer.
