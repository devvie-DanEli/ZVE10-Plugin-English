#!/usr/bin/env python3
"""Read-only candidate scanner for an AlphaPrism OpenGate Path-A ZV-E10 port.

This tool does not patch firmware, emit a .mod, or access a camera. It finds
candidate byte signatures in caller-supplied firmware files and writes a JSON
report only. A unique signature is a lead for manual disassembly, not proof
that the hook is safe to build or run.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path
from typing import Any

# ZV-E10 Gen 1 ORIL identity used by the repository's existing ZV-E10 table.
AVCAM_PA_BASE = 0x035C6000
AVCAM_VA_BASE = 0x635C6000
ORIL_MAGIC_0 = 0xEA00000A
ORIL_MAGIC_1 = 0x4C49524F  # "ORIL" in little-endian storage
ORIL_VERSION = 4
ORIL_DATA_VA_EXPECTED = 0x64560700
ORIL_DATA_SIZE_EXPECTED = 0x000D7A20

# AlphaPrism Path A: redirect SyncRCCalc's 16:9 TBB entry to 3:2.
SYNCRC_TBB_SIGNATURE = bytes.fromhex("df e8 03 f0 12 16 0c 1c 23 2b 34 00")
SYNCRC_TBB_PATCH_OFFSET = 4
SYNCRC_STOCK = bytes.fromhex("12 16")
SYNCRC_PATCHED = bytes.fromhex("0c 16")

# A6400 tkhd serializer prologue; ZV-E10 function identity is not yet proven.
TKHD_SERIALIZER_PROLOGUE = bytes.fromhex(
    "2d e9 f0 4f b7 b0 04 af 4f f0 00 08"
)

# Evidence-pinned ZV-E10 libmpr images surfaced in AlphaPrism research.
KNOWN_LIBMPR_IMAGES = {
    "68f426bf362783de9e548f5b84d3ba9093097b87de84ff4f94643994f5389a37": {
        "firmware": "2.02",
        "build": "8.2.7.6",
        "evidence": "prism-mods ZV-E10 FW 2.02 WiFiSync profile",
    },
    "e68436d1c7b5387c96cec4c126e482f52a4da8626b211dc4e9317a988a89674a": {
        "firmware": "2.03",
        "build": None,
        "evidence": "prism-research E0867 ZV-E10 2.03 libmpr dump",
    },
}


class ScanError(ValueError):
    """Raised when an input cannot be safely identified."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def find_all(data: bytes, needle: bytes) -> list[int]:
    if not needle:
        raise ValueError("needle must not be empty")
    hits: list[int] = []
    start = 0
    while True:
        pos = data.find(needle, start)
        if pos < 0:
            return hits
        hits.append(pos)
        start = pos + 1


def parse_oril_header(avcam: bytes) -> dict[str, int]:
    if len(avcam) < 0xC0:
        raise ScanError(f"av-cam.bin is too short for ORIL header: {len(avcam)} bytes")
    magic0, magic1, version = struct.unpack_from("<III", avcam, 0)
    data_va, data_size = struct.unpack_from("<II", avcam, 0xB8)
    actual = {
        "magic0": magic0,
        "magic1": magic1,
        "version": version,
        "data_va": data_va,
        "data_size": data_size,
    }
    expected = {
        "magic0": ORIL_MAGIC_0,
        "magic1": ORIL_MAGIC_1,
        "version": ORIL_VERSION,
        "data_va": ORIL_DATA_VA_EXPECTED,
        "data_size": ORIL_DATA_SIZE_EXPECTED,
    }
    mismatches = {
        key: {"expected": expected[key], "actual": value}
        for key, value in actual.items()
        if value != expected[key]
    }
    if mismatches:
        raise ScanError("ZV-E10 ORIL identity mismatch: " + json.dumps(mismatches, sort_keys=True))
    return actual


def parse_elf32_arm_load_segments(elf: bytes) -> list[dict[str, int]]:
    """Parse ELF32 little-endian ARM PT_LOAD headers using only the stdlib."""
    if len(elf) < 52 or elf[:4] != b"\x7fELF":
        raise ScanError("libmpr input is not an ELF file")
    if elf[4] != 1:
        raise ScanError(f"expected ELFCLASS32, got EI_CLASS={elf[4]}")
    if elf[5] != 1:
        raise ScanError(f"expected little-endian ELF, got EI_DATA={elf[5]}")
    machine = struct.unpack_from("<H", elf, 18)[0]
    if machine != 40:
        raise ScanError(f"expected EM_ARM (40), got e_machine={machine}")
    phoff = struct.unpack_from("<I", elf, 28)[0]
    phentsize = struct.unpack_from("<H", elf, 42)[0]
    phnum = struct.unpack_from("<H", elf, 44)[0]
    if phentsize < 32 or phnum == 0 or phoff + phentsize * phnum > len(elf):
        raise ScanError("invalid or truncated ELF32 program-header table")

    segments: list[dict[str, int]] = []
    for index in range(phnum):
        off = phoff + index * phentsize
        p_type, p_offset, p_vaddr, _p_paddr, p_filesz, p_memsz, p_flags, p_align = (
            struct.unpack_from("<IIIIIIII", elf, off)
        )
        if p_type != 1:  # PT_LOAD
            continue
        if p_offset + p_filesz > len(elf):
            raise ScanError(f"PT_LOAD #{index} extends beyond libmpr file")
        segments.append({
            "index": index,
            "offset": p_offset,
            "vaddr": p_vaddr,
            "filesz": p_filesz,
            "memsz": p_memsz,
            "flags": p_flags,
            "align": p_align,
        })
    if not segments:
        raise ScanError("libmpr ELF has no PT_LOAD segments")
    return segments


def scan_avcam(avcam: bytes) -> dict[str, Any]:
    oril = parse_oril_header(avcam)
    hits = find_all(avcam, SYNCRC_TBB_SIGNATURE)
    result: dict[str, Any] = {
        "signature_hex": SYNCRC_TBB_SIGNATURE.hex(),
        "match_count": len(hits),
        "matches": [],
        "status": "not_found" if not hits else "ambiguous" if len(hits) != 1 else "unique_candidate",
        "oril": {k: f"0x{v:08x}" for k, v in oril.items()},
        "write_performed": False,
    }
    for pos in hits:
        patch_off = pos + SYNCRC_TBB_PATCH_OFFSET
        stock = avcam[patch_off:patch_off + 2]
        result["matches"].append({
            "signature_file_offset": f"0x{pos:08x}",
            "patch_file_offset": f"0x{patch_off:08x}",
            "patch_pa_candidate": f"0x{AVCAM_PA_BASE + patch_off:08x}",
            "patch_va_candidate": f"0x{AVCAM_VA_BASE + patch_off:08x}",
            "stock_halfword": stock.hex(),
            "expected_stock": SYNCRC_STOCK.hex(),
            "patched_halfword_candidate": SYNCRC_PATCHED.hex(),
            "site_bytes_match_expected_stock": stock == SYNCRC_STOCK,
        })
    if len(hits) == 1 and result["matches"][0]["site_bytes_match_expected_stock"] is not True:
        result["status"] = "signature_stock_byte_mismatch"
    return result


def scan_libmpr(libmpr: bytes) -> dict[str, Any]:
    digest = sha256(libmpr)
    known = KNOWN_LIBMPR_IMAGES.get(digest)
    segments = parse_elf32_arm_load_segments(libmpr)
    hits = find_all(libmpr, TKHD_SERIALIZER_PROLOGUE)
    matches: list[dict[str, Any]] = []
    for pos in hits:
        segment = next(
            (s for s in segments if s["offset"] <= pos < s["offset"] + s["filesz"]),
            None,
        )
        executable = segment is not None and bool(segment["flags"] & 1)
        match: dict[str, Any] = {
            "signature_file_offset": f"0x{pos:08x}",
            "inside_pt_load": segment is not None,
            "inside_executable_pt_load": executable,
        }
        if segment is not None:
            match["segment_index"] = segment["index"]
            match["segment_vaddr_candidate"] = f"0x{segment['vaddr'] + pos - segment['offset']:08x}"
            match["segment_offset"] = f"0x{segment['offset']:08x}"
            match["segment_vaddr"] = f"0x{segment['vaddr']:08x}"
            match["segment_flags"] = f"0x{segment['flags']:x}"
        matches.append(match)

    if not hits:
        status = "not_found"
    elif len(hits) != 1:
        status = "ambiguous"
    elif not matches[0]["inside_executable_pt_load"]:
        status = "match_not_in_executable_segment"
    else:
        status = "unique_candidate_requires_disassembly"

    return {
        "sha256": digest,
        "size": len(libmpr),
        "known_image": known,
        "signature_hex": TKHD_SERIALIZER_PROLOGUE.hex(),
        "match_count": len(hits),
        "matches": matches,
        "status": status,
        "elf": {
            "class": "ELF32",
            "endianness": "little",
            "machine": "ARM",
            "load_segments": segments,
        },
        "write_performed": False,
    }


def scan_target(avcam: bytes, libmpr: bytes) -> dict[str, Any]:
    avcam_result = scan_avcam(avcam)
    libmpr_result = scan_libmpr(libmpr)
    identity = libmpr_result["known_image"]
    ready_for_manual_analysis = (
        avcam_result["status"] == "unique_candidate"
        and libmpr_result["status"] == "unique_candidate_requires_disassembly"
        and identity is not None
    )
    return {
        "schema": "alphaprism-opengate-path-a-zve10-scan/1",
        "target": "Sony ZV-E10 Gen 1 (ILCE-ZV-E10)",
        "firmware_identity": identity or {"firmware": "unknown", "build": None},
        "avcam": {
            "sha256": sha256(avcam),
            "size": len(avcam),
            **avcam_result,
        },
        "libmpr": libmpr_result,
        "port_state": (
            "candidate_sites_found_not_yet_validated"
            if ready_for_manual_analysis
            else "blocked_or_ambiguous"
        ),
        # These are invariant for this research-only scanner by design.
        "buildable": False,
        "installable": False,
        "camera_accessed": False,
        "firmware_files_modified": False,
        "mandatory_manual_checks": [
            "Disassemble the unique SyncRCCalc candidate and prove the TBB table selects aspect case 0 for the intended 4K recording mode and case 2 for 3:2.",
            "Verify PA/VA translation and the exact ORIL image mapping against this firmware dump.",
            "Disassemble the unique libmpr candidate and prove it is the tkhd v0 payload serializer, with matching argument/descriptor layout and safe restore semantics.",
            "Confirm the hook calling convention, displaced-instruction replay, trampoline return address, and runtime relocation base for this exact ZV-E10 firmware.",
            "Build a ZV-E10-specific offline Cortex-A5 Unicorn harness and test fail-closed mismatch handling, OFF restoration, mode switching, and MP4 tkhd metadata.",
            "Do not enable any camera-side write until offline checks pass and a separate supervised live-test plan is approved.",
        ],
    }



def write_json_report_exclusive(output: Path, rendered: str, protected_inputs: tuple[Path, ...]) -> None:
    """Create a report without ever overwriting an input or existing file."""
    output_resolved = output.resolve()
    protected = {path.resolve() for path in protected_inputs}
    if output_resolved in protected:
        raise ScanError("report output resolves to one of the firmware inputs; refusing to overwrite it")
    try:
        with output.open("x", encoding="utf-8", newline="\\n") as stream:
            stream.write(rendered)
    except FileExistsError as exc:
        raise ScanError(f"report output already exists; refusing to overwrite: {output}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--avcam", required=True, type=Path, help="ZV-E10 av-cam.bin dump")
    parser.add_argument("--libmpr", required=True, type=Path, help="Matching ZV-E10 libmpr.so dump")
    parser.add_argument("--output", type=Path, help="Optional JSON report path (inputs remain read-only)")
    args = parser.parse_args(argv)

    try:
        report = scan_target(args.avcam.read_bytes(), args.libmpr.read_bytes())
    except (OSError, ScanError) as exc:
        print(f"SCAN_ABORTED: {exc}", file=sys.stderr)
        return 2

    rendered = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        try:
            write_json_report_exclusive(args.output, rendered, (args.avcam, args.libmpr))
        except (OSError, ScanError) as exc:
            print(f"SCAN_ABORTED: {exc}", file=sys.stderr)
            return 2
    print(rendered, end="")
    return 0 if report["port_state"] == "candidate_sites_found_not_yet_validated" else 3


if __name__ == "__main__":
    raise SystemExit(main())
