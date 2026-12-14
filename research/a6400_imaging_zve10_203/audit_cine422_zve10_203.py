#!/usr/bin/env python3
"""Read-only structural audit for Sony ZV-E10 2.03 Cine422 4K and HD tables."""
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
    "hdavc": "a3124aa152775c141e7920394c556f63151c7e2feb577682d3ce417711989ed1",
    "hdch": "bee610ebc9c56658e7c46da08e5b31b0c8c9563444a41b9c5142d737aac894be",
    "hdprofiles": "23b7a6a4ff0d36ed507a5475cc1f28a9b8dce1ff8cde2ef8ed1cc682d14c22a7",
    "hdchannels": "97bf25d4be8a77f7d48537484faf23d88833927e4e2d0305373c38ad4808fafc",
    "resolver": "23733948c4e0d89bab70f82c30e927ae9101c1089db80680e8fb8b39f8156efe",
    "helper": "12c8dd49b28954ba0b3626d45c6192f516181e3ccd7708064de03e7861a296f2",
    "wrapper": "a30e207a78cd93de77074ad7172793f5f7f442ce4a0a471f8d496fe9ae8defbd",
    "dispatch_entry": "c7e18507e1e9f73667d6c71524d3f8835cef6c4bb156cefa096e0a4c2e97ef2b",
    "dispatch_body": "49c747a89eeba2973c9468115c92b2cc916d3c0d6baf67c8dae0ee9230fde0d0",
    "writer0": "1a4c34b6b36c429e22f66ed0103c0526acfc60b6eae80e047cd1d00a3a0f6ca7",
    "writer1": "79ec163f60694e1efff301cf6e135715ff71844000ec04944cefca11cd9cdb54",
    "writer2": "7f7bbaee4e3edaf75796adb154b4e324d0f7dbe87b9bb3a65b61db4630b4ccbc",
    "writer3": "946b63a79df927d2ab824aab63c83ec1638038755637e3cae0b4dd1ca2afa08e",
    "writer4": "f3de819f3598952644ab3a5da06aa0e0fd0798e1d8830866ea4afa3819fdc3a5",

}
WINDOWS = (
    (0x639FB080, 0xD0, "resolver"),
    (0x639FD6F4, 0xC8, "helper"),
    (0x639FD7CC, 0x290, "wrapper"),
    (0x63C7BFA6, 0x8, "dispatch_entry"),
    (0x63C81B58, 0x100, "dispatch_body"),
    (0x63684A28, 0x54, "writer0"),
    (0x63684820, 0x54, "writer1"),
    (0x63684618, 0x54, "writer2"),
    (0x63684410, 0x54, "writer3"),
    (0x63684208, 0x54, "writer4"),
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

    # Exact-target ordinary 1920x1080 progressive AVC candidates with quality key 13.
    hd_rows = (10, 11, 12, 13, 14)
    hd_selector_keys = (0, 1, 2, 3, 5)
    hdavc = b"".join(data[avc+i*AVC_STRIDE:avc+(i+1)*AVC_STRIDE] for i in hd_rows)
    hdch = b"".join(data[ch+i*CH_STRIDE:ch+(i+1)*CH_STRIDE] for i in hd_rows)
    hdprofiles = b"".join(data[avc+i*AVC_STRIDE+0x25:avc+i*AVC_STRIDE+0x2B] for i in hd_rows)
    hdchannels = b"".join(data[ch+i*CH_STRIDE+0x1C:ch+i*CH_STRIDE+0x22] for i in hd_rows)
    need(sha(hdavc) == EXPECTED["hdavc"], "HD AVC rows 10-14 hash mismatch")
    need(sha(hdch) == EXPECTED["hdch"], "HD create-channel rows 10-14 hash mismatch")
    need(sha(hdprofiles) == EXPECTED["hdprofiles"], "HD AVC profile fields hash mismatch")
    need(sha(hdchannels) == EXPECTED["hdchannels"], "HD create-channel format fields hash mismatch")
    hd_channel_signature = bytes.fromhex("00 01 01 03 05 07")
    for i, selector_key in zip(hd_rows, hd_selector_keys):
        a, c = avc+i*AVC_STRIDE, ch+i*CH_STRIDE
        need(struct.unpack_from("<I", data, a)[0] == 4, f"HD AVC row {i}: wrong type")
        need((u16(data,a+4),u16(data,a+6)) == (1920,1080), f"HD AVC row {i}: wrong raster")
        need(struct.unpack_from("<I",data,a+0x08)[0] == 0xFFFFFFFF, f"HD AVC row {i}: wrong match key")
        need(struct.unpack_from("<I",data,a+0x0C)[0] == selector_key, f"HD AVC row {i}: unexpected selector key")
        need(struct.unpack_from("<I",data,a+0x10)[0] == 0, f"HD AVC row {i}: wrong scan/mode key")
        need(struct.unpack_from("<I",data,a+0x14)[0] == 13, f"HD AVC row {i}: wrong quality key")
        expected_profile = bytes.fromhex("64 2A 01 00 05 07") if i in (10,11) else bytes.fromhex("64 29 01 00 05 07")
        need(data[a+0x25:a+0x2B] == expected_profile, f"HD AVC row {i}: stock level/profile differs")
        need(data[c+0x1C:c+0x22] == hd_channel_signature, f"HD channel row {i}: stock format differs")
        for co, ao, size in ALIGN:
            need(data[c+co:c+co+size] == data[a+ao:a+ao+size],
                 f"HD cross-table row {i} mismatch: CH+{co:#x} vs AVC+{ao:#x}")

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
    print("PASS: exact ordinary 1080p AVC rows 10-14 (1920x1080, quality 13) and matching create-channel records")
    print("PASS: five HD row/profile/channel hashes and per-row cross-table field matches")
    print("PASS: first 93 indices align across AVC and create-channel table fields")
    print("PASS: exact-target AVC resolver, channel helper, and wrapper code windows")
    print("PASS: CODEC V stream-profile dispatcher and five profile-writer code windows")
    print("LIMIT: runtime menu-state-to-row selection, selector-key meanings, and actual 4:2:2 recording remain unverified.")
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
