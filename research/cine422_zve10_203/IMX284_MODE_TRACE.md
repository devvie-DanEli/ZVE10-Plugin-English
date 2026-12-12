# ZV-E10 FW 2.03 IMX284 sensor-mode trace

**Status: capture-side selector and native mode setter mapped statically; internal mode-to-sensor-readout mapping remains unresolved.**

**Target image:** exact uploaded ZV-E10 2.03 av-cam.bin, size 17,289,388 bytes, SHA-256 bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa.

All work described here is offline analysis of the firmware image. No camera connection, RAM write, firmware write, reboot, plugin injection, or deployment was performed.

## 1. IMX284 controller object

The firmware contains a native controller identified by RTTI as:

Camera::Imager::IMX284::C_ImagerCtrl_IMX284

| Item | Target address |
|---|---:|
| Controller global slot | VA 0x6463E068 |
| Getter | VA 0x637AAC18 |
| Constructor | VA 0x637ABBE4 |
| Vtable | VA 0x64588E88 |

The following vtable slots were read from the target image and resolved as Thumb function pointers:

| Vtable offset | Function VA | Observed role |
|---:|---:|---|
| +0x28 | 0x637ACD98 | Native mode setter |
| +0x3C | 0x637ACA24 | Image read request |
| +0x44 | 0x637AD06C | Controller method |
| +0x48 | 0x637AB588 | Controller method |
| +0x6C | 0x637ACEE8 | Stream control |
| +0x98 | 0x637AD310 | Wake |

The vtable entries are target-specific and are now checked by audit_avcam.py against the pinned binary.

## 2. Capture-side wrapper and mode setter

The capture-side wrapper at 0x6390B8FC is ImagerSetMode. It calls 0x637AADD8 and then dispatches through controller vtable offset +0x28 to the native setter at 0x637ACD98.

One observed caller sequence is:

1. 0x638F51B8 builds a capture descriptor through 0x638D02A8.
2. 0x638F51C6 calls the wrapper 0x6390B8FC.
3. The wrapper reaches the IMX284 controller's +0x28 method.

At 0x637ACD98, the setter reads the internal mode ID from descriptor[0]. It rejects zero and IDs above 0xDA. It stores the requested ID at controller object +0x11C. The option byte at descriptor +4 is clamped to 0 or 1 and stored at controller +0x258.

The setter uses helper 0x63D2ABF0 for a table lookup with a 0x17-entry count. That helper linearly scans 32-bit table entries for the requested key and returns an index, or 0xFF if it does not find one. The selected index is stored at controller +0x128, and 0xFF is treated as a lookup failure. The setter then continues through controller and sensor-state routines.

There is a separate special path for internal mode ID 0x11 when a global gate is enabled. It dispatches through a handler at controller vtable +0x100. A target reset routine at 0x63D2B6EE performs ordered receiver-lane / PHY clearing writes for this transition. This marks ID 0x11 as a special controller mode, not as the HD encoder's 59.94p row.

The exact 23-key request table used by this setter is at VA 0x63E784E8. The PC-relative reference at 0x637ACED8 resolves to that address. The search helper 0x63D2ABF0 compares 32-bit request keys and returns the matching zero-based index, or 0xFF when no key is found.

| Index | Accepted key | Index | Accepted key | Index | Accepted key |
|---:|---:|---:|---:|---:|---:|
| 0 | 0x0B | 8 | 0x0A | 16 | 0x1F |
| 1 | 0x37 | 9 | 0x03 | 17 | 0x89 |
| 2 | 0x68 | 10 | 0x44 | 18 | 0x2F |
| 3 | 0x4E | 11 | 0x05 | 19 | 0xB2 |
| 4 | 0x01 | 12 | 0x07 | 20 | 0xB3 |
| 5 | 0x12 | 13 | 0x46 | 21 | 0xB4 |
| 6 | 0x08 | 14 | 0x0F | 22 | 0xB5 |
| 7 | 0x66 | 15 | 0x13 | | |

The key 0xA6 is absent. The setter stores the lookup index at controller +0x128. A missing key is detected as 0xFF and takes the setter's failure return path (return value 2). This means the setter's accepted key set is narrower than its preliminary numeric range check (1..0xDA).

The setter's existence and its lookup behavior are established. The actual mapping from each internal ID to a sensor register profile and physical readout geometry is not yet established.

## 3. Capture-side selector: context+0x790 produces descriptor codes

The helper at 0x6390B4F8 reads selector field context +0x790 and, depending on that selector and related context fields, computes a code that it stores at context +0x504. It also calls 0x638CF8B0 and stores a derived value at context +0x788. The code written to +0x504 is later used as the first word of a separate capture descriptor; it must not automatically be called an IMX284 mode ID.

In the ordinary selector-switch path (the global byte gate at the start of the function is clear), examples from the disassembly include:

| Capture selector at +0x790 | Value selected for context +0x504 |
|---:|---:|
| 1 | 0x52 |
| 2 | 0xA6 |
| 3 | Context-dependent values, including 0xA0, 0x8C, 0x90, 0xB1 and 0x6F |
| Other branches | Include 0xC0 and additional values |

The selector's numeric outputs are therefore capture descriptor codes until their consumer semantics are proven. The critical check below shows that 0xA6 is not one of the 23 keys accepted by the IMX284 profile lookup used by the observed downstream descriptor path. It is not established as a valid IMX284 sensor mode ID, register-profile index, readout geometry or frame-rate setting.

The helper may have additional gate-dependent behavior: when its global byte gate is nonzero, it follows a separate special branch that checks selector value 7. The table above describes the ordinary switch branch, not every possible execution mode.

## 4. ImageParamCapture sync-branch producer

The routine at 0x638DA894 is identified as an ImageParamCapture sync-branch path from its diagnostic strings and code behavior. It reads a branch/state value from context +0x314.

One branch, where the value is 3, selects constant 2 and stores it at context +0x790. The store is at 0x638DA9EE. In the same routine, a field from context +0x1B0 is copied to +0x504 and the derived +0x788 field is updated.

This proves one producer of selector value 2. The caller at 0x638F65FE invokes the selector helper, then loads the resulting context +0x504 value into r11. It passes r11 as descriptor word 0 to 0x638D02A8, then obtains the IMX284 controller and invokes wrapper 0x637AACA8, which dispatches through vtable +0x2C. The descriptor builder at 0x638D02A8 stores its first argument directly at descriptor +0.

The +0x2C method target is 0x63D2B012. It reads descriptor word 0 as a key, retrieves a provider object at controller +0x284, obtains its table pointer and count, and calls the same 23-key search helper 0x63D2ABF0. If the key is not found, the function branches to 0x63D2B19C, which returns 2. Thus, when this caller supplies the selector-derived code 0xA6, the observed +0x2C route misses the 23-key table and takes that failure return. This is a static control-flow result; it is not a claim that a live camera was tested or that every recording mode uses this exact path.

The meaning of Sony ImageRecordSetting value 3 is still unresolved, as are the producer(s) of +0x314 and the full recording-setting call chain. The branch does not by itself prove that it represents stock HD60 recording.

## 5. Readout dispatcher and profile-byte consumers

The target's readout dispatcher helper at 0x63D2A758 selects between two IMX284 virtual methods based on its second argument:
- zero selects controller vtable +0x48 (target function 0x637AB588);
- nonzero selects controller vtable +0x44 (target function 0x637AD06C).

The function signature at 0x63D2A758 is checked byte-for-byte by the read-only validator.

The +0x44 method at 0x637AD06C advances mode state. The requested key is held at object +0x11C; the current mode is stored at +0x120 and the previous mode at +0x124. The setter's table lookup index is stored at +0x128, and the transition copies that profile byte to +0x129. The profile byte is therefore distinct from the requested key.

The controller constructor at 0x637ABBE4 initializes a provider subobject at controller +0x3C4, then stores its address in controller +0x284. It passes a count of 0x17 and the key table address 0x63E784E8 to the provider initializer. The provider has indexed accessors including vtable +0x14 (0x637AD4C8) and +0x18 (0x637AD4F0); the former returns a record from a base pointer at provider +0x10 with a 0x30-byte stride, while the latter returns a record from provider +0x14 with a 0x78-byte stride. Other accessors use additional bases at +0x18/+0x1C/+0x20 with their own record strides.

The functions at 0x637AC228 and 0x637AC314 consume the profile byte through this provider object. Separately, the +0x2C descriptor builder at 0x63D2B012 uses the same provider's +8 table pointer and +4 count to resolve a descriptor key to an index. These are distinct APIs: the +0x28 setter accepts one of the 23 listed keys as descriptor word 0; the +0x2C builder also rejects an unknown descriptor word 0 before returning its profile records. Their relationship to the underlying sensor register arrays is not yet fully resolved.

## 6. Native IMX284 register-profile arrays and packed pool

The target image contains two mode-pointer array structures:
- first array at VA 0x645BC738;
- second array at VA 0x645BC804.

The first four 32-bit values in the target are:

| Array | Entry 0 | Entry 1 | Entry 2 | Entry 3 |
|---|---:|---:|---:|---:|
| 0x645BC738 | 0x646187DE | 0x646187DE | 0x646186FA | 0x64618642 |
| 0x645BC804 | 0x6449ACE8 | 0x6461879A | 0x646188B2 | 0x6461879E |

The first array's values point into the native register-data region. The second array begins with 0x6449ACE8, so its entries must not be assumed to be a uniform list of pointers into the same pool without tracing its consumer and representation.

The related packed register-write pool is identified in the upstream ZV-E10 sensor analysis as (u16 register, u16 value) records spanning VA 0x6461861E through 0x64618916. The first 16 bytes in the target at 0x6461861E are:

1a 00 00 00 2e 00 0a 00 11 00 18 00 76 09 04 00

The mode-pointer array and pool anchors are now checked directly against the pinned ZV-E10 2.03 binary. Their use as IMX284 register resources is also described in the ZV-E10 sensor-pipeline research references listed below.

Additional Mode-1 evidence is available in the upstream ZV-E10 sensor-pipeline work: array 0x645BC738 is used for a frame-synchronous Mode-1 sequence; it references 0x646187DE twice and then 0x646186FA for the third 0x0832 stream-latch write. The separate Mode-1 live-view setup is documented as a 1996x1122 active crop with 2016-pixel stride. That describes the Mode-1 live-view path only. It does not resolve the selector-derived code 0xA6, which fails the observed 23-key descriptor lookup when supplied by the 0x638F65FE caller.

### What this does and does not prove

The mode arrays and packed register pool are real target resources. The profile-byte consumers show how the IMX284 controller routes a profile index through a provider object. The +0x28 path now has a mapped 23-key lookup, and the +0x2C descriptor path is shown to reject 0xA6 when passed by the observed caller. The chain from a valid accepted key, through the resulting profile byte/provider object, to a specific sensor-register array and physical readout geometry is still not mapped end-to-end.

No evidence connects selector-derived descriptor code 0xA6 to:
- 6000-pixel-wide or 6000x4000 sensor readout;
- a 16:9 full-width sensor scan;
- 1920x1080 at 59.94p;
- a 10-bit 4:2:2 output mode; or
- the YC/SSYC/IMOLA input configuration modified by Cine422.

The separate 60000/1001 timing observed in DFE/LiveView material must not be treated as proof of movie-recording sensor timing.

## 7. Relationship to the AVC encoder table

The independent HD encoder table contains row 10 for 1920x1080 59.94p. That confirms the presence of a native HD59.94 encoder parameter record. It does not tell us which IMX284 internal mode feeds the row, what sensor dimensions are read, or whether a full-sensor oversampled input is available at that frame rate.

Keep these two layers separate:

- IMX284 selector/controller: chooses a sensor-side internal mode and controller profile.
- AVC encoder row: describes output encoding parameters for a raster/frame-rate record.

A matching nominal frame rate at the encoder does not establish an upstream 6K sensor mode.

## 8. Current findings and next offline gates

Established:
- The exact target contains the IMX284 native mode controller and the capture-side selector.
- Selector value 2 produces descriptor code 0xA6 in the ordinary selector branch; this is not established as a valid IMX284 mode key.
- The ImageParamCapture sync-branch routine can write selector value 2.
- The sensor setter accepts internal IDs 1 through 0xDA and resolves them through a target-side lookup.
- The native HD encoder table separately contains a 1080p59.94 record.

Unresolved:
- The meaning of branch/state value 3 at context +0x314.
- Whether the ImageParamCapture branch value 3 and selector value 2 are reached in stock 1080p59.94 movie recording, and why the observed downstream +0x2C profile lookup rejects code 0xA6.
- The mapping from accepted IMX284 keys to provider profile records, sensor-register arrays and readout dimensions.
- Whether that selected sensor output feeds the YC/SSYC/IMOLA path used by Cine422.
- Whether the complete sensor-to-encoder path sustains 59.94 frames per second.

Next offline work:
1. Trace the producer and enum semantics of context +0x314.
2. Explain why the selector-derived code 0xA6 is supplied to the +0x2C descriptor API in the observed caller but rejected by the controller's 23-key table.
3. Decode the provider constructor arguments and connect accepted keys/profile indices to the IMX284 register arrays.
4. Resolve which accepted key and profile are used in each stock movie setting, especially HD59.94 and HD50.
5. Cross-reference the selected sensor profile with YC/SSYC serializer inputs and the IMOLA open-parameter producer.
6. Only after those links are proven, consider target-specific instruction replay of candidate Cine422 patches.

## References and scope

This trace is target-specific to the uploaded ZV-E10 2.03 av-cam.bin. The IMX284 sensor implementation references and sensor DMA notes in the upstream ZV-E10 reverse-engineering research are useful context, but values from other Sony camera models must not be transplanted.

This document is static research only. It does not claim that a Cine422 port is functional, and it is not an installation guide.


## References for IMX284 register resources

The following ZV-E10-specific reverse-engineering notes document the mode-pointer arrays, packed register pool, native readout dispatch, and Mode-1 trace. The target bytes and addresses were independently cross-checked against the pinned av-cam.bin for this audit:
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/docs/hardware/SENSOR_DMA.md
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/docs/hardware/SENSOR_PIPELINE.md
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/device/zve10_ram_boot/imx284_sensor.h
