#!/usr/bin/env python3
"""Offline-only audit for the non-flash SilentShutterUnlock subset on ZV-E10 2.03.

This script never connects to a camera and never writes to input files.
It validates exact extracted ELF bytes and simulates a reversible DefInh bit patch
in memory. It does NOT validate or execute the libObj hook candidate.
"""
from __future__ import annotations

import argparse
import hashlib
import struct
from pathlib import Path

TARGET_LIBOBJ_SIZE = 21_305_528
TARGET_LIBOBJ_SHA256 = "cfdc59b94fa56116e9d99154ca03a2c1aaf6039dd272679b78b0b76e21c722ac"
TARGET_LIBSYSDEF_SIZE = 3_267_652
TARGET_LIBSYSDEF_SHA256 = "50cadff0a497b23bef47b39e4fa9d39b78444a8d7003465939e148e3422766c6"

HOOK_RVA = 0x00C8E8EC
HOOK_BYTES = bytes.fromhex("2de9f04104464cf2300000af")

DEFINH_FILE_OFFSET = 0x1A534
DEFINH_SIZE = 0x303180
DEFINH_WORDS_PER_FEATURE = 200
DEFINH_ROWS = DEFINH_SIZE // (DEFINH_WORDS_PER_FEATURE * 4)
FEATURE_MAX = 0x0F66
FACTOR_MAX = 0x18FD

SILENT_FACTORS = (0x0A83, 0x0DE2, 0x114F, 0x1296, 0x13BB)
FEATURE_IDS = (
    (0x00B6, 0x00B6),
    (0x00B8, 0x00C4),
    (0x036D, 0x0376),
    (0x0379, 0x0379),
    (0x037B, 0x0387),
    (0x03E8, 0x03E9),
    (0x041B, 0x041F),
    (0x0509, 0x050A),
    (0x07A2, 0x07B7),
)
MODE_FACTOR_RANGES = (
    (0x094B, 0x0962),
    (0x0967, 0x0968),
    (0x0B1F, 0x0B4B),
    (0x0B8B, 0x0B8B),
    (0x0B8D, 0x0B8D),
    (0x0CDB, 0x0CE1),
)
SENTINELS_SET = (0x0146, 0x051B)
SENTINEL_CLEAR = 0x0118


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_exact(path: Path, expected_size: int, expected_sha: str, label: str) -> bytes:
    try:
        blob = path.read_bytes()
    except OSError as exc:
        raise SystemExit(f"ERROR: cannot read {label}: {exc}") from exc
    actual_sha = digest(blob)
    if len(blob) != expected_size or actual_sha != expected_sha:
        raise SystemExit(
            f"ERROR: {label} does not match the extracted ZV-E10 2.03 target; "
            f"size={len(blob)} sha256={actual_sha}"
        )
    print(f"PASS {label}: size={len(blob)} sha256={actual_sha}")
    return blob


def expand(ranges: tuple[tuple[int, int], ...]) -> tuple[int, ...]:
    return tuple(value for low, high in ranges for value in range(low, high + 1))


def cell_offset(feature: int, factor: int) -> int:
    if not (0 <= feature < FEATURE_MAX):
        raise ValueError(f"FeatureId outside runtime maximum: {feature:#x}")
    if not (0 <= factor < FACTOR_MAX):
        raise ValueError(f"FactorId outside runtime maximum: {factor:#x}")
    word_index = feature * DEFINH_WORDS_PER_FEATURE + (factor >> 5)
    return DEFINH_FILE_OFFSET + word_index * 4


def read_word(table: bytes | bytearray, feature: int, factor: int) -> int:
    return struct.unpack_from("<I", table, cell_offset(feature, factor))[0]


def bit_is_set(table: bytes | bytearray, feature: int, factor: int) -> bool:
    return bool((read_word(table, feature, factor) >> (factor & 31)) & 1)


def selected_bits() -> tuple[tuple[int, int], ...]:
    features = expand(FEATURE_IDS)
    modes = expand(MODE_FACTOR_RANGES)
    pairs = tuple((feature, factor) for feature in features for factor in SILENT_FACTORS)
    pairs += tuple((0x0832, factor) for factor in modes)
    return pairs


def simulate_on_off(table: bytes) -> tuple[int, int]:
    before = bytearray(table)
    patched = bytearray(table)
    saved_words: dict[int, int] = {}
    changed = 0

    for feature, factor in selected_bits():
        off = cell_offset(feature, factor)
        word = struct.unpack_from("<I", patched, off)[0]
        mask = 1 << (factor & 31)
        if word & mask:
            saved_words.setdefault(off, word)
            struct.pack_into("<I", patched, off, word & ~mask)
            changed += 1

    expected_feature_bits = sum(
        int(bit_is_set(before, feature, factor))
        for feature in expand(FEATURE_IDS)
        for factor in SILENT_FACTORS
    )
    expected_mode_bits = sum(
        int(bit_is_set(before, 0x0832, factor))
        for factor in expand(MODE_FACTOR_RANGES)
    )

    if expected_feature_bits != 225 or expected_mode_bits != 80:
        raise SystemExit(
            f"ERROR: unexpected selected-bit counts: feature={expected_feature_bits}/345, "
            f"mode={expected_mode_bits}/80"
        )
    if changed != 305:
        raise SystemExit(f"ERROR: expected 305 changed bits, observed {changed}")

    # Restore the exact original words, then compare the whole ELF byte stream.
    for off, original_word in saved_words.items():
        struct.pack_into("<I", patched, off, original_word)

    if patched != before:
        raise SystemExit("ERROR: simulated OFF did not restore libSysDef.so byte-for-byte")

    for feature in SENTINELS_SET:
        for factor in SILENT_FACTORS:
            if not bit_is_set(before, feature, factor):
                raise SystemExit(
                    f"ERROR: set sentinel missing at feature {feature:#x}, factor {factor:#x}"
                )
    for factor in SILENT_FACTORS:
        if bit_is_set(before, SENTINEL_CLEAR, factor):
            raise SystemExit(
                f"ERROR: clear sentinel unexpectedly set at factor {factor:#x}"
            )

    return changed, len(saved_words)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lib-obj", required=True, type=Path,
                        help="Exact extracted ZV-E10 2.03 libObj.so")
    parser.add_argument("--lib-sysdef", required=True, type=Path,
                        help="Exact extracted ZV-E10 2.03 libSysDef.so")
    args = parser.parse_args()

    obj = load_exact(args.lib_obj, TARGET_LIBOBJ_SIZE, TARGET_LIBOBJ_SHA256, "libObj.so")
    sysdef = load_exact(args.lib_sysdef, TARGET_LIBSYSDEF_SIZE,
                        TARGET_LIBSYSDEF_SHA256, "libSysDef.so")

    if HOOK_RVA + len(HOOK_BYTES) > len(obj):
        raise SystemExit("ERROR: hook candidate lies outside libObj.so")
    if obj[HOOK_RVA:HOOK_RVA + len(HOOK_BYTES)] != HOOK_BYTES:
        raise SystemExit("ERROR: candidate prologue mismatch")
    count = obj.count(HOOK_BYTES)
    if count != 1:
        raise SystemExit(f"ERROR: expected unique hook signature, found {count} occurrences")
    print(f"PASS static hook candidate: unique signature at RVA {HOOK_RVA:#010x}")
    print("NOTE selector is ZV-E10-specific (#0xC030); candidate is NOT yet execution-validated")

    if DEFINH_FILE_OFFSET + DEFINH_SIZE > len(sysdef):
        raise SystemExit("ERROR: DefInh table lies outside libSysDef.so")
    if DEFINH_SIZE % (DEFINH_WORDS_PER_FEATURE * 4):
        raise SystemExit("ERROR: DefInh table size is not aligned to feature rows")
    if DEFINH_ROWS != 3948:
        raise SystemExit(f"ERROR: unexpected DefInh row count {DEFINH_ROWS}")
    if DEFINH_ROWS * DEFINH_WORDS_PER_FEATURE * 4 != DEFINH_SIZE:
        raise SystemExit("ERROR: DefInh geometry mismatch")

    features = expand(FEATURE_IDS)
    modes = expand(MODE_FACTOR_RANGES)
    if len(features) != 69 or len(modes) != 80:
        raise SystemExit("ERROR: source feature/factor range count mismatch")
    changed, words_saved = simulate_on_off(sysdef)
    print(
        f"PASS DefInh geometry: offset={DEFINH_FILE_OFFSET:#x}, size={DEFINH_SIZE:#x}, "
        f"rows={DEFINH_ROWS}, words_per_feature={DEFINH_WORDS_PER_FEATURE}"
    )
    print(f"PASS target non-flash subset: {len(features)} FeatureIds x 5 factors; set bits=225")
    print(f"PASS target Auto/SCN subset: {len(modes)} mode factors; set bits=80")
    print(
        f"PASS reversible host simulation: changed={changed} bits in {words_saved} words; "
        "full libSysDef restored byte-for-byte"
    )
    print("LIMIT: static table audit only; no runtime hook, camera write, or hardware qualification")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
