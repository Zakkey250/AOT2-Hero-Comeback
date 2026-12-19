"""Check the previous-squad member's native AOT3 route without loading a save.

This optional diagnostic uses the checked AOT3 Game State reader for ARC
records. It reports only constant game identifiers, never the player's name.
"""

import argparse
import json
from pathlib import Path
import struct

if __package__:
    from .find_installations import AOT3, find_installation
    from .target_archive import ArchiveSet, ResourceDB
    from .target_overlay import BINDINGS, CHARACTER_EDITOR, MODELS, _idok
else:
    from find_installations import AOT3, find_installation
    from target_archive import ArchiveSet, ResourceDB
    from target_overlay import BINDINGS, CHARACTER_EDITOR, MODELS, _idok


def _field(data, offset, fmt="I"):
    return struct.unpack_from("<" + fmt, data, offset)[0]


def _check(actual, expected, label):
    if actual != expected:
        raise ValueError(f"AOT3 target check failed: {label}")


def _label(data, row, sid):
    if row >= _field(data, 0):
        raise ValueError("AOT3 name index out of range")
    pos = 16 + 20 * row
    _check(_field(data, pos), sid, "name table ID")
    start = pos + 4 + _field(data, pos + 4)
    return data[start:data.index(b"\0", start)].decode("utf8")


def _users(data, stride, ofs, key):
    return [i for i in range(len(data) // stride) if _field(data, i * stride + ofs, "H") == key]


def identify(game: Path) -> dict:
    arcs = ArchiveSet(game)
    # The data1 text tables repeat in locale order. Japanese is locale 6.
    ja = 726 * 6
    _check(_label(arcs.entry(1, 560 + ja), 640, 10520640),
           "{{previous_squad_firstname:0}}", "previous first name")
    _check(_label(arcs.entry(1, 562 + ja), 309, 10530309),
           "{{previous_squad_familyname:0}}", "previous family name")
    members = arcs.entry(0, 555, expected_hash=0x67C78D6704989867)
    _check(len(members), 61 * 24, "squad table size")
    linked = [i for i in range(61) if struct.unpack_from("<HH", members, 24 * i + 4) == (640, 309)]
    _check(linked, [52], "unique previous-squad name pair")
    _check(_field(members, 52 * 24 + 8, "H"), 353, "linked member set")

    # On the exact executable checked by ArchiveSet, file offset = RVA - 0xC00
    # for these .text instructions. Read the special case and both fallbacks.
    with (game / "AOT3.exe").open("rb") as exe:
        exe.seek(0x3275B3F - 0xC00)
        case = exe.read(29)
    _check(case[:7], bytes.fromhex("80 78 0e 34 75 07 be"), "member ID branch")
    kind = _field(case, 7)
    _check((kind, _field(case, 18), _field(case, 25)), (98, 107, 106), "actor kind selection")
    kinds = arcs.entry(0, 164, expected_hash=0xF970955133D3D0C0)
    _check(len(kinds), 1150 * 36, "kind table size")
    _check(_users(kinds, 36, 0x10, 133), [kind], "unique generic label")
    fallback = _label(arcs.entry(1, 141 + ja), 133, 10310274)
    _check(_users(kinds, 36, 0x0A, 222), [kind], "unique character row")

    parts = arcs.entry(0, 421, expected_hash=0xF1542C7DB0CB9F1B)
    _check(len(parts), 2109 * 120, "character table size")
    _check(_users(parts, 120, 0x66, 675), [222], "unique model row")
    models = arcs.entry(0, 166, expected_hash=0xD2BEBA4EF1D84D5D)
    _check(len(models), 1222 * 16, "model table size")
    obj = _field(models, 675 * 16)
    _check(obj, 0x33023FC8, "model settings ID")

    db = ResourceDB(game)
    scene = db.blob(0xC06D668B)
    obj_db, obj_id = struct.unpack_from("<2I", scene, 0x58)
    _check((obj_db, obj_id), (0x1312AC92, obj), "scene to object reference")
    settings = db.blob(obj_db)
    _check(_field(settings, 0x28), obj, "character object")
    model_set = _field(settings, 0x7B4)
    _check(model_set, 0x0DC07C20, "LOD set")
    ce = db.blob(CHARACTER_EDITOR)
    offsets = {key: start for key, _, _, start in _idok(ce)}
    lod_keys = struct.unpack_from("<4I", ce, offsets[model_set])
    levels = []
    for lod, key in enumerate(lod_keys):
        model, _, ref = struct.unpack_from("<III", ce, offsets[key])
        table = _field(ce, offsets[ref])
        _check((model, table), (MODELS[lod], BINDINGS[int(lod != 0)]), "LOD model and texture table")
        _check(db.entries[model].path.name, "0x0ce927c7.fdata", "model archive")
        levels.append({"name": db.names[model], "model": f"0x{model:08x}", "table": f"0x{table:08x}"})
    return {"squadMemberID": 52, "name": 640, "surName": 309, "set": 353,
            "kind": kind, "actor_name_id": 133, "actor_label_ja": fallback,
            "character_row": 222, "model_row": 675, "lods": levels}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aot3-dir", type=Path)
    parser.add_argument("--steam-dir", type=Path)
    args = parser.parse_args()
    try:
        inst = find_installation(AOT3, args.aot3_dir, args.steam_dir)
        report = identify(inst.root)
    except (OSError, ValueError, KeyError, struct.error) as exc:
        parser.exit(1, f"{exc}\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
