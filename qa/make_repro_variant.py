"""Make a synthetic AOT2 PK save with a different appearance for reproducibility tests.

The source is the real slot 1 save (read-only). The output is a new slot 0 file
inside a separate test SAVEDATA directory. Only two palette selections in the
decoded appearance record are changed:

    hair palette  18 -> 22
    inner palette 35 -> 7

The decoded body checksums are recalculated and the body is re-encrypted with
the original state. No AOT2 game or real save is modified.

Usage:
    py -3 -B qa/make_repro_variant.py --output-dir <test SAVEDATA directory>
"""

import argparse
from array import array
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from find_installations import AOT2, find_installation
from inspect_source import LAYOUTS, decode_body
from source_avatar import profile
from source_equipment import equipment

SOURCE_SLOT = 1
OUTPUT_SLOT = 0
HAIR_PALETTE = (18, 22)
INNER_PALETTE = (35, 7)


def encode_body(original: bytes, body: bytes, layout) -> bytes:
    checksum = sum(array("H", body)) & 0xFFFF
    prefix_words = (layout.import_limit - 4) // 2
    if (sum(array("H", body)[:prefix_words]) & 0xFFFF) != checksum:
        raise ValueError("the modified body does not satisfy the import-prefix checksum")
    state0 = struct.unpack_from("<H", original, 2)[0]
    state = state0
    words = array("I", body)
    for index, word in enumerate(words):
        state = (state * 0x5B1A7851 + 0xCE4E) & 0xFFFFFFFF
        words[index] = word ^ state
    result = struct.pack("<HH", checksum, state0) + words.tobytes()
    if decode_body(result, layout) != body:
        raise ValueError("the variant save does not round-trip through decode_body")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True,
                        help="separate test SAVEDATA directory; must not be the real save directory")
    args = parser.parse_args()

    aot2 = find_installation(AOT2).root
    from build_head_overlay import aot2_default_save_dir
    real_save_dir = aot2_default_save_dir()
    output = args.output_dir.resolve()
    if output == real_save_dir.resolve():
        parser.error("refusing to write into the real AOT2 save directory")
    output.mkdir(parents=True, exist_ok=True)
    layout = LAYOUTS[0]
    source = real_save_dir / layout.filename.format(slot=SOURCE_SLOT)
    destination = output / layout.filename.format(slot=OUTPUT_SLOT)
    original = source.read_bytes()
    body = bytearray(decode_body(original, layout))
    record = layout.name_offset - 0x1A0 - 4
    if body[record + 0x14] != HAIR_PALETTE[0] or body[record + 0xBE] != INNER_PALETTE[0]:
        raise ValueError("the source save no longer has the expected palette selections")
    body[record + 0x14] = HAIR_PALETTE[1]
    body[record + 0xBE] = INNER_PALETTE[1]
    variant = encode_body(original, bytes(body), layout)
    destination.write_bytes(variant)

    result = profile(aot2, output, OUTPUT_SLOT)
    gear = equipment(aot2, output, OUTPUT_SLOT)
    manifest = {
        "source": str(source),
        "source_slot": SOURCE_SLOT,
        "output": str(destination),
        "output_slot": OUTPUT_SLOT,
        "source_sha256": hashlib.sha256(original).hexdigest(),
        "output_sha256": hashlib.sha256(variant).hexdigest(),
        "changed": {"hair_palette": list(HAIR_PALETTE), "inner_palette": list(INNER_PALETTE)},
        "profile_check": {
            "gender": result["gender"],
            "hair_selection": result["hair_selection"],
            "accessory_selection": result["accessory_selection"],
            "hair_palette": result["palettes"]["hair"]["selection"],
            "inner_palette": result["palettes"]["inner"]["selection"],
            "parts": sorted(result["parts"]),
        },
        "equipment": {role: {"equipment_id": item["equipment_id"], "id": item["id"]}
                      for role, item in gear["parts"].items()},
    }
    manifest_path = output.parent / "variant-manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
