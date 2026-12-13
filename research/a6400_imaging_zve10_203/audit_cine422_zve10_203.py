#!/usr/bin/env python3
"""Read-only structural audit for Sony ZV-E10 2.03 Cine422 4K tables."""
from __future__ import annotations
import argparse
import hashlib
import struct
import sys
from pathlib import Path

IMAGE_SIZE = 17_289_388
IMAGE_SHA256 = "bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa"
PA_BASE = 0x035C6000
VA_BASE = 0x635C6000
AVC_PA, AVC_STRIDE, AVC_SENTINEL = 0x03E8A620, 0x64, 148
CH_PA, CH_STRIDE, CH_ROWS = 0x03E8EFA4, 0x28, 168

EXPECTED = {
    "avc4k": "59030ef69feb6b3f51d23b70eb396c39538c8812ae0c8dd558d15bcb63cb5234",
    "ch4k": "139897bd6b8ac31348d55bbe453e676d80764ca897e0933023ef9373189c2ac1",
    "chfull": "46e943ea674f87c60eb944615ddb8b8c13f83dc2ae55ffe4c7cac61ba28b814d",
    "resolver": "23733948c4e0d89bab70f82c30e927ae9101c1089db80680e8fb8b39f8156efe",
    "helper": "12c8dd49b28954ba0b3626d45c6192f516181e3ccd7708064de03e7861a296f2",
    "wrapper": "a30e207a78cd93de77074ad7172793f5f7f442ce4a0a471f8d496fe9ae8defbd",
}
WINDOWS = (
    (0x639FB080, 0xD0, "resolver"),
    (0x639FD6F4, 0xC8, "helper"),
    (0x639FD7CC, 0x290, "wrapper"),
)
# (create-channel field offset, AVC field offset, byte width)
ALIGN = ((0x00,0x00,4),(0x04,0x08,4),(0x08,0x0C,4),
         (0x10,0x14,4),(0x14,0x18,4),(0x18,0x04,2),(0x1A,0x06,2))

def need(ok: bool, msg: str) -> None:
    if not ok:
        raise ValueError(msg)

def sha(blob: bytes) -> str:
    return hashlib.sha256(blob).hexdigest()

def u16(blob: bytes, off: int) -> int:
    return struct.unpack_from("<H", blob, off)[0]

def audit(path: Path) -> None:
    data = path.read_bytes()
    need(len(data) == IMAGE_SIZE, f"image size mismatch: {len(data)}")
    digest = sha(data)
    need(digest == IMAGE_SHA256, f"wrong target image SHA-256: {digest}")

    avc = AVC_PA - PA_BASE
    ch = CH_PA - PA_BASE
    avc4k = data[avc:avc + 6*AVC_STRIDE]
    chfull = data[ch:ch + CH_ROWS*CH_STRIDE]
    ch4k = data[ch + 0x1C:ch + 0x1C + 6*CH_STRIDE]
    need(sha(avc4k) == EXPECTED["avc4k"], "six-row AVC hash mismatch")
    need(sha(ch4k) == EXPECTED["ch4k"], "six-record create-channel hash mismatch")
    need(sha(chfull) == EXPECTED["chfull"], "full create-channel hash mismatch")

    need(struct.unpack_from("<I", data, avc + AVC_SENTINEL*AVC_STRIDE)[0] == 0x16,
         "AVC sentinel is not at expected index 148")
    stock_profile = bytes.fromhex("64 33 01 00 05 07")
    channel_signature = bytes.fromhex("00 01 01 03 05 07")
    for i in range(6):
        a = avc + i*AVC_STRIDE
        c = ch + i*CH_STRIDE + 0x1C
        need(struct.unpack_from("<I",data,a)[0] == 4, f"AVC row {i}: wrong type")
        need((u16(data,a+4),u16(data,a+6)) == (3840,2160), f"AVC row {i}: wrong raster")
        need(data[a+0x25:a+0x2B] == stock_profile, f"AVC row {i}: stock profile differs")
        need(data[c:c+6] == channel_signature, f"channel row {i}: stock signature differs")

    # First 93 entries align across the two table families, field for field.
    for i in range(93):
        a, c = avc + i*AVC_STRIDE, ch + i*CH_STRIDE
        for co, ao, size in ALIGN:
            need(data[c+co:c+co+size] == data[a+ao:a+ao+size],
                 f"cross-table row {i} mismatch: CH+{co:#x} vs AVC+{ao:#x}")

    # Pin the exact-target consumer code so an image/version or code shift fails closed.
    for va, size, key in WINDOWS:
        off = va - VA_BASE
        need(sha(data[off:off+size]) == EXPECTED[key], f"{key} code window hash mismatch")

    print("PASS: exact ZV-E10 2.03 av-cam.bin identity")
    print(f"PASS: AVC rows 0-5 are 3840x2160/type 4; sentinel at row {AVC_SENTINEL}")
    print("PASS: create-channel table has 168 records; first six are the 4K format prefix")
    print("PASS: first 93 indices align across AVC and create-channel table fields")
    print("PASS: exact-target AVC resolver, channel helper, and wrapper code windows")
    print("LIMIT: menu-state-to-row mapping and actual 4:2:2 recording remain unverified.")
    print("LIMIT: read-only offline audit; no camera or firmware data was modified.")

def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("av_cam_bin", type=Path)
    args = p.parse_args()
    try:
        audit(args.av_cam_bin)
    except (OSError, ValueError, struct.error) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
