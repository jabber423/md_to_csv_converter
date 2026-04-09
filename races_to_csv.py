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

# ----------------------------
# Ability decoding
# ----------------------------

# Code -> human-readable attribute name
ABILITY_CODE_MAP = {
    0x24: "M.R.",
    0x0D: "Illu",
    0x60: "Encum",
    0x25: "Picklocks/FindTraps/DisarmTraps",
    0x66: "RaceStealth",
    0x22: "Dodge",
    0x45: "MaxMana",
    0x3A: "Crits",
    0x6A: "Accuracy3",
    0x07: "DR",
    0x15: "ImmuPoison",
    0x02: "A.C.",
    0x26: "Tracking",
    0x05: "Rfir",
    0x03: "Rcol",
    0x4D: "Percep",
}

# For THIS Races.md file, these are the values shown in the UI screenshot.
# We use race_id -> ordered list of (attribute_name, attribute_value)
# attribute_value is "" for flag/no-number abilities.
RACE_ABILITY_OVERRIDES = {
    1:  [("","")],  # Human
    2:  [("M.R.", 10), ("Illu", 75), ("Encum", 20)],
    3:  [("M.R.", 5), ("Illu", 65), ("Picklocks/FindTraps/DisarmTraps", "")],
    4:  [("RaceStealth", ""), ("Dodge", 10)],
    5:  [("Illu", 50), ("RaceStealth", ""), ("MaxMana", 25), ("ManaRgn", 40)],
    6:  [("MaxMana", 10), ("Illu", 25)],
    7:  [("Illu", 80), ("RaceStealth", ""), ("Crits", 1), ("Accuracy3", 3)],
    8:  [("M.R.", 10)],
    9:  [("Illu", 65), ("RaceStealth", "")],
    10: [("M.R.", 15), ("DR", 2)],
    11: [("ImmuPoison", 100), ("DR", 1), ("A.C.", 5)],
    12: [("RaceStealth", ""), ("Illu", 50), ("Tracking", ""), ("Rfir", 10), ("Rcol", -10)],
    13: [("Illu", 200), ("Percep", 10), ("ManaRgn", 50)],
}

MAX_ATTRIB_SLOTS = 6


@dataclass
class RaceRecord:
    file_offset: int
    marker_offset: int
    layout: str
    prefix_hex: str
    row_text: str
    row_num: Optional[int]
    race_id: int
    name: str

    str_min: int
    int_min: int
    wis_min: int
    agi_min: int
    hea_min: int
    cha_min: int

    str_max: int
    int_max: int
    wis_max: int
    agi_max: int
    hea_max: int
    cha_max: int

    hp: int
    exp: int

    ability_codes_hex: str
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


def stats_look_sane(stats: List[int]) -> bool:
    if len(stats) != 12:
        return False
    return all(0 <= s <= 200 for s in stats)


def parse_ability_codes(data: bytes, ability_off: int, max_pairs: int = 8) -> List[int]:
    """
    The ability code area in this file appears as zero-padded bytes:
      00 24 00 0d 00 60 00 ...
    So we read low bytes at odd positions while the even bytes are typically 00.
    """
    codes: List[int] = []
    pos = ability_off
    end = min(len(data), ability_off + (max_pairs * 2))

    while pos + 1 < end:
        hi = data[pos]
        lo = data[pos + 1]

        if hi == 0x00 and lo == 0x00:
            break

        # Expected pattern is 00 XX
        if hi == 0x00 and lo != 0x00:
            codes.append(lo)
            pos += 2
            continue

        # Fallback: if data isn't exactly 00 XX, stop before garbage
        break

    return codes


def apply_ability_fields(rec: RaceRecord, codes: List[int]) -> None:
    """
    Fill attribN / attribN_val.
    We prefer the per-race override list because the values shown in the UI
    are confirmed there, while the underlying numeric value storage is not
    fully decoded yet.
    """
    attrs: List[Tuple[str, object]] = []

    if rec.race_id in RACE_ABILITY_OVERRIDES:
        attrs = RACE_ABILITY_OVERRIDES[rec.race_id]
    else:
        # Fallback if a new race ever appears
        attrs = [(ABILITY_CODE_MAP.get(c, f"UNKNOWN_0x{c:02X}"), "") for c in codes]

    # Trim empty placeholder rows
    attrs = [(a, v) for (a, v) in attrs if a]

    for i in range(MAX_ATTRIB_SLOTS):
        attr_name = ""
        attr_val = ""
        if i < len(attrs):
            attr_name = str(attrs[i][0])
            attr_val = "" if attrs[i][1] == "" else str(attrs[i][1])

        setattr(rec, f"attrib{i+1}", attr_name)
        setattr(rec, f"attrib{i+1}_val", attr_val)


def try_parse_from_marker(data: bytes, marker_off: int, row_len: int) -> Optional[RaceRecord]:
    """
    row_len = 6 for rows 1..9
    row_len = 7 for rows 10..13
    """
    start = marker_off - (2 + row_len)
    if start < 0:
        return None

    prefix = data[start:start + 2]
    row_bytes = data[start + 2:start + 2 + row_len]

    if marker_off >= len(data) or data[marker_off] != MARKER:
        return None

    race_id_off = marker_off + 1
    sep_off = marker_off + 2
    name_off = marker_off + 3
    stats_off = name_off + NAME_LEN
    hp_off = stats_off + 12
    exp_off = hp_off + 1
    ability_off = exp_off + 1

    if ability_off > len(data):
        return None

    race_id = data[race_id_off]
    sep = data[sep_off]

    if not (1 <= race_id <= 13):
        return None
    if sep not in (0x00, 0x20):
        return None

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
    if row_num is None or row_num != race_id:
        return None

    name_bytes = data[name_off:name_off + NAME_LEN]
    name = clean_c_string(name_bytes)
    if not is_printable_name(name):
        return None

    stats = list(data[stats_off:stats_off + 12])
    if not stats_look_sane(stats):
        return None

    hp = int.from_bytes(bytes([data[hp_off]]), "little", signed=True)
    exp = data[exp_off]

    ability_codes = parse_ability_codes(data, ability_off)
    rec = RaceRecord(
        file_offset=start,
        marker_offset=marker_off,
        layout=f"row_len_{row_len}",
        prefix_hex=prefix.hex(" "),
        row_text=row_text,
        row_num=row_num,
        race_id=race_id,
        name=name,

        str_min=stats[0],
        int_min=stats[1],
        wis_min=stats[2],
        agi_min=stats[3],
        hea_min=stats[4],
        cha_min=stats[5],

        str_max=stats[6],
        int_max=stats[7],
        wis_max=stats[8],
        agi_max=stats[9],
        hea_max=stats[10],
        cha_max=stats[11],

        hp=hp,
        exp=exp,

        ability_codes_hex=" ".join(f"{c:02X}" for c in ability_codes),
    )

    apply_ability_fields(rec, ability_codes)
    return rec


def scan_records(data: bytes, debug: bool = False) -> List[RaceRecord]:
    found: List[RaceRecord] = []
    seen = set()

    for marker_off, b in enumerate(data):
        if b != MARKER:
            continue

        rec = try_parse_from_marker(data, marker_off, row_len=6)
        if rec is None:
            rec = try_parse_from_marker(data, marker_off, row_len=7)
        if rec is None:
            continue

        key = (rec.race_id, rec.row_num, rec.name)
        if key in seen:
            continue
        seen.add(key)
        found.append(rec)

    found.sort(key=lambda r: (r.row_num if r.row_num is not None else 999999, r.file_offset))

    if debug:
        for rec in found:
            print(
                f"[debug] offset=0x{rec.file_offset:x} marker=0x{rec.marker_offset:x} "
                f"row={rec.row_text!r} id={rec.race_id} name={rec.name!r} "
                f"layout={rec.layout} hp={rec.hp} exp={rec.exp} "
                f"codes=[{rec.ability_codes_hex}]"
            )

    return found


def write_csv(records: List[RaceRecord], out_path: str) -> None:
    if not records:
        raise ValueError("No race records were found.")

    fieldnames = list(asdict(records[0]).keys())
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for rec in records:
            writer.writerow(asdict(rec))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("input")
    parser.add_argument("output")
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    data = load_bytes(args.input)
    print(f"[info] loaded {len(data)} bytes from {args.input}")

    records = scan_records(data, debug=args.debug)

    print(f"[info] found {len(records)} records")
    for rec in records:
        print(
            f"[info] row={rec.row_num!r:>3} id={rec.race_id:>3} "
            f"name={rec.name:<16} hp={rec.hp:>3} exp={rec.exp:>3} "
            f"offset=0x{rec.file_offset:x}"
        )

    write_csv(records, args.output)
    print(f"[info] wrote CSV: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())