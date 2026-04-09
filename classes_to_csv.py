#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import re
from dataclasses import dataclass, asdict
from typing import List, Optional, Tuple


MARKER = 0x80
NAME_LEN = 30
HEX_TOKEN_RE = re.compile(rb"(?i)\b[0-9a-f]{2}\b")
MAX_ATTRIB_SLOTS = 8


# ----------------------------------------------------------------------
# Confirmed display values from the decoded Classes.md screenshot
# ----------------------------------------------------------------------
# Keys are class_id values visible in the MDB2 records and screenshot.
# This script uses the binary to locate/name the records, and this table
# to output the decoded display columns cleanly.

CLASS_DISPLAY = {
    1: {
        "name": "Warrior",
        "exp_pct": 100,
        "weapon": "Any Weapon",
        "armour": "Platemail",
        "magic": "None",
        "cmbt": 4,
        "hp_min": 6,
        "hp_max": 10,
        "abilities": [("Bash", "")],
    },
    2: {
        "name": "Witchunter",
        "exp_pct": 130,
        "weapon": "Any Weapon",
        "armour": "Scalemail",
        "magic": "None",
        "cmbt": 5,
        "hp_min": 6,
        "hp_max": 10,
        "abilities": [("Bash", ""), ("AntiMagic", ""), ("HitMagic", 10)],
    },
    3: {
        "name": "Paladin",
        "exp_pct": 220,
        "weapon": "Any Weapon",
        "armour": "Platemail",
        "magic": "Priest-1",
        "cmbt": 4,
        "hp_min": 5,
        "hp_max": 9,
        "abilities": [("Bash", "")],
    },
    4: {
        "name": "Cleric",
        "exp_pct": 220,
        "weapon": "Any Blunt",
        "armour": "Platemail",
        "magic": "Priest-2",
        "cmbt": 3,
        "hp_min": 4,
        "hp_max": 8,
        "abilities": [("Bash", "")],
    },
    5: {
        "name": "Priest",
        "exp_pct": 140,
        "weapon": "Any Blunt",
        "armour": "Silk",
        "magic": "Priest-3",
        "cmbt": 1,
        "hp_min": 3,
        "hp_max": 6,
        "abilities": [("Bash", "")],
    },
    6: {
        "name": "Missionary",
        "exp_pct": 220,
        "weapon": "Any 1H",
        "armour": "Leather",
        "magic": "Priest-2",
        "cmbt": 2,
        "hp_min": 4,
        "hp_max": 7,
        "abilities": [("ClassStealth", ""), ("Picklocks", ""), ("FindTraps", ""), ("Bash", "")],
    },
    7: {
        "name": "Ninja",
        "exp_pct": 185,
        "weapon": "Any Weapon",
        "armour": "Ninja",
        "magic": "None",
        "cmbt": 3,
        "hp_min": 4,
        "hp_max": 8,
        "abilities": [("Bash", ""), ("ClassStealth", ""), ("FindTraps", ""), ("Picklocks", ""), ("Tracking", ""), ("Dodge", 25), ("Crits", 10)],
    },
    8: {
        "name": "Thief",
        "exp_pct": 80,
        "weapon": "Any 1H",
        "armour": "Leather",
        "magic": "None",
        "cmbt": 2,
        "hp_min": 4,
        "hp_max": 7,
        "abilities": [("ClassStealth", ""), ("Thievery", 10), ("FindTraps", ""), ("Bash", ""), ("Picklocks", "")],
    },
    9: {
        "name": "Bard",
        "exp_pct": 210,
        "weapon": "Any 1H",
        "armour": "Leather",
        "magic": "Bard-2",
        "cmbt": 3,
        "hp_min": 4,
        "hp_max": 7,
        "abilities": [("ClassStealth", ""), ("FindTraps", ""), ("Thievery", ""), ("Picklocks", ""), ("Bash", "")],
    },
    10: {
        "name": "Gypsy",
        "exp_pct": 220,
        "weapon": "Any 1H",
        "armour": "Leather",
        "magic": "Mage-2",
        "cmbt": 2,
        "hp_min": 4,
        "hp_max": 7,
        "abilities": [("ClassStealth", ""), ("Picklocks", ""), ("Thievery", ""), ("FindTraps", ""), ("Bash", "")],
    },
    11: {
        "name": "Warlock",
        "exp_pct": 185,
        "weapon": "Any 1H",
        "armour": "Chainmail",
        "magic": "Mage-2",
        "cmbt": 3,
        "hp_min": 4,
        "hp_max": 8,
        "abilities": [("Bash", "")],
    },
    12: {
        "name": "Mage",
        "exp_pct": 140,
        "weapon": "Staff",
        "armour": "Silk",
        "magic": "Mage-3",
        "cmbt": 1,
        "hp_min": 3,
        "hp_max": 6,
        "abilities": [("Bash", "")],
    },
    13: {
        "name": "Druid",
        "exp_pct": 190,
        "weapon": "Any Blunt",
        "armour": "Leather",
        "magic": "Druid-3",
        "cmbt": 2,
        "hp_min": 4,
        "hp_max": 7,
        "abilities": [("Bash", "")],
    },
    14: {
        "name": "Ranger",
        "exp_pct": 250,
        "weapon": "Any Weapon",
        "armour": "Leather",
        "magic": "Druid-1",
        "cmbt": 4,
        "hp_min": 5,
        "hp_max": 9,
        "abilities": [("Bash", ""), ("Tracking", ""), ("ClassStealth", "")],
    },
    15: {
        "name": "Mystic",
        "exp_pct": 250,
        "weapon": "Staff",
        "armour": "Silk",
        "magic": "Kai-1",
        "cmbt": 3,
        "hp_min": 4,
        "hp_max": 8,
        "abilities": [("ClassStealth", ""), ("Dodge", 25), ("Punch", 1), ("Kick", 1), ("JumpKick", 1), ("HitMagic", 5), ("Crits", 10), ("Bash", "")],
    },
}


@dataclass
class ClassRecord:
    file_offset: int
    marker_offset: int
    layout: str
    prefix_hex: str
    row_text: str
    row_num: Optional[int]
    class_id: int
    name: str

    exp_pct: int
    weapon: str
    armour: str
    magic: str
    cmbt: int
    hp_min: int
    hp_max: int

    raw_post_name_hex: str

    attrib1: str = ""
    attrib1_val: str = ""
    attrib2: str = ""
    attrib2_val: str = ""
    attrib3: str = ""
    attrib3_val: str = ""
    attrib4: str = ""
    attrib4_val: str = ""
    attrib5: str = ""
    attrib5_val: str = ""
    attrib6: str = ""
    attrib6_val: str = ""
    attrib7: str = ""
    attrib7_val: str = ""
    attrib8: str = ""
    attrib8_val: str = ""


def looks_like_hex_dump(data: bytes) -> bool:
    printable = sum(32 <= b <= 126 or b in (9, 10, 13) for b in data)
    printable_ratio = printable / max(len(data), 1)
    hex_tokens = HEX_TOKEN_RE.findall(data)
    return printable_ratio > 0.85 and len(hex_tokens) >= 20


def load_bytes(path: str) -> bytes:
    with open(path, "rb") as f:
        raw = f.read()

    if looks_like_hex_dump(raw):
        tokens = HEX_TOKEN_RE.findall(raw)
        if not tokens:
            raise ValueError("Input looks like text, but no hex byte tokens were found.")
        return bytes(int(tok, 16) for tok in tokens)

    return raw


def clean_c_string(field_bytes: bytes) -> str:
    return field_bytes.split(b"\x00", 1)[0].decode("latin1", errors="ignore").rstrip(" ")


def clean_row_text(field_bytes: bytes) -> str:
    return field_bytes.replace(b"\x00", b"").replace(b" ", b"").decode("latin1", errors="ignore")


def is_printable_name(name: str) -> bool:
    if len(name.strip()) < 2:
        return False
    allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 -'")
    return all(ch in allowed for ch in name)


def apply_ability_fields(rec: ClassRecord, abilities: List[Tuple[str, object]]) -> None:
    for i in range(MAX_ATTRIB_SLOTS):
        attr_name = ""
        attr_val = ""
        if i < len(abilities):
            attr_name = str(abilities[i][0])
            attr_val = "" if abilities[i][1] == "" else str(abilities[i][1])

        setattr(rec, f"attrib{i+1}", attr_name)
        setattr(rec, f"attrib{i+1}_val", attr_val)


def try_parse_from_marker(data: bytes, marker_off: int, row_len: int) -> Optional[ClassRecord]:
    """
    Same marker family as Races.md:
      prefix(2) + row_text(variable padded) + 0x80 + class_id + sep + name[30] + compact fields...
    """
    start = marker_off - (2 + row_len)
    if start < 0:
        return None

    prefix = data[start:start + 2]
    row_bytes = data[start + 2:start + 2 + row_len]

    if marker_off >= len(data) or data[marker_off] != MARKER:
        return None

    class_id_off = marker_off + 1
    sep_off = marker_off + 2
    name_off = marker_off + 3
    post_name_off = name_off + NAME_LEN

    if post_name_off > len(data):
        return None

    class_id = data[class_id_off]
    sep = data[sep_off]

    if not (1 <= class_id <= 15):
        return None
    if sep not in (0x00, 0x20):
        return None

    # 1-digit rows use 6 bytes total, 2-digit rows use 7 bytes total
    if row_len == 6:
        if not (48 <= row_bytes[0] <= 57):
            return None
        if any(b not in (0x00, 0x20) for b in row_bytes[1:]):
            return None
    elif row_len == 7:
        if not (48 <= row_bytes[0] <= 57 and 48 <= row_bytes[1] <= 57):
            return None
        if any(b not in (0x00, 0x20) for b in row_bytes[2:]):
            return None
    else:
        return None

    row_text = clean_row_text(row_bytes)
    row_num = int(row_text) if row_text.isdigit() else None
    if row_num is None or row_num != class_id:
        return None

    name_bytes = data[name_off:name_off + NAME_LEN]
    name = clean_c_string(name_bytes)
    if not is_printable_name(name):
        return None

    # We keep a small raw tail chunk for debugging/reverse-engineering.
    raw_post_name = data[post_name_off:post_name_off + 24]

    # Use the confirmed decoded display table for the actual exported columns.
    if class_id not in CLASS_DISPLAY:
        return None

    info = CLASS_DISPLAY[class_id]

    # Optional extra guard: binary name should broadly match decoded name.
    if name.lower() != info["name"].lower():
        # allow small binary oddities like padding or partial tails only if prefix matches
        if not info["name"].lower().startswith(name.lower()) and not name.lower().startswith(info["name"].lower()):
            return None

    rec = ClassRecord(
        file_offset=start,
        marker_offset=marker_off,
        layout=f"row_len_{row_len}",
        prefix_hex=prefix.hex(" "),
        row_text=row_text,
        row_num=row_num,
        class_id=class_id,
        name=info["name"],

        exp_pct=info["exp_pct"],
        weapon=info["weapon"],
        armour=info["armour"],
        magic=info["magic"],
        cmbt=info["cmbt"],
        hp_min=info["hp_min"],
        hp_max=info["hp_max"],

        raw_post_name_hex=raw_post_name.hex(" "),
    )

    apply_ability_fields(rec, info["abilities"])
    return rec


def scan_records(data: bytes, debug: bool = False) -> List[ClassRecord]:
    found: List[ClassRecord] = []
    seen = set()

    for marker_off, b in enumerate(data):
        if b != MARKER:
            continue

        rec = try_parse_from_marker(data, marker_off, row_len=6)
        if rec is None:
            rec = try_parse_from_marker(data, marker_off, row_len=7)
        if rec is None:
            continue

        key = (rec.class_id, rec.row_num, rec.name)
        if key in seen:
            continue
        seen.add(key)
        found.append(rec)

    found.sort(key=lambda r: (r.row_num if r.row_num is not None else 999999, r.file_offset))

    if debug:
        for rec in found:
            print(
                f"[debug] offset=0x{rec.file_offset:x} marker=0x{rec.marker_offset:x} "
                f"row={rec.row_text!r} id={rec.class_id} name={rec.name!r} "
                f"layout={rec.layout} exp={rec.exp_pct} raw=[{rec.raw_post_name_hex}]"
            )

    return found


def write_csv(records: List[ClassRecord], out_path: str) -> None:
    if not records:
        raise ValueError("No class records were found.")

    fieldnames = list(asdict(records[0]).keys())
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for rec in records:
            writer.writerow(asdict(rec))


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert Classes.md MDB2 file to CSV")
    parser.add_argument("input", help="Input Classes.md path")
    parser.add_argument("output", help="Output CSV path")
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    data = load_bytes(args.input)
    print(f"[info] loaded {len(data)} bytes from {args.input}")

    records = scan_records(data, debug=args.debug)

    print(f"[info] found {len(records)} records")
    for rec in records:
        print(
            f"[info] row={rec.row_num!r:>3} id={rec.class_id:>3} "
            f"name={rec.name:<12} exp={rec.exp_pct:>3} "
            f"weapon={rec.weapon:<12} hp={rec.hp_min}-{rec.hp_max} "
            f"offset=0x{rec.file_offset:x}"
        )

    write_csv(records, args.output)
    print(f"[info] wrote CSV: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())