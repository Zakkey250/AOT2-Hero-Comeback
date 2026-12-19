"""Resolve a local AOT2 Final Battle appearance. Export is opt-in.

--profile reads model and texture selections for all supported parts.
The optional export returns the selected hairstyle and its source bindings.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import pack, unpack_from

if __package__:
    from .inspect_source import LAYOUTS, decode_body
    from .source_catalog import Catalog, _checked, _u16, _u32, record
else:
    from inspect_source import LAYOUTS, decode_body
    from source_catalog import Catalog, _checked, _u16, _u32, record


def profile(install: Path, save_dir: Path, slot: int = 0) -> dict:
    """Resolve the selected PK record. Never return any names or other save contents."""
    if not 0 <= slot <= 9999:
        raise ValueError("invalid AOT2 slot")
    layout = LAYOUTS[0]
    with (save_dir / layout.filename.format(slot=slot)).open("rb") as stream:
        save = stream.read(max(layout.sizes) + 1)
    if len(save) not in layout.sizes:
        raise ValueError("unsupported AOT2 PK save size")
    # RVA 9B3190 reads game_save+114610. The linked name is +1147B0.
    # The first four on-disk bytes are excluded from decode_body's result.
    start = layout.name_offset - 0x1A0
    src = decode_body(save, layout)[start - 4:start - 4 + 0xDC]
    return profile_from_record(install, src, slot)


def selection_rows(catalog: Catalog, src: bytes) -> dict[str, int]:
    """Resolve enabled options using the on-disk PK appearance structure."""
    if len(src) != 0xDC:
        raise ValueError("expected the 220-byte PK appearance record")
    # RVA 9B39B0 remaps some fields for the runtime. RVA 1192762 reads
    # the disk fields directly. B6C330 aligns packed rows to four bytes.
    gender = _u16(src, 0x10)
    hair, brow, nose, mouth = unpack_from("<4H", src)
    inner = _u16(src, 0xBC)
    accessory = _u16(src, 0xD4)
    face = src[8]
    roles = {
        "body": catalog.row("body", gender),
        "eye": catalog.row("eye", 0),
        "brow": catalog.row("brow", brow),
        "nose": catalog.row("nose", nose) + (4 if face == 3 else 0),
        "mouth": catalog.row("mouth", mouth) + (4 + face * 2 if face < 3 else 0),
        "hair": catalog.row("hair", hair),
        # RVA BA1180 chooses the second inner model when a jacket is enabled.
        "inner": catalog.row("inner", inner, gender) + (2 if src[0xC3] else 0),
    }
    if accessory:
        roles["accessory"] = catalog.row("accessory", accessory - 1)
    if src[0xC3]:
        roles["jacket"] = catalog.row("jacket", _u16(src, 0xC0), gender)
    if src[0xDB]:
        roles["cape"] = catalog.row("cape", _u16(src, 0xD8), gender)
    return roles


def profile_from_record(install: Path, src: bytes, slot: int = 0) -> dict:
    """Resolve an isolated, decoded appearance record without accessing a save."""
    catalog = Catalog(install)
    rows = selection_rows(catalog, src)
    parts = {role: catalog.part(role, row) for role, row in rows.items()}
    gender = _u16(src, 0x10)
    hair = _u16(src, 0)
    accessory = _u16(src, 0xD4)
    start = LAYOUTS[0].name_offset - 0x1A0
    table = catalog.table
    # RVA C8F820 copies the first three float values of each selected
    # row into the shader constant slots. Banks 4 and 5 are byte-identical.
    palettes = {}
    for name, offset, bank in (("hair", 0x14, 0), ("pupil", 0x5C, 2), ("skin", 0x94, 3),
                               ("inner", 0xBE, 4 + gender), ("inner_secondary", 0xBF, 5),
                               ("jacket", 0xC2, 6), ("color_4", 0xC4, 7),
                               ("accessory", 0xC8, 8), ("color_6", 0xCC, 9),
                               ("color_7", 0xD0, 10), ("cape", 0xDA, 11)):
        color = src[offset]
        if color >= 100:
            raise ValueError(f"{name}: out-of-range palette entry")
        row = 0xEC0 + 0xC80 * bank + 32 * color
        palettes[name] = {"selection": color, "save_offset": start + offset,
                          "table_offset": row, "swatch": table[row + 28:row + 31].hex(),
                          "adjustments": unpack_from("<6f", table, row + 4)}
    # Only decode fields explicitly copied by RVA 9B39B0. Gaps in the save
    # structure are not slider values. C8FF10 consumes the remapped fields.
    sliders = {f"0x{offset:02x}": unpack_from("<f", src, offset)[0] for offset in (
        0x18, 0x1C, 0x28, 0x2C, 0x30, 0x34, 0x38,
        0x48, 0x4C, 0x50, 0x54, 0x58, 0x68, 0x6C,
        0x78, 0x7C, 0x80, 0x84, 0x88, 0x8C, 0x90,
        0x98, 0x9C, 0xA0, 0xA4, 0xA8, 0xAC, 0xB0,
    )}
    return {"build": 4403644, "slot": slot, "record_start": start, "gender": gender,
            "hair_selection": hair, "accessory_selection": accessory,
            "parts": parts, "palettes": palettes, "sliders": sliders}


def _textures(g1t: bytes) -> list[dict]:
    start, count = unpack_from("<II", g1t, 12)
    offsets = [start + v for v in unpack_from(f"<{count}I", g1t, start)] + [len(g1t)]
    result = []
    for slot, pos in enumerate(offsets[:-1]):
        flags, fmt, wh = unpack_from("<3B", g1t, pos)
        data = pos + 8 + _u32(g1t, pos + 8)
        result.append(dict(slot=slot, type=fmt, width=1 << (wh & 15), height=1 << (wh >> 4),
                           mips=flags >> 4, offset=data, size=offsets[slot + 1] - data))
    return result


def _bc1(g1t: bytes, tex: dict) -> bytes:
    w, h = tex["width"], tex["height"]
    pos = tex["offset"]
    if tex["type"] != 0x59:
        raise ValueError("expected BC1 diffuse texture")
    header = pack("<4s7I44x2I4s20xI16x", b"DDS ", 124, 0xA1007, h, w,
                  w * h // 2, 0, tex["mips"], 32, 4, b"DXT1", 0x401008)
    return header + g1t[pos:pos + tex["size"]]


def avatar(install: Path, save_dir: Path, slot: int = 0) -> tuple[dict, dict[str, bytes]]:
    """Return the selected hair component and its original bindings."""
    return hairstyle(install, profile(install, save_dir, slot))


def hairstyle(install: Path, selected: dict) -> tuple[dict, dict[str, bytes]]:
    """Return the same hairstyle data from a resolved in-memory profile.

    The G1M remains byte-exact. For a shared stream subtract each draw's
    subtract_from_indices value before addressing its own vertex span.
    """
    if __package__:
        from .source_parts import isolated_draw, read_part
    else:
        from source_parts import isolated_draw, read_part

    info = selected.copy()
    part = info["parts"]["hair"]
    meta, original = read_part(install, part)
    data, g1t = original["model.bin"], original["textures.g1t"]
    if len(meta["models"]) != 1:
        raise ValueError("unexpected number of hairstyle components")
    skeleton, model = meta["skeleton"], meta["models"][0]
    skel, mesh = skeleton["start_in_bin"], model["start_in_bin"]
    textures = meta["textures"]
    files = {"hair.bin": data, "hair.g1t": g1t,
             "skeleton.g1m": data[skel:skel + skeleton["length"]],
             "hair.g1m": data[mesh:mesh + model["length"]]}
    meshes = []
    joints = {}
    for idx, draw in enumerate(model["meshes"]):
        _, isolated = isolated_draw(meta, original, 0, idx)
        entry = isolated["model"]
        entry["subtract_from_indices"] = draw["subtract_from_indices"]
        # Retain the trial's descriptive names for its two original draws.
        name = "hair" if idx == 0 else f"hair_{idx}"
        if part["label"] == "4553_HeroFace_Hair_053" and idx == 1:
            name = "hat"
        entry["name"] = name
        files[name + ".dds"] = _bc1(g1t, isolated["texture"])
        meshes.append(entry)
        for j, external in zip(draw["palette"], draw["palette_uses_skeleton"]):
            if not external:
                continue
            while j >= 0 and j not in joints:
                joints[j] = skeleton["joints"][j]
                j = joints[j]["parent"]
    info.update(meshes=meshes, textures=textures, mesh_start=mesh, skeleton_start=skel,
                joints=joints, local_joints=model["joints"], palette_index_divisor=3,
                fourth_weight="1 - w0 - w1 - w2", matrices_g1mm=model["matrices_g1mm"],
                sha256={k: sha256(v).hexdigest() for k, v in files.items()})
    return info, files


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("install", type=Path)
    parser.add_argument("save_dir", type=Path)
    parser.add_argument("--slot", required=True, type=int)
    parser.add_argument("--profile", action="store_true", help="report selections without exporting")
    parser.add_argument("--output", type=Path, help="new local directory for the selected hairstyle")
    args = parser.parse_args()
    if args.profile:
        if args.output:
            parser.error("--profile cannot be combined with --output")
        print(json.dumps(profile(args.install, args.save_dir, args.slot), indent=2))
        return
    info, files = avatar(args.install, args.save_dir, args.slot)
    report = json.dumps(info, indent=2)
    if args.output:
        if any(args.output.resolve().is_relative_to(p.resolve()) for p in (args.install, args.save_dir)):
            parser.error("choose a separate output directory outside the game and save directories")
        args.output.mkdir(parents=True, exist_ok=False)
        for key, value in files.items():
            (args.output / key).write_bytes(value)
        (args.output / "avatar.json").write_text(report + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
