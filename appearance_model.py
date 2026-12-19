"""Write skinned AOT2 appearance draws into the four M0570 AOT3 models."""

from collections import defaultdict
from dataclasses import dataclass
import struct

import numpy as np

from appearance_skin import FINGER_JOINTS, PRIMARY_JOINTS, active_bones, retarget_mesh, target_joints, world_poses
from flower_conversion import SOLDIER_MODELS, attributes_at, material_at, sections_of, split_model, u32
from target_cloth import (JACKET_DRIVERS, cape_bands, native_cloth_points, native_draw_points, pack_cloth_draw,
                          replace_native_indices, rig_frame, section_rows)


TORSO_DRAWS = (15, 15, 12, 11)
LEG_DRAWS = (26, 26, 18, 17)
CAPE_DRAWS = (25, 25, 17, 16)
STOCK_CAPE_DRAWS = (range(20, 26), range(20, 26), (16, 17), (15, 16))
FACE_DRAWS = (2, 2, 2, 2)
SKIN_DRAWS = (7, 7, 7, 6)


@dataclass
class AppearanceDraw:
    role: str
    source: bytes
    component: dict
    mesh: dict
    skeleton: dict
    poses: dict
    custom_poses: dict
    textures: dict[int, str]
    cloth: tuple | None = None
    exposed_skin: bool = False


def _triangle_indices(data, mesh):
    bits = mesh["index_bits"]
    raw = np.frombuffer(data, dtype="<u2" if bits == 16 else "<u4", count=mesh["index_count"],
                        offset=mesh["index_start_in_bin"]).astype(np.int64)
    raw -= mesh["subtract_from_indices"]
    if raw.min() < 0 or raw.max() >= mesh["vertex_count"] or len(raw) % 3:
        raise ValueError("AOT2 index bounds changed during appearance conversion")
    return raw.reshape(-1, 3)


def _pack_indices(raw):
    raw = raw.reshape(-1)
    width = 16 if raw.max() < 65536 else 32
    values = raw.astype("<u2" if width == 16 else "<u4").tobytes()
    return struct.pack("<3I", len(raw), width, 0) + values + bytes((-len(values)) % 4)


def _read_palette(section):
    start = 0
    first = {}
    joint_count = 0
    for _ in range(section.count):
        n = u32(section.payload, start)
        start += 4
        end = start + n * 12
        for matrix, selector, joint in struct.iter_unpack("<3I", section.payload[start:end]):
            if selector == 0:
                first.setdefault(joint, matrix)
        joint_count += n
        start = end
    if start != len(section.payload):
        raise ValueError("AOT3 palette size mismatch")
    return first, joint_count


def _vertices(layout, fields, vertex_color):
    position, normal, uv, tangent, joints, weights = fields
    entries = tuple(struct.iter_unpack("<HH4B", layout[12:]))
    size = {2: 12, 5: 4, 7: 8, 10: 4, 11: 8, 13: 4}
    stride = max(offset + size[fmt] for _, offset, fmt, _, _, _ in entries)
    result = bytearray(len(position) * stride)
    if u32(layout, 0) != 1:
        raise ValueError("Only single-stream AOT3 donors are supported")
    for stream, offset, fmt, flags, semantic, layer in entries:
        if stream or flags:
            raise ValueError("Unrecognized AOT3 vertex stream selector")
        match semantic, layer, fmt:
            case 0, 0, 2:
                values, dtype = position, "<f4"
            case 1, 0, 11:
                values, dtype = weights, "<f2"
            case 1, 0, 10:
                values, dtype = weights[:, :2], "<f2"
            case 2, 0, 5 | 7:
                values, dtype = joints, "u1" if fmt == 5 else "<u2"
            case 3, 0, 11:
                values, dtype = np.column_stack((normal, np.zeros(len(normal)))), "<f2"
            case 5, 0, 10:
                values, dtype = uv, "<f2"
            case 6, 0, 11:
                values, dtype = tangent, "<f2"
            case 10, 0, 13:
                # AOT2 vertex color encodes shader controls incompatible with
                # these AOT3 donors. The baked albedo already carries the dye.
                values, dtype = np.broadcast_to(vertex_color, (len(position), 4)), "u1"
            case (1, 1, 10 | 11) | (2, 1, 5 | 7) | (10, _, 13):
                continue
            case _:
                raise ValueError(f"Unknown AOT3 vertex attribute {(semantic, layer, fmt)}")
        if np.dtype(dtype).kind == "u" and values.max() > np.iinfo(dtype).max:
            raise ValueError("Joint palette exceeds the destination vertex type")
        stream_view = np.ndarray(values.shape, dtype=dtype, buffer=result, offset=offset,
                                 strides=(stride, np.dtype(dtype).itemsize))
        stream_view[:] = values
    return struct.pack("<4I", 0, stride, len(position), 0) + result


def _hide_original_draws(section, meshes):
    """Collapse original triangles while preserving render/cloth group membership."""
    spans = defaultdict(list)
    for mesh in meshes:
        if mesh[9] != 3:
            raise ValueError("An original M0570 draw does not use triangles")
        spans[mesh[7]].append((mesh[12], mesh[13]))
    dst = bytearray(section.payload)
    offset = 0
    for i in range(section.count):
        count, width, _ = struct.unpack_from("<3I", dst, offset)
        if width not in (8, 16, 32):
            raise ValueError("Unexpected M0570 index width")
        step = width // 8
        base = offset + 12
        end = base + step * count
        for start, length in spans.pop(i, ()):
            if length % 3 or start + length > count:
                raise ValueError("Original M0570 mesh exceeds the index buffer")
            left = base + start * step
            dst[left:left + length * step] = dst[left:left + step] * length
        offset = (end + 3) & ~3
    if offset != len(dst) or spans:
        raise ValueError("M0570 index buffer size mismatch")
    section.payload = dst


def hide_stock_cape(model, model_key):
    """Preserve every render group and collapse only the native cape triangles."""
    chunks = split_model(model)
    index = next(i for i, chunk in enumerate(chunks) if chunk[:4] == b"GM1G")
    geometry = chunks[index]
    sections = sections_of(geometry)
    draws = tuple(struct.iter_unpack("<14I", sections[0x10008].payload))
    cape = STOCK_CAPE_DRAWS[tuple(SOLDIER_MODELS).index(model_key)]
    _hide_original_draws(sections[0x10007], (draws[i] for i in cape))
    chunks[index] = geometry[:48] + b"".join(section.pack() for section in sections.values())
    return model[:24] + b"".join(chunks)


def _extend_lod(lod, added, matrix_count, matrix_added):
    if lod.count != 1:
        raise ValueError("Unexpected M0570 LOD structure")
    payload = bytearray(lod.payload)
    if u32(payload, 24) != matrix_count:
        raise ValueError("M0570 LOD inverse bind count differs from G1MM")
    struct.pack_into("<I", payload, 24, matrix_count + matrix_added)
    groups = [payload[:36]]
    for at, end, mode, _, ids in section_rows(lod):
        extra = [i for mesh in ids for i in added.pop((mode, mesh), ())]
        groups.extend((payload[at:at + 24], struct.pack("<I", len(ids) + len(extra)), payload[at + 28:end]))
        groups.extend(struct.pack("<I", i) for i in extra)
    if added:
        raise ValueError("A new appearance draw has no compatible destination group")
    lod.payload = b"".join(groups)


def _replace_material(template, textures, slot_numbers):
    material = bytearray(template)
    represented = set()
    for i, (_, _, use, secondary_use, _, _) in enumerate(struct.iter_unpack("<6H", template[16:])):
        if use in textures and (use in (1, 5, 47) or secondary_use == 8):
            struct.pack_into("<H", material, 16 + i * 12, slot_numbers[textures[use]])
            represented.add(use)
    if 1 not in represented:
        raise ValueError("Destination material has no matching albedo slot")
    return material


def _parameter_records(section):
    at = 0
    records = []
    for _ in range(section.count):
        start = at
        count = u32(section.payload, at)
        name_bytes = 0
        at += 4
        for _ in range(count):
            size, name = struct.unpack_from("<2I", section.payload, at)
            if size < 16 + name or at + size > len(section.payload):
                raise ValueError("Invalid M0570 material parameter")
            name_bytes += name
            at += size
        records.append((section.payload[start:at], count, name_bytes))
    if at != len(section.payload):
        raise ValueError("M0570 material parameter size mismatch")
    return records


def _split_cloth_faces(donor, stock_donor, faces, active, zone, candidates, points):
    moving = active[faces].any(axis=1)
    if moving.any():
        yield 1, donor, faces[moving], (active, zone, candidates, points)
    if not moving.all():
        yield 0, stock_donor, faces[~moving], None


def _draw_bindings(part, fields, indices, stock_donor, native, cape_donors, jacket_donors):
    if native is not None and part.role == "cape":
        palette, weights = active_bones(part.mesh, part.source)
        bones = np.asarray(part.mesh["palette"])[palette]
        free = ((bones >= 139) & (bones <= 190) & (weights > 0.0)).any(axis=1)
        if free.any():
            donors = cape_donors.setdefault(part.textures[1], (22, 23) if not cape_donors else (20, 21))
            for band, faces, active, zone, candidates, ids in cape_bands(fields[0], indices, free):
                yield from _split_cloth_faces(donors[band], stock_donor, faces, active, zone, candidates, ids)
            return
    if native is not None and part.role in ("jacket", "inner") and not part.exposed_skin:
        xyz = fields[0]
        if part.cloth is not None:
            free = ~part.cloth[-1]
        else:
            x, y, _ = xyz.T
            # Keep the fitted torso and cuffs weighted to the original bones.
            # The lower shirt around the waist follows the native jacket cage.
            free = (np.abs(x) < 17.0) & (y < 117.0)
        if free.any() and jacket_donors:
            driver = jacket_donors.pop(0)
            point_ids = np.arange(len(native[1][1][0]))
            yield from _split_cloth_faces(driver, stock_donor, indices, free, np.zeros(len(free), dtype="u1"),
                                          (point_ids,), point_ids)
            return
    yield 0, stock_donor, indices, None


def _palette_for_joints(joints, weights, frame_id, rig, palette, records, extra, matrices):
    active = tuple(int(j) for j in np.unique(joints[weights > 0]))
    key = frame_id, active
    if key not in extra:
        rows = []
        bind_frame = rig[frame_id] if frame_id else np.eye(4)
        for joint in active:
            inverse = np.linalg.solve(rig[joint], bind_frame)
            matrix = records.get(joint) if not frame_id else None
            if matrix is None:
                matrix = (len(matrices) - 16) // 64
                matrices.extend(inverse.T.astype("<f4").tobytes())
                if not frame_id:
                    records[joint] = matrix
            else:
                start = 16 + matrix * 64
                bind = np.frombuffer(bytes(matrices[start:start + 64]), dtype="<f4").reshape(4, 4).T
                if not np.allclose(bind, inverse, rtol=1e-4, atol=1e-4):
                    raise ValueError(f"M0570 inverse bind matrix disagrees for joint {joint}")
            rows.append(struct.pack("<3I", matrix, frame_id, joint))
        extra[key] = palette.count
        palette.append(struct.pack("<I", len(rows)) + b"".join(rows))
    packed = np.zeros_like(joints)
    for local, joint in enumerate(active):
        packed[joints == joint] = 3 * local
    return extra[key], packed


def _native_palette_joints(section, index, joints, skeleton):
    at = 0
    for _ in range(index):
        at += 4 + 12 * u32(section.payload, at)
    n = u32(section.payload, at)
    entries = tuple(struct.iter_unpack("<3I", section.payload[at+4:at+4+12*n]))
    lookup = {joint: i * 3 for i, (_, _, joint) in enumerate(entries)}
    packed = np.zeros_like(joints)
    for original in np.unique(joints):
        joint = int(original)
        while joint not in lookup and joint >= 0:
            joint = skeleton[joint]["parent"]
        packed[joints == original] = lookup.get(joint, 0)
    return packed


def assemble_model(stock, model_key, appearance, slot_numbers, *, simulate_cloth=False, stock_cape=False):
    chunks = {chunk[:4]: chunk for chunk in split_model(stock)}
    geometry = chunks[b"GM1G"]
    parts = sections_of(geometry)
    material, parameters, vertex, layout, palette, ib, draws, lod = (parts[k] for k in range(0x10002, 0x1000A))
    stock_draws = tuple(struct.iter_unpack("<14I", draws.payload))
    records, total_palette = _read_palette(palette)
    if not set(FINGER_JOINTS.values()).issubset(records):
        raise ValueError("M0570 is missing a native finger inverse bind matrix")
    matrices = bytearray(chunks[b"MM1G"])
    matrix_count = u32(matrices, 12)
    if len(matrices) != 16 + 64 * matrix_count or matrices[:8] != b"MM1G0200":
        raise ValueError("Unrecognized AOT3 inverse bind matrix section")
    skeleton = target_joints(chunks[b"SM1G"])
    rig = world_poses(skeleton)
    all_positions = []
    membership = defaultdict(list)
    substitutions = defaultdict(set)
    count = 0
    extra_palettes = {}
    lod_number = tuple(SOLDIER_MODELS).index(model_key)
    native = None
    if simulate_cloth and lod_number <= 1:
        # The imported AOT2 body is not the stock M0570 body the original cape
        # cage was tuned for. Give both the stock AOT3 cape and the AOT2 cape
        # the larger M2621 arm colliders so the cloth does not cut through the
        # imported arms/body while moving.
        cage = bytearray(chunks[b"ONUN"])
        native = native_cloth_points(cage, cape_clearance=True)
        chunks[b"ONUN"] = cage
    references = {i: ref - 20000 for _, _, mode, ref, ids in section_rows(lod) if mode == 1 for i in ids}
    cape_donors = {}
    jacket_donors = list(JACKET_DRIVERS)
    native_draws = defaultdict(list)
    stock_params = _parameter_records(parameters) if native is not None else []
    added_params = []
    keep = STOCK_CAPE_DRAWS[lod_number] if stock_cape else ()
    _hide_original_draws(ib, (draw for i, draw in enumerate(stock_draws) if i not in keep))
    if stock_cape and "stock_cape_dye" in slot_numbers:
        cape_materials = {stock_draws[i][6] for i in keep}
        if cape_materials != {12, 13}:
            raise ValueError("Unexpected AOT3 stock cape materials")
        replaced = []
        for i in range(material.count):
            row = material_at(material.payload, i)
            if i in cape_materials:
                row = _replace_material(row, {1: "stock_cape_dye"}, slot_numbers)
            replaced.append(row)
        material.payload = b"".join(replaced)
    for part in appearance:
        fields = retarget_mesh(part.source, part.mesh, part.component, part.skeleton, part.poses,
                               part.custom_poses, rig, PRIMARY_JOINTS, cloth=part.cloth)
        position, _, _, _, _, _, fallback = fields
        substitutions[part.role].update(fallback)
        vertex_color = (0, 0, 0, 128)
        if part.role in ("hair", "accessory"):
            donor_index = SOLDIER_MODELS[model_key]
            vertex_color = (255, 255, 255, 255)
        elif part.role in ("eye", "brow", "nose", "mouth"):
            donor_index = FACE_DRAWS[lod_number]
        elif part.exposed_skin:
            # The cloth material's detail and reflectance maps put buckles
            # and straps on the imported bare skin at unrelated UV positions.
            donor_index = SKIN_DRAWS[lod_number]
            vertex_color = (255, 0, 0, 127)
        elif part.role == "body" and position[:, 1].max() < 110.0:
            donor_index = LEG_DRAWS[lod_number]
        elif part.role == "cape":
            donor_index = CAPE_DRAWS[lod_number]
        else:
            donor_index = TORSO_DRAWS[lod_number]
        indices = _triangle_indices(part.source, part.mesh)
        for mode, destination, faces, binding in _draw_bindings(part, fields, indices, donor_index, native,
                                                               cape_donors, jacket_donors):
            donor = list(stock_draws[destination])
            donor_layout = attributes_at(layout.payload, donor[1])
            donor_material = material_at(material.payload, donor[6])
            if binding is not None:
                active, zone, candidates, ids = binding
                ref = references[destination]
                parent, tables = native[ref]
                frame = rig_frame(chunks[b"SM1G"], rig, parent)
                points = native[3][1][0] if part.role == "cape" else tables[0]
                used, rebased = np.unique(faces, return_inverse=True)
                frame_fields = [a[used] for a in fields[:6]]
                faces = rebased.reshape(-1, 3)
                packed = _native_palette_joints(palette, donor[2], frame_fields[4], skeleton)
                stream = pack_cloth_draw(donor_layout, *frame_fields[:4], packed, frame_fields[5],
                                         frame=frame, active=active[used], points=points, zones=zone[used],
                                         candidates=candidates, point_ids=ids, color=vertex_color)
                native_draws[destination].append((stream, faces, part.textures))
                continue
            joints, weights = fields[4:6]
            palette_id, packed = _palette_for_joints(joints, weights, 0, rig, palette,
                                                      records, extra_palettes, matrices)
            stream = _vertices(donor_layout, (*fields[:4], packed, weights), vertex_color)
            donor[1:3] = layout.count, palette_id
            donor[6:8] = material.count, ib.count
            donor[10:14] = 0, len(joints), 0, faces.size
            membership[mode, destination].append(draws.count)
            ib.append(_pack_indices(faces))
            material.append(_replace_material(donor_material, part.textures, slot_numbers))
            if stock_params:
                added_params.append(stock_params[donor[5]])
                donor[3] = donor[5] = parameters.count
                parameters.append(added_params[-1][0])
            layout.append(donor_layout[:4] + struct.pack("<I", vertex.count) + donor_layout[8:])
            vertex.append(stream)
            draws.append(struct.pack("<14I", *donor))
            count += 1
        all_positions.append(position)
    for destination, replacements in native_draws.items():
        donor = list(stock_draws[destination])
        donor_material = material_at(material.payload, donor[6])
        streams, faces, textures = zip(*replacements)
        if any(value != textures[0] for value in textures):
            raise ValueError("AOT3 cloth draw has multiple materials")
        shifted = []
        count_vertices = 0
        stride = u32(streams[0], 4)
        for stream, triangles in zip(streams, faces):
            if u32(stream, 4) != stride:
                raise ValueError("AOT3 cloth stream stride mismatch")
            shifted.append(triangles + count_vertices)
            count_vertices += u32(stream, 8)
        indices = np.concatenate(shifted, axis=0)
        # Keep the original allocations, draw ranges and shared cloth buffers.
        # Extra render geometry belongs in the ordinary skinned render groups.
        _, current, offset, stock_stride = native_draw_points(parts, donor)
        if count_vertices > donor[11] or stride != stock_stride:
            raise ValueError(f"Cloth draw {destination} needs {count_vertices} vertices, stock capacity {donor[11]}")
        data = b"".join(s[16:] for s in streams)
        end = offset + donor[11] * stride
        vertex.payload = current[:offset] + data + data[:stride] * (donor[11] - count_vertices) + current[end:]
        replace_native_indices(ib, donor, indices)
        donor[6] = material.count
        material.append(_replace_material(donor_material, textures[0], slot_numbers))
        added_params.append(stock_params[donor[5]])
        donor[3] = donor[5] = parameters.count
        parameters.append(added_params[-1][0])
        draws.payload = (draws.payload[:56 * destination] + struct.pack("<14I", *donor)
                         + draws.payload[56 * (destination + 1):])
    matrix_added = (len(matrices) - 16) // 64 - matrix_count
    _extend_lod(lod, membership, matrix_count, matrix_added)
    struct.pack_into("<2I", matrices, 8, len(matrices), matrix_count + matrix_added)
    chunks[b"MM1G"] = matrices
    summary = bytearray(chunks[b"FM1G"])
    if summary[:8] != b"FM1G3400":
        raise ValueError("Unexpected M0570 model summary version")
    for field, expected, increment in (
        (3, matrix_count, matrix_added), (5, material.count - count - len(native_draws), count + len(native_draws)),
        (10, vertex.count - count, count), (11, layout.count - count, count), (12, layout.count - count, count),
        (13, palette.count - len(extra_palettes), len(extra_palettes)),
        (14, total_palette, sum(len(joints) for _, joints in extra_palettes)),
        (15, ib.count - count, count),
        (16, len(stock_draws), count), (17, len(stock_draws), count), (20, len(stock_draws), count),
    ):
        offset = 12 + field * 4
        if u32(summary, offset) != expected:
            raise ValueError(f"M0570 model summary field {field} disagrees with its payload")
        struct.pack_into("<I", summary, offset, expected + increment)
    if stock_params:
        original_params = (len(stock_params), sum(c for _, c, _ in stock_params),
                           sum(n for _, _, n in stock_params), sum(len(r) - 4 for r, _, _ in stock_params))
        params_added = (len(added_params), sum(c for _, c, _ in added_params),
                        sum(n for _, _, n in added_params), sum(len(r) - 4 for r, _, _ in added_params))
        for field, original, added in zip(range(6, 10), original_params, params_added):
            offset = 12 + 4 * field
            if u32(summary, offset) != original:
                raise ValueError("M0570 summary and material parameter table disagree")
            struct.pack_into("<I", summary, offset, original + added)
    chunks[b"FM1G"] = summary
    payload = b"".join(p.pack() for p in parts.values())
    bounds = np.concatenate(all_positions)
    old = struct.unpack_from("<6f", geometry, 20)
    lo, hi = np.minimum(bounds.min(0), old[:3]), np.maximum(bounds.max(0), old[3:])
    header = bytearray(geometry[:48])
    struct.pack_into("<I", header, 8, len(header) + len(payload))
    struct.pack_into("<6f", header, 20, *lo, *hi)
    chunks[b"GM1G"] = header + payload
    content = b"".join(chunks.values())
    return stock[:8] + struct.pack("<I", 24 + len(content)) + stock[12:24] + content, substitutions
