#!/usr/bin/env python3
"""Read-only validator for ZV-E10 2.03 libObj.so SetRecFormat research pins."""
from __future__ import annotations

import argparse
import hashlib
import struct
import sys
from pathlib import Path

SIZE = 21_305_528
SHA256 = "cfdc59b94fa56116e9d99154ca03a2c1aaf6039dd272679b78b0b76e21c722ac"

# Exact ELF file offsets / VAs in the first PT_LOAD segment.
STRINGS = {
    0x0107CE44: b"Usage : MOVREC SetRecFormat [-CO ColorFormat(420/422/INVALID)]\0",
    0x0107CE83: b"Usage : MOVREC SetRecFormat [-VI VideoBitDepth(8bit/10bit/INVALID)]\0",
    0x0107CF2A: b"SetRecFormat\0",
    0x0107CF37: b"SetRecFormat : Few argument(s).\0",
    0x01075C61: b"MOVIE_COLOR_FORMAT_YCbCr420\0",
    0x01075C7D: b"MOVIE_COLOR_FORMAT_YCbCr422\0",
    0x01075C99: b"MOVIE_COLOR_FORMAT_INVALID\0",
    0x01075CB4: b"VIDEO_BIT_DEPTH_8BIT\0",
    0x01075CC9: b"VIDEO_BIT_DEPTH_10BIT\0",
    0x01075CDF: b"VIDEO_BIT_DEPTH_INVALID\0",
}

# Descriptor resides in the second load segment: its ELF VA is 0x013C5580,
# but its file offset is 0x013BD580 (VA - 0x8000).
COMMAND_DESCRIPTOR_OFFSET = 0x013BD580
COMMAND_DESCRIPTOR = struct.pack("<III", 0x0107CF2A, 0x00975DFD, 0x0107CF37)

WINDOWS = (
    (0x00975DFC, 0x824, "SetRecFormat handler",
     "1336528ba483fee639a20992e54446267e9b7aa7b71b340ed9272923b4b79d1b"),
    (0x00970A40, 0x304, "recorder property cache",
     "783febaa119c96829f143291d85fe5a157a629ce3e910dbb57d4adbd222821a2"),
    (0x009625A0, 0x36, "recorder property setters",
     "34d6b25b465216b296a75562749e3a0c35266ade6d1632c2b3f2bc4a2d779b9d"),
    (0x0095DA68, 0x36, "recorder property getters",
     "c9c64ccfe24195cceaee7dddff4532ede6ebd0c99ce20dd0c14fd6b1f4e3cd77"),
)

def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)

def sha(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()

def audit(path: Path) -> None:
    blob = path.read_bytes()
    require(len(blob) == SIZE, f"size mismatch: {len(blob)} bytes")
    digest = sha(blob)
    require(digest == SHA256, f"wrong target libObj.so SHA-256: {digest}")
    require(blob[:7] == b"\x7fELF\x01\x01\x01", "not ELF32 little-endian")

    for offset, expected in STRINGS.items():
        actual = blob[offset:offset + len(expected)]
        require(actual == expected, f"string mismatch at {offset:#x}")

    descriptor = blob[COMMAND_DESCRIPTOR_OFFSET:COMMAND_DESCRIPTOR_OFFSET + 12]
    require(descriptor == COMMAND_DESCRIPTOR,
            f"SetRecFormat command descriptor mismatch: {descriptor.hex()}")

    for offset, length, label, expected in WINDOWS:
        actual = sha(blob[offset:offset + length])
        require(actual == expected, f"{label} code-window hash mismatch: {actual}")

    print("PASS: exact ZV-E10 2.03 libObj.so identity")
    print("PASS: SetRecFormat monitor-command descriptor names the exact parser")
    print("PASS: 420/422 and 8bit/10bit format labels and help strings")
    print("PASS: parser, recorder property-cache, setter, and getter code windows")
    print("LIMIT: numeric color-format mapping and mode-handler implementation remain open.")
    print("LIMIT: this does not prove camera-menu exposure, RTOS propagation, or actual encoded sample format.")
    print("LIMIT: read-only file validation; no camera command or setting was changed.")

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("libobj_so", type=Path)
    args = parser.parse_args()
    try:
        audit(args.libobj_so)
    except (OSError, ValueError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
