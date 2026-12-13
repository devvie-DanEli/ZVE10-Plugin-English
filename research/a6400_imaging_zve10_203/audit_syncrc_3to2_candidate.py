#!/usr/bin/env python3
"""Read-only audit of the ZV-E10 2.03 SyncRCCalc 16:9 -> 3:2 TBB candidate.

This script never writes or patches the input firmware image. It only validates
the exact target image, decodes the stock TBB table, and previews the one-byte
candidate in memory.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

IMAGE_SIZE = 17_289_388
IMAGE_SHA256 = "bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa"

PA_BASE = 0x035C6000
TBB_VA = 0x6394DE4A
TBB_PA = 0x0394DE4E
TBB_FILE_OFFSET = TBB_PA - PA_BASE

# Seven entries: selector 0..6. The eighth byte is alignment/padding and
# must remain unchanged; it is deliberately excluded from TBB decoding.
STOCK_TABLE = bytes.fromhex("0A 13 04 19 20 28 31 00")
CANDIDATE_TABLE = bytes.fromhex("04 13 04 19 20 28 31 00")
STOCK_TABLE_SHA256 = "33d441ecf87c8b0e3fee8524ef27dc5f934c719a030e0fd029673bca719c7011"
CANDIDATE_TABLE_SHA256 = "3845e88d69a6689880bce8578f16b57c4209485915040b6973355d29f6812d11"

EXPECTED_TARGETS = (
    0x6394DE62,  # selector 0: 16:9
    0x6394DE74,  # selector 1: 4:3
    0x6394DE56,  # selector 2: 3:2
    0x6394DE80,  # selector 3: 16:6
    0x6394DE8E,  # selector 4: 1:1
    0x6394DE9E,  # selector 5: 15:9
    0x6394DEB0,  # selector 6: 256:135
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def decode_tbb_targets(table: bytes) -> tuple[int, ...]:
    # In Thumb TBB, the table base is PC (address of TBB instruction + 4),
    # and each unsigned table byte is an offset in halfwords.
    pc_base = TBB_VA + 4
    return tuple(pc_base + 2 * entry for entry in table[:7])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("av_cam_bin", type=Path)
    args = parser.parse_args()

    try:
        image = args.av_cam_bin.read_bytes()
    except OSError as exc:
        print(f"FAIL: cannot read {args.av_cam_bin}: {exc}", file=sys.stderr)
        return 2

    if len(image) != IMAGE_SIZE:
        print(f"FAIL: image size {len(image)} != expected {IMAGE_SIZE}", file=sys.stderr)
        return 1
    image_hash = sha256(image)
    if image_hash != IMAGE_SHA256:
        print(f"FAIL: image SHA-256 {image_hash} != expected target", file=sys.stderr)
        return 1
    print("PASS: exact ZV-E10 2.03 av-cam.bin identity")

    if TBB_FILE_OFFSET < 0 or TBB_FILE_OFFSET + len(STOCK_TABLE) > len(image):
        print("FAIL: TBB table lies outside image", file=sys.stderr)
        return 1

    actual = image[TBB_FILE_OFFSET:TBB_FILE_OFFSET + len(STOCK_TABLE)]
    if actual != STOCK_TABLE:
        print(f"FAIL: stock TBB bytes {actual.hex(' ')} != expected {STOCK_TABLE.hex(' ')}",
              file=sys.stderr)
        return 1
    if sha256(actual) != STOCK_TABLE_SHA256:
        print("FAIL: stock TBB table SHA-256 mismatch", file=sys.stderr)
        return 1
    print(f"PASS: stock TBB table at VA 0x{TBB_VA + 4:08X} / PA 0x{TBB_PA:08X}")

    stock_targets = decode_tbb_targets(actual)
    if stock_targets != EXPECTED_TARGETS:
        print("FAIL: stock TBB branch mapping mismatch", file=sys.stderr)
        return 1
    print("PASS: all seven stock selector destinations match the disassembly")

    # Simulate the one-byte change in memory only.
    candidate = bytearray(actual)
    candidate[0] = 0x04
    candidate_bytes = bytes(candidate)
    if candidate_bytes != CANDIDATE_TABLE:
        print("FAIL: unexpected candidate table contents", file=sys.stderr)
        return 1
    if sha256(candidate_bytes) != CANDIDATE_TABLE_SHA256:
        print("FAIL: candidate table SHA-256 mismatch", file=sys.stderr)
        return 1
    candidate_targets = decode_tbb_targets(candidate_bytes)
    if candidate_targets[0] != EXPECTED_TARGETS[2]:
        print("FAIL: selector 0 does not resolve to the existing 3:2 case", file=sys.stderr)
        return 1
    if candidate_targets[1:] != stock_targets[1:]:
        print("FAIL: a selector other than selector 0 changed", file=sys.stderr)
        return 1
    if candidate_bytes[7] != actual[7]:
        print("FAIL: TBB alignment byte changed", file=sys.stderr)
        return 1

    print("PASS: in-memory candidate changes only selector 0 from 16:9 case to 3:2 case")
    print(f"PASS: stock table SHA-256     {STOCK_TABLE_SHA256}")
    print(f"PASS: candidate table SHA-256 {CANDIDATE_TABLE_SHA256}")
    print(f"CANDIDATE ONLY: PA 0x{TBB_PA:08X}, byte 0x{actual[0]:02X} -> 0x{candidate_bytes[0]:02X}")
    print("LIMIT: this does not prove selector 0 is active during 4K24/25 recording.")
    print("LIMIT: no downstream RC0/RC1 geometry or MP4 display-aspect result is validated.")
    print("LIMIT: read-only audit; no firmware file was written or modified.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
