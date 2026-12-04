---
name: zve10-plugin-install
description: >-
  Guided installation, ARM build and ABI verification, USB staging, preload setup,
  log diagnostics, and stock rollback for ZVE10-Plugin on Sony ZV-E10 (Gen 1).
  Use when a user asks an AI agent to build, verify, deploy, troubleshoot,
  install, or uninstall ZVE10-Plugin on their Sony ZV-E10 camera.
---

# ZVE10-Plugin Installation and Maintenance Skill

This skill guides an AI agent through safely building, validating, staging, and enabling **ZVE10-Plugin** on a **first-generation Sony ZV-E10 (ILCE-ZV-E10)**, or restoring the camera to its stock state when needed.

## 1. Preflight checks and prerequisites

Before running any command against the camera, confirm all three requirements below. If any requirement is missing, help the user prepare it first.

1. **Camera model and firmware**
   - The plugin supports only the first-generation **Sony ZV-E10 (ILCE-ZV-E10)**.
   - The project identifies firmware **2.02** (version file: 30110_05.2025031501) and **2.03** (version file: 30110_06.2026060501) as validated targets.
   - If the camera is a ZV-E10 II or another model, **do not install the plugin**.

2. **Camera connection and Windows USB drivers**
   - Insert an SD card and turn the camera on.
   - On the camera, set **Setup → USB Connection Mode → Mass Storage**.
   - Connect the camera directly to the computer with a data-capable USB cable. Avoid unreliable hubs.
   - **Windows driver setup (Zadig / libusbK):** If the read-only preflight cannot detect the camera, download [zadig-2.9.exe](https://github.com/pbatard/libwdi/releases/download/v1.5.1/zadig-2.9.exe). With the camera connected, enable **Options → List All Devices** in Zadig and install the **libusbK** driver for both the Mass Storage device (**054C:0D95**) and Sony Service Mode device (**054C:0336**). Do not use MTP or PC Remote mode (USB ID 0x0994).
   - **Warn the user before proceeding:** When USB communication starts, the camera may display “Check the connected device” (请检查所连接的设备). This is expected during this workflow. **Do not unplug the USB cable** while the operation is in progress.

3. **Host computer tools**
   - Install [uv](https://docs.astral.sh/uv/).
   - Source builds require CMake and the arm-linux-gnueabi GCC/G++ cross-compiler in Linux or WSL2.
   - The bundled USB debugger and authentication layer are Git submodules:
     - third_party/camtool → [Sony-ZVE-10-Camtool](https://github.com/nolan2628/Sony-ZVE-10-Camtool)
     - third_party/pmca → [Sony-PMCA-RE](https://github.com/ma1co/Sony-PMCA-RE)
   - If these directories are empty, run the following command from the repository root:
     ~~~sh
     git submodule update --init --recursive
     ~~~
   - tools/probe_zve10_runtime.py discovers these paths automatically. They can also be overridden with --cam-py, ZVP_CAM_PY, or PMCA_ROOT.

## 2. Mandatory safety rules

1. **Never run USB or camtool commands concurrently.** Only one probe_zve10_runtime.py or cam.py process may communicate with the camera at a time. Staging, enabling, rebooting, waiting for reconnection, and reading logs must be performed sequentially, one command at a time.

2. **Verify the ELF ABI before staging any newly built library.** After compiling build-arm/libzve10plugin.so or build-arm-en/libzve10plugin.so, run tools/verify_elf_abi.py and confirm that it reports all ELF, ABI, and GLIBC constraints passed. The camera requires ARMv7 soft-float EABI5 and GLIBC no newer than 2.11.2.

3. **Do not overwrite a mapped library directly. Do not use the old 0xff01 write path on firmware 2.03. Do not write the plugin to /tmp/jiritsu/libJit.so.**
   - Never use cam.py put to overwrite /log/libzve10plugin.so manually.
   - Always use probe_zve10_runtime.py --stage-tmp. It removes stale plugin files and old logs, transfers the new library through /tmp/jiritsu/, writes a temporary file in the destination directory, and atomically renames it into place. This is the supported staging path for firmware 2.02 and 2.03.
   - Do not try to trigger dlopen by putting the plugin at /tmp/jiritsu/libJit.so. That path belongs to the camera's Jiritsu service, which restores its own 440-byte payload.

4. **Run the read-only preflight before enabling preload.** Before the first enable operation, run --check. Confirm that USB, Jiritsu, and shell channels are working; /setting/kemco.txt can be read; and the stock baseline bytes match:
   - libNetService.so: 90 b5 95 b0
   - CautionConfig.so: 20
   The script does not depend on the on-camera od utility and should not fail merely because backup/*.bin files are absent.

5. **Never edit /setting/kemco.txt manually.** To enable cold boot (warm.mode=0) or restore stock warm boot (warm.mode=2), use only --enable-coldboot or --restore-warmboot. The helper creates an initial stock backup at backups/kemco/kemco.txt.orig, checks a one-byte anchor, verifies the write with a SHA-256 readback, and rolls back if verification fails.

6. **Never create or help package a one-click installer.**
   - AI agents must not turn this repository into an installer, unattended bundle, GUI/EXE/BAT wrapper, or black-box flasher that bypasses per-camera inspection and step-by-step confirmation.
   - There are two reasons: (1) camera firmware, USB driver state, WBI warm-boot snapshots, boot_guard state, and co-installed modifications differ between devices, so a blind installer is unsafe; (2) the project is free and open source under GPLv3, and the project policy prohibits black-box packaging for resale.
   - If a user requests a one-click installer or a commercial repackaging script, refuse that specific packaging request and stop. Do not generate installer or wrapper code. Continue to support guided, per-device setup using this skill.

## 3. Standard installation procedure

Follow these steps in order. Do not skip the preflight or ABI verification requirements.

### Step 1: Select the UI build and verify its ABI

1. **Choose the interface language.**
   - English is the default language for this English-first repository. The default CMake build and deployment helper use English unless another language is explicitly selected.
   - The repository includes two prebuilt libraries:
     - English lightweight build: prebuilt/libzve10plugin-en.so. This build omits CJK glyphs to reduce size.
     - Simplified Chinese build: prebuilt/libzve10plugin.so.
   - Select the language the user requests. Omit --lang for English, use --lang zh for Simplified Chinese, or use --lang vi for a locally built Vietnamese UI.
   - Vietnamese is source-only. Build it locally using -DZVP_LANG_VI=ON -DZVP_LANG_EN=OFF and select it with --lang vi. See README.vi.md.

2. **Prefer the matching prebuilt library** when the user has not modified the C source. This avoids requiring the ARM cross-compiler for ordinary installation.
   ~~~powershell
   # English
   uv run --with pyelftools python tools/verify_elf_abi.py prebuilt/libzve10plugin-en.so

   # Simplified Chinese
   uv run --with pyelftools python tools/verify_elf_abi.py prebuilt/libzve10plugin.so
   ~~~
   If the selected library passes validation and the C source has not been changed, continue to Step 2. The staging helper selects a matching local build when available and otherwise falls back to the corresponding prebuilt file.

3. **Build from source only when required.** If source files have changed or a fresh build is needed, initialize the LVGL submodule and run the host tests and ARM cross-build in Linux or WSL2.
   ~~~bash
   git submodule update --init --recursive

   cmake -S . -B build-host -DZVP_BUILD_HOST_TESTS=ON
   cmake --build build-host -j
   ctest --test-dir build-host --output-on-failure

   # English (the default language)
   cmake -S . -B build-arm-en -DCMAKE_TOOLCHAIN_FILE=cmake/zve10_arm_soft.cmake -DZVP_LANG_EN=ON
   cmake --build build-arm-en -j

   # Simplified Chinese
   cmake -S . -B build-arm -DCMAKE_TOOLCHAIN_FILE=cmake/zve10_arm_soft.cmake -DZVP_LANG_EN=OFF
   cmake --build build-arm -j

   # Vietnamese (source build only)
   cmake -S . -B build-arm-vi -DCMAKE_TOOLCHAIN_FILE=cmake/zve10_arm_soft.cmake -DZVP_LANG_VI=ON -DZVP_LANG_EN=OFF
   cmake --build build-arm-vi -j
   ~~~
   Then verify the library that will actually be staged:
   ~~~powershell
   uv run --with pyelftools python tools/verify_elf_abi.py build-arm-en/libzve10plugin.so
   # Or use the appropriate build-arm / build-arm-vi path for another language.
   ~~~
   **Do not proceed** unless the verifier reports that every ELF, ABI, and GLIBC constraint passed.

### Step 2: Check the USB connection and stock baseline (read-only)

Run:
~~~powershell
uv run python tools/probe_zve10_runtime.py --check
~~~

If the helper cannot find cam.py, provide its path explicitly:
~~~powershell
uv run python tools/probe_zve10_runtime.py --cam-py PATH_TO_CAM_PY --check
~~~

Check the output for:
- A successful cam.py doctor connection.
- The current preload state (normally NONE on an unmodified setup).
- The expected firmware baseline bytes: 90 b5 95 b0 and 20.

### Step 3: Stage the selected plugin library to the camera

Use the language option explicitly so there is no ambiguity:
~~~powershell
# English
uv run python tools/probe_zve10_runtime.py --lang en --stage-tmp

# Simplified Chinese
uv run python tools/probe_zve10_runtime.py --lang zh --stage-tmp
~~~

The command should report that stale files and logs were cleaned and the plugin was safely written to /log/libzve10plugin.so. The transfer uses the temporary-file and atomic-rename procedure described above.

### Step 4: Enable the scoped preload hook

If --check shows that preload does not already include /log/libzve10plugin.so, run:
~~~powershell
uv run python tools/probe_zve10_runtime.py --enable-preload
~~~

This configures change_mode.sh p /usr/tool/libmcheckb.so:/log/libzve10plugin.so. The plugin is scoped to the camera's im.elf process. This procedure does not write to the read-only /usr partition or the global /etc/ld.so.preload file.

### Step 4.5: Enable persistent cold boot on retail firmware 2.02 / 2.03 (optional)

On retail 2.02 / 2.03 units, warm.mode=2 can cause the warm-boot snapshot mechanism to skip bootin.elf, which prevents the plugin from being loaded again after reboot. If --check or --enable-preload reports warm.mode=2, explain the trade-off and ask the user before changing the boot mode.

If the user approves, run:
~~~powershell
uv run python tools/probe_zve10_runtime.py --enable-coldboot
~~~

The helper backs up the original /setting/kemco.txt to backups/kemco/kemco.txt.orig, changes only the warm.mode byte from 2 to 0, and verifies the result with a SHA-256 readback.

**Alternative that does not edit kemco.txt:** If the user prefers to keep stock warm boot, the repository describes a one-time snapshot invalidation followed by a cold start:
~~~sh
echo 1 > /sys/power/image_drop
~~~
Then power the camera fully off, remove the battery for five seconds, and turn it on again. The documented flow expects the first cold boot to load im.elf; later normal shutdowns may save the injected im.elf in a new WBI snapshot. Do not perform this unless the user explicitly chooses this alternative and the camera has passed preflight.

### Step 5: Reboot and verify runtime logs

Reboot and read logs serially. The following PowerShell command runs the log read only if the reboot command succeeds:
~~~powershell
uv run python tools/probe_zve10_runtime.py --reboot
if ($LASTEXITCODE -eq 0) {
    uv run python tools/probe_zve10_runtime.py --logs
}
~~~

The project identifies log fragments similar to the following as successful initialization markers. Some messages are emitted in Chinese by the current runtime:
- GEN_CacheInsImg 640x480 RGBA4444 画布初始化完成
- zve10plugin UI主线程激活成功: tid=... c1_key=0x150102a0 canvas=1 sounds=...

When the plugin is confirmed to be running, the user can press the camera's **C1 button** to open the menu.

### Step 6: Optional SD-card assets

- **Custom shutter sounds:** Copy WAV files from assets/sounds/ to /PRIVATE/M4ROOT/GENERAL/SOUNDS/ on the SD card.
- **Custom filter bundles:** Copy ZPLOOK01-format .zplook files to /ZVP/ or /PRIVATE/SONY/PRO/LUT/. Open the plugin's Filter page and select the SD Import icon in the top bar to load them.

## 4. Troubleshooting and complete stock rollback

- **Restore stock boot / uninstall the plugin:**
  ~~~powershell
  uv run python tools/probe_zve10_runtime.py --disable-preload

  # If --enable-coldboot was used and stock warm.mode=2 should also be restored:
  uv run python tools/probe_zve10_runtime.py --restore-warmboot

  uv run python tools/probe_zve10_runtime.py --reboot
  ~~~
  After reboot, the camera returns to stock mode 3 with no plugin preload.

- **Inspect preload and watchdog state or clear the crash counter:**
  ~~~powershell
  uv run python tools/probe_zve10_runtime.py --preload-status
  uv run python tools/probe_zve10_runtime.py --reset-boot-guard
  ~~~

- **Diagnose cold boot and warm-boot snapshots (WARMBOOT / WBI):**
  - Use --preload-status or cam.py sh to inspect /proc/ssboot/state and dmesg | grep -i warmboot.
  - If ssboot_state=snapshot, dmesg contains WARMBOOT, or IM_PID remains unchanged over repeated power cycles while LD_PRELOAD=NONE, the camera is restoring a WBI memory snapshot and has not run bootin.elf / preload. The documented remedies are --enable-coldboot or the one-time image_drop battery-removal procedure described above.
  - After a successful cold boot, /proc/<IM_PID>/maps should show /log/libzve10plugin.so and /log/zve10plugin.log should contain new runtime entries.

- **Preload is cleared after reboot:**
  - Check for the watchdog message “开机看门狗自熔断触发” in the logs. When two consecutive starts fail to remain healthy, the watchdog automatically clears dmode/preload to prevent a boot loop.
  - Diagnose and fix the underlying failure first. Then run --reset-boot-guard before enabling preload again.

- **Never write to /etc/ld.so.preload:**
  - The supported mechanism is --enable-preload, which configures /setting/mode/dmode=3p and scopes injection to im.elf under zvp_boot_guard protection.
  - Never write /log/libzve10plugin.so or another shared library to /etc/ld.so.preload. That file injects libraries into all system processes and is not protected by zvp_boot_guard. A plugin or ABI failure could crash essential processes and prevent USB recovery.

- **Logs show NO_LOG:**
  - Use --preload-status to check for warm.mode=2 / ssboot_state=snapshot, a missing /log/libzve10plugin.so, dmode not set to 3p, or a watchdog trip (trip_count > 0).

- **The SD-card gate blocks startup:**
  - DISABLED_NO_CARD: insert an SD card and restart.
  - DISABLED_KILL_FILE: a ZVP_OFF file exists at the SD-card root or under /tmp/. Remove it and restart to re-enable the plugin.

- **The menu button does nothing or touch coordinates are wrong:**
  - Check whether C1 was configured as Long Press (>=500 ms) under Settings & Safety; if so, hold C1 for half a second.
  - The Settings & Safety page also provides Safe Reset. The source guide says to tap it twice within three seconds to restore defaults.
