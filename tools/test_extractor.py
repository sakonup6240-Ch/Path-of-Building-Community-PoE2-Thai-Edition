#!/usr/bin/env python3
"""Unit tests for tools/extract_thai_data.py (CSD parser, DAT64 pairer, Lua template compiler)."""

import struct
import tempfile
from pathlib import Path

import extract_thai_data as ex


def build_synthetic_datc64(strings: list[str]) -> bytes:
    """Build a minimal valid .datc64 file with one 8-byte string-pointer column and one 4-byte int column."""
    row_count = len(strings)
    var_blob = bytearray(ex.MAGIC_DAT64)
    offsets = []
    for s in strings:
        offsets.append(len(var_blob))
        var_blob.extend(s.encode("utf-16-le") + b"\x00\x00")
    fixed = bytearray(struct.pack("<I", row_count))
    for idx, off in enumerate(offsets):
        fixed.extend(struct.pack("<IQ", idx + 1, off))
    return bytes(fixed) + bytes(var_blob)


def test_datc64_pairing() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp)
        en = p / "en.datc64"
        th = p / "th.datc64"
        en.write_bytes(build_synthetic_datc64(["Fireball", "Spark", "Heavy Belt"]))
        th.write_bytes(build_synthetic_datc64(["ลูกบอลไฟ", "ประกายสายฟ้า", "เข็มขัดหนัก"]))
        pairs = ex.parse_datc64_aligned_pairs(en, th)
        assert pairs["Fireball"] == "ลูกบอลไฟ", pairs
        assert pairs["Spark"] == "ประกายสายฟ้า", pairs
        assert pairs["Heavy Belt"] == "เข็มขัดหนัก", pairs


def test_csd_parsing_and_swapped_placeholders() -> None:
    sample_csd = """
description
\t2 local_minimum_added_fire_damage local_maximum_added_fire_damage
\t1
\t\t# # "Adds {0} to {1} Fire Damage"
\tlang "Thai"
\t1
\t\t# # "เพิ่มความเสียหายไฟ {0} ถึง {1}"

description
\t2 test_stat_a test_stat_b
\t1
\t\t# # "Deals {0} damage per {1} seconds"
\tlang "Thai"
\t1
\t\t# # "ทุกๆ {1} วินาที สร้างความเสียหาย {0}"
"""
    with tempfile.TemporaryDirectory() as tmp:
        csd_path = Path(tmp) / "stat_descriptions.csd"
        csd_path.write_bytes(b"\xff\xfe" + sample_csd.encode("utf-16-le"))
        pairs = ex.parse_csd_file(csd_path)
        assert len(pairs) == 2, pairs
        assert pairs[0] == ("Adds {0} to {1} Fire Damage", "เพิ่มความเสียหายไฟ {0} ถึง {1}")
        assert pairs[1] == ("Deals {0} damage per {1} seconds", "ทุกๆ {1} วินาที สร้างความเสียหาย {0}")

        compiled = ex.compile_template_entry(*pairs[1])
        assert compiled is not None
        assert compiled["enOrder"] == [0, 1]
        assert compiled["thOrder"] == [1, 0]


if __name__ == "__main__":
    test_datc64_pairing()
    test_csd_parsing_and_swapped_placeholders()
    print("[PASS] All extractor tests passed.")
