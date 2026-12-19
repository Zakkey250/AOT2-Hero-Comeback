"""Identify the AOT2 save used as the source for an appearance import."""

import argparse
from array import array
from dataclasses import dataclass
from pathlib import Path
import struct
import sys


@dataclass(frozen=True)
class SaveLayout:
    filename: str
    sizes: tuple[int, ...]
    import_limit: int
    name_offset: int


# Save layouts read by the AOT3 Steam build 26917873 import routine.
LAYOUTS = (
    SaveLayout("Attack on Titan2_AOT2_PK_WIN{slot:04d}.dat", (0x384000, 0x38461C),
               0x384000, 0x22935C),
    SaveLayout("Attack on Titan2_AOT2_WIN{slot:04d}.dat", (0x12C61C,),
               0x12C61C, 0x114C1C),
)
NAME_FIELD_SIZE = 0x44


def decode_body(save: bytes, layout: SaveLayout) -> bytes:
    expected_checksum, state = struct.unpack_from("<HH", save)
    words = array("I", save[4:])
    if sys.byteorder != "little":
        words.byteswap()
    for index, word in enumerate(words):
        state = (state * 0x5B1A7851 + 0xCE4E) & 0xFFFFFFFF
        words[index] = word ^ state
    if sys.byteorder != "little":
        words.byteswap()
    body = words.tobytes()

    # Check the entire file and the prefix read by the AOT3 executable.
    checksum_words = array("H", body)
    if sys.byteorder != "little":
        checksum_words.byteswap()
    import_count = (layout.import_limit - 4) // 2
    if (sum(checksum_words) & 0xFFFF) != expected_checksum:
        raise ValueError("AOT2 save checksum mismatch")
    if len(checksum_words) > import_count:
        if (sum(checksum_words[:import_count]) & 0xFFFF) != expected_checksum:
            raise ValueError("AOT3 import prefix checksum mismatch")
    return body


def inspect_save(path: Path, layout: SaveLayout) -> str:
    with path.open("rb") as source:
        save = source.read(max(layout.sizes) + 1)
    if len(save) not in layout.sizes:
        raise ValueError(f"unsupported save size ({len(save)} bytes read)")
    body = decode_body(save, layout)
    name_start = layout.name_offset - 4
    name_field = body[name_start:name_start + NAME_FIELD_SIZE]
    name_bytes, terminator, _ = name_field.partition(b"\0")
    if not terminator:
        raise ValueError("missing character-name terminator")
    name = name_bytes.decode("utf-8")
    if not name or not name.isprintable():
        raise ValueError("empty or invalid character name")
    return name


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("save_dir", type=Path, help="AOT2 SAVEDATA directory")
    parser.add_argument("--slot", type=int, required=True, help="AOT2 SaveDataSlot value")
    parser.add_argument("--show-name", action="store_true", help="print the local character name")
    args = parser.parse_args()
    if not 0 <= args.slot <= 9999:
        parser.error("--slot must be between 0 and 9999")

    for layout in LAYOUTS:
        path = args.save_dir / layout.filename.format(slot=args.slot)
        try:
            character_name = inspect_save(path, layout)
        except FileNotFoundError:
            continue
        except (OSError, ValueError) as error:
            print(f"{path.name}: {error}", file=sys.stderr)
            continue
        print(f"Validated import source for slot {args.slot:04d}: {path.name}")
        if args.show_name:
            print(f"Character name: {character_name}")
        return 0

    print(f"No supported import source for slot {args.slot:04d}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
