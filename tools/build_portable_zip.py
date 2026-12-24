#!/usr/bin/env python3
"""
Path of Building Community (PoE2) - Thai Edition Portable ZIP Packager
======================================================================
Builds a ready-to-run Windows x64 Portable ZIP archive containing:
  - PoB2 runtime binaries (Path of Building-PoE2.exe, LuaJIT, libraries)
  - Thai-enabled SimpleGraphic.dll (+ dependency DLLs when --dll-dir is passed)
  - Bundled Noto Sans Thai fonts (SimpleGraphic/Fonts/)
  - Complete PoB2 application scripts + official Thai data tables (src/ -> root)
  - Portable manifest.xml (branch="thai-portable") that prevents upstream
    auto-updates from overwriting Thai files
  - Thai quick-start guide (วิธีใช้งาน-ภาษาไทย.txt)

Usage:
  python tools/build_portable_zip.py
  python tools/build_portable_zip.py --dll-dir dist/thai-dll --version 0.27.0-thai.1
"""

from __future__ import annotations

import argparse
import fnmatch
import re
import struct
import sys
import zipfile
from pathlib import Path
from typing import Dict, Iterable, Set, Tuple

ROOT_FOLDER_NAME = "PathOfBuilding-PoE2-Thai"

RUNTIME_EXCLUDE_FILES: Set[str] = {
    "Update.exe",
    "imgui.ini",
    "SimpleGraphic.cfg",
    "SimpleGraphic.log",
    "lua-profiler.lua",
}

SRC_EXCLUDE_TOP_DIRS: Set[str] = {
    "Export",
    "Builds",
    "__pycache__",
}

SRC_EXCLUDE_FILES: Set[str] = {
    "HeadlessWrapper.lua",
    "LaunchInstall.lua",
    "Settings.xml",
    "_SimpleGraphic.def.lua",
    "luacov.stats.out",
    "poe_api_response.json",
    "export_lines.bat",
    "log_lines_extract.txt",
    "missingStats.txt",
    ".DS_Store",
}

SRC_EXCLUDE_GLOBS: Tuple[str, ...] = (
    "*.scm",
    "*.pyc",
    "*.pyo",
    "*.log",
)

REQUIRED_ARCHIVE_PATHS: Tuple[str, ...] = (
    "Path of Building-PoE2.exe",
    "SimpleGraphic.dll",
    "lua51.dll",
    "Launch.lua",
    "Launch.cfg",
    "manifest.xml",
    "lua/xml.lua",
    "Modules/Main.lua",
    "Modules/I18n.lua",
    "Modules/ThaiItemParser.lua",
    "Data/Thai/UI.lua",
    "Data/Thai/GameStrings.lua",
    "Data/Thai/ReverseNames.lua",
    "Data/Thai/StatTemplates.lua",
    "SimpleGraphic/Fonts/NotoSansThai-Regular.ttf",
    "SimpleGraphic/Fonts/NotoSansThai-Bold.ttf",
)

THAI_QUICKSTART_TXT = """============================================================
  Path of Building Community (PoE2) — Thai Edition (Portable)
============================================================

วิธีเปิดใช้งาน (ไม่ต้องติดตั้ง):
1. แตกไฟล์ .zip ทั้งหมดออกมาไว้ในโฟลเดอร์ใดก็ได้ (เช่น D:\\PoB2-Thai\\)
   * แนะนำให้แตกไฟล์ก่อน อย่าดับเบิลคลิกรันจากข้างในไฟล์ .zip โดยตรง
2. ดับเบิลคลิกไฟล์ "Path of Building-PoE2.exe" เพื่อเริ่มใช้งาน
   * หาก Windows แจ้งเตือน SmartScreen ให้กด "More info" -> "Run anyway"
3. ไฟล์บิลด์ (Builds/) และการตั้งค่า (Settings.xml) จะถูกเก็บไว้ในโฟลเดอร์นี้เลย

ฟีเจอร์หลัก:
- ปุ่มสลับภาษา "ภาษา: ไทย (TH)" / "Language: English (EN)" อยู่ที่มุมล่างซ้าย
- กดปุ่ม Alt ค้างไว้ขณะชี้ Tooltip (สกิลทรี / สกิล / ไอเทม) เพื่อดูต้นฉบับภาษาอังกฤษได้ทันที
- ช่องค้นหาในสกิลทรีและเจมสกิล รองรับทั้งภาษาไทยและภาษาอังกฤษ
- กด Ctrl+C ไอเทมจากเกม Path of Exile 2 ภาษาไทย แล้วกด Ctrl+V ในหน้า Items ได้ทันที
- โค้ดบิลด์ (pobb.in / XML) เป็นมาตรฐานอังกฤษ 100% แชร์และนำเข้าข้ามกับเวอร์ชันอังกฤษได้

การอัพเดทเวอร์ชันใหม่:
- โปรแกรมนี้ปิดระบบอัพเดทอัตโนมัติจากต้นฉบับ เพื่อไม่ให้ไฟล์ภาษาไทยถูกเขียนทับ
- หากต้องการอัพเดทเมื่อเกมมีแพตช์ใหม่ ให้กดปุ่ม "อัพเดท (GitHub)" มุมล่างซ้าย
  หรือโหลดเวอร์ชันล่าสุดจาก:
  https://github.com/sakonup6240-Ch/Path-of-Building-Community-PoE2-Thai-Edition/releases
- สามารถคัดลอกโฟลเดอร์ Builds/ และไฟล์ Settings.xml เดิมไปวางในโฟลเดอร์เวอร์ชันใหม่ได้ทันที
"""

RELEASE_NOTES_TEMPLATE = """## Path of Building Community (PoE2) — Thai Edition ({tag})

เวอร์ชัน **Portable พร้อมใช้งานทันที** (ไม่ต้องติดตั้ง Python หรือโปรแกรมเสริมใดๆ)

### วิธีใช้งาน (3 ขั้นตอน)
1. ดาวน์โหลดไฟล์ **`PathOfBuilding-PoE2-Thai-Portable.zip`** ด้านล่าง
2. **แตกไฟล์ (.zip)** ออกมาไว้ในโฟลเดอร์ที่ต้องการ (เช่น `D:\\PoB2-Thai\\`)
3. ดับเบิลคลิก **`Path of Building-PoE2.exe`** เพื่อเริ่มใช้งานได้เลย
   *(หาก Windows SmartScreen เตือน ให้กด **More info** → **Run anyway**)*

### จุดเด่นของเวอร์ชันนี้
- **ภาษาไทยครบทั้งเกม** — แปลจากไฟล์เกม Official Thai ของ Path of Exile 2 โดยตรง (สกิลทรี, สกิล, ไอเทม, ม็อด, UI)
- **สลับภาษา `TH / EN` ได้ทันที** ที่ปุ่มมุมล่างซ้าย และ **กด `Alt` ค้าง** ขณะชี้ Tooltip เพื่อดูต้นฉบับภาษาอังกฤษ
- **ค้นหาสกิลทรีและเจมได้ 2 ภาษา** (ไทย + อังกฤษ) ลื่นไหลไม่หน่วง
- **ก๊อปปี้ไอเทมจากเกมภาษาไทย (`Ctrl+C` → `Ctrl+V`)** มาวางคำนวณในหน้า Items ได้เลย
- **แชร์โค้ดบิลด์ (`pobb.in` / XML)** ร่วมกับเวอร์ชันภาษาอังกฤษได้ 100%
- **ป้องกันการอัพเดททับภาษาไทย** — ปิด Auto-Update จากต้นฉบับให้เรียบร้อย (ถ้าอัพเดทเวอร์ชันใหม่ แค่ก๊อปปี้โฟลเดอร์ `Builds/` และ `Settings.xml` ย้ายมาได้เลย)
"""


def detect_base_version(pob_dir: Path) -> str:
    manifest = pob_dir / "manifest.xml"
    if manifest.is_file():
        text = manifest.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r'<Version\s+[^>]*number="([^"]+)"', text)
        if m:
            ver = m.group(1).strip()
            return ver if "thai" in ver.lower() else f"{ver}-thai"
    return "0.27.0-thai"


def check_pe_x64(path: Path) -> None:
    data = path.read_bytes()
    if len(data) < 0x40 or data[:2] != b"MZ":
        raise RuntimeError(f"Invalid PE binary (missing MZ header): {path}")
    pe_off = struct.unpack_from("<I", data, 0x3C)[0]
    if pe_off + 6 > len(data) or data[pe_off : pe_off + 4] != b"PE\x00\x00":
        raise RuntimeError(f"Invalid PE signature: {path}")
    machine = struct.unpack_from("<H", data, pe_off + 4)[0]
    if machine != 0x8664:
        raise RuntimeError(f"Expected x64 PE binary (0x8664), got {hex(machine)}: {path}")


def should_exclude_src(rel_parts: Tuple[str, ...]) -> bool:
    if not rel_parts:
        return True
    if rel_parts[0] in SRC_EXCLUDE_TOP_DIRS:
        return True
    if "__pycache__" in rel_parts:
        return True
    name = rel_parts[-1]
    if name in SRC_EXCLUDE_FILES:
        return True
    for pat in SRC_EXCLUDE_GLOBS:
        if fnmatch.fnmatch(name, pat):
            return True
    return False


def collect_portable_files(
    pob_dir: Path, dll_dir: Path | None
) -> Dict[str, Path]:
    """Return mapping of archive-relative POSIX path -> source file path."""
    files: Dict[str, Path] = {}

    # 1. Runtime files (runtime/ -> root, replacing {space} with actual spaces)
    runtime_dir = pob_dir / "runtime"
    if not runtime_dir.is_dir():
        raise FileNotFoundError(f"Missing runtime directory: {runtime_dir}")

    for path in sorted(runtime_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(runtime_dir)
        if rel.name in RUNTIME_EXCLUDE_FILES:
            continue
        clean_parts = [part.replace("{space}", " ") for part in rel.parts]
        arc_rel = "/".join(clean_parts)
        files[arc_rel] = path

    # 2. Override with freshly built Thai SimpleGraphic.dll (+ dependency DLLs)
    if dll_dir is not None:
        if not dll_dir.is_dir():
            raise FileNotFoundError(f"Missing --dll-dir directory: {dll_dir}")
        thai_sg = dll_dir / "SimpleGraphic.dll"
        if not thai_sg.is_file():
            raise FileNotFoundError(f"SimpleGraphic.dll not found in {dll_dir}")
        check_pe_x64(thai_sg)
        for dll_path in sorted(dll_dir.glob("*.dll")):
            check_pe_x64(dll_path)
            files[dll_path.name] = dll_path

    # 3. Application Lua scripts & assets (src/ -> root)
    src_dir = pob_dir / "src"
    if not src_dir.is_dir():
        raise FileNotFoundError(f"Missing src directory: {src_dir}")

    for path in sorted(src_dir.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(src_dir)
        if should_exclude_src(rel.parts):
            continue
        arc_rel = "/".join(rel.parts)
        files[arc_rel] = path

    # 4. Root docs
    for doc_name in ("LICENSE.md", "changelog.txt", "help.txt"):
        doc_path = pob_dir / doc_name
        if doc_path.is_file():
            files[doc_name] = doc_path

    return files


def build_zip(
    pob_dir: Path,
    output_zip: Path,
    version: str,
    dll_dir: Path | None = None,
) -> Tuple[int, int]:
    file_map = collect_portable_files(pob_dir, dll_dir)

    portable_manifest = (
        "<?xml version='1.0' encoding='UTF-8'?>\n"
        "<PoBVersion>\n"
        f'\t<Version number="{version}" platform="win32" branch="thai-portable" />\n'
        "</PoBVersion>\n"
    )

    generated: Dict[str, bytes] = {
        "manifest.xml": portable_manifest.encode("utf-8"),
        "Launch.cfg": b"",
        "วิธีใช้งาน-ภาษาไทย.txt": THAI_QUICKSTART_TXT.encode("utf-8-sig"),
    }

    all_keys = set(file_map.keys()) | set(generated.keys())
    missing = [req for req in REQUIRED_ARCHIVE_PATHS if req not in all_keys]
    if missing:
        raise RuntimeError(f"Missing required files in portable package: {missing}")

    output_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(
        output_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6
    ) as zf:
        for arc_rel in sorted(file_map.keys()):
            if arc_rel in generated:
                continue
            arc_name = f"{ROOT_FOLDER_NAME}/{arc_rel}"
            zf.write(file_map[arc_rel], arcname=arc_name)
        for arc_rel in sorted(generated.keys()):
            arc_name = f"{ROOT_FOLDER_NAME}/{arc_rel}"
            zf.writestr(arc_name, generated[arc_rel])

    total_files = len(all_keys)
    size_bytes = output_zip.stat().st_size
    return total_files, size_bytes


def main(argv: Iterable[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Package Path of Building (PoE2) Thai Edition as a Portable ZIP."
    )
    parser.add_argument(
        "--pob-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent,
        help="Path to PathOfBuilding-PoE2 repository root",
    )
    parser.add_argument(
        "--dll-dir",
        type=Path,
        default=None,
        help="Directory containing freshly built Thai SimpleGraphic.dll and dependency DLLs",
    )
    parser.add_argument(
        "--version",
        type=str,
        default="",
        help="Version string to write into portable manifest.xml (default: auto from manifest.xml)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Output ZIP path (default: <pob-dir>/dist/PathOfBuilding-PoE2-Thai-Portable.zip)",
    )
    parser.add_argument(
        "--notes-out",
        type=Path,
        default=None,
        help="Optional path to write UTF-8 Thai GitHub Release notes markdown",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    pob_dir = args.pob_dir.resolve()
    version = args.version.strip() or detect_base_version(pob_dir)
    if version.startswith("v"):
        version = version[1:]
    output_zip = (
        args.output.resolve()
        if args.output
        else pob_dir / "dist" / "PathOfBuilding-PoE2-Thai-Portable.zip"
    )

    total_files, size_bytes = build_zip(
        pob_dir=pob_dir,
        output_zip=output_zip,
        version=version,
        dll_dir=args.dll_dir.resolve() if args.dll_dir else None,
    )
    if args.notes_out:
        notes_path = args.notes_out.resolve()
        notes_path.parent.mkdir(parents=True, exist_ok=True)
        notes_text = RELEASE_NOTES_TEMPLATE.format(tag=f"v{version}")
        notes_path.write_text(notes_text, encoding="utf-8", newline="\n")
        print(f"[DONE] Wrote release notes: {notes_path}")
    size_mb = size_bytes / (1024 * 1024)
    print(f"[DONE] Built portable package: {output_zip}")
    print(f"       Version : {version}")
    print(f"       Files   : {total_files}")
    print(f"       Size    : {size_mb:.2f} MB")
    print(f"       Thai DLL: {'custom (' + str(args.dll_dir) + ')' if args.dll_dir else 'runtime/SimpleGraphic.dll'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
