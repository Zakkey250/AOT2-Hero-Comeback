"""Replace equipment surfaces while retaining native AOT3 draw IDs and rigs."""

import struct

import numpy as np

from appearance_model import _hide_original_draws, _vertices
from appearance_skin import EXTERNAL, active_bones, pack_weights, target_joints, vector_stream, world_poses
from appearance_textures import convert_texture, equipment_reflectance
from equipment_blade import _indices, _tangents, blade_draw
from flower_conversion import attributes_at, material_at, sections_of, split_model, u32


DRAW_COUNTS = {"Sword": 6, "Grip": 4, "Panel": 4, "Fan": 2, "Launcher": 2, "Cylinder": 2, "Sheath": 6}
CASE_JOINTS = {64: 25, 65: 26, 102: 27, 103: 28}
GEAR_JOINTS = {3: 6, 66: 6, 68: 6, 70: 6, 88: 6, 89: 7, 90: 8, 101: 11}


def _palette_groups(raw):
    result = []
    start = 0
    while start < len(raw):
        count = u32(raw, start)
        start += 4
        end = start + count * 12
        result.append(tuple(struct.iter_unpack("<3I", raw[start:end])))
        start = end
    if start != len(raw):
        raise ValueError("Truncated equipment bone palette")
    return result


def _transfer(part, i, source, mesh, rows):
    position = vector_stream(source, mesh, 0, 3)
    joints, weights = active_bones(mesh, source)
    p = mesh["palette_raw"]
    if any(frame != EXTERNAL or not bone & EXTERNAL for _, frame, bone in p):
        raise ValueError("Unsupported equipment attachment frame")
    original = np.asarray(mesh["palette"])[joints]
    indices = _indices(source, mesh)
    if part in ("Cylinder", "Sheath") and (part == "Cylinder" or i >= 4):
        # AOT2 stores both halves in a single draw. AOT3 animates them
        # separately, with the positive-X assembly in the first draw.
        positive = i % 2 == 0
        source_joints = (65, 103) if positive else (64, 102)
        side = np.any(np.isin(original, source_joints) & (weights > 0), axis=1)
        triangles = indices.reshape(-1, 3)
        split = side[triangles]
        if (split.any(axis=1) != split.all(axis=1)).any():
            raise ValueError("AOT2 scabbard triangles span both sides")
        used, indices = np.unique(triangles[split[:, 0]].ravel(), return_inverse=True)
        indices = indices.ravel()
    else:
        used = slice(None)
    original, weights = original[used], weights[used]
    local = {joint: n for n, (_, _, joint) in enumerate(rows)}
    mapped = np.zeros_like(original)
    for bone in np.unique(original[weights > 0]):
        dst = (GEAR_JOINTS if part == "Launcher" else CASE_JOINTS).get(bone)
        if part == "Sheath" and dst in (27, 28):
            dst -= 2
        if part == "Launcher" and dst == 11 and dst not in local:
            dst = 6
        if dst not in local:
            raise ValueError(f"Missing attachment for {part} draw {i}, AOT2 bone {bone}")
        mapped[original == bone] = local[dst]
    mapped, weights = pack_weights(mapped, weights)
    position = position[used]
    normal = vector_stream(source, mesh, 3, 3)[used]
    uv = vector_stream(source, mesh, 5, 2)[used]
    tangent = _tangents(source, mesh)[used]
    binds = {use: slot for slot, _, use, _, _, _ in mesh["bindings"]}
    return (position, normal, uv, tangent, mapped * 3, weights), indices, binds


def _equipment_draw(part, i, info, files, rows, rig, source_rig):
    if part in ("Sword", "Grip"):
        return blade_draw(part, i, info, files, rows, rig, source_rig)
    models = info["models"]
    if part == "Cylinder":
        mesh = models[1]["meshes"][0]
    elif part == "Launcher":
        mesh = models[0]["meshes"][i]
    elif i < 4:
        options = models[2:]
        if len(options) not in (2, 3):
            raise ValueError("Unexpected AOT2 spare-blade variants")
        mesh = options[(0, 1, len(options) - 1, len(options) - 1)[i]]["meshes"][0]
    else:
        mesh = models[0]["meshes"][2]
    return _transfer(part, i, files["model.bin"], mesh, rows)


def assemble_equipment(db, stock, part, info, files, add_map, *, texture_cache=None):
    chunks = {chunk[:4]: chunk for chunk in split_model(stock)}
    geometry = chunks[b"GM1G"]
    parts = sections_of(geometry)
    mat, vertex, layout, palette, ib, draws = (parts[i] for i in (0x10002, 0x10004, 0x10005,
                                                                 0x10006, 0x10007, 0x10008))
    if draws.count != DRAW_COUNTS[part]:
        raise ValueError(f"Unexpected number of {part} draw states")
    if part in ("Panel", "Fan"):
        # The transferred grip and launcher include these surfaces.
        _hide_original_draws(ib, tuple(struct.iter_unpack("<14I", draws.payload)))
    else:
        _replace_draws(db, chunks, part, info, files, add_map, mat, vertex, layout, palette, ib, draws,
                       texture_cache=texture_cache)
    payload = b"".join(p.pack() for p in parts.values())
    header = bytearray(chunks[b"GM1G"][:48])
    struct.pack_into("<I", header, 8, len(header) + len(payload))
    chunks[b"GM1G"] = header + payload
    content = b"".join(chunks.values())
    return stock[:8] + struct.pack("<I", 24 + len(content)) + stock[12:24] + content


def _replace_draws(db, chunks, part, info, files, add_map, mat, vertex, layout, palette, ib, draws,
                   *, texture_cache=None):
    target = world_poses(target_joints(chunks[b"SM1G"]))
    source_rig = world_poses(info["skeleton"]["joints"])
    bone_groups = _palette_groups(palette.payload)
    new_draws = bytearray(draws.payload)
    dimensions = []
    initial = (mat.count, vertex.count, layout.count, ib.count)
    materials, maps = {}, {}
    for i in range(draws.count):
        start = 56 * i
        native = list(struct.unpack_from("<14I", new_draws, start))
        converted = _equipment_draw(part, i, info, files, bone_groups[native[2]], target, source_rig)
        if converted is None:
            continue
        fields, indices, bindings = converted
        pos, _, _, _, _, weights = fields
        if (np.count_nonzero(weights, axis=1) > native[4] + 1).any():
            raise ValueError(f"{part} draw {i} would discard skin weights")
        donor_layout = attributes_at(layout.payload, native[1])
        native[1] = layout.count
        layout.append(donor_layout[:4] + struct.pack("<I", vertex.count) + donor_layout[8:])
        vertex.append(_vertices(donor_layout, fields, (0, 0, 0, 128)))
        template = native[6]
        mat_key = template, tuple(bindings.items())
        if mat_key not in materials:
            new_mat = bytearray(material_at(mat.payload, template))
            for j, (_, _, use, _, _, _) in enumerate(struct.iter_unpack("<6H", new_mat[16:])):
                if use in bindings and use in (1, 2, 3, 5, 47):
                    key = (bindings[1], 2) if use == 2 else (bindings[use], int(use == 3))
                    if key not in maps:
                        slot, treatment = key
                        texture = info["textures"][slot]
                        if treatment == 2:
                            raw = equipment_reflectance(db, files["textures.g1t"], texture, cache=texture_cache)
                        else:
                            raw = convert_texture(db, files["textures.g1t"], texture,
                                                  normal=treatment == 1, cache=texture_cache)
                        maps[key] = add_map(f"{slot}_{treatment}", raw)
                    struct.pack_into("<H", new_mat, 16 + 12 * j, maps[key])
            materials[mat_key] = mat.count
            mat.append(bytes(new_mat))
        native[6] = materials[mat_key]
        native[7] = ib.count
        width = 16 if indices.max() < 65536 else 32
        packed = indices.astype("<u2" if width == 16 else "<u4").tobytes()
        ib.append(struct.pack("<3I", len(indices), width, 0) + packed + bytes(-len(packed) % 4))
        native[10:14] = 0, len(pos), 0, len(indices)
        struct.pack_into("<14I", new_draws, start, *native)
        dimensions.append((pos.min(0), pos.max(0)))
    draws.payload = bytes(new_draws)
    summary = bytearray(chunks[b"FM1G"])
    if summary[:8] != b"FM1G3400":
        raise ValueError("Unrecognized AOT3 equipment summary")
    for field, before, after in zip((5, 10, 11, 12, 15), (*initial[:3], initial[2], initial[3]),
                                     (mat.count, vertex.count, layout.count, layout.count, ib.count)):
        off = 12 + field * 4
        if u32(summary, off) != before:
            raise ValueError(f"AOT3 equipment summary {field} disagrees with G1MG")
        struct.pack_into("<I", summary, off, after)
    chunks[b"FM1G"] = summary
    geo = bytearray(chunks[b"GM1G"])
    old = struct.unpack_from("<6f", geo, 20)
    lo, hi = zip(*dimensions)
    struct.pack_into("<6f", geo, 20, *np.minimum(np.min(lo, axis=0), old[:3]),
                     *np.maximum(np.max(hi, axis=0), old[3:]))
    chunks[b"GM1G"] = geo
