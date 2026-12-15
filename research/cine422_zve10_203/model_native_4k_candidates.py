#!/usr/bin/env python3
"""Offline reference-model checks for candidate native 4K and 1080p Cine422 table edits.

This script never writes a firmware image, camera, or output binary. It applies
reference-derived candidate bytes to an in-memory copy only, checks the exact
allowed byte ranges, and confirms byte-for-byte restoration to the pinned stock
av-cam.bin. It is not a firmware emulator or a patch generator.
"""
from __future__ import annotations

import argparse
import hashlib
import struct
from pathlib import Path

EXPECTED_SIZE = 17_289_388
EXPECTED_SHA256 = "bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa"
ORIL_DATA_VA = 0x64560700
ORIL_DATA_SIZE = 0x000D7A20
FILE_PA_BASE = 0x035C6000
ROW_PA_BASE = 0x03E8A620
ROW_STRIDE = 0x64
CH_PA_BASE = 0x03E8EFC0  # six-byte create_ch profile field at record +0x1c
CH_TABLE_BASE_PA = CH_PA_BASE - 0x1C
CH_HD_FIRST_INDEX = 10
CH_STRIDE = 0x28
CH_TABLE_COUNT = 0xA8
ROW_COUNT = 6
HD_ROW_FIRST = 10
HD_ROW_COUNT = 5

STOCK_PROFILE = bytes.fromhex("64 33 01 00 05 07")
STOCK_HD_PROFILES = (
    bytes.fromhex("64 2A 01 00 05 07"),
    bytes.fromhex("64 2A 01 00 05 07"),
    bytes.fromhex("64 29 01 00 05 07"),
    bytes.fromhex("64 29 01 00 05 07"),
    bytes.fromhex("64 29 01 00 05 07"),
)
STOCK_HD_MN = (0x001E0003, 0x00180003, 0x000F0003, 0x000C0003, 0x000C0003)
STOCK_HD_IDR_SL = (0x0400003C, 0x04000030, 0x0400001E, 0x04000018, 0x04000018)
REFERENCE_HD_10B_422_PROFILES = (
    bytes.fromhex("7A 2A 02 01 04 06"),
    bytes.fromhex("7A 2A 02 01 04 06"),
    bytes.fromhex("7A 29 02 01 04 06"),
    bytes.fromhex("7A 29 02 01 04 06"),
    bytes.fromhex("7A 29 02 01 04 06"),
)
REFERENCE_HD_10B_422_CREATE_CH = bytes.fromhex("01 02 01 03 04 06")
STOCK_CREATE_CH = bytes.fromhex("00 01 01 03 05 07")
STOCK_MN = (0x000F0003, 0x000C0003, 0x000F0003,
            0x000C0003, 0x000C0003, 0x000C0003)
STOCK_IDR_SL = (0x0800001E, 0x08000018, 0x0800001E,
                0x08000018, 0x08000018, 0x08000018)

REFERENCE_MODES = {
    "4k-10b-420": {
        "profile": bytes.fromhex("6E 33 01 01 04 06"),
        "create_ch": bytes.fromhex("01 01 01 01 04 06"),
        "all_intra": False,
    },
    "4k-10b-422-all-intra": {
        "profile": bytes.fromhex("7A 33 02 01 06 06"),
        "create_ch": bytes.fromhex("01 02 01 00 06 06"),
        "all_intra": True,
    },
    "4k-8b-422": {
        "profile": bytes.fromhex("7A 33 02 00 05 07"),
        "create_ch": bytes.fromhex("00 02 01 01 05 07"),
        "all_intra": False,
    },
}


def u32(data: bytes | bytearray, offset: int) -> int:
    return struct.unpack_from("<I", data, offset)[0]


def pa_offset(pa: int) -> int:
    offset = pa - FILE_PA_BASE
    if offset < 0 or offset >= EXPECTED_SIZE:
        raise ValueError(f"PA outside pinned av-cam.bin: {pa:#x}")
    return offset


def verify_stock_image(data: bytes) -> None:
    digest = hashlib.sha256(data).hexdigest()
    if len(data) != EXPECTED_SIZE or digest != EXPECTED_SHA256:
        raise ValueError(
            "Refusing non-pinned firmware: "
            f"size={len(data)} sha256={digest}"
        )
    if data[4:8] != b"ORIL" or u32(data, 8) != 4:
        raise ValueError("Unexpected ORIL magic/version")
    if (u32(data, 0xB8), u32(data, 0xBC)) != (ORIL_DATA_VA, ORIL_DATA_SIZE):
        raise ValueError("Unexpected ORIL data VA/size")


def verify_native_4k_baseline(data: bytes) -> None:
    row_base = pa_offset(ROW_PA_BASE)
    ch_base = pa_offset(CH_PA_BASE)
    for index in range(ROW_COUNT):
        row = row_base + index * ROW_STRIDE
        channel = ch_base + index * CH_STRIDE
        if u32(data, row) != 4 or u32(data, row + 4) != 0x08700F00:
            raise ValueError(f"AVC row {index} is not type-4 3840x2160")
        if data[row + 0x25 : row + 0x2B] != STOCK_PROFILE:
            raise ValueError(f"AVC row {index} profile differs from stock")
        if u32(data, row + 0x1C) != STOCK_MN[index]:
            raise ValueError(f"AVC row {index} M/N differs from stock")
        if u32(data, row + 0x20) != STOCK_IDR_SL[index]:
            raise ValueError(f"AVC row {index} IDR/SL differs from stock")
        if data[channel : channel + 6] != STOCK_CREATE_CH:
            raise ValueError(f"create_ch record {index} signature differs from stock")
        full_record = pa_offset(CH_TABLE_BASE_PA) + index * CH_STRIDE
        if u32(data, full_record + 0x18) != 0x08700F00:
            raise ValueError(f"create_ch record {index} is not 3840x2160")
    # The firmware consumer's full 0x28-stride table has 168 entries.
    # The 4K signature begins at +0x1c in records 0..5; HD rows 10..14
    # have 1920x1080 geometry at +0x18 and the stock signature at +0x1c.
    table_off = pa_offset(CH_TABLE_BASE_PA)
    for index in range(CH_HD_FIRST_INDEX, CH_HD_FIRST_INDEX + 5):
        record = table_off + index * CH_STRIDE
        if u32(data, record + 0x18) != 0x04380780:
            raise ValueError(f"HD create_ch record {index} is not 1920x1080")
        if data[record + 0x1C : record + 0x22] != STOCK_CREATE_CH:
            raise ValueError(f"HD create_ch record {index} signature differs from stock")


def verify_native_1080_baseline(data: bytes) -> None:
    """Verify stock HD rows 10..14 and their matching 1080p create_ch records."""
    row_base = pa_offset(ROW_PA_BASE)
    table_base = pa_offset(CH_TABLE_BASE_PA)
    for index in range(HD_ROW_COUNT):
        row_index = HD_ROW_FIRST + index
        record_index = CH_HD_FIRST_INDEX + index
        row = row_base + row_index * ROW_STRIDE
        record = table_base + record_index * CH_STRIDE
        if u32(data, row + 4) != 0x04380780:
            raise ValueError(f"HD AVC row {row_index} is not 1920x1080")
        if data[row + 0x25 : row + 0x2B] != STOCK_HD_PROFILES[index]:
            raise ValueError(f"HD AVC row {row_index} stock profile differs")
        if u32(data, row + 0x1C) != STOCK_HD_MN[index]:
            raise ValueError(f"HD AVC row {row_index} stock M/N differs")
        if u32(data, row + 0x20) != STOCK_HD_IDR_SL[index]:
            raise ValueError(f"HD AVC row {row_index} stock IDR/SL differs")
        if u32(data, record + 0x18) != 0x04380780:
            raise ValueError(f"HD create_ch record {record_index} is not 1920x1080")
        if data[record + 0x1C : record + 0x22] != STOCK_CREATE_CH:
            raise ValueError(f"HD create_ch record {record_index} stock signature differs")


def hd_allowed_offsets() -> set[int]:
    allowed: set[int] = set()
    row_base = pa_offset(ROW_PA_BASE)
    table_base = pa_offset(CH_TABLE_BASE_PA)
    for index in range(HD_ROW_COUNT):
        row = row_base + (HD_ROW_FIRST + index) * ROW_STRIDE
        record = table_base + (CH_HD_FIRST_INDEX + index) * CH_STRIDE
        allowed.update(range(row + 0x25, row + 0x2B))
        allowed.update(range(record + 0x1C, record + 0x22))
    return allowed


def build_hd_10b_422_candidate(stock: bytes) -> bytearray:
    """Apply AlphaPrism's HD L4.2/L4.1 profile family to a RAM-only copy."""
    verify_stock_image(stock)
    verify_native_1080_baseline(stock)
    result = bytearray(stock)
    row_base = pa_offset(ROW_PA_BASE)
    table_base = pa_offset(CH_TABLE_BASE_PA)
    for index in range(HD_ROW_COUNT):
        row = row_base + (HD_ROW_FIRST + index) * ROW_STRIDE
        record = table_base + (CH_HD_FIRST_INDEX + index) * CH_STRIDE
        result[row + 0x25 : row + 0x2B] = REFERENCE_HD_10B_422_PROFILES[index]
        result[record + 0x1C : record + 0x22] = REFERENCE_HD_10B_422_CREATE_CH
    allowed = hd_allowed_offsets()
    changed = {i for i, (before, after) in enumerate(zip(stock, result)) if before != after}
    if changed - allowed:
        raise AssertionError(f"HD candidate changed unexpected offsets: {sorted(changed - allowed)[:8]}")
    return result


def verify_hd_10b_422_candidate(stock: bytes, candidate: bytearray) -> None:
    row_base = pa_offset(ROW_PA_BASE)
    table_base = pa_offset(CH_TABLE_BASE_PA)
    for index in range(HD_ROW_COUNT):
        row = row_base + (HD_ROW_FIRST + index) * ROW_STRIDE
        record = table_base + (CH_HD_FIRST_INDEX + index) * CH_STRIDE
        if candidate[row + 0x25 : row + 0x2B] != REFERENCE_HD_10B_422_PROFILES[index]:
            raise AssertionError(f"HD 10-bit 4:2:2 AVC profile row {HD_ROW_FIRST + index} mismatch")
        if candidate[record + 0x1C : record + 0x22] != REFERENCE_HD_10B_422_CREATE_CH:
            raise AssertionError(f"HD 10-bit 4:2:2 create_ch record {CH_HD_FIRST_INDEX + index} mismatch")
        if u32(candidate, row + 0x1C) != STOCK_HD_MN[index]:
            raise AssertionError(f"HD candidate unexpectedly changed M/N row {HD_ROW_FIRST + index}")
        if u32(candidate, row + 0x20) != STOCK_HD_IDR_SL[index]:
            raise AssertionError(f"HD candidate unexpectedly changed IDR/SL row {HD_ROW_FIRST + index}")
    changed = {i for i, (before, after) in enumerate(zip(stock, candidate)) if before != after}
    if changed - hd_allowed_offsets():
        raise AssertionError(f"HD candidate changed unexpected offsets: {sorted(changed - hd_allowed_offsets())[:8]}")


def restore_hd_candidate(candidate: bytearray, stock: bytes) -> bytearray:
    restored = bytearray(candidate)
    for offset in hd_allowed_offsets():
        restored[offset] = stock[offset]
    return restored


def allowed_offsets(mode: dict[str, object]) -> set[int]:
    allowed: set[int] = set()
    row_base = pa_offset(ROW_PA_BASE)
    ch_base = pa_offset(CH_PA_BASE)
    for index in range(ROW_COUNT):
        row = row_base + index * ROW_STRIDE
        channel = ch_base + index * CH_STRIDE
        allowed.update(range(row + 0x25, row + 0x2B))
        allowed.update(range(channel, channel + 6))
        if mode["all_intra"]:
            allowed.update(range(row + 0x1C, row + 0x24))
    return allowed


def build_candidate(stock: bytes, mode_name: str) -> bytearray:
    """Apply reference bytes to a RAM-only bytearray copy; never writes to disk."""
    verify_stock_image(stock)
    verify_native_4k_baseline(stock)
    if mode_name not in REFERENCE_MODES:
        raise ValueError(f"Unknown candidate mode: {mode_name}")
    mode = REFERENCE_MODES[mode_name]
    result = bytearray(stock)
    row_base = pa_offset(ROW_PA_BASE)
    ch_base = pa_offset(CH_PA_BASE)

    for index in range(ROW_COUNT):
        row = row_base + index * ROW_STRIDE
        channel = ch_base + index * CH_STRIDE
        result[row + 0x25 : row + 0x2B] = mode["profile"]
        result[channel : channel + 6] = mode["create_ch"]
        if mode["all_intra"]:
            struct.pack_into("<I", result, row + 0x1C, 0x00010001)
            all_i_idr = (STOCK_IDR_SL[index] & 0xFFFF0000) | 1
            struct.pack_into("<I", result, row + 0x20, all_i_idr)

    # Guard against accidental changes outside the explicitly modelled fields.
    allowed = allowed_offsets(mode)
    changed = {i for i, (before, after) in enumerate(zip(stock, result)) if before != after}
    unexpected = changed - allowed
    if unexpected:
        raise AssertionError(f"Candidate changed unexpected offsets: {sorted(unexpected)[:8]}")
    return result


def restore_candidate(candidate: bytearray, stock: bytes, mode_name: str) -> bytearray:
    """Restore only the fields this simulated mode is allowed to touch."""
    restored = bytearray(candidate)
    for offset in allowed_offsets(REFERENCE_MODES[mode_name]):
        restored[offset] = stock[offset]
    return restored


def verify_candidate(stock: bytes, candidate: bytearray, mode_name: str) -> None:
    mode = REFERENCE_MODES[mode_name]
    row_base = pa_offset(ROW_PA_BASE)
    ch_base = pa_offset(CH_PA_BASE)
    for index in range(ROW_COUNT):
        row = row_base + index * ROW_STRIDE
        channel = ch_base + index * CH_STRIDE
        if candidate[row + 0x25 : row + 0x2B] != mode["profile"]:
            raise AssertionError(f"{mode_name}: AVC profile row {index} mismatch")
        if candidate[channel : channel + 6] != mode["create_ch"]:
            raise AssertionError(f"{mode_name}: create_ch row {index} mismatch")
        if mode["all_intra"]:
            if u32(candidate, row + 0x1C) != 0x00010001:
                raise AssertionError(f"{mode_name}: M/N row {index} mismatch")
            expected_idr = (STOCK_IDR_SL[index] & 0xFFFF0000) | 1
            if u32(candidate, row + 0x20) != expected_idr:
                raise AssertionError(f"{mode_name}: IDR/SL row {index} mismatch")
        else:
            # These candidate modes do not alter the stock GOP fields here.
            if u32(candidate, row + 0x1C) != STOCK_MN[index]:
                raise AssertionError(f"{mode_name}: unexpected M/N change at row {index}")
            if u32(candidate, row + 0x20) != STOCK_IDR_SL[index]:
                raise AssertionError(f"{mode_name}: unexpected IDR/SL change at row {index}")

    allowed = allowed_offsets(mode)
    changed = {i for i, (before, after) in enumerate(zip(stock, candidate)) if before != after}
    if changed - allowed:
        raise AssertionError(f"{mode_name}: unexpected offsets {sorted(changed - allowed)[:8]}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("av_cam", type=Path, help="exact extracted ZV-E10 FW 2.03 av-cam.bin")
    args = parser.parse_args()
    stock = args.av_cam.read_bytes()
    verify_stock_image(stock)
    verify_native_4k_baseline(stock)
    verify_native_1080_baseline(stock)
    print(f"target_sha256={EXPECTED_SHA256} PASS")
    print("native_4k_rows=6 type=4 raster=3840x2160 stock_profile/GOP PASS")
    print("native_1080_rows=10..14 raster=1920x1080 L4.2/L4.1 stock_profile/GOP PASS")
    for mode_name in REFERENCE_MODES:
        candidate = build_candidate(stock, mode_name)
        verify_candidate(stock, candidate, mode_name)
        restored = restore_candidate(candidate, stock, mode_name)
        if bytes(restored) != stock:
            raise AssertionError(f"{mode_name}: OFF restoration was not byte-exact")
        print(f"candidate_model={mode_name} changed_bytes={sum(a != b for a, b in zip(stock, candidate))} PASS")
        print(f"candidate_model={mode_name} off_restore=byte-exact PASS")

    hd_candidate = build_hd_10b_422_candidate(stock)
    verify_hd_10b_422_candidate(stock, hd_candidate)
    hd_restored = restore_hd_candidate(hd_candidate, stock)
    if bytes(hd_restored) != stock:
        raise AssertionError("native 1080p 10-bit 4:2:2 OFF restoration was not byte-exact")
    print(f"candidate_model=1080p-10b-422 changed_bytes={sum(a != b for a, b in zip(stock, hd_candidate))} PASS")
    print("candidate_model=1080p-10b-422 off_restore=byte-exact PASS")
    print("No output binary created; no camera access or writes performed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
