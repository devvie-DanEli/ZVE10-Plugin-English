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

The setter's existence and its lookup behavior are established. The actual mapping from each internal ID to a sensor register profile and physical readout geometry is not yet established.

## 3. Capture-side selector: context+0x790

The helper at 0x6390B4F8 calculates an internal IMX284 mode ID from a capture-context object. It reads selector field context +0x790 and, depending on that value, combines other context fields such as +0x504, +0x85C, +0x208, +0x48, +0x4C, and +0x78C.

The following mappings were observed in the target disassembly:

| Capture selector at +0x790 | Result |
|---:|---:|
| 1 | Base internal mode ID 0x52 |
| 2 | Base internal mode ID 0xA6 |
| 3 | Conditional branches produce IDs including 0xA0, 0x8C, 0x90, 0xB1, and 0x6F |
| Other branches | Include an ID 0xC0 selection |

These values are internal sensor-mode identifiers. They are not documented frame sizes, crop dimensions, frame rates, or encoder modes. In particular, the observed selector-2 -> ID-0xA6 mapping does not yet establish a 6K sensor readout or an HD59.94 recording mode.

## 4. ImageParamCapture sync-branch producer

The routine at 0x638DA894 is identified as an ImageParamCapture sync-branch path from its diagnostic strings and code behavior. It reads a branch/state value from context +0x314.

One branch, where the value is 3, selects constant 2 and stores it at context +0x790. The store is at 0x638DA9EE. In the same routine, a field from context +0x1B0 is copied to +0x504 and the derived +0x788 field is updated.

This proves one producer of selector value 2. It does not establish what Sony ImageRecordSetting value 3 means, whether that branch is used for a specific movie-recording setting, or whether it is the path used for stock HD60 recording. The producer(s) of +0x314 and the full recording-setting call chain remain to be identified.

## 5. Readout dispatcher and profile-byte consumers

The target's readout dispatcher helper at 0x63D2A758 selects between two IMX284 virtual methods based on its second argument:
- zero selects controller vtable +0x48 (target function 0x637AB588);
- nonzero selects controller vtable +0x44 (target function 0x637AD06C).

The function signature at 0x63D2A758 is checked byte-for-byte by the read-only validator.

The +0x44 method at 0x637AD06C advances mode state. The requested internal mode is held at object +0x11C; the current mode is stored at +0x120 and the previous mode at +0x124. The method also copies the profile byte from object +0x128 to +0x129 as part of the transition. That profile byte is therefore a distinct state value from the requested mode ID.

Two further consumers at 0x637AC228 and 0x637AC314 use this profile byte in a follow-on profile-object lookup. They load the object pointer at controller +0x284, call its vtable method +0x14 with the profile byte from controller +0x128, and then use the returned profile object. Their entry signatures are checked by the validator. This establishes a profile-provider object in the path, but does not yet establish which profile byte corresponds to each internal mode ID or which concrete register-array entry is ultimately selected.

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

Additional Mode-1 evidence is available in the upstream ZV-E10 sensor-pipeline work: array 0x645BC738 is used for a frame-synchronous Mode-1 sequence; it references 0x646187DE twice and then 0x646186FA for the third 0x0832 stream-latch write. The separate Mode-1 live-view setup is documented as a 1996x1122 active crop with 2016-pixel stride. That describes the Mode-1 live-view path only; it is not evidence that selector 2 / internal ID 0xA6 uses that same profile or geometry.

### What this does and does not prove

The mode arrays and packed register pool are real target resources. The profile-byte consumers show how the IMX284 controller routes a profile index through a provider object. However, the chain from requested internal mode ID (including 0xA6), through the profile byte at +0x128 and the provider object's +0x14 method, to a specific array entry is not yet mapped end-to-end.

No evidence currently connects internal ID 0xA6 to:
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
- Selector value 2 generates internal mode ID 0xA6.
- The ImageParamCapture sync-branch routine can write selector value 2.
- The sensor setter accepts internal IDs 1 through 0xDA and resolves them through a target-side lookup.
- The native HD encoder table separately contains a 1080p59.94 record.

Unresolved:
- The meaning of branch/state value 3 at context +0x314.
- Whether selector 2 / ID 0xA6 is selected by stock 1080p59.94 movie recording.
- The ID-to-register-profile mapping and the actual readout dimensions for ID 0xA6.
- Whether that selected sensor output feeds the YC/SSYC/IMOLA path used by Cine422.
- Whether the complete sensor-to-encoder path sustains 59.94 frames per second.

Next offline work:
1. Trace the producer and enum semantics of context +0x314.
2. Decode the mode-ID lookup table and associate IDs with their IMX284 sensor register profiles.
3. Resolve which ID is active in each stock movie recording setting, especially HD59.94 and HD50.
4. Cross-reference the selected sensor profile with YC/SSYC serializer inputs and the IMOLA open-parameter producer.
5. Only after those links are proven, consider target-specific instruction replay of candidate Cine422 patches.

## References and scope

This trace is target-specific to the uploaded ZV-E10 2.03 av-cam.bin. The IMX284 sensor implementation references and sensor DMA notes in the upstream ZV-E10 reverse-engineering research are useful context, but values from other Sony camera models must not be transplanted.

This document is static research only. It does not claim that a Cine422 port is functional, and it is not an installation guide.


## References for IMX284 register resources

The following ZV-E10-specific reverse-engineering notes document the mode-pointer arrays, packed register pool, native readout dispatch, and Mode-1 trace. The target bytes and addresses were independently cross-checked against the pinned av-cam.bin for this audit:
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/docs/hardware/SENSOR_DMA.md
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/docs/hardware/SENSOR_PIPELINE.md
- https://github.com/qn06142/zv-e10-re/blob/dd362bbd514527d1148d330ee7ee811d00dfc469/research/device/zve10_ram_boot/imx284_sensor.h
