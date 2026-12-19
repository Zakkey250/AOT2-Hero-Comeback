"""Read M0570's native cloth control points and build drawable bindings."""

from itertools import combinations
import struct

import numpy as np

from flower_conversion import attributes_at, u32


# M0570 uses the primary control table in both near models.
JACKET_DRIVERS = (13, 14)


def native_cloth_points(chunk, *, cape_clearance=False):
    """Resolve NUNO5 control tables and optionally tune the mutable cape cage."""
    if chunk[:8] != b"ONUN6300" or u32(chunk, 8) != len(chunk):
        raise ValueError("Unsupported AOT3 cloth container")
    at = 16
    result = []
    bases = {}
    for _ in range(u32(chunk, 12)):
        kind, length, count = struct.unpack_from("<3I", chunk, at)
        end = at + length
        if length < 12 or end > len(chunk):
            raise ValueError("Invalid AOT3 cloth section length")
        if kind != 0x30005:
            at = end
            continue
        at += 16
        for _ in range(count):
            parent, _, lods, _, _, ident, _, _, _ = struct.unpack_from("<9I", chunk, at)
            if not 1 <= lods <= 2:
                raise ValueError("Unexpected AOT3 cloth resource LOD count")
            at += 36
            tables = []
            for i in range(lods):
                n, flags, *counts, has_extra = struct.unpack_from("<12I", chunk, at)
                at += 48
                extra = 0
                if has_extra:
                    size = u32(chunk, at)
                    a, _, _, d, _ = struct.unpack("<5I", chunk[at+4:at+min(size, 24)].ljust(20, b"\0"))
                    extra = a * 8 + d * 4
                    at += size
                at += u32(chunk, at)
                if not 0 < n <= 2048 or at + 44 * n > end:
                    raise ValueError("Invalid AOT3 cloth point table")
                pts = np.ndarray((n, 3), dtype="<f4", buffer=chunk, offset=at, strides=(44, 4)).copy()
                at += 44 * n + n * (32 * bool(flags & 1) + 24 * bool(flags & 2))
                at += sum(x * y for x, y in zip(counts[:5], (4, 12, 16, 12, 8)))
                for _ in range(counts[5]):
                    size = struct.unpack_from("<H", chunk, at + 6)[0]
                    if size < 8:
                        raise ValueError("Invalid AOT3 cloth extension")
                    at += size
                if cape_clearance and ident == 0x36:
                    _enlarge_cape_arm_colliders(chunk, at, counts[6])
                at += 72 * counts[6]
                if counts[7]:
                    base_parent, base_tables = bases[ident & 0xFFFF]
                    original = base_tables[min(i, len(base_tables) - 1)]
                    resolved = np.full_like(pts, np.nan)
                    for _ in range(counts[7]):
                        source_id, _, span, first, dest, _, _, _ = struct.unpack_from("<8I", chunk, at)
                        if source_id != ident & 0xFFFF or base_parent != parent:
                            raise ValueError("Unknown AOT3 cloth subset source")
                        resolved[dest:dest+span] = original[first:first+span]
                        at += 32
                    pts = resolved
                at += 4 * n * bool(flags & 4)
                for _ in range(counts[8]):
                    at += 16 + 4 * u32(chunk, at)
                at += extra
                if at > end or not np.isfinite(pts).all():
                    raise ValueError("Unresolved AOT3 cloth control point")
                tables.append(pts)
            if ident <= 0xFFFF:
                bases[ident] = (parent, tables)
            result.append((parent, tables))
        if at != end:
            raise ValueError("AOT3 cloth section size mismatch")
    if at != len(chunk) or len(result) != 6:
        raise ValueError("Unexpected M0570 cloth driver count")
    return result


def _enlarge_cape_arm_colliders(chunk, offset, count):
    # Match the larger arm collision dimensions used by AOT3's M2621 cape.
    # Keep each existing collider's center, bone pair, and other dimensions.
    if count != 12:
        raise ValueError("Unexpected M0570 cape collider count")
    for index, bones, original, larger in (
        (1, (19, 21), (4.5, 5.5, 5.0), (6.5, 6.0, 7.0)),
        (2, (21, 23), (5.0, 5.0, 5.0), (6.0, 5.0, 5.0)),
        (4, (20, 22), (4.5, 5.5, 5.0), (6.5, 6.0, 7.0)),
    ):
        start = offset + 72 * index
        if struct.unpack_from("<2I3f", chunk, start) != (*bones, *original):
            raise ValueError("Unexpected M0570 cape arm collider")
        struct.pack_into("<3f", chunk, start + 8, *larger)


def rig_frame(skeleton, rig, ident):
    # G1MS animation IDs can differ from the row number used by G1MG.
    row = struct.unpack_from("<H", skeleton, 28 + ident * 2)[0]
    return rig[row]


def section_rows(lod):
    at = 36
    for _ in range(sum(struct.unpack_from("<2I", lod.payload, 12))):
        mode, _, reference, count = struct.unpack_from("<HHII", lod.payload, at + 16)
        end = at + 28 + 4 * count
        draws = struct.unpack_from(f"<{count}I", lod.payload, at + 28)
        yield at, end, mode, reference, draws
        at = end
    if at != len(lod.payload):
        raise ValueError("AOT3 cloth draw groups do not match the LOD section")


def native_draw_points(sections, draw):
    layout = attributes_at(sections[0x10005].payload, draw[1])
    data = sections[0x10004].payload
    buffer = u32(layout, 4)
    at = 0
    for _ in range(buffer):
        _, stride, count, _ = struct.unpack_from("<4I", data, at)
        at += 16 + stride * count
    _, stride, count, _ = struct.unpack_from("<4I", data, at)
    if draw[10] + draw[11] > count:
        raise ValueError("AOT3 cloth draw exceeds its vertex buffer")
    at += 16 + stride * draw[10]
    return layout, data, at, stride


def replace_native_indices(section, draw, faces):
    data = bytearray(section.payload)
    at = 0
    for _ in range(draw[7]):
        count, width, _ = struct.unpack_from("<3I", data, at)
        at += 12 + ((count * (width // 8) + 3) & ~3)
    count, width, _ = struct.unpack_from("<3I", data, at)
    if draw[12] + draw[13] > count or faces.size > draw[13]:
        raise ValueError("Converted cloth exceeds its original index range")
    typename = {16: "<u2", 32: "<u4"}[width]
    step = width // 8
    at += 12 + draw[12] * step
    values = np.ndarray((draw[13],), dtype=typename, buffer=data, offset=at)
    values[:] = draw[10]
    values[:faces.size] = faces.reshape(-1) + draw[10]
    section.payload = bytes(data)


def _triangle_binding(position, points, *, triangles=None):
    """Fit each vertex to a local patch of the simulator, with a normal offset."""
    nearest_count = min(10, len(points))
    if triangles is None:
        triplets = np.asarray(tuple(combinations(range(nearest_count), 3)))
    else:
        centers = points[triangles].mean(axis=1)
    indices, weights, axes, offsets = [], [], [], []
    for start in range(0, len(position), 128):
        vertices = position[start:start + 128]
        distance = np.linalg.norm(vertices[:, None, :] - points, axis=2)
        if triangles is None:
            nearest = np.argsort(distance, axis=1, kind="stable")[:, :nearest_count]
            samples = nearest[:, triplets]
        else:
            distance_to_center = np.linalg.norm(vertices[:, None, :] - centers, axis=2)
            nearest = np.argsort(distance_to_center, axis=1, kind="stable")[:, :32]
            samples = triangles[nearest]
        a, b, c = points[samples].transpose(2, 0, 1, 3)
        edge1 = b - a
        edge2 = c - a
        delta = vertices[:, None] - a
        e1e1 = (edge1 * edge1).sum(-1)
        e2e2 = (edge2 * edge2).sum(-1)
        e1e2 = (edge1 * edge2).sum(-1)
        d1 = (delta * edge1).sum(-1)
        d2 = (delta * edge2).sum(-1)
        area2 = e1e1 * e2e2 - e1e2 * e1e2
        denom = np.maximum(area2, 1e-12)
        wb = (d1 * e2e2 - d2 * e1e2) / denom
        wc = (d2 * e1e1 - d1 * e1e2) / denom
        barycentric = np.stack((1 - wb - wc, wb, wc), axis=-1)
        normal = np.cross(edge2, edge1)
        norm = np.linalg.norm(normal, axis=-1)
        depth = (normal * delta).sum(-1) / np.maximum(norm, 1e-12)
        penalty = np.linalg.norm(barycentric.clip(max=0), axis=-1)
        anchor_distance = np.take_along_axis(distance[:, None, :], samples, axis=2).mean(2)
        if triangles is None:
            priority = anchor_distance + 4.0 * np.abs(depth) + 40.0 * penalty
        else:
            # The stock grid is much narrower across than down. Favor a close
            # connected patch even if an unrelated plane fits the point exactly.
            priority = 2.0 * anchor_distance + np.abs(depth) + 18.0 * penalty
        priority[(area2 < 0.25) | (norm < 0.20 * np.sqrt(e1e1 * e2e2))] = np.inf
        choice = np.argmin(priority, axis=1)
        take = np.arange(len(choice)), choice
        if not np.isfinite(priority[take]).all():
            raise ValueError("No usable AOT3 cloth control triangle")
        indices.append(samples[take])
        weights.append(barycentric[take])
        axes.append(np.stack((edge1[take], edge2[take]), axis=1))
        offsets.append(depth[take])
    return tuple(np.concatenate(values) for values in (indices, weights, axes, offsets))


def _cape_triangles(pool):
    # Follow the simulated cape's connected grid. Wider cells stay well
    # conditioned where several columns meet near the front opening.
    point_rows, point_columns = 13, 55
    index = np.full(point_rows * point_columns, -1, dtype=np.int32)
    index[pool] = np.arange(len(pool))
    index = index.reshape(point_rows, point_columns)
    triangles = []
    for step in (1, 2, 3):
        a, b = index[:-1, :-step].ravel(), index[:-1, step:].ravel()
        c, d = index[1:, :-step].ravel(), index[1:, step:].ravel()
        triangles.append(np.column_stack((a, b, c)))
        triangles.append(np.column_stack((d, c, b)))
    combined = np.concatenate(triangles)
    return combined[(combined >= 0).all(axis=1)]


def cape_bands(position, indices, free):
    # The two cape render groups read subsets of a common simulated grid.
    # Use the intersection around the boundary so split triangles keep
    # identical coefficients even when the subsets use different numbering.
    cut, overlap = 114.0, 7.0
    triangle = position[indices, 1]
    lower = triangle.mean(axis=1) < cut
    if (triangle[lower] > cut + overlap).any() or (triangle[~lower] < cut - overlap).any():
        raise ValueError("Cape has triangles too long to bind both simulation subsets")
    zone = np.select((position[:, 1] > cut + overlap, position[:, 1] < cut - overlap),
                     (0, 1), default=2)
    all_points = np.arange(715)
    upper = np.r_[all_points[:508], all_points[534:538]]
    bottom = all_points[284:]
    shared = np.intersect1d(upper, bottom)
    for band, face_mask, lookup in zip((0, 1), (~lower, lower), (upper, bottom)):
        faces = indices[face_mask]
        if len(faces):
            # The second stock draw has no skinned seams. Any overlap vertices
            # must use a common point patch even when rendered in the first.
            active = free | (zone != 0)
            yield band, faces, active, zone, (upper, bottom, shared), lookup


def _blend_cape_shoulders(local, points, axes, normal, barycentric, depth):
    # The top two stock rows are fixed. Let nearby cloth points borrow a
    # small part of their movement, with no change at the lower cape seam.
    anchor_count = 110
    distance = np.linalg.norm(local[:, None, :] - points[:anchor_count], axis=2)
    anchor = distance.argmin(axis=1)
    t = np.clip(local[:, 0] / 12, 0, 1)
    fixed_weight = 0.18 * t * t * (3 - 2 * t)
    # Resolve the anchor's offset in the original patch basis to retain the
    # imported rest position. The derivative rows stay on the local patch.
    correction = (local - points[anchor]) * fixed_weight[:, None]
    along_b, along_c, along_normal = np.linalg.solve(
        np.stack((axes[:, 0], axes[:, 1], normal), axis=2),
        correction[:, :, None],
    )[:, :, 0].T
    barycentric *= 1 - fixed_weight[:, None]
    barycentric += np.column_stack((-along_b - along_c, along_b, along_c))
    depth = depth * (1 - fixed_weight) + along_normal
    return anchor, fixed_weight, depth


def pack_cloth_draw(layout, position, normal, uv, tangent, joints, weights, *,
                    frame, active, points, zones, candidates, point_ids, color):
    """Build M0570's 14-field cloth stream including parent-local skin seams."""
    entries = tuple(struct.iter_unpack("<HH4B", layout[12:]))
    dt = {2: ("<f4", 3), 3: ("<f4", 4), 5: ("u1", 4), 7: ("<u2", 4), 10: ("<f2", 2), 13: ("u1", 4)}
    stride = max(o + np.dtype(dt[f][0]).itemsize * dt[f][1] for _, o, f, _, _, _ in entries)
    count = len(position)
    result = bytearray(stride * count)
    local = np.linalg.solve(frame[:3, :3], (position - frame[:3, 3]).T).T
    nor = normal @ frame[:3, :3]
    tan = np.linalg.solve(frame[:3, :3], tangent[:, :3].T).T
    u = np.column_stack((local, np.ones(count)))
    v = weights.copy()
    du = np.zeros((count, 4))
    dv = np.zeros((count, 4))
    digit = np.zeros((4, count, 4), dtype=np.int64)
    digit[0] = joints
    nw = np.zeros(count)
    points = points.astype(np.float64)
    numbering = np.full(len(points), -1, dtype=np.int32)
    numbering[point_ids] = np.arange(len(point_ids))
    for region in np.unique(zones[active]):
        use = np.flatnonzero(active & (zones == region))
        pool = candidates[region]
        triangles = _cape_triangles(pool) if len(points) == 715 else None
        tri, barycentric, edges, depth = _triangle_binding(local[use], points[pool], triangles=triangles)
        abc = numbering[pool[tri]]
        if (abc < 0).any():
            raise ValueError("Cape draw exceeds its native cloth subset")
        a, b, c = abc.T
        digit[0, use] = np.column_stack((a, b, c, a))
        digit[1, use] = c[:, None]
        digit[2, use] = a[:, None]
        digit[3, use] = b[:, None]
        # PSIZE is the shader's seam test. Rotate the two derivative rows
        # whenever the constant row would otherwise be all zero.
        use_zero = c == 0
        digit[1, use[use_zero]] = b[use_zero, None]
        digit[3, use[use_zero]] = c[use_zero, None]
        e1, e2 = edges.transpose(1, 0, 2)
        scale1 = np.linalg.norm(e1, axis=1)
        # Normalize the cross product through the derivative scale. Native
        # shader permutations use either the raw or the normalized cross for
        # depth, and use the raw cross for transforming the normal and tangent.
        cross = np.cross(e2, e1 / scale1[:, None])
        scale2 = np.linalg.norm(cross, axis=1)
        cross /= scale2[:, None]
        frame_local = np.stack((e1 / scale1[:, None], e2 / scale2[:, None], cross), axis=2)
        nor[use] = np.linalg.solve(frame_local, nor[use, :, None])[:, :, 0]
        tan[use] = np.linalg.solve(frame_local, tan[use, :, None])[:, :, 0]
        foot = np.zeros(len(use))
        rest_anchor = np.zeros_like(cross)
        if len(points) == 715 and region == 0:
            anchor, foot, depth = _blend_cape_shoulders(local[use], points, edges, cross, barycentric, depth)
            digit[0, use, 3] = numbering[anchor]
            rest_anchor = points[anchor] * foot[:, None]
        u[use] = np.column_stack((barycentric, foot))
        v[use] = (1, 0, 0, 0)
        du[use, 0] = -1.0 / scale1
        du[use, 1] = 1.0 / scale1
        dv[use, 1] = 1.0 / scale2
        dv[use, 2] = -1.0 / scale2
        dv[use[use_zero], 1] = 0
        dv[use[use_zero], 3] = 1.0 / scale2[use_zero]
        nw[use] = depth
        # The encoded surface must reproduce the requested position when
        # evaluated with the stock control points.
        rest = (points[pool[tri]] * barycentric[:, :, None]).sum(1) + rest_anchor + depth[:, None] * cross
        if not np.allclose(rest, local[use], atol=1e-4):
            raise ValueError("AOT3 cloth patch failed bind-position reconstruction")
    fields = {
        (0, 0): u, (1, 0): v,
        (2, 0): digit[0], (4, 0): digit[1], (11, 0): digit[2], (5, 5): digit[3],
        (3, 0): np.column_stack((nor, nw)), (6, 0): np.column_stack((tan, tangent[:, 3])),
        (7, 0): du, (10, 1): dv, (5, 0): uv,
        (10, 0): np.broadcast_to(color, (count, 4)),
    }
    for stream, offset, fmt, flags, semantic, layer in entries:
        dtype, width = dt[fmt]
        if stream or flags:
            raise ValueError("Unknown AOT3 cloth layout selector")
        values = fields.get((semantic, layer))
        if values is None and (semantic, layer) in {(1, 1), (2, 1)}:
            continue
        if values is None or values.shape != (count, width):
            raise ValueError(f"Unknown AOT3 cloth field {(semantic, layer, fmt)}")
        if np.dtype(dtype).kind == "u" and values.max() > np.iinfo(dtype).max:
            raise ValueError("Cloth patch indices exceed the native stream")
        dest = np.ndarray(values.shape, dtype=dtype, buffer=result, offset=offset,
                          strides=(stride, np.dtype(dtype).itemsize))
        dest[:] = values
    return struct.pack("<4I", 0, stride, count, 0) + result
