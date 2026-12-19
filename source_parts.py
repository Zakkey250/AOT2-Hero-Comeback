"""Read G1M/G1T components from a locally resolved source_avatar.profile part.

All offsets ending in _in_bin refer to files["model.bin"]. A component is a
G1M in the record. Multiple components can include alternative outfit pieces.
The caller chooses which ones to display. No files are written.
"""

from pathlib import Path
from struct import pack, unpack_from

if __package__:
    from .source_avatar import _checked, _textures, _u16, _u32, record
else:
    from source_avatar import _checked, _textures, _u16, _u32, record


def _geometry(data: bytes, start: int, mesh: int) -> list[dict]:
    pos = start + 48
    sections = {}
    for _ in range(_u32(data, start + 44)):
        kind, size, count = unpack_from("<3I", data, pos)
        if size < 12 or pos + size > start + _u32(data, start + 8):
            raise ValueError("invalid G1MG section")
        sections[kind - 0x10000] = pos + 12, count
        pos += size

    pos, count = sections[2]
    materials = []
    for _ in range(count):
        n = _u32(data, pos + 4)
        materials.append([unpack_from("<6H", data, pos + 16 + 12 * i) for i in range(n)])
        pos += 16 + 12 * n
    pos, count = sections[4]
    vbs = []
    for _ in range(count):
        step, n = unpack_from("<II", data, pos + 4)
        vbs.append((pos + 16, step, n))
        pos += 16 + step * n
    pos, count = sections[5]
    layouts = []
    for _ in range(count):
        streams, vb, n = unpack_from("<3I", data, pos)
        if streams != 1:
            raise ValueError("expected single-stream G1MG layout")
        attrs = {}
        for i in range(n):
            stream, offset, kind, usage = unpack_from("<4H", data, pos + 12 + 8 * i)
            if stream or usage in attrs or offset >= vbs[vb][1]:
                raise ValueError("unsupported G1MG vertex attribute")
            attrs[usage] = (offset, kind)
        layouts.append((vb, attrs))
        pos += 12 + 8 * n
    pos, count = sections[6]
    palettes = []
    for _ in range(count):
        n = _u32(data, pos)
        palettes.append([unpack_from("<3I", data, pos + 4 + 12 * i) for i in range(n)])
        pos += 4 + 12 * n
    pos, count = sections[7]
    ibs = []
    for _ in range(count):
        n, bits = unpack_from("<2I", data, pos)
        if bits not in (16, 32):
            raise ValueError("unexpected index size")
        ibs.append((pos + 12, bits, n))
        pos += 12 + ((n * (bits // 8) + 3) & ~3)

    pos, count = sections[8]
    meshes = []
    for i in range(count):
        draw = unpack_from("<14I", data, pos + 56 * i)
        flags, layout, palette, shader, weights, params, mat, ib, _, mode, vf, vc, ix, ic = draw
        buffer, attrs = layouts[layout]
        base, stride, nv = vbs[buffer]
        offset, bits, ni = ibs[ib]
        if mode != 3 or not ic or ic % 3 or vf + vc > nv or ix + ic > ni:
            raise ValueError("invalid G1MG triangle range")
        vertex = base + vf * stride
        index = offset + ix * (bits // 8)
        indices = unpack_from(f"<{ic}{'H' if bits == 16 else 'I'}", data, index)
        if min(indices) < vf or max(indices) >= vf + vc:
            raise ValueError("G1MG indices outside vertex span")
        palette_rows = palettes[palette]
        meshes.append({
            "flags": flags, "shader": shader, "parameters": params, "material": mat,
            "texture_slots": [row[0] for row in materials[mat]], "bindings": materials[mat],
            "vertex_start_in_bin": vertex, "vertex_start_in_g1m": vertex - mesh,
            "vertex_count": vc, "vertex_stride": stride, "attributes": attrs,
            "weight_count": weights, "index_start_in_bin": index,
            "index_start_in_g1m": index - mesh, "index_count": ic, "index_bits": bits,
            "primitive": "triangle_list", "subtract_from_indices": vf,
            "palette": [row[2] & 0x7FFFFFFF for row in palette_rows],
            "palette_uses_skeleton": [bool(row[2] & 0x80000000) for row in palette_rows],
            "matrix_indices": [row[0] for row in palette_rows], "palette_raw": palette_rows,
        })
    return meshes


def _component(data: bytes, start: int) -> dict:
    if data[start:start + 8] != b"_M1G7300":
        raise ValueError("unsupported G1M component")
    length, first = unpack_from("<2I", data, start + 8)
    if start + length > len(data):
        raise ValueError("truncated G1M")
    pos = start + first
    chunks = {}
    for _ in range(_u32(data, start + 20)):
        name, version, size = unpack_from("<4s4sI", data, pos)
        if size < 12 or pos + size > start + length:
            raise ValueError("invalid G1M chunk")
        chunks[name[::-1].decode("ascii")] = pos
        pos += size
    skel = chunks["G1MS"]
    first_joint = skel + _u32(data, skel + 12)
    joints = {}
    for j in range(_u16(data, skel + 20)):
        srt = unpack_from("<3fi8f", data, first_joint + j * 48)
        joints[j] = dict(parent=srt[3], scale=srt[:3],
                         quaternion_xyzw=srt[4:8], translation=srt[8:11])
    mm = chunks["G1MM"]
    matrices = [unpack_from("<16f", data, mm + 16 + 64 * i)
                for i in range(_u32(data, mm + 12))]
    return dict(start_in_bin=start, length=length, chunks_in_bin=chunks,
                joints=joints, matrices_g1mm=matrices, meshes=_geometry(data, chunks["G1MG"], start))


def read_part(install: Path, entry: dict) -> tuple[dict, dict[str, bytes]]:
    """Pass profile(install, save_dir, slot)["parts"][role] as entry.

    mesh["attributes"] maps usage to (byte offset, storage type). Usage
    0/1/2/3/5/6/10 = position/weights/palette/normal/UV/tangent/color.
    Types 0..3 store 1..4 floats, 5 and 13 store four bytes. Palette bytes
    use three matrix rows per bone. The implicit final weight is 1 - sum.
    """
    folder = install / "LINKDATA"
    data = _checked(record(folder / entry["model_archive"], entry["model_index"]),
                    entry["model_sha256"], "source model")
    g1t = _checked(record(folder / entry["texture_archive"], entry["texture_index"]),
                   entry["texture_sha256"], "source textures")
    textures = _textures(g1t)
    if any(t["size"] <= 0 or t["offset"] + t["size"] > len(g1t) for t in textures):
        raise ValueError("unsupported source textures")
    count = _u32(data, 0)
    if not 3 <= count <= 64:
        raise ValueError("unsupported source component count")
    offsets = unpack_from(f"<{count}I", data, 4)
    skeleton = _component(data, offsets[1])
    models = [_component(data, x) for x in offsets[2:]]
    for model in models:
        for draw in model["meshes"]:
            if any(t >= len(textures) for t in draw["texture_slots"]):
                raise ValueError("material references missing texture")
            for mat, _, joint in draw["palette_raw"]:
                joints = skeleton["joints"] if joint & 0x80000000 else model["joints"]
                if (joint & 0x7FFFFFFF) not in joints or mat >= len(model["matrices_g1mm"]):
                    raise ValueError("missing joint or matrix")
    return (dict(source=entry, skeleton=skeleton, models=models, textures=textures),
            {"model.bin": data, "textures.g1t": g1t})


def isolated_draw(info: dict, files: dict[str, bytes], model: int, draw: int) -> tuple[bytes, dict]:
    """Return the selected G1M with only this draw's indices rebased to zero.

    This in-memory copy is for reading a single draw. It is not a replacement
    game asset. Offsets match the source_avatar and source_flower APIs.
    """
    component = info["models"][model]
    begin = component["start_in_bin"]
    data = files["model.bin"][begin:begin + component["length"]]
    mesh = component["meshes"][draw].copy()
    attrs = mesh["attributes"]
    for usage, storage, key in ((0, 2, "position_f32x3"), (3, 2, "normal_f32x3"),
                                (5, 1, "uv_f32x2"), (6, 3, "tangent_f32x4"),
                                (10, 13, "color_bytes"), (2, 5, "indices_u8x4")):
        if usage in attrs:
            offset, kind = attrs[usage]
            if kind != storage:
                raise ValueError(f"unsupported type for G1MG attribute {usage}")
            mesh[key] = offset
    if mesh["weight_count"]:
        offset, kind = attrs[1]
        if kind + 1 != mesh["weight_count"]:
            raise ValueError("G1MG blend weight count mismatch")
        mesh[f"weights_f32x{kind + 1}"] = offset
    if mesh["subtract_from_indices"]:
        pos = mesh["index_start_in_g1m"]
        fmt = f"<{mesh['index_count']}{'H' if mesh['index_bits'] == 16 else 'I'}"
        indices = unpack_from(fmt, data, pos)
        rebased = pack(fmt, *(x - mesh["subtract_from_indices"] for x in indices))
        data = data[:pos] + rebased + data[pos + len(rebased):]
        mesh["subtract_from_indices"] = 0
    start = mesh["vertex_start_in_g1m"] + mesh["position_f32x3"]
    xyz = list(zip(*(unpack_from("<3f", data, start + i * mesh["vertex_stride"])
                     for i in range(mesh["vertex_count"]))))
    mesh["bounds"] = tuple(map(min, xyz)) + tuple(map(max, xyz))
    texture = info["textures"][mesh["texture_slots"][0]].copy()
    if texture["type"] == 0x59:
        texture["bc1_start"] = texture["offset"]
    return data, {"model": mesh, "texture": texture}
