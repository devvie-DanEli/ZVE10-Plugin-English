# PathProcessPrms setter callsite audit — ZV-E10 FW 2.03

**Target:** `av-cam.bin`, SHA-256 `bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa`  
**Scope:** offline static analysis only. No camera connection, RAM write, firmware write, reboot, or deployment was performed.

## 1. The concrete setter

The `VEF::PathProcessPrms` RTTI name is `N3VEF15PathProcessPrmsE` at VA `0x63F5A063`. Its typeinfo record is `0x645B490C`; its vtable address point is `0x645863C8`.

| Virtual slot | Entry VA | Target | Observed behavior |
|---:|---:|---:|---|
| +0x08 | `0x645863D0` | `0x63D04260` | Returns the 32-bit value at `this+0x0C`. |
| +0x0C | `0x645863D4` | `0x63D04268` | Returns `[this+0x0C] & 0xFF00`. |
| +0x14 | `0x645863DC` | `0x63D04264` | Stores argument `r1` at `[this+0x0C]`. |

The setter body is only `str r1,[r0,#0x0c]; bx lr`. The `+0x5C` virtual slot resolves through its wrapper to `0x6375FC60`, which returns a global object pointer. The code does not turn the setter argument into a structure; it writes the supplied 32-bit value unchanged.

## 2. Four Connect/Disconnect call paths

A target-wide byte-pattern check found four occurrences of the same sequence using the incoming parameter object's virtual slots `+0x54`, `+0x5C`, `+0x0C`, and `+0x14`. The four command owners are identified by their own RTTI/vtable records:

| Command owner | Owner RTTI name | Command method | Sequence starts | Setter call | Helper immediately after |
|---|---|---:|---:|---:|---:|
| VEF Connect | `N3VEF26SystemCmdPinRequestConnectE` | `0x63763CDC` | `0x63763D26` | `0x63763D3E` | `0x4FBE38` |
| VEF Disconnect | `N3VEF29SystemCmdPinRequestDisconnectE` | `0x63763DEC` | `0x63763E36` | `0x63763E4E` | `0x4FBA80` |
| NS_SCALAR_INFRA Connect | `N15NS_SCALAR_INFRA26SystemCmdPinRequestConnectE` | `0x63ABE0E0` | `0x63ABE12E` | `0x63ABE146` | `0x4FBE38` |
| NS_SCALAR_INFRA Disconnect | `N15NS_SCALAR_INFRA29SystemCmdPinRequestDisconnectE` | `0x63ABE204` | `0x63ABE252` | `0x63ABE26A` | `0x4FBA80` |

The command-owner vtable entries and RTTI strings are checked separately in the pinned binary. In both namespaces, the Connect and Disconnect command methods have closely matching control flow.

### What the sequence does

On the success branch, each method:

1. Sets `r1 = 1`.
2. Calls the incoming object's virtual `+0x5C` method.
3. Calls virtual `+0x0C` and preserves the masked value.
4. Calls virtual `+0x14`, which writes that literal `1` to `[this+0x0C]`.
5. Passes the preserved masked value and the setter's return value to the Connect/Disconnect helper.

This establishes that these four calls write the integer `1`, not an address of a mode-specific payload structure. Calling it an invalidation/sentinel value is the most plausible interpretation of the surrounding flow, but the semantic name of that state has not been recovered. The static call pattern also does not independently prove the dynamic concrete class of every incoming argument in the two NS_SCALAR_INFRA methods; those entries are therefore described as matching the same interface-shaped slot sequence.

## 3. What this resolves, and what remains open

**Resolved:** the four known Connect/Disconnect setter callsites are cleanup/state-transition paths. They are not evidence of the original producer that supplies a usable `PathProcessPrms` payload to `PathManager`.

**Still unresolved:** the caller that initially populates `PathProcessPrms.this+0x0C` with the payload whose first little-endian `u16` is read by `PathManager::SetPath`; which of the six VEF-allocated wrappers receives it; and how that key maps to a user-facing movie-recording setting. The `0x63761AE0` constructor body contains no direct store to `this+0x0C`, but that does not rule out allocator zeroing or initialization through another path.

The next useful offline target remains the producer/caller of the VEF `SetPath` command and the six-wrapper array, not these Connect/Disconnect handlers. This finding does not change the 1080p60 assessment: the stock 59.94-fps IMX284 receiver profiles still do not expose a 6K-class active rectangle, and no ZV-E10 2.03 6K-to-1080p59.94 patch is established.
