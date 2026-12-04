#!/usr/bin/env python3
"""
ZV-E10 runtime status, guided installation, and troubleshooting tool (firmware 2.02 / 2.03):
1. --check             Check USB / Jiritsu channels, warm.mode, process mappings, and firmware signature bytes (does not require od or a full local partition backup)
2. --preload-status    Show dmode, preload, kemco warm.mode, /log/libzve10plugin.so, and boot_guard status
3. --stage-tmp         Clean stale plugin files and logs, then stage libzve10plugin.so through Jiritsu and verify its ABI
4. --clean             Clean stale plugin files, transfer leftovers, and plugin logs on the camera
5. --enable-preload    Configure /setting/mode/dmode=3p and point preload to /log/libzve10plugin.so
6. --enable-coldboot   Back up /setting/kemco.txt, safely set warm.mode to 0 for persistent cold-boot loading, and verify by reading the file back
7. --restore-warmboot  Restore stock warm.mode=2 in /setting/kemco.txt and verify by reading the file back
8. --disable-preload   Restore stock /setting/mode=3 and clear preload
9. --reset-boot-guard  Clear the /tmp/zvp_boot_guard watchdog counter
10. --reboot           Reboot the camera (serialized command; do not run concurrently)
11. --logs             Retrieve diagnostic log /log/zve10plugin.log
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import os
import posixpath
import re
import shlex
import struct
import subprocess
import sys
import tempfile

TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.abspath(os.path.join(TOOLS_DIR, ".."))
BUILD_SO = os.path.join(REPO_ROOT, "build-arm", "libzve10plugin.so")
PREBUILT_SO = os.path.join(REPO_ROOT, "prebuilt", "libzve10plugin.so")
BUILD_SO_EN = os.path.join(REPO_ROOT, "build-arm-en", "libzve10plugin.so")
PREBUILT_SO_EN = os.path.join(REPO_ROOT, "prebuilt", "libzve10plugin-en.so")
def _cmake_option_enabled(build_dir: str, option_name: str) -> bool:
    """Return True only when the build directory explicitly enables an option."""
    cache_path = os.path.join(build_dir, "CMakeCache.txt")
    try:
        with open(cache_path, "r", encoding="utf-8", errors="replace") as cache:
            expected = f"{option_name}:BOOL=ON"
            return any(line.strip() == expected for line in cache)
    except OSError:
        return False


def resolve_default_so(lang: str = "en") -> str:
    if lang == "vi":
        return os.path.join(REPO_ROOT, "build-arm-vi", "libzve10plugin.so")
    if lang == "en":
        if os.path.isfile(BUILD_SO_EN):
            return BUILD_SO_EN
        # Since English is now the CMake default, use build-arm only when its
        # cache confirms it was configured with English enabled. This avoids
        # accidentally staging an older Chinese build from a reused directory.
        if os.path.isfile(BUILD_SO) and _cmake_option_enabled(os.path.join(REPO_ROOT, "build-arm"), "ZVP_LANG_EN"):
            return BUILD_SO
        return PREBUILT_SO_EN
    return BUILD_SO if os.path.isfile(BUILD_SO) else PREBUILT_SO
BACKUP_KEMCO_DIR = os.path.join(REPO_ROOT, "backups", "kemco")

REMOTE_TMP_SO = "/log/libzve10plugin.so"
REMOTE_PRELOAD_VAL = "/usr/tool/libmcheckb.so:/log/libzve10plugin.so"
REMOTE_KEMCO_PATH = "/setting/kemco.txt"
REMOTE_BOOT_GUARD = "/tmp/zvp_boot_guard"
REMOTE_LOG_PATH = "/log/zve10plugin.log"

# All plugin log paths on the camera (current /log and legacy /tmp locations)
REMOTE_LOG_PATHS = (
    REMOTE_LOG_PATH,
    "/log/zvp_mtf.log",
    "/log/zvp_w0.log",
    "/tmp/zve10plugin.log",
    "/tmp/zvp_mtf.log",
    "/tmp/zvp_w0.log",
)

# Legacy plugin binary locations
REMOTE_LEGACY_SO_PATHS = (
    "/tmp/libzve10plugin.so",
    "/tmp/zve10plugin.so",
    "/log/zve10plugin.so",
)

# Legacy transfer locations and incomplete atomic-write leftovers
REMOTE_STALE_GLOBS = (
    "/tmp/jiritsu/_zvp_stage_*",
    "/tmp/jiritsu/_zvp_pull_*",
    "/log/.*.zvp_tmp_*",
    "/tmp/.*.zvp_tmp_*",
    "/log/*.zvp_tmp_*",
    "/tmp/*.zvp_tmp_*",
)

NETSVC_SO_PATH = "/usr/lib/libNetService.so"
NETSVC_EXPECT_OFFSET = 416440
NETSVC_EXPECT_BYTES = b"\x90\xb5\x95\xb0"

CAUTION_SO_PATH = "/usr/lib/CautionConfig.so"
CAUTION_EXPECT_OFFSET = 14121188
CAUTION_EXPECT_BYTES = b"\x20"

ZVP_BOOT_GUARD_MAGIC = 0x5A564247  # 'ZVBG'

_ACTIVE_CAM_PY: str | None = None


def resolve_cam_py(explicit_path: str | None = None) -> str:
    candidates: list[str] = []
    if explicit_path:
        candidates.append(explicit_path)
    env_cam = os.environ.get("ZVP_CAM_PY")
    if env_cam:
        candidates.append(env_cam)
    candidates.extend([
        os.path.join(REPO_ROOT, "third_party", "camtool", "cam.py"),
        os.path.join(TOOLS_DIR, "camtool", "cam.py"),
        os.path.join(REPO_ROOT, "camtool", "camtool", "cam.py"),
        os.path.join(REPO_ROOT, "..", "camtool", "camtool", "cam.py"),
        os.path.join(REPO_ROOT, "..", "zve10", "camtool", "camtool", "cam.py"),
        os.path.join(REPO_ROOT, "..", "..", "camtool", "camtool", "cam.py"),
    ])
    for cand in candidates:
        p = os.path.abspath(cand)
        if os.path.isfile(p):
            return p
    return os.path.abspath(candidates[0])


def resolve_pmca_root(cam_py: str | None = None) -> str | None:
    candidates: list[str] = []
    env_pmca = os.environ.get("PMCA_ROOT")
    if env_pmca:
        candidates.append(env_pmca)
    resolved_cam = cam_py or resolve_cam_py(_ACTIVE_CAM_PY)
    candidates.extend([
        os.path.join(REPO_ROOT, "third_party", "pmca"),
        os.path.join(REPO_ROOT, "..", "Sony-PMCA-RE"),
        os.path.join(os.path.dirname(resolved_cam), "vendor"),
    ])
    for cand in candidates:
        p = os.path.abspath(cand)
        if os.path.isdir(os.path.join(p, "pmca")):
            return p
    return None


def run_cam(args: list[str], timeout: float = 60.0) -> subprocess.CompletedProcess:
    cam_py = resolve_cam_py(_ACTIVE_CAM_PY)
    if not os.path.isfile(cam_py):
        raise FileNotFoundError(
            f"Cannot find camtool cam.py ({cam_py}). Initialize submodules with 'git submodule update --init --recursive' or specify --cam-py."
        )
    env = os.environ.copy()
    env["MSYS_NO_PATHCONV"] = "1"
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("PYTHONUTF8", "1")
    pmca_root = resolve_pmca_root(cam_py)
    if pmca_root and not env.get("PMCA_ROOT"):
        env["PMCA_ROOT"] = pmca_root
    cmd = [
        "uv", "run",
        "--with", "pyusb",
        "--with", "libusb-package",
        "--with", "pycryptodomex",
        "python", cam_py, *args,
    ]
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        env=env,
    )


def print_usb_diagnostics(output_text: str) -> None:
    low = output_text.lower()
    print("\n[USB / Driver Troubleshooting]")
    if "0x0994" in low or "0994" in low or "mtp" in low or "pc" in low:
        print("  - The camera may be in MTP / PC Remote mode (0x0994), not Mass Storage. On the camera, open MENU -> Network/Setup -> USB Connection and select [Mass Storage].")
    print("  - Make sure the ZV-E10 is on and USB mode is [Mass Storage]. If the screen displays 'Check the connected device', do not unplug the cable.")
    print("  - On Windows, confirm that Zadig has installed the libusbK driver for both USB PIDs below (enable Options -> List All Devices to show them):")
    print("      1) Sony MSC Mass Storage mode: VID 054C / PID 0D95")
    print("      2) Sony Service Mode (Senser): VID 054C / PID 0336  <-- The camera may switch to this PID in Service Mode. Without libusbK, detection may fail or time out.")
    print("  - If concurrent USB commands previously left the channel unresponsive, power the camera off, remove and reinsert the battery, then retry.")


def parse_kemco_warm_mode(data: bytes) -> tuple[str, int]:
    """Match the b'warm.mode=' anchor exactly and return (current value string, starting byte offset)."""
    marker = b"warm.mode="
    hits: list[int] = []
    start = 0
    while True:
        idx = data.find(marker, start)
        if idx == -1:
            break
        hits.append(idx)
        start = idx + 1
    if len(hits) != 1:
        raise ValueError(f"Expected exactly one warm.mode= entry in kemco.txt, found {len(hits)}.")

    val_offset = hits[0] + len(marker)
    end = val_offset
    while end < len(data) and data[end : end + 1] not in (b"\r", b"\n", b"\x00"):
        end += 1
    val_raw = data[val_offset:end]
    try:
        val_str = val_raw.decode("ascii").strip()
    except UnicodeDecodeError as exc:
        raise ValueError("warm.mode contains non-ASCII bytes") from exc
    if len(val_str) != 1 or val_raw != val_str.encode("ascii"):
        raise ValueError(f"Invalid warm.mode format (expected a single character, 0 or 2); found {val_raw!r}.")
    return val_str, val_offset


def patch_kemco_warm_mode(data: bytes, target_mode: str) -> bytes:
    """Safely switch kemco.txt warm.mode between '0' and '2' while preserving the file length and every other byte."""
    if target_mode not in ("0", "2"):
        raise ValueError(f"Unsupported target warm.mode={target_mode!r}; only '0' and '2' are allowed.")
    cur_mode, val_offset = parse_kemco_warm_mode(data)
    if cur_mode not in ("0", "2"):
        raise ValueError(f"Current warm.mode={cur_mode!r} is not a supported stock value ('0'/'2'); the change was aborted for safety.")
    if cur_mode == target_mode:
        return data

    out = bytearray(data)
    out[val_offset] = ord(target_mode)
    patched = bytes(out)

    if len(patched) != len(data):
        raise AssertionError("File length changed after modification")
    diff_count = sum(1 for a, b in zip(data, patched) if a != b)
    if diff_count != 1:
        raise AssertionError(f"Expected exactly one changed byte, found {diff_count}.")
    verify_mode, _ = parse_kemco_warm_mode(patched)
    if verify_mode != target_mode:
        raise AssertionError("Secondary parse validation failed")
    return patched


def parse_firmware_probe_slices(raw_bytes: bytes) -> dict[str, object]:
    """Parse the five-byte firmware signature slice: four bytes from libNetService.so plus one byte from CautionConfig.so."""
    expected_len = len(NETSVC_EXPECT_BYTES) + len(CAUTION_EXPECT_BYTES)
    if len(raw_bytes) != expected_len:
        raise ValueError(f"Invalid firmware signature length: expected {expected_len} bytes, got {len(raw_bytes)}.")
    net_bytes = raw_bytes[:4]
    caution_bytes = raw_bytes[4:5]
    return {
        "net_hex": " ".join(f"{b:02x}" for b in net_bytes),
        "net_ok": net_bytes == NETSVC_EXPECT_BYTES,
        "caution_hex": " ".join(f"{b:02x}" for b in caution_bytes),
        "caution_ok": caution_bytes == CAUTION_EXPECT_BYTES,
    }


def extract_cmdline_warm_mode(cmdline_text: str) -> str | None:
    m = re.search(r"\bwarm\.mode=([^\s]+)", cmdline_text)
    return m.group(1) if m else None


def parse_boot_guard_bytes(raw: bytes) -> dict[str, int] | None:
    if len(raw) < 16:
        return None
    magic, version, fail_count, trip_count = struct.unpack("<IIII", raw[:16])
    return {
        "magic": magic,
        "version": version,
        "fail_count": fail_count,
        "trip_count": trip_count,
        "magic_ok": int(magic == ZVP_BOOT_GUARD_MAGIC),
    }


def stage_push_file(local_path: str, remote_path: str, file_mode: str = "0644") -> None:
    """
    Atomic file staging compatible with firmware 2.02 / 2.03:
    Firmware 2.03 disables 0xff01 FileControl; cam.py uses the Jiritsu SET_FILE route only for /tmp/jiritsu/.
    Therefore, upload to a temporary path under /tmp/jiritsu/ first, then copy it to a same-directory temporary file and atomically move it into place on the camera.
    """
    if not os.path.isfile(local_path):
        raise FileNotFoundError(f"Local file does not exist: {local_path}")

    if remote_path.startswith("/tmp/jiritsu/"):
        res = run_cam(["put", local_path, remote_path], timeout=120.0)
        if res.returncode != 0:
            raise RuntimeError(f"cam.py put failed: {res.stdout}\n{res.stderr}".strip())
        return

    base = posixpath.basename(remote_path)
    parent = posixpath.dirname(remote_path) or "/"
    stage_remote = f"/tmp/jiritsu/_zvp_stage_{os.getpid()}_{base}"
    tmp_target = posixpath.join(parent, f".{base}.zvp_tmp_{os.getpid()}")

    res_put = run_cam(["put", local_path, stage_remote], timeout=120.0)
    if res_put.returncode != 0:
        # After --reboot, /tmp/jiritsu may not yet be mounted when put is first called (resp=130). Trigger the mount through sh, then retry once.
        run_cam(["sh", "true"], timeout=20.0)
        res_put = run_cam(["put", local_path, stage_remote], timeout=120.0)
    if res_put.returncode != 0:
        raise RuntimeError(
            f"Jiritsu upload to {stage_remote} failed:\n{res_put.stdout}\n{res_put.stderr}".strip()
        )

    expected_size = os.path.getsize(local_path)
    q_stage = shlex.quote(stage_remote)
    q_tmp = shlex.quote(tmp_target)
    q_parent = shlex.quote(parent)
    q_dst = shlex.quote(remote_path)
    install_cmd = (
        f"mkdir -p {q_parent} && "
        f"(cp {q_stage} {q_tmp} || (rm -f {q_tmp} {q_dst} && cp {q_stage} {q_tmp})) && "
        f"chmod {file_mode} {q_tmp} && "
        f"mv {q_tmp} {q_dst} && "
        f"sync && "
        f"rm -f {q_stage} && "
        f"ls -l {q_dst}"
    )
    res_mv = run_cam(["sh", install_cmd], timeout=60.0)
    if res_mv.returncode != 0:
        run_cam(["sh", f"rm -f {q_stage} {q_tmp}"], timeout=20.0)
        raise RuntimeError(
            f"Atomic placement on the camera failed for {remote_path}:\n{res_mv.stdout}\n{res_mv.stderr}".strip()
        )

    lines = [ln.strip() for ln in res_mv.stdout.splitlines() if ln.strip() and not ln.strip().startswith("[exit=")]
    for ln in reversed(lines):
        parts = ln.split()
        if len(parts) >= 5 and parts[4].isdigit():
            actual_size = int(parts[4])
            if actual_size != expected_size:
                raise RuntimeError(f"File size mismatch after placement: local={expected_size}, camera={actual_size}")
            break


def stage_pull_bytes(remote_path: str) -> bytes:
    """Download remote file bytes through /tmp/jiritsu/ to avoid 0xff01 FileControl read failures on firmware 2.03."""
    stage_remote = f"/tmp/jiritsu/_zvp_pull_{os.getpid()}_{posixpath.basename(remote_path)}"
    q_remote = shlex.quote(remote_path)
    q_stage = shlex.quote(stage_remote)

    res_cp = run_cam(["sh", f"test -f {q_remote} && cp {q_remote} {q_stage}"], timeout=40.0)
    if res_cp.returncode != 0:
        raise RuntimeError(f"Remote copy to {remote_path} failed:\n{res_cp.stdout}\n{res_cp.stderr}".strip())

    fd, local_tmp = tempfile.mkstemp(prefix="zvp_pull_", suffix=".bin")
    os.close(fd)
    try:
        res_get = run_cam(["get", stage_remote, local_tmp], timeout=60.0)
        if res_get.returncode != 0:
            raise RuntimeError(f"Download from {stage_remote} failed:\n{res_get.stdout}\n{res_get.stderr}".strip())
        with open(local_tmp, "rb") as f:
            return f.read()
    finally:
        run_cam(["sh", f"rm -f {q_stage}"], timeout=20.0)
        try:
            os.remove(local_tmp)
        except OSError:
            pass


def probe_firmware_target_bytes() -> dict[str, object]:
    """Read the key signature bytes from libNetService.so and CautionConfig.so without depending on od."""
    stage_remote = f"/tmp/jiritsu/_zvp_slices_{os.getpid()}.bin"
    q_stage = shlex.quote(stage_remote)
    slice_cmd = (
        f"(dd if={NETSVC_SO_PATH} bs=1 skip={NETSVC_EXPECT_OFFSET} count={len(NETSVC_EXPECT_BYTES)} 2>/dev/null; "
        f"dd if={CAUTION_SO_PATH} bs=1 skip={CAUTION_EXPECT_OFFSET} count={len(CAUTION_EXPECT_BYTES)} 2>/dev/null) "
        f"> {q_stage}"
    )
    res_dd = run_cam(["sh", slice_cmd], timeout=40.0)
    if res_dd.returncode != 0:
        raise RuntimeError(f"Failed to capture the firmware signature slice:\n{res_dd.stdout}\n{res_dd.stderr}".strip())

    fd, local_tmp = tempfile.mkstemp(prefix="zvp_slices_", suffix=".bin")
    os.close(fd)
    try:
        res_get = run_cam(["get", stage_remote, local_tmp], timeout=40.0)
        if res_get.returncode != 0:
            raise RuntimeError(f"Failed to read the firmware signature slice:\n{res_get.stdout}\n{res_get.stderr}".strip())
        with open(local_tmp, "rb") as f:
            raw = f.read()
        return parse_firmware_probe_slices(raw)
    finally:
        run_cam(["sh", f"rm -f {q_stage}"], timeout=20.0)
        try:
            os.remove(local_tmp)
        except OSError:
            pass


def save_kemco_backup(raw_bytes: bytes) -> tuple[str, str]:
    """Write a protected local backup of the stock baseline (kemco.txt.orig) and a timestamped backup for this operation."""
    os.makedirs(BACKUP_KEMCO_DIR, exist_ok=True)
    orig_path = os.path.join(BACKUP_KEMCO_DIR, "kemco.txt.orig")
    if not os.path.exists(orig_path):
        with open(orig_path, "wb") as f:
            f.write(raw_bytes)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    snap_path = os.path.join(BACKUP_KEMCO_DIR, f"kemco.txt.{ts}.bak")
    with open(snap_path, "wb") as f:
        f.write(raw_bytes)
    return orig_path, snap_path


def run_verify_abi(so_path: str) -> int:
    verify_script = os.path.join(TOOLS_DIR, "verify_elf_abi.py")
    if not os.path.isfile(verify_script):
        return 0
    import shutil
    uv_bin = shutil.which("uv")
    cmd = (
        [uv_bin, "run", "--with", "pyelftools", "python", verify_script, so_path]
        if uv_bin
        else [sys.executable, verify_script, so_path]
    )
    proc = subprocess.run(cmd, check=False)
    return proc.returncode


def cmd_check() -> int:
    print("[1/3] Checking camera USB / Jiritsu / shell channel status...")
    try:
        res_info = run_cam(["info"], timeout=35.0)
        res_sh = run_cam(["sh", "echo ZVP_CAM_OK; uname -a"], timeout=35.0)
    except Exception as exc:
        print(f"[ERROR] cam.py call failed: {exc}")
        print_usb_diagnostics(str(exc))
        return 1

    if res_info.returncode == 0 and res_info.stdout.strip():
        print(res_info.stdout.strip())
    if res_sh.returncode != 0 or "ZVP_CAM_OK" not in res_sh.stdout:
        combined = f"{res_info.stdout}\n{res_info.stderr}\n{res_sh.stdout}\n{res_sh.stderr}"
        print(combined.strip())
        print_usb_diagnostics(combined)
        return res_sh.returncode or 1

    print(res_sh.stdout.strip())

    # Missing full-partition camtool backups are reported as a warning only; they do not block checks or staging.
    cam_dir = os.path.dirname(resolve_cam_py(_ACTIVE_CAM_PY))
    missing_bins = [
        name for name in ("nflasha1.bin", "nflasha2.bin", "nflasha5.bin", "nflasha10.bin")
        if not os.path.isfile(os.path.join(cam_dir, "backup", name))
    ]
    if missing_bins:
        print(f"[NOTE] No full camtool partition backup was found ({', '.join(missing_bins)}). This does not block plugin checks or the separate /setting/kemco.txt backup; run cam.py backup when practical.")

    print("\n[2/3] Reading runtime process mappings, startup arguments, and key directory state (read-only)...")
    probe_sh = (
        "PID=$(pidof im.elf || ps | awk '/im\\.elf/{print $1; exit}'); "
        "echo IM_PID=$PID; "
        "if [ -n \"$PID\" ]; then "
        "  grep -E 'libObj\\.so|libNetService\\.so|CautionConfig\\.so|libbackup\\.so|libInfraFsys\\.so|libzve10plugin\\.so' /proc/$PID/maps || true; "
        "  echo '--- im.elf LD_PRELOAD env ---'; "
        "  tr '\\0' '\\n' < /proc/$PID/environ 2>/dev/null | grep -E '^(LD_PRELOAD|LD_LIBRARY_PATH)=' || echo 'LD_PRELOAD=NONE'; "
        "fi; "
        "echo '--- boot & warmboot state ---'; "
        "echo cmdline=$(cat /proc/cmdline 2>/dev/null || echo NONE); "
        "echo image_dev=$(cat /sys/power/image_dev 2>/dev/null || echo NONE); "
        "echo ssboot_state=$(cat /proc/ssboot/state 2>/dev/null || echo NONE); "
        "echo '--- mode & tmp files ---'; "
        "ls -la /setting/mode/ /log/libzve10plugin.so /tmp/libzve10plugin.so /tmp/zvp_boot_guard /log/zve10plugin.log 2>/dev/null || true; "
        "echo dmode=$(cat /setting/mode/dmode 2>/dev/null || echo NONE); "
        "echo preload=$(cat /setting/mode/preload 2>/dev/null || echo NONE); "
        "echo kemco_warm=$(grep -m1 '^warm\\.mode=' /setting/kemco.txt 2>/dev/null || echo NONE); "
        "df -h /tmp /setting /usr 2>/dev/null || true"
    )
    res2 = run_cam(["sh", probe_sh], timeout=45.0)
    print(res2.stdout)
    if res2.returncode != 0 and res2.stderr.strip():
        print(res2.stderr)

    cmdline_mode = None
    kemco_mode = None
    for line in res2.stdout.splitlines():
        if line.startswith("cmdline="):
            cmdline_mode = extract_cmdline_warm_mode(line[len("cmdline="):])
        elif line.startswith("kemco_warm="):
            kemco_mode = line.split("=", 2)[-1].strip() if "warm.mode=" in line else None

    if cmdline_mode == "2" or kemco_mode == "2":
        print("\n[IMPORTANT] The camera is configured to use warm.mode=2 (warm-boot snapshot mode).")
        print("           In this mode, the kernel skips bootin.elf on power cycles, so /setting/mode/preload may not be loaded automatically after a reboot.")
        print("           To enable persistent plugin loading at boot, run: uv run python tools/probe_zve10_runtime.py --enable-coldboot")

    print("\n[3/3] Verifying key firmware-library bytes through Jiritsu slices (no od dependency)...")
    try:
        slices = probe_firmware_target_bytes()
    except Exception as exc:
        print(f"[WARNING] Could not complete the firmware-library byte check: {exc}")
        return 1

    net_tag = "OK" if slices["net_ok"] else "MISMATCH"
    cau_tag = "OK" if slices["caution_ok"] else "MISMATCH"
    print(f"  libNetService.so @ {NETSVC_EXPECT_OFFSET}: [{slices['net_hex']}]  (expect 90 b5 95 b0) -> {net_tag}")
    print(f"  CautionConfig.so @ {CAUTION_EXPECT_OFFSET}: [{slices['caution_hex']}]           (expect 20)          -> {cau_tag}")
    if not (slices["net_ok"] and slices["caution_ok"]):
        print("[WARNING] Some bytes do not match the expected 2.01/2.02/2.03 signatures. Proceed cautiously and report the camera model and firmware version.")
        return 1
    return 0


def cmd_preload_status() -> int:
    print("Checking current preload, warm.mode, and boot watchdog status (read-only)...")
    status_sh = (
        "echo dmode=$(cat /setting/mode/dmode 2>/dev/null || echo NONE); "
        "echo preload=$(cat /setting/mode/preload 2>/dev/null || echo NONE); "
        "echo kemco_warm=$(grep -m1 '^warm\\.mode=' /setting/kemco.txt 2>/dev/null || echo NONE); "
        "echo cmdline=$(cat /proc/cmdline 2>/dev/null || echo NONE); "
        "ls -l /log/libzve10plugin.so /tmp/libzve10plugin.so /tmp/zvp_boot_guard /log/zve10plugin.log 2>/dev/null || true; "
        "PID=$(pidof im.elf || ps | awk '/im\\.elf/{print $1; exit}'); "
        "echo IM_PID=$PID; "
        "if [ -n \"$PID\" ]; then "
        "  grep 'libzve10plugin\\.so' /proc/$PID/maps || echo 'LOADED_IN_IM=NO'; "
        "fi"
    )
    res = run_cam(["sh", status_sh], timeout=40.0)
    print(res.stdout.strip())
    if res.returncode != 0:
        print(res.stderr)
        return res.returncode

    try:
        bg_raw = stage_pull_bytes(REMOTE_BOOT_GUARD)
        bg = parse_boot_guard_bytes(bg_raw)
        if bg:
            print(
                f"boot_guard: magic=0x{bg['magic']:08x} (ok={bool(bg['magic_ok'])}), "
                f"version={bg['version']}, fail_count={bg['fail_count']}, trip_count={bg['trip_count']}"
            )
    except Exception:
        print("boot_guard: no file (watchdog has not tripped or the file was cleared)")
    return 0


def _build_remote_cleanup_cmd(clear_unmapped_target: bool = True) -> str:
    """Build the POSIX shell command used to remove old plugin files, temporary leftovers, and logs. Remove the old target .so only when it is not mapped by im.elf."""
    fixed_paths = " ".join(shlex.quote(p) for p in (*REMOTE_LEGACY_SO_PATHS, *REMOTE_LOG_PATHS))
    glob_exprs = " ".join(REMOTE_STALE_GLOBS)
    q_dst = shlex.quote(REMOTE_TMP_SO)
    lines = [
        "REMOVED=''",
        "IN_USE=0",
        f"for p in {fixed_paths} {glob_exprs}; do "
        "if [ -f \"$p\" ] || [ -L \"$p\" ]; then rm -f \"$p\" && REMOVED=\"$REMOVED $p\"; fi; "
        "done",
    ]
    if clear_unmapped_target:
        q_dst_regex = shlex.quote(REMOTE_TMP_SO.replace(".", "\\."))
        lines.extend([
            "PID=$(pidof im.elf || ps | awk '/im\\.elf/{print $1; exit}')",
            f"if [ -n \"$PID\" ] && [ -r \"/proc/$PID/maps\" ] && grep {q_dst_regex} \"/proc/$PID/maps\" >/dev/null 2>&1; then "
            "IN_USE=1; "
            f"elif [ -f {q_dst} ] || [ -L {q_dst} ]; then "
            f"rm -f {q_dst} && REMOVED=\"$REMOVED {REMOTE_TMP_SO}\"; "
            "fi",
        ])
    lines.extend([
        "sync",
        "echo \"CLEANED:${REMOVED:- NONE}\"",
        "echo \"TARGET_MAPPED=$IN_USE\"",
        "df -h /log /tmp 2>/dev/null || true",
    ])
    return "; ".join(lines)


def cleanup_remote_artifacts(clear_unmapped_target: bool = True) -> subprocess.CompletedProcess:
    """Remove legacy plugin files, temporary leftovers, and all plugin logs from the camera."""
    res = run_cam(["sh", _build_remote_cleanup_cmd(clear_unmapped_target=clear_unmapped_target)], timeout=30.0)
    if res.returncode != 0:
        raise RuntimeError(f"Camera cleanup of stale files/logs failed:\n{res.stdout}\n{res.stderr}".strip())
    return res


def cleanup_remote_logs() -> subprocess.CompletedProcess:
    """Clear only the camera's plugin logs (used after staging to remove stale log entries from the transfer window)."""
    paths = " ".join(shlex.quote(p) for p in REMOTE_LOG_PATHS)
    res = run_cam(["sh", f"rm -f {paths}; sync"], timeout=20.0)
    if res.returncode != 0:
        raise RuntimeError(f"Failed to clear camera-side logs:\n{res.stdout}\n{res.stderr}".strip())
    return res


def cmd_clean() -> int:
    print("Cleaning stale plugin files, transfer leftovers, and old logs on the camera...")
    try:
        res = cleanup_remote_artifacts(clear_unmapped_target=True)
    except Exception as exc:
        print(f"[ERROR] Cleanup failed: {exc}")
        print_usb_diagnostics(str(exc))
        return 1
    out = res.stdout.strip()
    if out:
        print(out)
    print("[OK] Stale camera files and logs have been cleaned.")
    return 0


def cmd_stage_tmp(so_path: str) -> int:
    if not os.path.exists(so_path):
        print(f"ERROR: Plugin shared library not found: {so_path}")
        return 1
    abi_rc = run_verify_abi(so_path)
    if abi_rc != 0:
        print("[ERROR] The local shared library failed ELF/ABI validation. Upload aborted.")
        return abi_rc

    with open(so_path, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    try:
        print("[1/3] Cleaning stale plugin files, temporary transfer files, and old logs before staging...")
        clean_res = cleanup_remote_artifacts(clear_unmapped_target=True)
        for ln in clean_res.stdout.splitlines():
            ln_s = ln.strip()
            if ln_s and not ln_s.startswith("[exit="):
                print(f"      {ln_s}")

        print(f"[2/3] Uploading through Jiritsu (/tmp/jiritsu staging path): {so_path} ({os.path.getsize(so_path)} B, sha256={sha[:16]}...) -> {REMOTE_TMP_SO} ...")
        stage_push_file(so_path, REMOTE_TMP_SO, file_mode="0755")

        print("[3/3] Placement complete. Clearing plugin logs again to remove any stale entries from the staging window...")
        cleanup_remote_logs()
    except Exception as exc:
        print(f"[ERROR] Cleanup or upload failed: {exc}")
        print_usb_diagnostics(str(exc))
        return 1
    print(f"[OK] Stale files and logs were cleaned, and the plugin was safely written to {REMOTE_TMP_SO}.")
    return 0


def cmd_logs() -> int:
    res = run_cam(["sh", f"cat {REMOTE_LOG_PATH} 2>/dev/null || echo NO_LOG"], timeout=35.0)
    out = res.stdout.strip()
    print(out)
    if "NO_LOG" in out:
        print("\n[NOTE] /log/zve10plugin.log has not been created yet. Common causes:")
        print("  1) The camera is still in warm.mode=2 warm-boot mode (run --check to see whether --enable-coldboot is needed)")
        print("  2) No SD card is inserted, or the card contains a ZVP_OFF / ZVP_UNINSTALL file")
        print("  3) --enable-preload and --reboot have not been run")
    return res.returncode


def cmd_enable_preload() -> int:
    print(f"Enabling the native preload hook (change_mode.sh p {REMOTE_PRELOAD_VAL})...")
    res = run_cam(["sh", f"change_mode.sh p {REMOTE_PRELOAD_VAL}"], timeout=40.0)
    print(res.stdout.strip())
    if res.returncode != 0:
        print(res.stderr)
        return res.returncode

    verify = run_cam(
        ["sh", "echo dmode=$(cat /setting/mode/dmode 2>/dev/null); echo preload=$(cat /setting/mode/preload 2>/dev/null); grep -m1 '^warm\\.mode=' /setting/kemco.txt 2>/dev/null || true"],
        timeout=30.0,
    )
    print(verify.stdout.strip())
    if "warm.mode=2" in verify.stdout:
        print("\n[NOTE] /setting/mode/preload is enabled, but /setting/kemco.txt currently has warm.mode=2.")
        print("       Retail firmware 2.02/2.03 warm boot skips bootin.elf. To keep the plugin active after reboots, run:")
        print("       uv run python tools/probe_zve10_runtime.py --enable-coldboot")
    else:
        print("Run --reboot next to restart the camera and activate the plugin.")
    return 0


def cmd_disable_preload() -> int:
    print("Restoring the stock boot mode (change_mode.sh 3) and clearing preload...")
    res = run_cam(
        ["sh", "change_mode.sh 3; echo -n > /setting/mode/preload; sync; echo dmode=$(cat /setting/mode/dmode 2>/dev/null); echo preload=$(cat /setting/mode/preload 2>/dev/null)"],
        timeout=40.0,
    )
    print(res.stdout.strip())
    if res.returncode != 0:
        print(res.stderr)
    else:
        print("Preload injection has been disabled. Run --reboot to return to stock behavior.")
    return res.returncode


def _switch_kemco_warm_mode(target_mode: str) -> int:
    action_desc = "Persistent cold-boot mode (warm.mode=0)" if target_mode == "0" else "Stock warm-boot mode (warm.mode=2)"
    print(f"Reading {REMOTE_KEMCO_PATH} from the camera before switching to {action_desc}...")
    try:
        orig_bytes = stage_pull_bytes(REMOTE_KEMCO_PATH)
        cur_mode, _ = parse_kemco_warm_mode(orig_bytes)
    except Exception as exc:
        print(f"[ERROR] Failed to read or parse {REMOTE_KEMCO_PATH}: {exc}")
        return 1

    orig_sha = hashlib.sha256(orig_bytes).hexdigest()
    orig_bak, snap_bak = save_kemco_backup(orig_bytes)
    print(f"Backed up the original kemco.txt ({len(orig_bytes)} B, sha256={orig_sha[:16]}...):")
    print(f"  - Baseline backup: {orig_bak}")
    print(f"  - Snapshot for this operation: {snap_bak}")

    if cur_mode == target_mode:
        print(f"[NOTE] {REMOTE_KEMCO_PATH} is already at warm.mode={target_mode}; no change is needed.")
        return 0

    try:
        patched_bytes = patch_kemco_warm_mode(orig_bytes, target_mode)
    except Exception as exc:
        print(f"[ERROR] Failed to construct the modified bytes. Write aborted: {exc}")
        return 1

    expected_sha = hashlib.sha256(patched_bytes).hexdigest()
    fd, local_tmp = tempfile.mkstemp(prefix="zvp_kemco_", suffix=".txt")
    os.close(fd)
    try:
        with open(local_tmp, "wb") as f:
            f.write(patched_bytes)
        print(f"Changing exactly one byte (warm.mode={cur_mode} -> {target_mode}, new sha256={expected_sha[:16]}...) and uploading...")
        stage_push_file(local_tmp, REMOTE_KEMCO_PATH, file_mode="0644")

        readback = stage_pull_bytes(REMOTE_KEMCO_PATH)
        readback_sha = hashlib.sha256(readback).hexdigest()
        rb_mode, _ = parse_kemco_warm_mode(readback)
        if readback_sha != expected_sha or rb_mode != target_mode:
            print(f"[CRITICAL] Readback verification mismatch! Expected sha256={expected_sha}; got {readback_sha}.")
            print("Attempting to restore the backup from before this change...")
            with open(local_tmp, "wb") as fb:
                fb.write(orig_bytes)
            stage_push_file(local_tmp, REMOTE_KEMCO_PATH, file_mode="0644")
            return 2

        print(f"[OK] {REMOTE_KEMCO_PATH} was safely changed to warm.mode={target_mode}; SHA-256 readback matches.")
        print("Run --reboot next so the kernel and startup sequence use the new mode.")
        return 0
    except Exception as exc:
        print(f"[ERROR] Failed to write or verify {REMOTE_KEMCO_PATH}: {exc}")
        return 1
    finally:
        try:
            os.remove(local_tmp)
        except OSError:
            pass


def cmd_reset_boot_guard() -> int:
    print(f"Clearing {REMOTE_BOOT_GUARD}...")
    res = run_cam(["sh", f"rm -f {REMOTE_BOOT_GUARD} && ls -l {REMOTE_BOOT_GUARD} 2>/dev/null || echo BOOT_GUARD_CLEARED"], timeout=30.0)
    print(res.stdout.strip())
    return res.returncode


def cmd_reboot(wait_sec: int = 30) -> int:
    print("[1/2] Sending reboot reboot --confirm...")
    res = run_cam(["reboot", "reboot", "--confirm"], timeout=90.0)
    print(res.stdout.strip())
    if res.returncode != 0:
        if res.stderr.strip():
            print(res.stderr)
        return res.returncode
    print(f"[2/2] Waiting for the camera to reboot and reconnect (up to {wait_sec}s)...")
    res2 = run_cam(["wait", str(wait_sec)], timeout=float(wait_sec + 30))
    print(res2.stdout.strip())
    if res2.returncode != 0 and res2.stderr.strip():
        print(res2.stderr)
    return res2.returncode


def main() -> int:
    parser = argparse.ArgumentParser(description="ZV-E10 runtime diagnostics and guided deployment tool (firmware 2.02 / 2.03)")
    parser.add_argument("--lang", choices=["zh", "en", "vi"], default="en",
                        help="UI language/build to stage (en=English default, zh=Simplified Chinese, vi=local Vietnamese build; used unless --so is provided)")
    parser.add_argument("--so", default=None, help="Explicitly select the plugin .so file (otherwise selected automatically from build-arm* or prebuilt by --lang)")
    parser.add_argument("--cam-py", default=None, help="Explicit path to camtool cam.py (auto-discovered when omitted)")
    parser.add_argument("--check", action="store_true", help="Check USB channels, warm.mode, and firmware signature bytes")
    parser.add_argument("--preload-status", action="store_true", help="Show dmode, preload, kemco, and boot_guard status")
    parser.add_argument("--clean", action="store_true", help="Clean stale plugin files, transfer leftovers, and old logs on the camera")
    parser.add_argument("--stage-tmp", action="store_true", help="Clean old files and logs, then atomically stage the .so at /log/libzve10plugin.so (firmware 2.02/2.03)")
    parser.add_argument("--enable-preload", action="store_true", help="Enable preload injection (/setting/mode/dmode=3p)")
    parser.add_argument("--disable-preload", action="store_true", help="Restore the stock mode (/setting/mode/dmode=3)")
    parser.add_argument("--enable-coldboot", action="store_true", help="Back up kemco.txt and set warm.mode=0 for persistent cold-boot loading")
    parser.add_argument("--restore-warmboot", action="store_true", help="Restore kemco.txt warm.mode=2 for stock warm boot")
    parser.add_argument("--reset-boot-guard", action="store_true", help="Clear the /tmp/zvp_boot_guard watchdog counter")
    parser.add_argument("--reboot", action="store_true", help="Reboot the camera")
    parser.add_argument("--logs", action="store_true", help="Read /log/zve10plugin.log")
    args = parser.parse_args()

    global _ACTIVE_CAM_PY
    _ACTIVE_CAM_PY = args.cam_py

    actions = [
        args.check,
        args.preload_status,
        args.clean,
        args.stage_tmp,
        args.enable_preload,
        args.disable_preload,
        args.enable_coldboot,
        args.restore_warmboot,
        args.reset_boot_guard,
        args.reboot,
        args.logs,
    ]
    if not any(actions):
        parser.print_help()
        return 0

    if args.check:
        rc = cmd_check()
        if rc != 0:
            return rc
    if args.preload_status:
        rc = cmd_preload_status()
        if rc != 0:
            return rc
    if args.clean:
        rc = cmd_clean()
        if rc != 0:
            return rc
    if args.reset_boot_guard:
        rc = cmd_reset_boot_guard()
        if rc != 0:
            return rc
    if args.stage_tmp:
        target_so = args.so if args.so else resolve_default_so(args.lang)
        rc = cmd_stage_tmp(target_so)
        if rc != 0:
            return rc
    if args.enable_preload:
        rc = cmd_enable_preload()
        if rc != 0:
            return rc
    if args.enable_coldboot:
        rc = _switch_kemco_warm_mode("0")
        if rc != 0:
            return rc
    if args.restore_warmboot:
        rc = _switch_kemco_warm_mode("2")
        if rc != 0:
            return rc
    if args.disable_preload:
        rc = cmd_disable_preload()
        if rc != 0:
            return rc
    if args.reboot:
        rc = cmd_reboot()
        if rc != 0:
            return rc
    if args.logs:
        rc = cmd_logs()
        if rc != 0:
            return rc
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
