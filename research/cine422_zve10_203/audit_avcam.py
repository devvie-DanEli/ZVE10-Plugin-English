#!/usr/bin/env python3
"""Read-only static audit of Sony ZV-E10 FW 2.03 av-cam.bin for Cine422 research.

This is a research validator only. It does not patch, write, deploy, or contact a camera.
"""
from __future__ import annotations

import argparse
import hashlib
import struct
import sys
from pathlib import Path

EXPECTED_SIZE = 17_289_388
EXPECTED_SHA256 = "bc6cba98c1ce5ef9c7692b9701ed855c25958d285a646ef90dc3fdf398f5c4fa"
ORIL_DATA_VA = 0x64560700
ORIL_DATA_SIZE = 0x000D7A20
PA_FILE_BASE = 0x035C6000
VA_FILE_BASE = 0x635C6000

ROW_BASE_PA = 0x03E8A620
ROW_STRIDE = 0x64
CH_STRIDE = 0x28
CH_TABLE_BASE_PA = 0x03E8EFA4
CH_TABLE_COUNT = 0xA8
CH_PROFILE_OFFSET = 0x1C
CH_GEOMETRY_OFFSET = 0x18
CH4_BASE_PA = CH_TABLE_BASE_PA + CH_PROFILE_OFFSET
CHHD_FIRST_INDEX = 10
CHHD_BASE_PA = CH_TABLE_BASE_PA + CHHD_FIRST_INDEX * CH_STRIDE + CH_PROFILE_OFFSET

APL0_STOCK = bytes.fromhex("01 3b 04 2b 1a d8 e6 4b")
APL0_CANDIDATE_PATCH = bytes.fromhex("00 2b 1b d0 01 23 17 e0")
CHROMA_STOCK = bytes.fromhex("00 23 e3 61")
INPUT_WIDTH_STOCK = bytes.fromhex(
    "84 f8 20 60 84 f8 21 60 e3 61 02 23 84 f8 22 60 "
    "84 f8 23 30 d5 f8 b0 77 00 2f"
)
INPUT_WIDTH_CANDIDATE_PATCH = bytes.fromhex(
    "26 62 d5 f8 b0 77 00 2f 08 bf 5b 00 e3 61 02 23 "
    "84 f8 23 30 00 2f 00 bf 00 bf"
)


def pa_to_offset(pa: int) -> int:
    return pa - PA_FILE_BASE


def va_to_offset(va: int) -> int:
    return va - VA_FILE_BASE


def all_offsets(blob: bytes, needle: bytes) -> list[int]:
    out: list[int] = []
    start = 0
    while True:
        pos = blob.find(needle, start)
        if pos < 0:
            return out
        out.append(pos)
        start = pos + 1


def u32(blob: bytes, off: int) -> int:
    if off < 0 or off + 4 > len(blob):
        raise ValueError(f"u32 read out of bounds at {off:#x}")
    return struct.unpack_from("<I", blob, off)[0]


def check_exact(blob: bytes, off: int, expected: bytes, label: str) -> None:
    actual = blob[off : off + len(expected)]
    if actual != expected:
        raise ValueError(
            f"{label} mismatch at file offset {off:#x}: "
            f"expected {expected.hex()}, got {actual.hex()}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("av_cam", type=Path, help="path to the extracted av-cam.bin")
    args = parser.parse_args()

    blob = args.av_cam.read_bytes()
    digest = hashlib.sha256(blob).hexdigest()
    print(f"file_size={len(blob)}")
    print(f"sha256={digest}")
    if len(blob) != EXPECTED_SIZE or digest != EXPECTED_SHA256:
        print("REFUSED: this is not the pinned ZV-E10 FW 2.03 image.", file=sys.stderr)
        return 2

    if blob[4:8] != b"ORIL" or u32(blob, 8) != 4:
        raise ValueError("unexpected ORIL magic/version")
    data_va = u32(blob, 0xB8)
    data_size = u32(blob, 0xBC)
    print(f"oril_magic={blob[4:8].decode('ascii')}")
    print(f"oril_version={u32(blob, 8)}")
    print(f"oril_data_va={data_va:#010x}")
    print(f"oril_data_size={data_size:#010x}")
    if (data_va, data_size) != (ORIL_DATA_VA, ORIL_DATA_SIZE):
        raise ValueError("ORIL data segment differs from the pinned target")

    row_off = pa_to_offset(ROW_BASE_PA)
    print(f"encoder_row_base_pa={ROW_BASE_PA:#010x}")
    print(f"encoder_row_base_va={VA_FILE_BASE + row_off:#010x}")
    print("hd_rows:")
    for row in range(10, 15):
        off = row_off + row * ROW_STRIDE
        typ = u32(blob, off)
        size = u32(blob, off + 4)
        frame = u32(blob, off + 0x0C)
        quality = u32(blob, off + 0x14)
        mn = u32(blob, off + 0x1C)
        idr = u32(blob, off + 0x20)
        profile = u32(blob, off + 0x24)
        if size != 0x04380780:
            raise ValueError(f"HD row {row} is not 1920x1080: {size:#x}")
        print(
            f"  row={row} type={typ} raster=1920x1080 frame={frame} "
            f"quality={quality} mn={mn:#010x} idr={idr:#010x} "
            f"profile={profile:#010x}"
        )

    print("create_ch_table_consumer:")
    # The target's config_create_ch_param path resolves this exact 0x28-stride
    # array. LDR r7,[pc,#0x2d8] at file offset 0x437824 loads a PC-relative
    # delta; ADD r7,pc at 0x437838 resolves it to the full record base.
    consumer_ldr = 0x437824
    consumer_add = 0x437838
    if struct.unpack_from("<H", blob, consumer_ldr)[0] != 0x4FB6:
        raise ValueError("config_create_ch_param table-base LDR signature mismatch")
    if struct.unpack_from("<H", blob, consumer_add)[0] != 0x447F:
        raise ValueError("config_create_ch_param table-base ADD-PC signature mismatch")
    pool_off = ((consumer_ldr + 4) & ~3) + ((0x4FB6 & 0xFF) * 4)
    table_target = u32(blob, pool_off) + ((consumer_add + 4) & ~3)
    table_off = pa_to_offset(CH_TABLE_BASE_PA)
    if table_target != table_off:
        raise ValueError(
            f"create_ch consumer table target mismatch: expected {table_off:#x}, got {table_target:#x}"
        )
    check_exact(blob, 0x4377CC, bytes.fromhex("2d e9 f0 43"),
                "config_create_ch_param Thumb function entry")
    check_exact(blob, 0x437980,
                bytes.fromhex("08 f1 01 08 28 36 b8 f1 a8 0f 85 d1"),
                "config_create_ch_param 0x28-stride / 0xA8-entry scan loop")
    if table_off + CH_TABLE_COUNT * CH_STRIDE > len(blob):
        raise ValueError("create_ch table extent falls outside pinned firmware")
    print(
        f"  full_table_pa={CH_TABLE_BASE_PA:#010x} file_offset={table_off:#x} "
        f"count={CH_TABLE_COUNT} stride={CH_STRIDE:#x} PASS"
    )
    print(
        f"  consumer_table_target={table_target:#x} LDR@{consumer_ldr:#x} "
        f"ADD_PC@{consumer_add:#x} PASS"
    )
    print("  consumer_loop=168 records, increment=0x28 PASS")

    # The selected record index is then passed to the target's 16-byte
    # ImageSizeInfo/encoder descriptor builder at 0x4376F4. This helper
    # independently resolves the same full table base.
    helper_entry = 0x4376F4
    helper_ldr = 0x437736
    helper_add = 0x43773A
    helper_pool = 0x4377C4
    check_exact(blob, helper_entry,
                bytes.fromhex("f0 b5 87 b0 07 46 0e 46 15 46 1c 46"),
                "create_ch record-to-descriptor helper entry")
    check_exact(blob, helper_ldr, bytes.fromhex("23 4b"), "descriptor helper table LDR")
    check_exact(blob, helper_add, bytes.fromhex("7b 44"), "descriptor helper ADD PC")
    helper_literal = u32(blob, helper_pool)
    # For this Thumb high-register ADD r3,PC, PC is current instruction + 4
    # (unaligned here); LDR-literal's own pool address is word aligned.
    helper_target = helper_literal + helper_add + 4
    if helper_target != table_off:
        raise ValueError(
            f"descriptor helper table target mismatch: expected {table_off:#x}, got {helper_target:#x}"
        )
    check_exact(blob, 0x437740,
                bytes.fromhex("03 f1 18 02 1b 8b 23 80"),
                "descriptor helper copies record width at +0x18")
    check_exact(blob, 0x437778,
                bytes.fromhex("28 22 13 4b 7b 44 02 fb"),
                "descriptor helper indexes the same table by 0x28")
    helper_calls = (
        (0x437906, bytes.fromhex("ff f7 f5 fe")),
        (0x43794C, bytes.fromhex("ff f7 d2 fe")),
        (0x4379B4, bytes.fromhex("ff f7 9e fe")),
        (0x437A14, bytes.fromhex("ff f7 6e fe")),
    )
    for site, signature in helper_calls:
        check_exact(blob, site, signature, f"config_create_ch_param call to descriptor helper at {site:#x}")
    print(
        f"  descriptor_helper={helper_entry:#x} LDR@{helper_ldr:#x} "
        f"ADD_PC@{helper_add:#x} target={helper_target:#x} PASS"
    )
    print("  selected record index reused by descriptor helper at all four callsites: PASS")

    # Verify the AVC configuration-row selector in
    # create_imola_enc_start_param() (enc/imola_enc_param.cpp).
    avc_selector_entry = 0x435080
    avc_selector_ldr = 0x4350B2
    avc_selector_add = 0x4350B8
    check_exact(blob, avc_selector_entry,
                bytes.fromhex("2d e9 f0 43 04 46 00 f5 dc 60 89 b0"),
                "create_imola_enc_start_param Thumb entry")
    check_exact(blob, avc_selector_ldr, bytes.fromhex("df f8 04 59"),
                "AVC start-param table LDR.W")
    check_exact(blob, avc_selector_add, bytes.fromhex("7d 44"),
                "AVC start-param table ADD PC")
    avc_pool = ((avc_selector_ldr + 4) & ~3) + 0x904
    avc_table_target = u32(blob, avc_pool) + avc_selector_add + 4
    avc_table_off = pa_to_offset(ROW_BASE_PA)
    if avc_table_target != avc_table_off:
        raise ValueError(
            f"AVC start-param table target mismatch: expected {avc_table_off:#x}, got {avc_table_target:#x}"
        )
    check_exact(blob, 0x435140, bytes.fromhex("64 22"),
                "AVC table row stride immediate 0x64")
    check_exact(blob, 0x4351CC, bytes.fromhex("64 35"),
                "AVC table row pointer increment 0x64")
    check_exact(blob, 0x4350BE,
                bytes.fromhex("d4 f8 f8 16 8a 42 40 f0 81 80 "
                              "35 f8 12 1c b4 f8 ee 26 91 42"),
                "AVC selector compares config type and row fields")
    check_exact(blob, 0x435148, bytes.fromhex("c4 f8 e0 37"),
                "AVC selector stores selected row pointer at this+0x7e0")
    check_exact(blob, 0x43782A, bytes.fromhex("fd f7 29 fc"),
                "action_open_command calls create_imola_enc_start_param")
    check_exact(blob, 0x43512E, bytes.fromhex("df f8 90 38 7b 44"),
                "AVC selector overwrite-config diagnostic reference")
    check_exact(blob, 0x43516A, bytes.fromhex("df f8 68 38 7b 44"),
                "AVC selector found-index diagnostic reference")
    print(
        f"  config_start_param_avc_table={ROW_BASE_PA:#010x} "
        f"selector={avc_selector_entry:#x} stride=0x64 PASS"
    )
    print("  action_open_command invokes the AVC-row selector before create_ch scan: PASS")
    print("  selected AVC row pointer is retained in encoder state +0x7e0: PASS")
    print("  Source values populating state selector fields remain a separate trace requirement.")

    # create_imola_enc_start_param first copies the entire 0x88-byte
    # IMOLA open request to encoder-object+0x6e4. The fields compared above
    # therefore come directly from request bytes, not a separate hidden
    # selector-state writer.
    check_exact(
        blob, avc_selector_entry,
        bytes.fromhex("2d e9 f0 43 04 46 00 f5 dc 60 89 b0 "
                      "88 22 04 30 00 26 88 46 ed f0 aa e9"),
        "AVC selector request copy: this+0x6e4 <- request[0:0x88]"
    )
    request_compare_sites = (
        (0x4350BE, bytes.fromhex("d4 f8 f8 16 8a 42 40 f0 81 80"),
         "row type vs request+0x14 stream type"),
        (0x4350C8, bytes.fromhex("35 f8 12 1c b4 f8 ee 26 91 42"),
         "row height vs request+0x0a"),
        (0x4350D4, bytes.fromhex("35 f8 14 1c b4 f8 ec 26 91 42"),
         "row width vs request+0x08"),
        (0x4350E0, bytes.fromhex("55 f8 0c 1c d4 f8 04 27 91 42"),
         "row frame enum vs request+0x20"),
        (0x4350EC, bytes.fromhex("55 f8 08 1c d4 f8 00 27 91 42"),
         "row progressive flag vs request+0x1c"),
        (0x4350F8, bytes.fromhex("55 f8 04 1c d4 f8 18 27 91 42"),
         "row quality enum vs request+0x34"),
        (0x435104, bytes.fromhex("55 f8 10 2c b2 f1 ff 3f"),
         "row recording-format ID/wildcard vs request+0x18")
    )
    for site, signature, label in request_compare_sites:
        check_exact(blob, site, signature, label)
    print("  selector input mapping: stream type, width, height, rec-format ID, progressive, frame enum, quality: PASS")

    # The selected AVC row is then copied into the encoder start segment.
    check_exact(blob, 0x4347C0,
                bytes.fromhex("01 23 84 f8 8b 30 d5 f8 88 37 00 26 28 46 "
                              "c4 f8 8c 60 c4 f8 90 30 b0 f3 60 f8"),
                "create_imola_enc_start_segment entry and selected-row setup")
    check_exact(blob, 0x4347E0,
                bytes.fromhex("d5 f8 e0 37 00 2b 00 f0 e5 83 1b 7f 84 f8 94 30"),
                "start segment rejects null selection and copies profile byte")
    check_exact(blob, 0x4347F4,
                bytes.fromhex("db 8b a4 f8 98 30 d5 f8 e0 37 1b 8c a4 f8 9a 30"),
                "start segment copies selected row M/N and IDR/SL fields")
    check_exact(blob, 0x43482C,
                bytes.fromhex("d5 f8 e0 37 93 f8 23 30 84 f8 9d 30 "
                              "d5 f8 e0 37 93 f8 24 30 84 f8 9e 30"),
                "start segment copies additional profile controls")
    print("  selected AVC row +0x7e0 is consumed to build encoder start segment: PASS")

    # Reproduce the selector's exact primary row-key comparisons against
    # the copied request fields for known 4K and HD request combinations.
    # This is a static comparison model, not execution of the full firmware.
    def selector_key_matches(stream_type, width, height, rec_format, progressive, frame, quality):
        matches = []
        for row_index in range(148):
            row = avc_table_off + row_index * ROW_STRIDE
            row_type = u32(blob, row + 0x00)
            row_width, row_height = struct.unpack_from("<HH", blob, row + 0x04)
            row_rec_format = u32(blob, row + 0x08)
            row_frame = u32(blob, row + 0x0C)
            row_progressive = u32(blob, row + 0x10)
            row_quality = u32(blob, row + 0x14)
            if (row_type == stream_type and row_width == width and row_height == height
                    and (row_rec_format == 0xFFFFFFFF or row_rec_format == (rec_format & 0xFFFFFFFF))
                    and row_frame == frame and row_progressive == progressive and row_quality == quality):
                matches.append(row_index)
        return matches

    expected_request_rows = (
        (4, 3840, 2160, -1, 0, 2, 11, 0),
        (4, 3840, 2160, -1, 0, 3, 11, 1),
        (4, 3840, 2160, -1, 0, 5, 11, 4),
        (4, 3840, 2160, -1, 0, 2, 12, 2),
        (4, 3840, 2160, -1, 0, 3, 12, 3),
        (4, 3840, 2160, -1, 0, 5, 12, 5),
        (5, 3840, 2160, -1, 0, 2, 11, 37),
        (5, 3840, 2160, -1, 0, 3, 11, 39),
        (5, 3840, 2160, -1, 0, 5, 11, 41),
        (5, 3840, 2160, -1, 0, 2, 12, 38),
        (5, 3840, 2160, -1, 0, 3, 12, 40),
        (5, 3840, 2160, -1, 0, 5, 12, 42),
        (4, 1920, 1080, -1, 0, 0, 13, 10),
        (4, 1920, 1080, -1, 0, 1, 13, 11),
        (4, 1920, 1080, -1, 0, 2, 13, 12),
        (4, 1920, 1080, -1, 0, 3, 13, 13),
        (4, 1920, 1080, -1, 0, 5, 13, 14),
    )
    for stream_type, width, height, rec_format, progressive, frame, quality, expected_row in expected_request_rows:
        found = selector_key_matches(
            stream_type, width, height, rec_format, progressive, frame, quality
        )
        if found != [expected_row]:
            raise ValueError(
                f"selector request (type={stream_type}, {width}x{height}, frame={frame}, "
                f"quality={quality}) expected row {expected_row}, found {found}"
            )
    print("  request-key model: 4K type-4 quality 11/12, type-5 quality 11/12, HD type-4 quality 13: 17 unique matches PASS")
    print("  Type-5 is recorded as stream-type ID 5 only; its public format/menu label remains unresolved.")

    # The encoder stream-type guards distinguish AVC, HEVC, and MPEG-2.
    # Stream type 5 takes the explicit successful branch in the AVC guard.
    avc_guard = 0x7E489A
    hevc_guard = 0x7E48CC
    mpeg2_guard = 0x7E4882
    check_exact(
        blob, avc_guard,
        bytes.fromhex("d0 f8 f8 06 01 28 13 d0 78 b1 04 28 0d d0 "
                      "05 28 0b d0 08 28 09 d0 11 28 07 d0 "
                      "10 28 07 d0 a0 f1 14 02 50 42 40 eb "
                      "02 00 70 47 01 20 70 47 01 20 70 47"),
        "AVC stream-type classifier (accepts type ID 5)")
    check_exact(
        blob, hevc_guard,
        bytes.fromhex("d0 f8 f8 06 0e 28 09 d0 13 28 07 d0 "
                      "12 28 07 d0 a0 f1 15 01 48 42 40 eb "
                      "01 00 70 47 01 20 70 47 01 20 70 47"),
        "HEVC stream-type classifier (type ID 5 falls through to false)")
    check_exact(
        blob, mpeg2_guard,
        bytes.fromhex("d0 f8 f8 06 06 28 05 d0 a0 f1 07 03 "
                      "58 42 40 eb 03 00 70 47 01 20 70 47"),
        "MPEG-2 stream-type classifier (type ID 5 falls through to false)")
    check_exact(blob, 0x4350A6, bytes.fromhex("f3 af fb f8"),
                "AVC selector calls AVC stream-type classifier")
    check_exact(blob, 0x4347D6, bytes.fromhex("f3 b0 f8 60"),
                "encoder start-segment calls AVC stream-type classifier")
    print("  stream type 5 -> AVC classifier true; HEVC false; MPEG-2 false: PASS")
    print("  Public XAVC/container/menu label for stream type 5 remains unresolved.")

    # The selector has a second, reduced-key fallback pass over the same
    # 148-row AVC table. It matches type (+0x00) and one u16 (+0x06), then
    # persists the selected row pointer into this+0x7e0.
    fallback_ldr = 0x435224
    fallback_add = 0x435228
    fallback_pool = 0x4359E4
    check_exact(blob, fallback_ldr, bytes.fromhex("df f8 bc 67"),
                "AVC fallback-scan table LDR.W")
    check_exact(blob, fallback_add, bytes.fromhex("7e 44"),
                "AVC fallback-scan table ADD PC")
    fallback_target = u32(blob, fallback_pool) + fallback_add + 4
    if fallback_target != avc_table_off:
        raise ValueError(
            f"AVC fallback scan table target mismatch: expected {avc_table_off:#x}, got {fallback_target:#x}"
        )
    check_exact(blob, 0x43522A,
                bytes.fromhex("f2 58 16 2a d7 d1"),
                "AVC fallback scan sentinel loop")
    check_exact(blob, 0x435236,
                bytes.fromhex("d4 f8 f8 16 8a 42 23 d1 f2 18 "
                              "d1 88 b4 f8 ee 26 91 42 1d d1"),
                "AVC fallback scan reduced type/frame selector")
    check_exact(blob, 0x435280, bytes.fromhex("c4 f8 e0 57"),
                "AVC fallback selected-row pointer store at +0x7e0")

    avc_sentinel_index = 148
    for index in range(avc_sentinel_index):
        row_off = avc_table_off + index * ROW_STRIDE
        if u32(blob, row_off) == 0x16:
            raise ValueError(f"AVC table ended early at row {index}")
    sentinel_off = avc_table_off + avc_sentinel_index * ROW_STRIDE
    if u32(blob, sentinel_off) != 0x16:
        raise ValueError("AVC table sentinel missing at expected row 148")
    avc_table_hash = hashlib.sha256(
        blob[avc_table_off:avc_table_off + avc_sentinel_index * ROW_STRIDE]
    ).hexdigest()
    if avc_table_hash != "625f04ebc8655c5f65489ea984aa156d7d2f71559ea9cd663edfcbb88d61d840":
        raise ValueError(f"AVC selector table hash mismatch: {avc_table_hash}")
    print("  fallback selector scans the same AVC table with type/+0x06 reduced key: PASS")
    print("  AVC config table entries=148, first sentinel=0x16 at index 148: PASS")
    print(f"  AVC selector table SHA-256={avc_table_hash} PASS")

    # Separate type-5 4K rows (37..42) share the same raster/profile bytes
    # as type-4 rows (0..5) but carry different GOP/selector metadata. They
    # are deliberately inventoried, not patched, until their mode semantics
    # and runtime selection state are understood.
    type5_rows = []
    for index in range(37, 43):
        row_off = avc_table_off + index * ROW_STRIDE
        if u32(blob, row_off) != 5 or u32(blob, row_off + 4) != 0x08700F00:
            raise ValueError(f"secondary 4K AVC row {index} type/raster mismatch")
        check_exact(blob, row_off + 0x25, bytes.fromhex("64 33 01 00 05 07"),
                    f"secondary type-5 4K AVC profile row {index}")
        record_off = table_off + index * CH_STRIDE
        if u32(blob, record_off + CH_GEOMETRY_OFFSET) != 0x08700F00:
            raise ValueError(f"secondary 4K create_ch record {index} raster mismatch")
        check_exact(blob, record_off + CH_PROFILE_OFFSET,
                    bytes.fromhex("00 01 01 03 05 07"),
                    f"secondary type-5 4K create_ch signature record {index}")
        key = (
            u32(blob, row_off + 0x00),
            u32(blob, row_off + 0x08),
            u32(blob, row_off + 0x0C),
            u32(blob, row_off + 0x10),
            u32(blob, row_off + 0x14),
            u32(blob, row_off + 0x04),
        )
        matches = []
        for candidate_index in range(CH_TABLE_COUNT):
            candidate = table_off + candidate_index * CH_STRIDE
            candidate_key = (
                u32(blob, candidate + 0x00),
                u32(blob, candidate + 0x04),
                u32(blob, candidate + 0x08),
                u32(blob, candidate + 0x0C),
                u32(blob, candidate + 0x10),
                u32(blob, candidate + CH_GEOMETRY_OFFSET),
            )
            if candidate_key == key:
                matches.append(candidate_index)
        if matches != [index]:
            raise ValueError(
                f"type-5 4K AVC row {index} static key does not uniquely match create_ch record {index}: {matches}"
            )
        type5_rows.append(row_off)
    type5_hash = hashlib.sha256(blob[type5_rows[0]:type5_rows[-1] + ROW_STRIDE]).hexdigest()
    if type5_hash != "0117cb3b502bab5b3ee6607eed29cc808393a456de60f7ee29e07a851d066a59":
        raise ValueError(f"type-5 4K AVC row 37..42 hash mismatch: {type5_hash}")
    type5_ch_hash = hashlib.sha256(
        blob[table_off + 37*CH_STRIDE:table_off + 43*CH_STRIDE]
    ).hexdigest()
    if type5_ch_hash != "dfc8e70783304cea8281422e58d17ee3fd35b87bffe7d59710476df929de5f5d":
        raise ValueError(f"type-5 4K create_ch region hash mismatch: {type5_ch_hash}")
    print("  type-5 4K rows 37..42 and create_ch records 37..42: stock raster/profile and unique static keys PASS")
    print(f"  type-5 AVC rows SHA-256={type5_hash}; create_ch SHA-256={type5_ch_hash}")
    print("  type-5 row semantics are unresolved; no candidate profile is written for this family.")

    # Verify sfmc_enc_codec_video::open -> image-info field transfer.
    # The helper is passed the PIN_YC_IMAGE_SIZE_INFO pointer in r1 and an
    # output block at open_param+0x3c in r3.
    check_exact(blob, 0x0C8848, bytes.fromhex("2d e9 f0 47"),
                "sfmc_enc_codec_video::open entry")
    check_exact(blob, 0x0C8968,
                bytes.fromhex("17 ab 15 90 20 46 fd f7 d9 ff"),
                "open passes ImageSizeInfo to metadata helper")
    check_exact(blob, 0x0C6924, bytes.fromhex("2d e9 f0 43"),
                "YC ImageSizeInfo to IMOLA open-param substructure helper entry")
    check_exact(blob, 0x0C6958,
                bytes.fromhex("91 f8 2f 30 02 2b 04 d0 03 2b 02 d0 01 2b 18 bf 00 23 a3 61"),
                "YC compression byte +0x2f normalized to 0..3 at output +0x18")
    check_exact(blob, 0x0C696C,
                bytes.fromhex("91 f8 36 30 03 b1 01 23 63 61 00 23 e3 61"),
                "YC depth-related byte +0x36 collapsed to boolean; chroma field zeroed")
    codec_metadata_labels = (
        (0x0C760A, 0x0C7610, 0x0C789C, 0x95EF6A,
         bytes.fromhex("23 6d"), "input_image_bit_depth", 0x50),
        (0x0C763C, 0x0C7642, 0x0C78A0, 0x95EF9F,
         bytes.fromhex("63 6d"), "input_image_compress", 0x54),
        (0x0C766E, 0x0C7674, 0x0C78A4, 0x95EFD4,
         bytes.fromhex("a3 6d"), "input_image_chroma", 0x58),
    )
    for ldr, add, pool, expected_string, field_load, label, field_offset in codec_metadata_labels:
        literal = u32(blob, pool)
        resolved = literal + add + 4  # Thumb high-register ADD reads PC = insn + 4.
        if resolved != expected_string:
            raise ValueError(
                f"{label} diagnostic-string target mismatch: {resolved:#x}"
            )
        check_exact(blob, ldr + 4, bytes.fromhex("7b 44"),
                    f"{label} diagnostic ADD-PC")
        check_exact(blob, add + 4, field_load,
                    f"{label} diagnostic field load at +{field_offset:#x}")
    print("  open_param diagnostic labels/field offsets +0x50/+0x54/+0x58: PASS (independent reader check)")
    print("  ImageSizeInfo byte +0x36 -> open-param flag 0/1, not numeric 8/10/12 depth: PASS")
    print("  ImageSizeInfo byte +0x2f -> compression enum 0..3; open input_image_chroma field is set to 0: PASS")
    print("  Meanings of source +0x36 and input_image_chroma=0 are not proven to represent physical bit depth or 4:2:2.")
    print("  This does not establish the actual YC sample precision or 4:2:2 producer format.")

    print("create_ch_geometry_and_signatures:")
    create_ch_geometries = {}
    for label, first_index, nrows, expected_geometry in (
        ("4k", 0, 6, 0x08700F00),
        ("hd", CHHD_FIRST_INDEX, 5, 0x04380780),
    ):
        geometries = []
        for index in range(nrows):
            record = table_off + (first_index + index) * CH_STRIDE
            signature_off = record + CH_PROFILE_OFFSET
            if blob[signature_off : signature_off + 6] != bytes.fromhex("00 01 01 03 05 07"):
                raise ValueError(
                    f"{label} create_ch record {first_index + index} signature mismatch"
                )
            geometry = u32(blob, record + CH_GEOMETRY_OFFSET)
            geometries.append(geometry)
            if geometry != expected_geometry:
                raise ValueError(
                    f"{label} create_ch record {first_index + index} geometry mismatch: {geometry:#010x}"
                )
        create_ch_geometries[label] = geometries
        print(
            f"  {label}_records={first_index}..{first_index+nrows-1} "
            f"signature_offset=+{CH_PROFILE_OFFSET:#x} geometry_offset=+{CH_GEOMETRY_OFFSET:#x} "
            f"geometry=" + ", ".join(f"{value:#010x}" for value in geometries) + " PASS"
        )

    # Intermediate 1080p entries 6..9 use a different create_ch signature.
    for index in range(6, 10):
        record = table_off + index * CH_STRIDE
        if u32(blob, record + CH_GEOMETRY_OFFSET) != 0x04380780:
            raise ValueError(f"intermediate HD create_ch record {index} geometry mismatch")
        if blob[record + CH_PROFILE_OFFSET : record + CH_PROFILE_OFFSET + 6] != bytes.fromhex("00 01 01 02 01 07"):
            raise ValueError(f"intermediate HD create_ch record {index} signature mismatch")
    print("  intermediate_HD_records=6..9 geometry=1920x1080 signature=00 01 01 02 01 07 PASS")

    # Exact-target 4K Cine422 encoder/create_ch inventory.
    # The consumer compares each 0x28-byte record against the AVC-derived
    # request fields; this section checks unique row-to-record field matches.
    row4_off = pa_to_offset(ROW_BASE_PA)
    ch4_off = table_off + CH_PROFILE_OFFSET
    for index in range(6):
        row_pa = ROW_BASE_PA + index * ROW_STRIDE
        row_off = row4_off + index * ROW_STRIDE
        record_off = table_off + index * CH_STRIDE
        if u32(blob, row_off) != 4:
            raise ValueError(f"4K AVC row {index} type is not 4")
        if u32(blob, row_off + 4) != 0x08700F00:
            raise ValueError(f"4K AVC row {index} raster is not 3840x2160")
        check_exact(blob, row_off + 0x25, bytes.fromhex("64 33 01 00 05 07"),
                    f"4K stock AVC profile row {index}")
        check_exact(blob, record_off + CH_PROFILE_OFFSET,
                    bytes.fromhex("00 01 01 03 05 07"),
                    f"4K stock create_ch record {index}")

        # Static data correlation only: compare this AVC row's candidate
        # six-field key with all 168 create_ch records. The runtime caller
        # that populates config_create_ch_param's incoming object is still open.
        avc_key = (
            u32(blob, row_off + 0x00),
            u32(blob, row_off + 0x08),
            u32(blob, row_off + 0x0C),
            u32(blob, row_off + 0x10),
            u32(blob, row_off + 0x14),
            u32(blob, row_off + 0x04),
        )
        matches = []
        for candidate_index in range(CH_TABLE_COUNT):
            candidate = table_off + candidate_index * CH_STRIDE
            create_key = (
                u32(blob, candidate + 0x00),
                u32(blob, candidate + 0x04),
                u32(blob, candidate + 0x08),
                u32(blob, candidate + 0x0C),
                u32(blob, candidate + 0x10),
                u32(blob, candidate + CH_GEOMETRY_OFFSET),
            )
            if create_key == avc_key:
                matches.append(candidate_index)
        if matches != [index]:
            raise ValueError(
                f"4K AVC row {index} key does not uniquely content-match create_ch record {index}: {matches}"
            )

    hd_stock_profiles = (
        bytes.fromhex("64 2A 01 00 05 07"),
        bytes.fromhex("64 2A 01 00 05 07"),
        bytes.fromhex("64 29 01 00 05 07"),
        bytes.fromhex("64 29 01 00 05 07"),
        bytes.fromhex("64 29 01 00 05 07"),
    )
    hd_stock_mn = (0x001E0003, 0x00180003, 0x000F0003, 0x000C0003, 0x000C0003)
    hd_stock_idr = (0x0400003C, 0x04000030, 0x0400001E, 0x04000018, 0x04000018)
    for index in range(5):
        avc_row_index = 10 + index
        row_off = row4_off + avc_row_index * ROW_STRIDE
        record_index = CHHD_FIRST_INDEX + index
        record_off = table_off + record_index * CH_STRIDE
        if u32(row_off + 4) != 0x04380780:
            raise ValueError(f"HD AVC row {avc_row_index} raster is not 1920x1080")
        check_exact(blob, row_off + 0x25, hd_stock_profiles[index],
                    f"HD stock AVC profile row {avc_row_index}")
        if u32(blob, row_off + 0x1C) != hd_stock_mn[index]:
            raise ValueError(f"HD AVC row {avc_row_index} stock M/N mismatch")
        if u32(blob, row_off + 0x20) != hd_stock_idr[index]:
            raise ValueError(f"HD AVC row {avc_row_index} stock IDR/SL mismatch")
        if u32(record_off + CH_GEOMETRY_OFFSET) != 0x04380780:
            raise ValueError(f"HD create_ch record {record_index} raster is not 1920x1080")
        check_exact(
            blob, record_off + CH_PROFILE_OFFSET,
            bytes.fromhex("00 01 01 03 05 07"),
            f"HD stock create_ch profile record {record_index}"
        )
        avc_key = (
            u32(blob, row_off + 0x00),
            u32(blob, row_off + 0x08),
            u32(blob, row_off + 0x0C),
            u32(blob, row_off + 0x10),
            u32(blob, row_off + 0x14),
            u32(blob, row_off + 0x04),
        )
        matches = []
        for candidate_index in range(CH_TABLE_COUNT):
            candidate = table_off + candidate_index * CH_STRIDE
            create_key = (
                u32(blob, candidate + 0x00),
                u32(blob, candidate + 0x04),
                u32(blob, candidate + 0x08),
                u32(blob, candidate + 0x0C),
                u32(blob, candidate + 0x10),
                u32(blob, candidate + CH_GEOMETRY_OFFSET),
            )
            if create_key == avc_key:
                matches.append(candidate_index)
        if matches != [record_index]:
            raise ValueError(
                f"HD AVC row {avc_row_index} key does not uniquely content-match create_ch record {record_index}: {matches}"
            )

    print("  HD rows 10..14 stock L4.2/L4.1 profile bytes, M/N, and IDR/SL arrays: PASS")
    print("  HD rows 10..14 are checked independently from the 6K->1080p bypass path.")

    row4_hash = hashlib.sha256(blob[row4_off:row4_off + 6 * ROW_STRIDE]).hexdigest()
    ch4_hash = hashlib.sha256(blob[table_off:table_off + 6 * CH_STRIDE]).hexdigest()
    ch4_signature_hash = hashlib.sha256(
        b"".join(
            blob[table_off + index * CH_STRIDE + CH_PROFILE_OFFSET:
                 table_off + index * CH_STRIDE + CH_PROFILE_OFFSET + 6]
            for index in range(6)
        )
    ).hexdigest()
    chhd_hash = hashlib.sha256(
        blob[table_off + CHHD_FIRST_INDEX * CH_STRIDE:
             table_off + (CHHD_FIRST_INDEX + 5) * CH_STRIDE]
    ).hexdigest()
    if row4_hash != "59030ef69feb6b3f51d23b70eb396c39538c8812ae0c8dd558d15bcb63cb5234":
        raise ValueError(f"4K AVC rows 0..5 hash mismatch: {row4_hash}")
    if ch4_hash != "2b05aa2998744f7e51469720130291d8e4b357d82b6556f9b372921b2f7b1c9b":
        raise ValueError(f"4K create_ch full-record region hash mismatch: {ch4_hash}")
    if ch4_signature_hash != "538e3d2bf1bef1356216a8835a4835c57e1941a5b099d0112a1c2d2249266241":
        raise ValueError(f"4K create_ch signature fields hash mismatch: {ch4_signature_hash}")
    if chhd_hash != "bee610ebc9c56658e7c46da08e5b31b0c8c9563444a41b9c5142d737aac894be":
        raise ValueError(f"HD create_ch full-record region hash mismatch: {chhd_hash}")
    print("cine422_4k_stock_tables:")
    print(f"  avc_rows_pa={ROW_BASE_PA:#010x} va={VA_FILE_BASE + row4_off:#010x} count=6 stride={ROW_STRIDE:#x} raster=3840x2160")
    print(f"  create_ch_table_pa={CH_TABLE_BASE_PA:#010x} signature_pa={CH4_BASE_PA:#010x} "
          f"records=0..5 count=6 stride={CH_STRIDE:#x}")
    print(f"  stock_profile_each=64 33 01 00 05 07 avc_sha256={row4_hash} PASS")
    print(f"  stock_create_ch_full_records_sha256={ch4_hash} signatures_sha256={ch4_signature_hash} PASS")
    print("  AVC rows 0..5 have unique static six-field key matches in create_ch records 0..5: PASS")
    print(f"  HD AVC rows 10..14 have unique static key matches in create_ch records 10..14 full_sha256={chhd_hash}: PASS")
    expected_mn = (
        0x000F0003, 0x000C0003, 0x000F0003,
        0x000C0003, 0x000C0003, 0x000C0003,
    )
    expected_idr = (
        0x0800001E, 0x08000018, 0x0800001E,
        0x08000018, 0x08000018, 0x08000018,
    )
    for index in range(6):
        row = row4_off + index * ROW_STRIDE
        if u32(blob, row + 0x1C) != expected_mn[index]:
            raise ValueError(f"4K AVC row {index} stock M/N word mismatch")
        if u32(blob, row + 0x20) != expected_idr[index]:
            raise ValueError(f"4K AVC row {index} stock IDR/SL word mismatch")
    print("  stock_MN_rows=" + ", ".join(f"{x:#010x}" for x in expected_mn))
    print("  stock_IDR_SL_rows=" + ", ".join(f"{x:#010x}" for x in expected_idr))
    print("  Native 4K stock GOP arrays match reference row-for-row: PASS")
    print("  The create_ch table consumer and row-to-record field matching are verified; encoder/YC output behavior remains unverified.")

    # The helper at 0x6368C924 fills a subrecord at request+0x3c.
    # Its store [r4,#0x1c] therefore writes request+0x58, which the
    # separate IMOLA open_param diagnostic reads as input_image_chroma.
    chroma_va = 0x6368C976
    chroma_off = va_to_offset(chroma_va)
    check_exact(blob, chroma_off, bytes.fromhex("00 23 e3 61"),
                "IMOLA input_image_chroma setter")
    check_exact(blob, va_to_offset(0x6368C924),
                bytes.fromhex("2d e9 f0 43"), "IMOLA input-info builder entry")
    check_exact(blob, va_to_offset(0x6368E848),
                bytes.fromhex("2d e9 f0 47"), "IMOLA open-parameter construction caller")
    check_exact(blob, va_to_offset(0x6368E96E),
                bytes.fromhex("fd f7 d9 ff"), "caller BL to 0x6368C924")
    check_exact(blob, va_to_offset(0x6368E9A4),
                bytes.fromhex("fe f7 2a fb"), "caller BL to 0x6368CFFC diagnostic")
    check_exact(blob, va_to_offset(0x6368CFFC),
                bytes.fromhex("2d e9 f0 47"), "IMOLA open-parameter diagnostic entry")
    print(
        f"imola_input_image_chroma_candidate_va={chroma_va:#010x} "
        f"pa={chroma_va - 0x60000000:#010x} "
        "stock=00 23 candidate=01 23"
    )
    print("  caller passes r3=sp+0x5c to 0x6368C924, then passes r1=sp+0x20 to diagnostic 0x6368CFFC.")
    print("  The output block is request+0x3c; helper [r4,#0x1c] store is request+0x58.")
    print("  Diagnostic labels request+0x58 as input_image_chroma; this site is therefore a high-confidence setter.")
    print("  Helper also maps source byte +0x2f to request+0x54 input_image_compress and +0x36 to +0x50 input_image_bit_depth.")

    print("ssyc_serializer_sites:")
    for va, expected in (
        (0x6374AE88, bytes.fromhex("70 b5")),
        (0x6391B21C, bytes.fromhex("2d e9 f0 4f")),
        (0x63D8DD46, bytes.fromhex("2d e9 f0 47")),
    ):
        check_exact(blob, va_to_offset(va), expected, f"serializer/config function at {va:#x}")
        print(f"  function_va={va:#010x} entry_signature=PASS")
    print("  ImageSizeInfo copy logic: source row = base + index*0x40; +0x24->out+0x04; +0x28->out+0x08; +0x0a->out+0x2e; geometry[index*12+8]->out+0x2f")
    print("  Liro mode config builds 3840x2160 descriptor values 0x2d7/0x2d9 and 1920x1080 descriptors 0x297/0x295 (field semantics still unresolved).")

    width_pa = 0x039FA568
    width_off = pa_to_offset(width_pa)
    check_exact(blob, width_off, INPUT_WIDTH_STOCK, "IMOLA InputBufferWidth candidate")
    width_hits = all_offsets(blob, INPUT_WIDTH_STOCK)
    print(
        f"imola_inputbufferwidth_candidate_pa={width_pa:#010x} "
        f"va={width_pa + 0x60000000:#010x} "
        f"stock_signature_hits={len(width_hits)} "
        f"candidate_patch={INPUT_WIDTH_CANDIDATE_PATCH.hex()}"
    )
    if width_hits != [width_off]:
        raise ValueError("InputBufferWidth stock signature is not unique")

    apl_pa = 0x039253AC
    apl_off = pa_to_offset(apl_pa)
    check_exact(blob, apl_off, APL0_STOCK, "APL0 bypass candidate")
    apl_hits = all_offsets(blob, APL0_STOCK)
    print(
        f"apl0_bypass_candidate_pa={apl_pa:#010x} "
        f"va={apl_pa + 0x60000000:#010x} "
        f"stock_signature_hits={len(apl_hits)} "
        f"candidate_patch={APL0_CANDIDATE_PATCH.hex()}"
    )
    if apl_hits != [apl_off]:
        raise ValueError("APL0 stock signature is not unique")

    print("adf_yc_stocker:")
    stocker_sites = (
        (0x63600174, bytes.fromhex("13 b5"), "PinStockerInit"),
        (0x63600280, bytes.fromhex("f0 b5"), "StockEntry"),
        (0x63600AE0, bytes.fromhex("37 b5"), "GetStockedYcEntry wrapper"),
        (0x63600F1C, bytes.fromhex("70 b5"), "GetYcRecordingState"),
        (0x6360AB08, bytes.fromhex("70 b5"), "stocker singleton initializer"),
        (0x6360AB54, bytes.fromhex("30 b5"), "stocker clear"),
        (0x6360AC0C, bytes.fromhex("30 b5"), "stocker pop/copy"),
        (0x6360AC6C, bytes.fromhex("38 b5"), "stocker append wrapper"),
        (0x63C52BAA, bytes.fromhex("70 b5"), "stocker append"),
        (0x63C52BD8, bytes.fromhex("0a 29 38 b5"), "stocker get-entry"),
        (0x63C52C20, bytes.fromhex("38 b5"), "stocker pop"),
    )
    for va, signature, label in stocker_sites:
        check_exact(blob, va_to_offset(va), signature, label)
        print(f"  {label}: {va:#010x} entry_signature=PASS")

    singleton_literal = u32(blob, va_to_offset(0x6360AB44))
    singleton_va = 0x6360AB20 + singleton_literal
    if singleton_literal != 0x00C00064 or singleton_va != 0x6420AB84:
        raise ValueError(
            f"stocker singleton literal changed: literal={singleton_literal:#x}, "
            f"resolved_va={singleton_va:#x}"
        )
    print(
        f"  singleton_va={singleton_va:#010x} literal={singleton_literal:#010x} "
        "ring_count=10 record_stride=0x84"
    )
    print("  ring_indices: read=object+4, write=object+5, count=object+6")
    print("  ring_bytes: object+8 .. object+8+10*0x84")



    print("imx284_sensor_mode_dispatch:")
    sensor_sites = (
        (0x637AAC18, bytes.fromhex("02 4b 03 4a 7b 44 98 58 70 47"), "IMX284 controller getter"),
        (0x637ABBE4, bytes.fromhex("f0 b5 8f b0"), "IMX284 controller constructor"),
        (0x637ACD98, bytes.fromhex("4c 4b 0a 68 30 b5"), "IMX284 native mode setter"),
        (0x6390B4F8, bytes.fromhex("80 4b 81 4a 7b 44 70 b5"), "capture-side mode-ID selector"),
        (0x6390B8FC, bytes.fromhex("38 b5 05 46"), "ImagerSetMode wrapper"),
        (0x638DA894, bytes.fromhex("f0 b5 0c 46"), "ImageParamCapture sync-branch routine"),
        (0x638DA814, bytes.fromhex("73 b5 0d 46 16 46"), "capture descriptor helper"),
        (0x638D02A8, bytes.fromhex("f0 b5 08 4d"), "capture descriptor writer"),
        (0x638DA9BC, bytes.fromhex("02 27"), "sync branch selects selector value 2"),
        (0x638DA9EE, bytes.fromhex("c5 f8 90 77"), "sync branch stores context+0x790"),
        (0x638F51B8, bytes.fromhex("db f7 76 f8"), "capture descriptor-builder call site"),
        (0x638F51C6, bytes.fromhex("16 f0 99 fb"), "ImagerSetMode call site"),
    )
    for va, signature, label in sensor_sites:
        check_exact(blob, va_to_offset(va), signature, label)
        print(f"  {label}: {va:#010x} signature=PASS")

    imx_vtable_va = 0x64588E88
    vtable_entries = (
        (0x28, 0x637ACD99, "native mode setter"),
        (0x3C, 0x637ACA25, "image read request"),
        (0x44, 0x637AD06D, "controller method"),
        (0x48, 0x637AB589, "controller method"),
        (0x6C, 0x637ACEE9, "stream control"),
        (0x98, 0x637AD311, "wake"),
    )
    for offset, expected_pointer, label in vtable_entries:
        actual_pointer = u32(blob, va_to_offset(imx_vtable_va + offset))
        if actual_pointer != expected_pointer:
            raise ValueError(
                f"IMX284 vtable +{offset:#x} {label}: "
                f"expected {expected_pointer:#010x}, got {actual_pointer:#010x}"
            )
        print(f"  vtable+{offset:#04x} -> {actual_pointer:#010x} {label}=PASS")

    print("  selector mapping: context+0x790 == 1 -> descriptor code 0x52; == 2 -> descriptor code 0xA6.")
    print("  selector == 3 has additional context-dependent descriptor codes; examples include 0xA0, 0x8C, 0x90, 0xB1, 0x6F.")
    print("  SyncBranch branch value 3 stores selector value 2 at context+0x790.")
    print("  IMPORTANT: descriptor code 0xA6 is not an accepted key in the following 23-entry IMX284 lookup.")



    print("imx284_readout_profile_resources:")
    profile_sites = (
        (0x63D2A758, bytes.fromhex("10 b5 04 46 21 b9 00 68 03 68 9b 6c 98 47 10 bd"), "IMX284 readout dispatcher"),
        (0x637AC228, bytes.fromhex("2d e9 f8 43 06 46 30 4c"), "IMX284 profile consumer A"),
        (0x637AC314, bytes.fromhex("2d e9 f0 41 04 46 d0 f8 84 02"), "IMX284 profile consumer B"),
    )
    for va, signature, label in profile_sites:
        check_exact(blob, va_to_offset(va), signature, label)
        print(f"  {label}: {va:#010x} signature=PASS")

    profile_arrays = (
        (0x645BC738, (0x646187DE, 0x646187DE, 0x646186FA, 0x64618642), "array A"),
        (0x645BC804, (0x6449ACE8, 0x6461879A, 0x646188B2, 0x6461879E), "array B"),
    )
    for va, expected_words, label in profile_arrays:
        actual_words = tuple(u32(blob, va_to_offset(va + index * 4)) for index in range(4))
        if actual_words != expected_words:
            raise ValueError(
                f"IMX284 {label} anchor mismatch at {va:#010x}: "
                f"expected {[hex(x) for x in expected_words]}, "
                f"got {[hex(x) for x in actual_words]}"
            )
        print(f"  {label} at {va:#010x}: {[hex(x) for x in actual_words]} PASS")

    pool_va = 0x6461861E
    pool_prefix = bytes.fromhex("1a 00 00 00 2e 00 0a 00 11 00 18 00 76 09 04 00")
    check_exact(blob, va_to_offset(pool_va), pool_prefix, "IMX284 packed register-pool prefix")
    print(f"  packed_register_pool={pool_va:#010x} prefix={pool_prefix.hex()} PASS")
    print("  dispatcher uses vtable +0x48 for arg zero and +0x44 for nonzero; +0x44 updates mode/profile state.")
    print("  profile consumers call provider object at controller+0x284 vtable+0x14 with profile byte +0x128.")
    print("  profile array anchors are verified, but selector-derived descriptor code 0xA6 is rejected by the observed 23-key lookup; its recording-mode meaning remains unresolved.")



    # The +0x28 setter and +0x2c descriptor builder both use this same
    # 23-key request map. A6 is a selector-derived descriptor code but is
    # not a valid key in this table.
    key_lookup_va = 0x63D2ABF0
    key_lookup_sig = bytes.fromhex(
        "10 b5 00 20 06 e0 52 f8 04 4b a1 42 01 d1 c0 b2 "
        "10 bd 01 30 98 42 f6 d3 ff 20 10 bd"
    )
    check_exact(blob, va_to_offset(key_lookup_va), key_lookup_sig,
                "IMX284 23-key lookup helper")
    key_table_literal = u32(blob, va_to_offset(0x637ACED8))
    key_table_va = 0x637ACE02 + key_table_literal
    if key_table_va != 0x63E784E8:
        raise ValueError(f"IMX284 key table pointer mismatch: {key_table_va:#010x}")
    accepted_keys = tuple(
        u32(blob, va_to_offset(key_table_va + index * 4))
        for index in range(23)
    )
    expected_keys = (
        0x0B, 0x37, 0x68, 0x4E, 0x01, 0x12, 0x08, 0x66,
        0x0A, 0x03, 0x44, 0x05, 0x07, 0x46, 0x0F, 0x13,
        0x1F, 0x89, 0x2F, 0xB2, 0xB3, 0xB4, 0xB5,
    )
    if accepted_keys != expected_keys:
        raise ValueError(
            "IMX284 accepted-key table mismatch: "
            f"expected {[hex(x) for x in expected_keys]}, "
            f"got {[hex(x) for x in accepted_keys]}"
        )
    if 0xA6 in accepted_keys:
        raise ValueError("selector descriptor code 0xA6 unexpectedly appears in key table")
    print(f"  accepted_key_table_va={key_table_va:#010x} count=23 keys={[hex(x) for x in accepted_keys]} PASS")
    print("  selector code 0xA6 is absent from accepted keys.")

    api_sites = (
        (0x637AACA8, bytes.fromhex("10 b5 1c 46 02 b1 3b b9"), "IMX284 +0x2c wrapper"),
        (0x63D2B012, bytes.fromhex("2d e9 f0 47 04 46 d2 f8 00 90"), "IMX284 +0x2c descriptor builder"),
        (0x638F65FE, bytes.fromhex("14 f0 7b ff d4 f8 04 b5 2b f0 7f fd"), "selector-to-descriptor caller"),
        (0x638F661C, bytes.fromhex("58 46 d9 f7 43 fe"), "descriptor writer call"),
        (0x638F6622, bytes.fromhex("b4 f6 f9 fa 00 21 3a 46"), "controller getter before +0x2c dispatch"),
        (0x638F662E, bytes.fromhex("b4 f6 3b fb"), "controller +0x2c dispatch call"),
        (0x63D2B19C, bytes.fromhex("02 20 bd e8 f0 87"), "+0x2c key-miss return value 2"),
    )
    for va, signature, label in api_sites:
        check_exact(blob, va_to_offset(va), signature, label)
        print(f"  {label}: {va:#010x} signature=PASS")
    print("  In the 0x638F65FE caller, descriptor word 0 comes from capture context+0x504.")
    print("  +0x2c API resolves that word against the same 23-key table; a miss returns 2.")



    print("imx284_provider_record_accessors:")
    accessor_sites = (
        (0x637AD4C8, bytes.fromhex("43 68 99 42 05 d2 3a b9"), "header accessor; provider+0x10; stride 0x30"),
        (0x637AD4F0, bytes.fromhex("43 68 99 42 05 d2 3a b9"), "timing accessor; provider+0x14; stride 0x78"),
        (0x637AD518, bytes.fromhex("43 68 99 42 05 d2 3a b9"), "geometry accessor; provider+0x18; stride 0x38"),
        (0x637AD540, bytes.fromhex("43 68 99 42 05 d2 3a b9"), "aux accessor; provider+0x1c; stride 0x14"),
        (0x637AD568, bytes.fromhex("43 68 99 42 04 d2 32 b9"), "aux accessor; provider+0x20; stride 0x08"),
    )
    for va, signature, label in accessor_sites:
        check_exact(blob, va_to_offset(va), signature, label)
        print(f"  {label}: {va:#010x} signature=PASS")

    provider_vtable = 0x64588FB0
    provider_vtable_entries = (
        (0x14, 0x637AD4C9, "header"),
        (0x18, 0x637AD4F1, "timing"),
        (0x1C, 0x637AD519, "geometry"),
        (0x20, 0x637AD541, "aux-14"),
        (0x24, 0x637AD569, "aux-08"),
    )
    for offset, expected_pointer, label in provider_vtable_entries:
        actual = u32(blob, va_to_offset(provider_vtable + offset))
        if actual != expected_pointer:
            raise ValueError(
                f"IMX284 provider vtable +{offset:#x} {label}: "
                f"expected {expected_pointer:#010x}, got {actual:#010x}"
            )
        print(f"  provider_vtable+{offset:#04x} -> {actual:#010x} {label}=PASS")
    print("  consumers at 0x637AC228/0x637AC314/0x637AC3B4 call +0x14, which returns header records.")

    print("imx284_capture_mode_key_producers:")
    capture_sites = (
        (0x637AB004, bytes.fromhex("02 4b 03 4a 7b 44 98 58"), "controller vtable+0x94 table getter"),
        (0x637B2B40, bytes.fromhex("f8 b5 07 46 f8 f7 68 f8"), "global-state key-table search"),
        (0x63D2B92E, bytes.fromhex("38 b5 05 46 7f f6 71 f1"), "global-state-to-key translator"),
        (0x637B5904, bytes.fromhex("11 4b 7b 44 1b 68 37 2b"), "global-state classifier"),
        (0x637B5970, bytes.fromhex("10 b5 04 46 13 48 78 44"), "global-state key-map wrapper"),
        (0x63D8A0A4, bytes.fromhex("00 f5 d0 43 10 b5 04 46"), "capture status gate"),
        (0x6395B074, bytes.fromhex("1b 28 08 b5 0b 46 2a d0"), "context-key fallback selector"),
        (0x6390B214, bytes.fromhex("00 f5 d0 43 37 b5 04 46"), "initial context key producer"),
        (0x6390B29C, bytes.fromhex("66 4b 67 4a 7b 44 70 b5"), "later context key recalculator"),
        (0x6390C760, bytes.fromhex("00 f5 ce 43 2d e9 f0 47"), "capture context post-initializer"),
        (0x638FFEAE, bytes.fromhex("0b f0 b1 f9 20 46 29 46"), "parent call to initial key producer"),
        (0x6390C89E, bytes.fromhex("fe f7 fd fc d4 f8 8c 77"), "later key-recalculation call"),
        (0x6390B240, bytes.fromhex("01 23 08 e0 01 a8 aa f6"), "global-state==1 selects key 0x01"),
        (0x6390B36A, bytes.fromhex("01 23 00 e0 0b 23 c4 f8"), "special context branch selects key 0x01"),
    )
    for va, signature, label in capture_sites:
        check_exact(blob, va_to_offset(va), signature, label)
        print(f"  {label}: {va:#010x} signature=PASS")

    classifier_table = bytes.fromhex(
        "22 00 77 00 77 00 22 00 99 00 bb 00 99 00 77 00 "
        "77 00 77 00 99 00 99 00 99 00 99 00 99 00 99 00 "
        "99 00 99 00 99 00 77 00 77 00 99 00 99 00 22 00 "
        "77 00 bb 00 77 00 77 00 22 00 99 00 99 00 77 00 "
        "77 00 77 00"
    )
    check_exact(blob, va_to_offset(0x6390B2C0), classifier_table,
                "34-entry context+0x208 Thumb jump table")
    print("  context+0x208 jump table at 0x6390B2C0: 34 entries signature=PASS")
    print("  key 0x01 has two target code paths, but the semantic recording-setting labels of their context/global fields remain unverified.")
    print("  The global-state table returned by controller vtable+0x94 uses a pointer slot outside av-cam.bin and is not decoded by this validator.")



    print("imx284_capture_context_record_copy:")
    record_copy_sites = (
        (0x6394FA78, bytes.fromhex("01 48 78 44 70 47"), "global capture-parameter base accessor"),
        (0x638D8F16, bytes.fromhex("76 f0 af fd"), "setup caller obtains parameter-object base"),
        (0x638D8F6E, bytes.fromhex("07 f1 74 00 29 46"), "caller prepares destination context+0x6474 and source object"),
        (0x638D8F74, bytes.fromhex("9b f0 d0 f1"), "caller invokes packed-record copy helper"),
        (0x63D74318, bytes.fromhex("cb 6d 1a 68 02 60 9a 68 42 60"), "copy helper loads source object+0x5c and copies leading words"),
        (0x6390B31C, bytes.fromhex("5a 6f c2 2a 2b d1 93 f8 88 30"), "key selector reads context+0x6474 and +0x6488"),
        (0x6390C946, bytes.fromhex("04 f5 c8 42 53 6f c2 2b 0f d1 92 f8 88 20"), "post-initializer observes context+0x6474/+0x6488"),
        (0x6390CA34, bytes.fromhex("04 f5 c8 43 5a 6f c2 2a 10 d1 93 f8 88 30"), "alternate post-initializer observes context+0x6474/+0x6488"),
        (0x63911E3A, bytes.fromhex("04 f5 c8 43 5b 6f c2 3b 02 2b d8 d8"), "another reader checks context+0x6474"),
        (0x63E2023A, bytes.fromhex("04 f5 c8 43 93 f8 88 20 01 92 3a 46 93 f8 89 30"), "logger passes context bytes+0x6488/+0x6489"),
    )
    for va, signature, label in record_copy_sites:
        check_exact(blob, va_to_offset(va), signature, label)
        print(f"  {label}: {va:#010x} signature=PASS")

    global_base_literal = u32(blob, va_to_offset(0x6394FA80))
    global_base_va = (0x6394FA7E + global_base_literal) & 0xFFFFFFFF
    if global_base_literal != 0x00A88B6E or global_base_va != 0x643D85EC:
        raise ValueError(
            f"capture parameter base mismatch: literal={global_base_literal:#x}, "
            f"resolved={global_base_va:#x}"
        )
    source_ptr_slot_va = global_base_va + 0x5C
    source_ptr_slot = u32(blob, va_to_offset(source_ptr_slot_va))
    if source_ptr_slot != 0:
        raise ValueError(
            f"expected source pointer slot {source_ptr_slot_va:#010x} to be zero in static image, "
            f"got {source_ptr_slot:#010x}"
        )
    print(f"  global_parameter_object={global_base_va:#010x} source_pointer_slot={source_ptr_slot_va:#010x} static_value=0")
    print("  copy helper maps source_record+0x00 -> context+0x6474, source_record+0x5e -> context+0x6488, source_record+0x5f -> context+0x6489.")
    print("  The pointed-to source record and its runtime initializer are unresolved in av-cam.bin.")



    print("imx284_receiver_profile_geometry:")
    receiver_sites = (
        (0x6377F690, bytes.fromhex("03 68 1f 2b 00 f0 8f 80 20 d8 08 2b 61 d0 0e d8"), "CamCore receiver profile lookup"),
        (0x637714D0, bytes.fromhex("2d e9 f0 41 98 b0 05 46 0c 46 14 a8 98 46 17 46 1e 9e"), "native GetArcFrame"),
        (0x63D06F98, bytes.fromhex("f0 b5 8c 68 16 68 95 68 84 60 75 1b 1e 19 ad 19 05 60"), "native split-frame rectangle merge"),
        (0x63D07026, bytes.fromhex("70 b5 05 46 0c 46 ff f7 eb ff 28 1d 04 f1 08 01 ff f7 eb ff"), "native rectangle expansion"),
    )
    for va, signature, label in receiver_sites:
        check_exact(blob, va_to_offset(va), signature, label)
        print(f"  {label}: {va:#010x} signature=PASS")

    profile_hashes = (
        (0x63E691D0, "54c54b4cb60f2f2ffe3371ad30424a49e10d2f88c05c29b4a6ff3437f59bfe11", "key 0x01 profile"),
        (0x63E66290, "e02480d0a27df5d46b6493cadd174a37026107f5be1e4d50b418735a49146bdb", "key 0x03 profile"),
        (0x63E66D10, "c92f0bf872433db9b55bbc240ed4c1ceb9efc72e57e8c4e8e75cd6fd64e50134", "key 0x44 profile"),
        (0x63E67CD0, "d7f94869609c3519606cd47d8f4806897077b88fe6c59ad7c0a0bc3477480f55", "key 0x05/0xB2 profile"),
        (0x63E6AC10, "091e70c3121c178d6d4d0670f2f6aed2c662c5ee2a3cd2b2196491226eebe1a6", "key 0x0F profile"),
        (0x63E67790, "9927c4a31b767cc02ab5bb61ec14121ba309c77c2937547c4dfa4094102db2ac", "key 0x1F split profile A"),
        (0x63E68750, "1a54686b932414c355a16749d4dcb2beee234c9ffaf1a172941b51d9c7340025", "key 0x1F split profile B"),
        (0x63E6A6D0, "0d66bb6716bb7d6170dd5b95b44fb23e234f4e7a93858a7163f3a3548a7d802f", "key 0xB5 split profile A"),
        (0x63E65810, "d69fcb8ed977540b104ebe0a5923ef83228bbfdab11d4ab6a19a9931130ac10e", "key 0xB5 split profile B"),
    )
    for va, expected_sha, label in profile_hashes:
        actual_sha = hashlib.sha256(blob[va_to_offset(va):va_to_offset(va)+0x100]).hexdigest()
        if actual_sha != expected_sha:
            raise ValueError(
                f"{label} mismatch at {va:#010x}: expected {expected_sha}, got {actual_sha}"
            )
        print(f"  {label}: {va:#010x} sha256={actual_sha} PASS")
    print("  The 59.94-fps provider keys resolve through nonsplit receiver geometry; 6K-class split geometry is present only in slower profile keys.")
    print("  Geometry results are static native-emulation outputs; this validator checks their firmware code/data anchors, not the harness output or physical cadence.")



    print("imx284_native_movie_mwrap_configuration:")
    mwrap_sites = (
        (0x637A2608, bytes.fromhex("70 b5 04 46 0d 4d 16 46"), "native Mwrap constructor"),
        (0x63D24FC8, bytes.fromhex("03 46 08 46 10 b5 1a 7a"), "native Mwrap header application"),
        (0x637A6C24, bytes.fromhex("30 b9 06 48 78 44 c8 f1 4b be"), "native Mwrap script executor"),
        (0x637A2448, bytes.fromhex("2d e9 f0 4f 06 1d 89 b0"), "Mwrap diagnostic identifies transfer counters"),
    )
    for va, signature, label in mwrap_sites:
        check_exact(blob, va_to_offset(va), signature, label)
        print(f"  {label}: {va:#010x} signature=PASS")
    check_exact(
        blob, va_to_offset(0x63E72740),
        bytes.fromhex("08 70 0a fc 00 00 00 00 0c 70 0a fc 00 00 00 00"),
        "Mwrap script table for sensor keys 0x05/0x07"
    )
    check_exact(
        blob, va_to_offset(0x63E71264),
        bytes.fromhex("08 70 0a fc 00 00 00 00 0c 70 0a fc 00 00 00 00"),
        "Mwrap script table for sensor key 0x0F"
    )
    print("  Mwrap scripts at 0x63E72740 and 0x63E71264: data anchors=PASS")
    print("  Native Mwrap verifier's test-selected key 0x05 uses +0x64 setting 0x2c; no UI-mode association or real frame is inferred.")


    print("vdf_ssyc_property_accessor_owner:")
    accessor_rtti = (
        (0x645B3860, 0x6458F570, "SubsystemAccessorIf vtable"),
        (0x645B3864, 0x63F56AA0, "SubsystemAccessorIf RTTI name pointer"),
        (0x645B386C, 0x6458F438, "SubsystemAccessor concrete vtable"),
        (0x645B3870, 0x63F56A86, "SubsystemAccessor RTTI name pointer"),
    )
    for va, expected, label in accessor_rtti:
        actual = u32(blob, va_to_offset(va))
        if actual != expected:
            raise ValueError(f"{label} mismatch at {va:#010x}: {actual:#010x}")
        print(f"  {label}: {va:#010x} -> {actual:#010x} PASS")
    for va, expected_text, label in (
        (0x63F56AA0, b"N3VDF19SubsystemAccessorIfE\\0", "SubsystemAccessorIf"),
        (0x63F56A86, b"N3VDF17SubsystemAccessorE\\0", "SubsystemAccessor"),
    ):
        actual = blob[va_to_offset(va):va_to_offset(va)+len(expected_text)]
        if actual != expected_text:
            raise ValueError(f"{label} RTTI string mismatch: {actual!r}")
        print(f"  {label} RTTI string: PASS")
    accessor_slots = (
        (0x6458FFB8, 0x63DFE5DF, "SubsystemAccessor +0xb80"),
        (0x6458FFC0, 0x63DFDCC5, "SubsystemAccessor +0xb88"),
        (0x6458FFC8, 0x63AE1AA5, "SubsystemAccessor +0xb90"),
    )
    for va, expected, label in accessor_slots:
        actual = u32(blob, va_to_offset(va))
        if actual != expected:
            raise ValueError(f"{label} mismatch at {va:#010x}: {actual:#010x}")
        print(f"  {label}: {actual:#010x} PASS")
    accessor_calls = (
        (0x63729258, bytes.fromhex("2d e9 f0 43 88 46 47 4c"), "key-0x11 payload builder"),
        (0x637292E6, bytes.fromhex("d3 f8 80 3b 98 47"), "SubsystemAccessor +0xb80 call"),
        (0x637292F2, bytes.fromhex("d3 f8 88 3b 98 47"), "SubsystemAccessor +0xb88 call"),
        (0x637292FE, bytes.fromhex("d3 f8 90 3b 98 47"), "SubsystemAccessor +0xb90 call"),
        (0x6372939A, bytes.fromhex("2d e9 f3 41 06 46 9b 68"), "SetHdTrimming PinSendMyself caller"),
        (0x63DFE5DE, bytes.fromhex("03 68 10 b5 04 46 db 6a 98 47 00 23 84 f8 0e 31"), "SubsystemAccessor slot +0xb80 target"),
        (0x63DFDCC4, bytes.fromhex("08 b5 03 68 5b 6a 98 47 c0 b2 08 bd"), "SubsystemAccessor slot +0xb88 target"),
        (0x63AE1AA4, bytes.fromhex("04 49 1b 22 80 b5 79 44 00 af 02 20"), "SubsystemAccessor slot +0xb90 target"),
    )
    for va, signature, label in accessor_calls:
        check_exact(blob, va_to_offset(va), signature, label)
        print(f"  {label}: {va:#010x} signature=PASS")
    print("  This maps the vtable owner/call targets only; it does not link this key-0x11 payload to out_pin0_send.")


    print("actual_out_pin0_send_producer_path:")
    producer_sites = (
        (0x6374C55A, bytes.fromhex("7a 44 40 f2 43 63 13 f1 72 f4"), "SystemCmdSysv out_pin0_send source label"),
        (0x6374C576, bytes.fromhex("df b9 4f f0 3c 09 39 46 4a 46 e4 a8 9c f3 a6 ea"), "out_pin0_send entry block"),
        (0x6374C58C, bytes.fromhex("fe f7 7c fc"), "out_pin0_send ImageSizeInfo slot-1 serializer call"),
        (0x6374C5B6, bytes.fromhex("fe f7 67 fc"), "out_pin0_send second ImageSizeInfo serializer call"),
        (0x6374C5BA, bytes.fromhex("fc f7 0b fa 01 68 00 22 3b 89 90 46 00 92 7a 68 d1 f8 00 c0"), "out_pin0_send ownership-manager share sequence"),
        (0x6374C5E6, bytes.fromhex("b8 47 2a 49 0d f5 a7 60"), "out_pin0_send pin-send dispatch"),
        (0x6374C8C6, bytes.fromhex("fe f7 df fa"), "out_pin0_send slot-2 serializer call"),
        (0x6374C922, bytes.fromhex("b8 47 d1 a8 d2 f7 bb fd"), "out_pin0_send second registration send"),
        (0x6374AE88, bytes.fromhex("70 b5 0b 78 03 70"), "ImageSizeInfo serializer entry"),
        (0x63CE259A, bytes.fromhex("10 b5 04 46 ff f7 e7 ff"), "native property accessor helper"),
    )
    for va, signature, label in producer_sites:
        check_exact(blob, va_to_offset(va), signature, label)
        print(f"  {label}: {va:#010x} signature=PASS")
    print("  Producer is inline in SystemCmdSysv::Execute; 0x6374C55A is a source label, not a function entry.")
    print("  The +0xB80/+0xB88/+0xB90 property builders are separate VDF input-command paths.")


    print("vef_yc_attachment_allocator_path:")
    vef_sites = (
        (0x6374CDD8, bytes.fromhex("d8 f8 28 30 00 22 e2 60 63 60"), "VEF table-record unit_type to ImageSizeInfo"),
        (0x6374D08E, bytes.fromhex("d8 f8 28 70 1b 68 98 47"), "VEF table-record unit_type to RDV allocator"),
        (0x6374D0A2, bytes.fromhex("07 f0 a3 fa 30 b1"), "VEF RDV allocator callsite"),
        (0x6374D0CE, bytes.fromhex("b2 8b 22 81 01 23"), "VEF returned handle to ImageSizeInfo"),
        (0x637545EC, bytes.fromhex("2d e9 ff 41 15 46 00 26 07 46 d6 80"), "native RDV allocator entry"),
        (0x6375462A, bytes.fromhex("67 60 84 bf 40 f6 ff 72 ad f8 0e 20 0c 22"), "RDV allocator DMM request setup"),
        (0x6375463C, bytes.fromhex("22 80 00 22 62 80 1b 11 a2 82"), "RDV allocator DMM request type/command"),
        (0x63754662, bytes.fromhex("a3 88 22 89 ab 80 04 f1 10 03 64 88"), "RDV allocator response handle"),
    )
    for va, signature, label in vef_sites:
        check_exact(blob, va_to_offset(va), signature, label)
        print(f"  {label}: {va:#010x} signature=PASS")
    print("  VEF reads table-record+0x28 as unit_type and forwards it to the native RDV allocator.")
    print("  The known exercised HD geometry records use type 0x295; this is not a proof that all modes use 0x295.")


    print("vef_mode_table_selection:")
    selector_sites = (
        (0x63761E68, bytes.fromhex("02 38 0b 46 10 b5 11 46 09 28 00 f2 8c 80 df e8 00 f0 05 0e 17 20 29 3b"), "VEF table selector entry and switch table"),
        (0x63761E96, bytes.fromhex("46 4b 0b 24 46 4a 7b 44 7a 44 1a 60 45 4b 7b 44 7a e0 44 4b 45 4a"), "VEF selector mode 3 branch"),
        (0x63761EA8, bytes.fromhex("44 4b 45 4a 7b 44 7a 44 1a 60 0b 22 43 4b 7b 44 67 e0 43 4b"), "VEF selector mode 4 branch"),
        (0x63761DCC, bytes.fromhex("01 28 2d e9 f0 43 9d f8 1c 50 9d f8 20 60 06 d1 00 2e 14 bf 4f f0 01 0c 4f f0 02 0c 00 e0 84 46"), "VEF record geometry lookup"),
    )
    for va, signature, label in selector_sites:
        check_exact(blob, va_to_offset(va), signature, label)
        print(f"  {label}: {va:#010x} signature=PASS")

    def thumb_ldr_literal(va: int, imm12: int) -> int:
        literal_va = ((va + 4) & ~3) + imm12
        return u32(blob, va_to_offset(literal_va))

    def thumb_add_pc(va: int, loaded_displacement: int) -> int:
        return (va + 4 + loaded_displacement) & 0xFFFFFFFF

    # The mode-3 and mode-4 blocks each write the same table pointer to
    # 0x6425961C and set the record count at 0x6449A782 to 11.
    mode3_pointer_slot = thumb_add_pc(0x63761E9C, thumb_ldr_literal(0x63761E96, 0x118))
    mode3_table = thumb_add_pc(0x63761E9E, thumb_ldr_literal(0x63761E9A, 0x118))
    mode3_count_slot = thumb_add_pc(0x63761EA4, thumb_ldr_literal(0x63761EA2, 0x114))
    mode4_pointer_slot = thumb_add_pc(0x63761EAC, thumb_ldr_literal(0x63761EA8, 0x110))
    mode4_table = thumb_add_pc(0x63761EAE, thumb_ldr_literal(0x63761EAA, 0x114))
    mode4_count_slot = thumb_add_pc(0x63761EB6, thumb_ldr_literal(0x63761EB4, 0x10C))
    expected_selector = (0x6425961C, 0x645B580C, 0x6449A782)
    if (mode3_pointer_slot, mode3_table, mode3_count_slot) != expected_selector:
        raise ValueError("VEF selector mode 3 PC-relative table assignment mismatch")
    if (mode4_pointer_slot, mode4_table, mode4_count_slot) != expected_selector:
        raise ValueError("VEF selector mode 4 PC-relative table assignment mismatch")
    print("  Internal VEF selector modes 3 and 4 both select table 0x645B580C, count=11: PASS")

    table_va = 0x645B580C
    table_count = 11
    table_stride = 56
    table_bytes = blob[va_to_offset(table_va):va_to_offset(table_va) + table_count * table_stride]
    table_sha256 = hashlib.sha256(table_bytes).hexdigest()
    if table_sha256 != "805e695cdd22ac3af9a532bee58b1881639afa4441368c083e0af0b27262ab31":
        raise ValueError(f"VEF 11-record table hash mismatch: {table_sha256}")
    expected_rows = (
        ((1920, 1080), (1920, 1080), (1920, 1080), 0x295),
        ((1920, 1080), (1440, 1080), (1472, 1080), 0x295),
        ((1440, 920), (1440, 920), (1472, 920), 0x295),
        ((1440, 1080), (1440, 1080), (1472, 1080), 0x295),
        ((1280, 720), (1280, 720), (1280, 720), 0x295),
        ((640, 480), (640, 480), (640, 480), 0x295),
        ((1920, 540), (1920, 540), (1920, 540), 0x294),
        ((1920, 540), (1440, 540), (1472, 540), 0x294),
        ((1440, 540), (1440, 540), (1472, 540), 0x294),
        ((720, 240), (720, 240), (768, 240), 0x294),
        ((720, 288), (720, 288), (768, 288), 0x294),
    )
    for index, (lookup, valid, canvas, unit_type) in enumerate(expected_rows):
        off = va_to_offset(table_va + index * table_stride)
        actual = (
            struct.unpack_from("<HH", blob, off + 0x0C),
            struct.unpack_from("<HH", blob, off + 0x14),
            struct.unpack_from("<HH", blob, off + 0x18),
            u32(blob, off + 0x28),
        )
        expected = (lookup, valid, canvas, unit_type)
        if actual != expected:
            raise ValueError(f"VEF record {index} mismatch: expected {expected!r}, got {actual!r}")
    print(f"  VEF table SHA-256={table_sha256}; 11 record geometry/type rows: PASS")
    print("  This table's largest lookup geometry is 1920x1080; this is not a claim about every VEF table.")
    print("  Modes 3/4 are internal selector values, not yet mapped to user-facing movie settings.")

    path_manager_slot = u32(blob, va_to_offset(0x64586298))
    if path_manager_slot != 0x63D04115:
        raise ValueError(f"VEF PathManager vtable +0x18 mismatch: {path_manager_slot:#010x}")
    check_exact(blob, va_to_offset(0x63D04114),
                bytes.fromhex("2d e9 f0 4f 87 b0 04 46 08 46 04 93 16 46 0b 68 89 46 00 27"),
                "VEF PathManager dynamic selector method")
    check_exact(blob, va_to_offset(0x63D04152),
                bytes.fromhex("05 f1 34 0b 08 30 69 6b 2a 6b 98 47 07 2f"),
                "VEF PathManager dynamic selector field read")
    print("  VEF::PathManager vtable +0x18 dispatches through a dynamic selector field at this+0x14F4.")
    print("  The source that assigns the live nonzero value to that field remains unresolved.")



    print("vef_selector_table_inventory_hashes:")
    vef_table_regions = (
        (0x645B4E6C, 4, "bc6179b7e26b4ff5e3fad3c6124c4822d7e39d1ad8fc55838a5f8a2b398ef3da", "selector 2"),
        (0x645B580C, 11, "805e695cdd22ac3af9a532bee58b1881639afa4441368c083e0af0b27262ab31", "selector 3/4"),
        (0x645B4D54, 5, "c1bb5bb88c63d25232246666a59867c9dcec6259421c941a05bf80ec40cd946d", "selector 5"),
        (0x645B4F4C, 10, "ab133c8bc1b931e7e5b919dc4d48936f6f6a8223b18fbe816e6ac3de04199b64", "selector 6 r3==1 / selector 7 r3==1 r1==2"),
        (0x645B517C, 10, "c420646b19425aee4eb1583267acb4c510f6d3ce526dcc6bfadf455b7bdd6895", "selector 6 r3!=1 / selector 7 r3!=1 r1==2"),
        (0x645B53AC, 10, "5cc4ef9a1fb183d14e5cbd849e032ccdfb715f072715be8d49d872db13f28a9f", "selector 7 r3==1 r1==1"),
        (0x645B55DC, 10, "ab133c8bc1b931e7e5b919dc4d48936f6f6a8223b18fbe816e6ac3de04199b64", "selector 7 r3==1 r1==2"),
        (0x645B5A74, 10, "de11da120ccf950b06c26ff448b706dc794c9f94d77244ac19ffb4cfd4a39fe2", "selector 7 r3!=1 r1==1"),
        (0x645B4B24, 10, "c420646b19425aee4eb1583267acb4c510f6d3ce526dcc6bfadf455b7bdd6895", "selector 7 r3!=1 r1==2"),
        (0x645B492C, 8, "57e485dec54a731a8e188d2de9913975f738aa0e5128944b88edb67931e6910b", "selector 11"),
        (0x645B4AEC, 56, "5c6fb2f6072206f14067d3cdb9488e5324948ff7245bea817a562da82e096862", "selectors 8-10 fallback"),
    )
    for table_va, count, expected_sha, label in vef_table_regions:
        table_data = blob[va_to_offset(table_va):va_to_offset(table_va) + count * 56]
        actual_sha = hashlib.sha256(table_data).hexdigest()
        if actual_sha != expected_sha:
            raise ValueError(f"{label} table hash mismatch at {table_va:#010x}: {actual_sha}")
        print(f"  {label}: {table_va:#010x}, {count} records, SHA-256=PASS")

    print("vef_pathprocessprms_selector_source:")
    # PathProcessPrms is a concrete implementation of PathProcessPrmsIf.
    prms_vtable = 0x645863C8
    if u32(blob, va_to_offset(prms_vtable - 4)) != 0x645B490C:
        raise ValueError("PathProcessPrms vtable RTTI pointer mismatch")
    if u32(blob, va_to_offset(prms_vtable + 8)) != 0x63D04261:
        raise ValueError("PathProcessPrms +0x08 payload getter mismatch")
    if u32(blob, va_to_offset(prms_vtable + 0x14)) != 0x63D04265:
        raise ValueError("PathProcessPrms +0x14 payload setter mismatch")
    prms_name = b"N3VEF15PathProcessPrmsE\x00"
    if blob[va_to_offset(0x63F5A063):va_to_offset(0x63F5A063)+len(prms_name)] != prms_name:
        raise ValueError("PathProcessPrms RTTI name mismatch")
    check_exact(blob, va_to_offset(0x63D04260), bytes.fromhex("c0 68 70 47"),
                "PathProcessPrms payload getter")
    check_exact(blob, va_to_offset(0x63D04264), bytes.fromhex("c1 60 70 47"),
                "PathProcessPrms payload setter")
    check_exact(blob, va_to_offset(0x63D04124),
                bytes.fromhex("89 46 00 27 9b 68 98 47 33 46 98 46 26 46 03 90"),
                "PathManager reads PathProcessPrms payload pointer")
    check_exact(blob, va_to_offset(0x63D0417A),
                bytes.fromhex("13 88 62 68 cb f8 00 30 52 f8 23 00"),
                "PathManager copies payload first halfword into +0x14f4")
    check_exact(blob, va_to_offset(0x63D04152),
                bytes.fromhex("05 f1 34 0b 08 30 69 6b 2a 6b 98 47 07 2f"),
                "PathManager dynamic selector field base")
    print("  PathProcessPrms +0x08 returns its payload pointer from object+0x0c.")
    print("  PathManager reads the payload's first u16 and stores it at this+0x14f4 before VEF table selection.")
    print("  This identifies the selector's immediate data source, not the producer or user-facing meaning of that u16.")


    print("vef_pathprocessprms_concrete_constructor_and_instance_array:")

    # PathProcessPrmsIf base and concrete PathProcessPrms RTTI/vtable chain.
    # Function 0x63761810 installs the PathProcessPrmsIf base vtable.
    check_exact(blob, va_to_offset(0x63761810),
                bytes.fromhex("03 4b 04 4a 7b 44 9b 58 08 33 03 60 70 47"),
                "PathProcessPrmsIf vtable initializer")
    base_got = (((0x63761814 + 4) & ~3) +
                u32(blob, va_to_offset(0x63761820)) +
                u32(blob, va_to_offset(0x63761824))) & 0xFFFFFFFF
    if base_got != 0x6463D3EC or u32(blob, va_to_offset(base_got)) != 0x64586310:
        raise ValueError("PathProcessPrmsIf vtable GOT/header mismatch")
    if u32(blob, va_to_offset(0x64586314)) != 0x645B48E4:
        raise ValueError("PathProcessPrmsIf RTTI record mismatch")
    base_if_name = b"N3VEF17PathProcessPrmsIfE\x00"
    if blob[va_to_offset(0x63F5A028):va_to_offset(0x63F5A028)+len(base_if_name)] != base_if_name:
        raise ValueError("PathProcessPrmsIf RTTI name mismatch")

    # Concrete constructor: base vptr setup, concrete vptr replacement,
    # and initialization of the embedded member at this+0x2dc.
    check_exact(blob, va_to_offset(0x63761AE0),
                bytes.fromhex("70 b5 04 46 ff f7 94 fe 28 4d 29 4b 7d 44 eb 58 04 f5 37 75 28 46 08 33 23 60"),
                "PathProcessPrms constructor and vtable installation")
    check_exact(blob, va_to_offset(0x63761AF8), bytes.fromhex("23 60"),
                "PathProcessPrms concrete vptr store")
    derived_got = (((0x63761AEC + 4) & ~3) +
                   u32(blob, va_to_offset(0x63761B8C)) +
                   u32(blob, va_to_offset(0x63761B90))) & 0xFFFFFFFF
    if derived_got != 0x6463D354 or u32(blob, va_to_offset(derived_got)) != 0x645863C0:
        raise ValueError("PathProcessPrms concrete vtable GOT/header mismatch")
    if u32(blob, va_to_offset(0x645863C4)) != 0x645B490C:
        raise ValueError("PathProcessPrms concrete RTTI record mismatch")
    prms_name = b"N3VEF15PathProcessPrmsE\x00"
    if blob[va_to_offset(0x63F5A063):va_to_offset(0x63F5A063)+len(prms_name)] != prms_name:
        raise ValueError("PathProcessPrms concrete RTTI name mismatch")
    check_exact(blob, va_to_offset(0x63761AE4), bytes.fromhex("ff f7 94 fe"),
                "PathProcessPrms base-interface setup call")
    check_exact(blob, va_to_offset(0x63761AFA), bytes.fromhex("fe f7 79 fc"),
                "PathProcessPrms embedded-member initialization call")

    # The VEF initializer constructs six PathProcessPrms records in a
    # contiguous 0x2f8-byte stride array beginning at context+0x08.
    check_exact(blob, va_to_offset(0x63760FE4),
                bytes.fromhex("f8 b5 04 46 ff f7 68 fe 17 4d 26 46 17 4b 7d 44 eb 58 06 25 08 33 46 f8 08 3b 37 46 38 46"),
                "VEF PathProcessPrms array initializer")
    check_exact(blob, va_to_offset(0x63760FF6), bytes.fromhex("06 25"),
                "VEF PathProcessPrms instance count")
    check_exact(blob, va_to_offset(0x63761002), bytes.fromhex("00 f0 6d fd"),
                "VEF PathProcessPrms constructor loop call")
    check_exact(blob, va_to_offset(0x6376100A), bytes.fromhex("07 f5 3e 77"),
                "VEF PathProcessPrms array stride 0x2f8")
    check_exact(blob, va_to_offset(0x6376100E), bytes.fromhex("f7 e7"),
                "VEF PathProcessPrms constructor loop back-edge")
    check_exact(blob, va_to_offset(0x63761078), bytes.fromhex("ff f7 b4 ff"),
                "VEF initializer calls PathProcessPrms array initializer")
    print("  PathProcessPrmsIf base RTTI/vtable: PASS")
    print("  PathProcessPrms concrete constructor and RTTI/vtable: PASS")
    print("  Six PathProcessPrms instances, 0x2f8-byte stride: PASS")

    print("vef_pathprocessprm_accessor_and_command_adapter:")

    # PathProcessPrmAccessor RTTI/vtable and its statically registered instance.
    accessor_vtable = 0x645863B0
    if u32(blob, va_to_offset(accessor_vtable - 4)) != 0x645B48F4:
        raise ValueError("PathProcessPrmAccessor RTTI pointer mismatch")
    accessor_name = b"N3VEF22PathProcessPrmAccessorE\x00"
    if blob[va_to_offset(0x63F5A07B):va_to_offset(0x63F5A07B)+len(accessor_name)] != accessor_name:
        raise ValueError("PathProcessPrmAccessor RTTI name mismatch")
    if u32(blob, va_to_offset(accessor_vtable + 0x08)) != 0x63D0420F:
        raise ValueError("PathProcessPrmAccessor +0x08 getter mismatch")
    if u32(blob, va_to_offset(accessor_vtable + 0x0C)) != 0x63D04213:
        raise ValueError("PathProcessPrmAccessor +0x0C getter mismatch")
    if u32(blob, va_to_offset(0x6463A5C8)) != accessor_vtable - 8:
        raise ValueError("PathProcessPrmAccessor vtable GOT slot mismatch")
    if u32(blob, va_to_offset(0x64642850)) != 0x64259438:
        raise ValueError("PathProcessPrmAccessor singleton pointer mismatch")
    check_exact(blob, va_to_offset(0x637617F8),
                bytes.fromhex("03 4b 04 4a 7b 44 9b 58 08 33 03 60 70 47"),
                "PathProcessPrmAccessor base constructor")
    check_exact(blob, va_to_offset(0x63761854),
                bytes.fromhex("38 b5 05 46 ff f7 ce ff 04 4c 28 46 04 4b 7c 44 e3 58 08 33 2b 60 00 23"),
                "PathProcessPrmAccessor constructor")
    check_exact(blob, va_to_offset(0x63761B94),
                bytes.fromhex("70 b5 08 4c 08 4b 7c 44 e5 58 28 46 ff f7 58 fe"),
                "PathProcessPrmAccessor static initializer")
    check_exact(blob, va_to_offset(0x63761BA0), bytes.fromhex("ff f7 58 fe"),
                "PathProcessPrmAccessor constructor callsite")
    check_exact(blob, va_to_offset(0x63761BB2), bytes.fromhex("7f f3 f7 bf"),
                "PathProcessPrmAccessor registration helper tail")
    check_exact(blob, va_to_offset(0x63D0420E), bytes.fromhex("40 68 70 47"),
                "PathProcessPrmAccessor +0x08 body")
    check_exact(blob, va_to_offset(0x63D04212), bytes.fromhex("40 68 6c 30 70 47"),
                "PathProcessPrmAccessor +0x0C body")
    print("  PathProcessPrmAccessor RTTI, vtable, singleton slot, constructor and registration: PASS")

    # PathProcessPrms is a different class. Its payload property is at +0x0c;
    # the selector handler also consumes other vtable methods at +0x54..+0x60.
    prms_vtable = 0x645863C8
    if u32(blob, va_to_offset(prms_vtable - 4)) != 0x645B490C:
        raise ValueError("PathProcessPrms RTTI pointer mismatch")
    prms_name = b"N3VEF15PathProcessPrmsE\x00"
    if blob[va_to_offset(0x63F5A063):va_to_offset(0x63F5A063)+len(prms_name)] != prms_name:
        raise ValueError("PathProcessPrms RTTI name mismatch")
    prms_slots = (
        (0x08, 0x63D04261, "payload getter"),
        (0x14, 0x63D04265, "payload setter"),
        (0x54, 0x63D0423B, "metadata method +0x54"),
        (0x58, 0x63D04655, "metadata method +0x58"),
        (0x5C, 0x63D04651, "metadata method +0x5c"),
        (0x60, 0x63D04469, "metadata method +0x60"),
        (0x64, 0x63D04479, "metadata method +0x64"),
    )
    for slot_off, expected, label in prms_slots:
        if u32(blob, va_to_offset(prms_vtable + slot_off)) != expected:
            raise ValueError(f"PathProcessPrms {label} vtable mismatch")
    check_exact(blob, va_to_offset(0x63D04260), bytes.fromhex("c0 68 70 47"),
                "PathProcessPrms payload getter body")
    check_exact(blob, va_to_offset(0x63D04264), bytes.fromhex("c1 60 70 47"),
                "PathProcessPrms payload setter body")
    check_exact(blob, va_to_offset(0x63D0423A), bytes.fromhex("00 23 80 f8 4a 32 70 47"),
                "PathProcessPrms +0x54 state reset")
    check_exact(blob, va_to_offset(0x63D04654), bytes.fromhex("5d f6 3e b3"),
                "PathProcessPrms +0x58 adapter tail branch")
    check_exact(blob, va_to_offset(0x63D04650), bytes.fromhex("5b f6 06 b3"),
                "PathProcessPrms +0x5c adapter tail branch")
    check_exact(blob, va_to_offset(0x63D04468),
                bytes.fromhex("90 f8 45 32 0b b9 80 8a 70 47 4f f0 ff 30"),
                "PathProcessPrms +0x60 state/halfword accessor")
    check_exact(blob, va_to_offset(0x63D04478), bytes.fromhex("80 f8 46 12 70 47"),
                "PathProcessPrms +0x64 state-byte setter")
    print("  PathProcessPrms payload property and +0x54/+0x58/+0x5c/+0x60/+0x64 vtable methods: PASS")

    # VefPathCmdSetPath constructor and registration. 0x63D01D40 is its
    # deleting-destructor wrapper, not its constructor.
    setpath_vtable = 0x64585C70
    if u32(blob, va_to_offset(setpath_vtable - 4)) != 0x645B4728:
        raise ValueError("VefPathCmdSetPath RTTI pointer mismatch")
    setpath_name = b"N3VEF17VefPathCmdSetPathE\x00"
    if blob[va_to_offset(0x63F59D04):va_to_offset(0x63F59D04)+len(setpath_name)] != setpath_name:
        raise ValueError("VefPathCmdSetPath RTTI name mismatch")
    if u32(blob, va_to_offset(0x646407CC)) != setpath_vtable - 8:
        raise ValueError("VefPathCmdSetPath vtable GOT slot mismatch")
    if u32(blob, va_to_offset(setpath_vtable + 0x14)) != 0x6375E569:
        raise ValueError("VefPathCmdSetPath handler vtable slot mismatch")
    check_exact(blob, va_to_offset(0x6375E9F0),
                bytes.fromhex("38 b5 04 46 ff f7 ec ff 05 4d 20 46 05 4b 7d 44 eb 58 08 33 23 60 00 23 63 60 a3 60 38 bd"),
                "VefPathCmdSetPath constructor")
    check_exact(blob, va_to_offset(0x6375EB12), bytes.fromhex("ff f7 6d ff"),
                "VefPathCmdSetPath initializer constructor call")
    check_exact(blob, va_to_offset(0x6375EB22), bytes.fromhex("83 f3 3f f8"),
                "VefPathCmdSetPath registration helper call")
    check_exact(blob, va_to_offset(0x6375E658), bytes.fromhex("a3 f1 dc f3"),
                "VefPathCmdSetPath hand-off to command adapter")
    check_exact(blob, va_to_offset(0x63D01D40),
                bytes.fromhex("10 b5 04 46 5c f6 9a f1 20 46 df f5 21 ff"),
                "VefPathCmdSetPath deleting-destructor wrapper")
    print("  VefPathCmdSetPath RTTI, constructor, registration and adapter hand-off: PASS")


    print("vef_selector11_table:")
    check_exact(blob, va_to_offset(0x63761F7A),
                bytes.fromhex("2e 4b 2e 4a 7b 44 7a 44 1a 60 08 22 2d 4b 7b 44 1c 80 10 bd"),
                "VEF selector 11 table assignment")
    mode11_slot = thumb_add_pc(0x63761F7E, thumb_ldr_literal(0x63761F7A, 0xB8))
    mode11_table = thumb_add_pc(0x63761F80, thumb_ldr_literal(0x63761F7C, 0xB8))
    mode11_count_slot = thumb_add_pc(0x63761F88, thumb_ldr_literal(0x63761F86, 0xB4))
    if (mode11_slot, mode11_table, mode11_count_slot) != (0x6425961C, 0x645B492C, 0x6449A782):
        raise ValueError("VEF selector 11 table assignment mismatch")
    mode11_bytes = blob[va_to_offset(mode11_table):va_to_offset(mode11_table) + 8 * 56]
    mode11_hash = hashlib.sha256(mode11_bytes).hexdigest()
    if mode11_hash != "57e485dec54a731a8e188d2de9913975f738aa0e5128944b88edb67931e6910b":
        raise ValueError(f"VEF selector 11 table hash mismatch: {mode11_hash}")
    mode11_expected = (
        ((1920,1080),(1920,1080),(1920,1080),0x3FE),
        ((1920,1080),(1280,720),(1280,720),0x294),
        ((1440,1080),(1280,720),(1280,720),0x294),
        ((1280,720),(1280,720),(1280,720),0x294),
        ((1920,540),(1920,1080),(1920,1080),0x3FE),
        ((1920,540),(1280,720),(1280,720),0x294),
        ((1440,540),(1280,720),(1280,720),0x294),
        ((0,0),(1280,720),(1280,720),0x294),
    )
    for index, (lookup, valid, canvas, unit_type) in enumerate(mode11_expected):
        off = va_to_offset(mode11_table + index * 56)
        actual = (
            struct.unpack_from("<HH", blob, off + 0x0C),
            struct.unpack_from("<HH", blob, off + 0x14),
            struct.unpack_from("<HH", blob, off + 0x18),
            u32(blob, off + 0x28),
        )
        if actual != (lookup, valid, canvas, unit_type):
            raise ValueError(f"VEF selector 11 record {index} mismatch: {actual!r}")
    print(f"  Selector 11 selects 8 records at 0x645B492C; SHA-256={mode11_hash}: PASS")
    print("  This table has a 1920x1080 record using unit type 0x3FE and HD resize records using 0x294.")
    print("  It remains a VEF path table; neither its user-facing mode nor its relationship to Cine422 is established.")


    print("vef_set_path_command_to_pathmanager_selector:")
    # VEF::VefPathCmdSetPath RTTI/vtable and its +0x14 command method.
    if u32(blob, va_to_offset(0x64585C6C)) != 0x645B4728:
        raise ValueError("VefPathCmdSetPath vtable RTTI pointer mismatch")
    if u32(blob, va_to_offset(0x64585C84)) != 0x6375E569:
        raise ValueError("VefPathCmdSetPath vtable +0x14 target mismatch")
    vef_set_path_name = b"N3VEF17VefPathCmdSetPathE\x00"
    if blob[va_to_offset(0x63F59D04):va_to_offset(0x63F59D04)+len(vef_set_path_name)] != vef_set_path_name:
        raise ValueError("VefPathCmdSetPath RTTI name mismatch")
    check_exact(blob, va_to_offset(0x6375E568),
                bytes.fromhex("13 68 2d e9 f0 47 07 46 5b 6f 86 b0 10 46 0c 46 15 46"),
                "VefPathCmdSetPath method entry")
    check_exact(blob, va_to_offset(0x6375E658), bytes.fromhex("a3 f1 dc f3"),
                "VefPathCmdSetPath PathManager wrapper call")

    # The PathManager's +0x18 method is called by this wrapper with the
    # PathProcessPrms-style input pointer passed through unchanged in r1.
    check_exact(blob, va_to_offset(0x63D01E14),
                bytes.fromhex("2d e9 f0 43 85 b0 0c 46 91 46 05 46"),
                "PathManager +0x18 call wrapper entry")
    check_exact(blob, va_to_offset(0x63D01E42),
                bytes.fromhex("97 69 4a 46 ad f8 0e 00 40 46 b8 47"),
                "PathManager +0x18 virtual dispatch")
    if u32(blob, va_to_offset(0x6458627C)) != 0x645B48D8:
        raise ValueError("PathManager vtable RTTI pointer mismatch")
    if u32(blob, va_to_offset(0x64586298)) != 0x63D04115:
        raise ValueError("PathManager vtable +0x18 target mismatch")
    path_manager_name = b"N3VEF11PathManagerE\x00"
    if blob[va_to_offset(0x63F5A014):va_to_offset(0x63F5A014)+len(path_manager_name)] != path_manager_name:
        raise ValueError("PathManager RTTI name mismatch")
    check_exact(blob, va_to_offset(0x63D04122),
                bytes.fromhex("0b 68 89 46 00 27 9b 68 98 47"),
                "PathManager obtains PathProcessPrms payload via virtual +0x08")
    check_exact(blob, va_to_offset(0x63D0417A),
                bytes.fromhex("13 88 62 68 cb f8 00 30"),
                "PathManager copies first payload u16 into +0x14f4")
    check_exact(blob, va_to_offset(0x63D041FE),
                bytes.fromhex("5d f6 33 f6"),
                "PathManager invokes VEF selector with payload key")

    print("  VefPathCmdSetPath passes its r1 PathProcessPrms-style object through wrapper 0x63D01E14.")
    print("  The wrapper dispatches PathManager vtable +0x18 (0x63D04114).")
    print("  PathManager obtains payload via input vtable +0x08, copies its first u16 to this+0x14f4,")
    print("  and passes that internal key to 0x63761E68. The key is a VEF path selector, not yet a UI movie-mode mapping.")


    print("vef_selector_keys_to_pathprocess_owners:")
    # Selector 7 is emitted by PathProcessDowncon.
    if u32(blob, va_to_offset(0x645855EC)) != 0x645B40B4:
        raise ValueError("PathProcessDowncon vtable RTTI pointer mismatch")
    if u32(blob, va_to_offset(0x64585614)) != 0x6374E3B9:
        raise ValueError("PathProcessDowncon selector method vtable pointer mismatch")
    downcon_name = b"N3VEF18PathProcessDownconE\x00"
    if blob[va_to_offset(0x63F597C4):va_to_offset(0x63F597C4)+len(downcon_name)] != downcon_name:
        raise ValueError("PathProcessDowncon RTTI name mismatch")
    check_exact(blob, va_to_offset(0x6374E3B8),
                bytes.fromhex("2d e9 f0 4f 1e 46 13 68 97 b0 83 46 10 46 0d 46 9b 68 98 47"),
                "PathProcessDowncon method")
    check_exact(blob, va_to_offset(0x6374E406),
                bytes.fromhex("07 20 13 f0 2e fd"),
                "PathProcessDowncon selector-7 call")

    # Selector 11 is emitted by PathProcessMapDownconHd.
    if u32(blob, va_to_offset(0x64585784)) != 0x645B4128:
        raise ValueError("PathProcessMapDownconHd vtable RTTI pointer mismatch")
    if u32(blob, va_to_offset(0x64585794)) != 0x63750ECD:
        raise ValueError("PathProcessMapDownconHd selector method vtable pointer mismatch")
    mapdowncon_name = b"N3VEF23PathProcessMapDownconHdE\x00"
    if blob[va_to_offset(0x63F5987B):va_to_offset(0x63F5987B)+len(mapdowncon_name)] != mapdowncon_name:
        raise ValueError("PathProcessMapDownconHd RTTI name mismatch")
    check_exact(blob, va_to_offset(0x63750ECC),
                bytes.fromhex("2d e9 f0 4f c7 b0 1e 46 0b 68 50 9f 05 46 08 46 14 46 9b 68 b7 f8"),
                "PathProcessMapDownconHd method")
    check_exact(blob, va_to_offset(0x63750F00),
                bytes.fromhex("0b 20 10 f0 b1 ff"),
                "PathProcessMapDownconHd selector-11 call")
    print("  Direct selector 7 call is inside PathProcessDowncon (0x6374E3B8).")
    print("  Direct selector 11 call is inside PathProcessMapDownconHd (0x63750ECC).")
    print("  These are VEF path-process owners; their presence alone does not prove either is used by stock movie recording.")


    print("vef_downcon_sd_geometry_tables:")
    downcon_inputs = (
        (1920,1080),(1440,1080),(1280,720),(640,480),(1920,540),
        (1440,540),(640,240),(720,240),(720,288),(0,0),
    )
    downcon_tables = (
        (0x645B53AC, 0x187, 576, "selector 7 / 720x576 / type 0x187"),
        (0x645B55DC, 0x1B0, 576, "selector 7 / 720x576 / type 0x1B0"),
        (0x645B5A74, 0x187, 480, "selector 7 / 720x480 / type 0x187"),
        (0x645B4B24, 0x1B0, 480, "selector 7 / 720x480 / type 0x1B0"),
    )
    for table_va, unit_type, height, label in downcon_tables:
        for index, (input_w, input_h) in enumerate(downcon_inputs):
            off = va_to_offset(table_va + index * 56)
            actual = (
                struct.unpack_from("<HH", blob, off + 0x0C),
                struct.unpack_from("<HH", blob, off + 0x14),
                struct.unpack_from("<HH", blob, off + 0x18),
                u32(blob, off + 0x28),
            )
            expected = ((input_w,input_h),(720,height),(768,height),unit_type)
            if actual != expected:
                raise ValueError(f"{label} record {index} mismatch: expected {expected!r}, got {actual!r}")
        print(f"  {label}: 10 input→SD output records PASS")
    print("  PathProcessDowncon's selector-7 tables map listed HD/SD source sizes to SD 720x480/576 valid images.")
    print("  The 768-pixel canvas and unit types 0x187/0x1B0 are table values; no pixel packing is inferred.")


    print("vef_pathprocess_constructor_registration:")
    check_exact(blob, va_to_offset(0x63761068),
                bytes.fromhex("73 b5 5f 4c 5f 4b 7c 44 5f 4e e5 58 7e 44 28 46 ff f7 b4 ff"),
                "VEF process registration initializer")
    check_exact(blob, va_to_offset(0x63761128),
                bytes.fromhex("ff f7 88 fe 41 4b 30 46 41 4e 2a 46"),
                "PathProcessDowncon constructor call and registration setup")
    check_exact(blob, va_to_offset(0x63761138),
                bytes.fromhex("80 f3 34 fd 30 46 ff f7"),
                "PathProcessDowncon registration helper call")
    check_exact(blob, va_to_offset(0x63761180),
                bytes.fromhex("ff f7 e0 fe 33 4b 30 46 33 4e 2a 46"),
                "PathProcessMapDownconHd constructor call and registration setup")
    check_exact(blob, va_to_offset(0x63761190),
                bytes.fromhex("80 f3 08 fd 09 21 30 46"),
                "PathProcessMapDownconHd registration helper call")
    check_exact(blob, va_to_offset(0x63AE1BA4),
                bytes.fromhex("03 46 08 46 80 b4 19 46 00 af bd 46 80 bc 04 f0 cf bd"),
                "VEF registration argument-swap thunk")
    check_exact(blob, va_to_offset(0x63AE6754),
                bytes.fromhex("2d e9 f8 43 04 46 4d f6 1c 40 15 46 00 af c6 f2 5e 40 0e 46"),
                "shared VEF object registration helper")
    check_exact(blob, va_to_offset(0x63AE6786),
                bytes.fromhex("60 5c 60 9e f2 c6 40 5e 68 11 60 dd"),
                "VEF registration node stores token/object/owner fields")
    print("  VEF initializer constructs PathProcessDowncon and PathProcessMapDownconHd, then registers both.")
    print("  Registration helper stores a linked-list node; this proves subsystem registration, not active movie-mode selection.")


    print("pathmanager_key_to_static_pathprocess_object_map:")
    check_exact(blob, va_to_offset(0x63760B04),
                bytes.fromhex("70 b5 06 46 11 4b 00 f5 a6 55 00 24 7b 44 43 60"),
                "PathManager +0x08 installs static PathProcess lookup table")
    process_table_va = thumb_add_pc(0x63760B10, thumb_ldr_literal(0x63760B08, 0x44))
    if process_table_va != 0x645B4898:
        raise ValueError(f"PathManager PathProcess table base mismatch: {process_table_va:#010x}")
    expected_process_objects = (
        0x642572A8, 0x64257E7C, 0x64257630, 0x64257E84,
        0x642592AC, 0x64256F2C, 0x64257A40, 0x6425762C,
        0x64257E74, 0x64258914, 0x64256590, 0x642572AC,
        0x64257628, 0x64257E80, 0x64256F28, 0x642572A8,
    )
    actual_process_objects = tuple(u32(blob, va_to_offset(process_table_va + i * 4)) for i in range(16))
    if actual_process_objects != expected_process_objects:
        raise ValueError(f"PathManager ProcessPrms key table mismatch: {actual_process_objects!r}")
    process_table_hash = hashlib.sha256(
        blob[va_to_offset(process_table_va):va_to_offset(process_table_va) + 16 * 4]
    ).hexdigest()
    if process_table_hash != "d715f444f3878f74a1ac063d4ba54cb6d5faf87ee9a85ff916274f6cefcccdc6":
        raise ValueError(f"PathManager ProcessPrms table SHA-256 mismatch: {process_table_hash}")
    # The VEF initializer loads each static object address from a PC-relative
    # literal, registers the preceding object, then constructs the next one.
    key7_object = thumb_add_pc(0x63761120, thumb_ldr_literal(0x6376111A, 0x114))
    key11_object = thumb_add_pc(0x63761178, thumb_ldr_literal(0x63761172, 0xDC))
    if key7_object != expected_process_objects[7] or key11_object != expected_process_objects[11]:
        raise ValueError("PathProcess key 7/11 initializer object address mismatch")
    check_exact(blob, va_to_offset(0x63761128), bytes.fromhex("ff f7 88 fe"),
                "PathProcessDowncon constructor call at key-7 object")
    check_exact(blob, va_to_offset(0x63761180), bytes.fromhex("ff f7 e0 fe"),
                "PathProcessMapDownconHd constructor call at key-11 object")
    check_exact(blob, va_to_offset(0x63761138), bytes.fromhex("80 f3 34 fd"),
                "key-7 Downcon object registration helper call")
    check_exact(blob, va_to_offset(0x63761190), bytes.fromhex("80 f3 08 fd"),
                "key-11 MapDownconHd object registration helper call")
    print(f"  PathManager +0x08 installs object table 0x{process_table_va:08x}; 16 entries/hash: PASS")
    print(f"  key 7 -> {key7_object:#010x} -> PathProcessDowncon constructor 0x63760E3C: PASS")
    print(f"  key 11 -> {key11_object:#010x} -> PathProcessMapDownconHd constructor 0x63760F44: PASS")
    print("  Key 15 aliases key 0. Other key-to-class identities are not inferred in this check.")


    print("pathmanager_all_pathprocess_keys_0_to_14:")
    pathprocess_rows = (
        (0, 0x642572A8, 0x63760CD4, 0x6463D718, 0x64585628, 0x645B40C0, "N3VEF15PathProcessIdleE", 0x63CFC502, "38 b5 05 46 ff f7 e4 ff"),
        (1, 0x64257E7C, 0x63760CF4, 0x6463B568, 0x645857F8, 0x645B4138, "N3VEF16PathProcessNoMemE", 0x63CFD63A, "38 b5 05 46 ff f7 d4 ff"),
        (2, 0x64257630, 0x63760D14, 0x646394AC, 0x645855B8, 0x645B40A8, "N3VEF18PathProcessDaterecE", 0x6374E1F8, "38 b5 05 46 ff f7 c4 ff"),
        (3, 0x64257E84, 0x63760D34, 0x6463EE50, 0x645854A0, 0x645B4088, "N3VEF19PathProcessColorbarE", 0x6374CC1C, "38 b5 05 46 ff f7 b4 ff"),
        (4, 0x642592AC, 0x63760D54, 0x6463BF20, 0x64585830, 0x645B4144, "N3VEF16PathProcessNoRecE", 0x63751284, "f8 b5 04 46 ff f7 a4 ff 18 4d 40 26"),
        (5, 0x64256F2C, 0x63760DC8, 0x64642018, 0x64585670, 0x645B40D4, "N3VEF14PathProcessMapE", 0x6374EAC0, "38 b5 04 46 ff f7 6a ff"),
        (6, 0x64257A40, 0x63760E1C, 0x6463CC58, 0x64585718, 0x645B4110, "N3VEF21PathProcessMapDownconE", 0x63750380, "38 b5 05 46 ff f7 d2 ff"),
        (7, 0x6425762C, 0x63760E3C, 0x6463AA44, 0x645855F0, 0x645B40B4, "N3VEF18PathProcessDownconE", 0x6374E324, "38 b5 05 46 ff f7 30 ff"),
        (8, 0x64257E74, 0x63760E5C, 0x6464248C, 0x64585868, 0x645B4158, "N3VEF17PathProcessScrollE", 0x63CFE67E, "38 b5 05 46 ff f7 20 ff"),
        (9, 0x64258914, 0x63760E7C, 0x646391BC, 0x645858A0, 0x645B4164, "N3VEF15PathProcessZoomE", 0x63753360, "70 b5 04 46 ff f7 10 ff 14 4d 4f f4"),
        (10,0x64256590, 0x63760EE0, 0x64640764, 0x64585580, 0x645B409C, "N3VEF25PathProcessCompressScrollE", 0x6374D27C, "70 b5 04 46 ff f7 de fe 14 4d 4f f4"),
        (11,0x642572AC, 0x63760F44, 0x64641430, 0x64585788, 0x645B4128, "N3VEF23PathProcessMapDownconHdE", 0x63750ECC, "38 b5 05 46 ff f7 3e ff"),
        (12,0x64257628, 0x63760F84, 0x646401FC, 0x645861A0, 0x645B4868, "N3VEF22PathProcessExtVinDvCamE", 0x63D03610, "38 b5 05 46 ff f7 ec ff"),
        (13,0x64257E80, 0x63760FA4, 0x646406A4, 0x64586210, 0x645B4880, "N3VEF23PathProcessExtVinResizeE", 0x63D03610, "38 b5 05 46 ff f7 dc ff"),
        (14,0x64256F28, 0x63760FC4, 0x64641674, 0x64586248, 0x645B488C, "N3VEF23PathProcessExtVoutDvCamE", 0x63D03610, "38 b5 05 46 ff f7 cc ff"),
    )
    for key, obj, ctor, vtable_slot, vtable, typeinfo, rtti_name, setpath_fn, ctor_sig in pathprocess_rows:
        check_exact(blob, va_to_offset(ctor), bytes.fromhex(ctor_sig), f"PathProcess key {key} constructor")
        if u32(blob, va_to_offset(vtable_slot)) != vtable - 8:
            raise ValueError(f"PathProcess key {key} constructor vtable slot mismatch")
        if u32(blob, va_to_offset(vtable - 4)) != typeinfo:
            raise ValueError(f"PathProcess key {key} RTTI/typeinfo link mismatch")
        name_ptr = u32(blob, va_to_offset(typeinfo + 4))
        expected_name = rtti_name.encode("ascii") + b"\x00"
        actual_name = blob[va_to_offset(name_ptr):va_to_offset(name_ptr)+len(expected_name)]
        if actual_name != expected_name:
            raise ValueError(f"PathProcess key {key} RTTI name mismatch: {actual_name!r}")
        if (u32(blob, va_to_offset(vtable + 0x0C)) & ~1) != setpath_fn:
            raise ValueError(f"PathProcess key {key} SetPath virtual method mismatch")
        if u32(blob, va_to_offset(0x645B4898 + key * 4)) != obj:
            raise ValueError(f"PathManager key {key} object-address mismatch")
        print(f"  key {key:02d} -> {rtti_name} @ {obj:#010x}; SetPath virtual={setpath_fn:#010x}: PASS")
    if u32(blob, va_to_offset(0x645B4898 + 15 * 4)) != 0x642572A8:
        raise ValueError("PathManager key 15 is no longer an alias of key 0")
    print("  key 15 -> key 0 (PathProcessIdle) alias: PASS")
    print("  Keys 12-14 share SetPath virtual stub 0x63D03610; this only identifies that vtable slot, not their other behaviors.")


    pathprocess_ctor_callsites = (
        (0, 0x6376108E, "ff f7 21 fe"),
        (1, 0x637610A4, "ff f7 26 fe"),
        (2, 0x637610BA, "ff f7 2b fe"),
        (3, 0x637610D0, "ff f7 30 fe"),
        (4, 0x637610E6, "ff f7 35 fe"),
        (5, 0x637610FC, "ff f7 64 fe"),
        (6, 0x63761112, "ff f7 83 fe"),
        (7, 0x63761128, "ff f7 88 fe"),
        (8, 0x6376113E, "ff f7 8d fe"),
        (9, 0x63761154, "ff f7 92 fe"),
        (10,0x6376116A, "ff f7 b9 fe"),
        (11,0x63761180, "ff f7 e0 fe"),
        (12,0x63761198, "ff f7 f4 fe"),
        (13,0x637611B8, "ff f7 f4 fe"),
        (14,0x637611D2, "ff f7 f7 fe"),
    )
    for key, callsite, signature in pathprocess_ctor_callsites:
        check_exact(blob, va_to_offset(callsite), bytes.fromhex(signature),
                    f"VEF initializer key {key} constructor callsite")
    check_exact(blob, va_to_offset(0x63760D5C),
                bytes.fromhex("18 4d 40 26 18 4b 32 46 7d 44 15 4f 04 f1 1c 00 eb 58 00 25 29 46 27 61 08 33 a5 82 23 60"),
                "PathProcessNoRec primary vtable assignment")
    check_exact(blob, va_to_offset(0x63760E84),
                bytes.fromhex("14 4d 4f f4 46 76 14 4b 40 22 7d 44 04 f1 10 00 eb 58 25 00 29 46 25 81 08 33 23 60"),
                "PathProcessZoom primary vtable assignment")
    check_exact(blob, va_to_offset(0x63760EE8),
                bytes.fromhex("14 4d 4f f4 46 76 14 4b 40 22 7d 44 04 f1 10 00 eb 58 25 00 29 46 25 81 08 33 23 60"),
                "PathProcessCompressScroll primary vtable assignment")
    print("  VEF initializer constructor callsites keys 0-14: PASS")
    print("  Non-simple primary vtable stores for keys 4, 9 and 10: PASS")


    print("pathprocessprms_setter_callsite_audit:")

    # PathProcessPrms concrete wrapper: address point 0x645863C8.
    if u32(blob, va_to_offset(0x645863C4)) != 0x645B490C:
        raise ValueError("PathProcessPrms RTTI/typeinfo link mismatch")
    prms_name_ptr = u32(blob, va_to_offset(0x645B490C + 4))
    prms_name = b"N3VEF15PathProcessPrmsE\x00"
    if blob[va_to_offset(prms_name_ptr):va_to_offset(prms_name_ptr)+len(prms_name)] != prms_name:
        raise ValueError("PathProcessPrms RTTI name mismatch")
    if u32(blob, va_to_offset(0x645863D0)) != 0x63D04261:
        raise ValueError("PathProcessPrms getter (+0x08) vtable entry mismatch")
    if u32(blob, va_to_offset(0x645863D4)) != 0x63D04269:
        raise ValueError("PathProcessPrms masked getter (+0x0c) vtable entry mismatch")
    if u32(blob, va_to_offset(0x645863DC)) != 0x63D04265:
        raise ValueError("PathProcessPrms setter (+0x14) vtable entry mismatch")
    check_exact(blob, va_to_offset(0x63D04260), bytes.fromhex("c0 68 70 47"),
                "PathProcessPrms raw getter")
    check_exact(blob, va_to_offset(0x63D04264), bytes.fromhex("c1 60 70 47"),
                "PathProcessPrms pointer/value setter")
    check_exact(blob, va_to_offset(0x63D04268), bytes.fromhex("c0 68 00 f4 7f 40 70 47"),
                "PathProcessPrms masked state getter")
    check_exact(blob, va_to_offset(0x6375FC60), bytes.fromhex("02 4b 03 4a 7b 44 98 58 70 47"),
                "PathProcessPrms +0x5c global-object getter")

    # Each command's own RTTI/vtable identifies the Connect/Disconnect owner.
    # The command methods then invoke the PathProcessPrms-shaped +0x54/+0x5c/
    # +0x0c/+0x14 slot sequence on their incoming parameter object.
    setter_command_rows = (
        (0x645869C0, 0x645B5D58, 0x645869DC, 0x63763CDD,
         0x63F5A24F, "N3VEF26SystemCmdPinRequestConnectE"),
        (0x645869E0, 0x645B5D64, 0x645869FC, 0x63763DED,
         0x63F5A272, "N3VEF29SystemCmdPinRequestDisconnectE"),
        (0x6458F228, 0x645EAF30, 0x6458F244, 0x63ABE0E1,
         0x63FD9A6B, "N15NS_SCALAR_INFRA26SystemCmdPinRequestConnectE"),
        (0x6458F248, 0x645EAF3C, 0x6458F264, 0x63ABE205,
         0x63FD9B3C, "N15NS_SCALAR_INFRA29SystemCmdPinRequestDisconnectE"),
    )
    for header, typeinfo, method_slot, method_ptr, name_ptr, rtti_name in setter_command_rows:
        if u32(blob, va_to_offset(header + 4)) != typeinfo:
            raise ValueError(f"{rtti_name} typeinfo link mismatch")
        if u32(blob, va_to_offset(method_slot)) != method_ptr:
            raise ValueError(f"{rtti_name} command method vtable entry mismatch")
        if u32(blob, va_to_offset(typeinfo + 4)) != name_ptr:
            raise ValueError(f"{rtti_name} name pointer mismatch")
        expected_name = rtti_name.encode("ascii") + b"\\x00"
        actual_name = blob[va_to_offset(name_ptr):va_to_offset(name_ptr)+len(expected_name)]
        if actual_name != expected_name:
            raise ValueError(f"{rtti_name} RTTI name mismatch: {actual_name!r}")

    # The exact success-branch instruction sequence loads r1=1, calls +0x5c,
    # reads the +0x0c masked value, then calls the +0x14 setter. It is present
    # at these four and only these four locations in the pinned firmware.
    setter_sequence = bytes.fromhex(
        "01 21 db 6d 20 46 98 47 23 68 20 46 db 68 98 47 "
        "23 68 5b 69 05 46 20 46 98 47"
    )
    expected_setter_sites = [
        va_to_offset(0x63763D26),
        va_to_offset(0x63763E36),
        va_to_offset(0x63ABE12E),
        va_to_offset(0x63ABE252),
    ]
    actual_setter_sites = all_offsets(blob, setter_sequence)
    if actual_setter_sites != expected_setter_sites:
        raise ValueError(
            "PathProcessPrms-shaped Connect/Disconnect setter sequence locations changed: "
            f"expected {[hex(x) for x in expected_setter_sites]}, "
            f"got {[hex(x) for x in actual_setter_sites]}"
        )
    print("  PathProcessPrms getter/setter vtable and function bodies: PASS")
    print("  VEF and NS_SCALAR_INFRA Connect/Disconnect RTTI/vtables: PASS")
    print("  Four matching setter call sequences (r1=1) and no other exact matches: PASS")
    print("  These calls are command-state updates; the initial movie-mode payload producer remains unresolved.")

    # Cross-check the stock fingerprints used by the repository's existing
    # 4.9K-to-1080p hires module. This confirms exact-target bytes only; it
    # does not prove each patch site's semantic role or native 4K 4:2:2 output.
    hires_stock_sites = (
        (0x03E934C4, bytes.fromhex("01 00 00 00"), "hires SSYC 0x2d7 pool word"),
        (0x0395AED2, bytes.fromhex("04 22 12 92 03 32"), "hires VFX format record 1"),
        (0x0395AFEC, bytes.fromhex("04 22 24 92 03 32"), "hires VFX format record 2"),
        (0x039253AC, APL0_STOCK, "hires APL0 candidate"),
        (0x0368C976, bytes.fromhex("00 23"), "hires IMOLA chroma setter"),
        (0x039FA568, INPUT_WIDTH_STOCK, "hires IMOLA width candidate"),
        (0x03E8A645, bytes.fromhex("64 33 01 00 05 07"), "hires AVC row 0 profile"),
        (0x03E8A658, bytes.fromhex("68 20 17 00"), "hires AVC row 0 target bitrate"),
        (0x03E8A660, bytes.fromhex("ae 2f 00 00"), "hires AVC row 0 peak bitrate"),
        (0x03E8A668, bytes.fromhex("74 19 03 00"), "hires AVC row 0 CPB"),
        (0x03E8EFC0, bytes.fromhex("00 01 01 03 05 07"), "hires create_ch record 0"),
    )
    for pa, expected, label in hires_stock_sites:
        check_exact(blob, pa_to_offset(pa), expected, label)
    print(f"existing_hires_stock_fingerprints={len(hires_stock_sites)}/11 PASS")
    print("  This is a stock-byte check only, not a bitstream/hardware validation.")

    print("LIMITS:")
    print("  SSYC runtime state words/paired flags are not identified by this static audit.")
    print("  Encoder row support does not prove a full-sensor 6K readout at 59.94p.")
    print("  0x0368C976 is a high-confidence IMOLA input_image_chroma setter (stock forces zero); no deployable patch exists.")
    print("  Candidate InputBufferWidth/APL0 bytes are not a deployable patch or a claim of a working port.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
