from __future__ import annotations

import struct
import tempfile
import unittest
from pathlib import Path

from tools.scan_opengate_path_a_target import (
    AVCAM_PA_BASE,
    AVCAM_VA_BASE,
    ORIL_DATA_SIZE_EXPECTED,
    ORIL_DATA_VA_EXPECTED,
    ORIL_MAGIC_0,
    ORIL_MAGIC_1,
    ORIL_VERSION,
    SYNCRC_PATCHED,
    SYNCRC_STOCK,
    SYNCRC_TBB_SIGNATURE,
    TKHD_SERIALIZER_PROLOGUE,
    ScanError,
    scan_avcam,
    scan_libmpr,
    scan_target,
    write_json_report_exclusive,
)


def make_avcam(*, copies: int = 1, bad_oril: bool = False) -> bytes:
    data = bytearray(0x3000)
    struct.pack_into("<III", data, 0, ORIL_MAGIC_0, ORIL_MAGIC_1, ORIL_VERSION)
    struct.pack_into(
        "<II",
        data,
        0xB8,
        ORIL_DATA_VA_EXPECTED,
        ORIL_DATA_SIZE_EXPECTED + (1 if bad_oril else 0),
    )
    for i in range(copies):
        pos = 0x200 + i * 0x100
        data[pos:pos + len(SYNCRC_TBB_SIGNATURE)] = SYNCRC_TBB_SIGNATURE
    return bytes(data)


def make_arm_elf(*, prologue_copies: int = 1, executable: bool = True) -> bytes:
    data = bytearray(0x1000)
    data[0:16] = b"\x7fELF" + bytes([1, 1, 1, 0]) + bytes(8)
    struct.pack_into("<H", data, 16, 3)      # ET_DYN
    struct.pack_into("<H", data, 18, 40)     # EM_ARM
    struct.pack_into("<I", data, 20, 1)      # EV_CURRENT
    struct.pack_into("<I", data, 28, 52)     # e_phoff
    struct.pack_into("<H", data, 40, 52)     # e_ehsize
    struct.pack_into("<H", data, 42, 32)     # e_phentsize
    struct.pack_into("<H", data, 44, 1)      # e_phnum
    flags = 5 if executable else 4           # PF_R | PF_X or PF_R
    struct.pack_into(
        "<IIIIIIII", data, 52,
        1, 0, 0x10000, 0, len(data), len(data), flags, 0x1000,
    )
    for i in range(prologue_copies):
        pos = 0x200 + i * 0x100
        data[pos:pos + len(TKHD_SERIALIZER_PROLOGUE)] = TKHD_SERIALIZER_PROLOGUE
    return bytes(data)


class ScanOpenGatePathATests(unittest.TestCase):
    def test_avcam_unique_candidate_and_addresses(self) -> None:
        result = scan_avcam(make_avcam())
        self.assertEqual(result["status"], "unique_candidate")
        match = result["matches"][0]
        patch_off = 0x204
        self.assertEqual(int(match["patch_file_offset"], 16), patch_off)
        self.assertEqual(int(match["patch_pa_candidate"], 16), AVCAM_PA_BASE + patch_off)
        self.assertEqual(int(match["patch_va_candidate"], 16), AVCAM_VA_BASE + patch_off)
        self.assertEqual(bytes.fromhex(match["stock_halfword"]), SYNCRC_STOCK)
        self.assertEqual(bytes.fromhex(match["patched_halfword_candidate"]), SYNCRC_PATCHED)

    def test_avcam_duplicate_signature_is_ambiguous(self) -> None:
        result = scan_avcam(make_avcam(copies=2))
        self.assertEqual(result["status"], "ambiguous")
        self.assertEqual(result["match_count"], 2)

    def test_avcam_oril_mismatch_aborts(self) -> None:
        with self.assertRaises(ScanError):
            scan_avcam(make_avcam(bad_oril=True))

    def test_libmpr_unique_signature_must_be_executable(self) -> None:
        result = scan_libmpr(make_arm_elf())
        self.assertEqual(result["status"], "unique_candidate_requires_disassembly")
        self.assertTrue(result["matches"][0]["inside_executable_pt_load"])
        self.assertEqual(int(result["matches"][0]["segment_vaddr_candidate"], 16), 0x10200)

    def test_libmpr_ambiguous_signature_is_rejected(self) -> None:
        result = scan_libmpr(make_arm_elf(prologue_copies=2))
        self.assertEqual(result["status"], "ambiguous")

    def test_libmpr_signature_outside_executable_segment_is_rejected(self) -> None:
        result = scan_libmpr(make_arm_elf(executable=False))
        self.assertEqual(result["status"], "match_not_in_executable_segment")

    def test_non_arm_elf_is_rejected(self) -> None:
        bad = bytearray(make_arm_elf())
        struct.pack_into("<H", bad, 18, 3)
        with self.assertRaises(ScanError):
            scan_libmpr(bytes(bad))

    def test_scan_report_is_never_marked_buildable(self) -> None:
        report = scan_target(make_avcam(), make_arm_elf())
        self.assertFalse(report["buildable"])
        self.assertFalse(report["installable"])
        self.assertFalse(report["camera_accessed"])
        self.assertFalse(report["firmware_files_modified"])

    def test_report_writer_never_overwrites_firmware_or_existing_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "av-cam.bin"
            source.write_bytes(b"firmware")
            with self.assertRaises(ScanError):
                write_json_report_exclusive(source, "{}\\n", (source,))
            self.assertEqual(source.read_bytes(), b"firmware")

            report = Path(tmp) / "report.json"
            report.write_text("existing", encoding="utf-8")
            with self.assertRaises(ScanError):
                write_json_report_exclusive(report, "{}\\n", (source,))
            self.assertEqual(report.read_text(encoding="utf-8"), "existing")

            fresh = Path(tmp) / "fresh-report.json"
            write_json_report_exclusive(fresh, "{}\\n", (source,))
            self.assertEqual(fresh.read_text(encoding="utf-8"), "{}\\n")


if __name__ == "__main__":
    unittest.main()
