"""Recover AOT2 G1M cloth surfaces at rest in the parent joint's bind space.

The vertex math follows the cloth VS in LINKDATA_PLATFORM_DX11[40], DXBC 2.
The rest control points come from the selected model's own NUNO or NUNV.
"""

from struct import unpack_from

import numpy as np


def _chunk(data, component, name, signature):
    start = component["chunks_in_bin"].get(name)
    base = component["start_in_bin"]
    limit = base + component["length"]
    if (start is None or not 0 <= base <= start <= limit - 16 or limit > len(data)
            or data[start:start + 8] != signature):
        raise ValueError(f"Invalid AOT2 {name} for cloth")
    end = start + unpack_from("<I", data, start + 8)[0]
    if not start + 16 <= end <= limit:
        raise ValueError(f"Truncated AOT2 {name} for cloth")
    return start, end


def _driver(data, start, end, component, mesh):
    """Resolve a cloth draw through the model's G1MG 0x10009 group list."""
    if end - start < 48:
        raise ValueError("Truncated cloth geometry")
    draws = component["meshes"]
    index = draws.index(mesh)
    pos = start + 48
    for _ in range(unpack_from("<I", data, start + 44)[0]):
        if pos + 12 > end:
            raise ValueError("Truncated cloth geometry section")
        kind, size, count = unpack_from("<3I", data, pos)
        if size < 12 or pos + size > end:
            raise ValueError("Invalid cloth geometry section")
        if kind == 0x10009:
            break
        pos += size
    else:
        raise ValueError("Missing cloth draw groups")
    if count != 1 or size < 48 or unpack_from("<I", data, pos + 12)[0] != 0:
        raise ValueError("Unsupported cloth LOD layout")
    stop = pos + size
    groups = sum(unpack_from("<2I", data, pos + 24))
    pos += 48
    driver = None
    for _ in range(groups):
        if pos + 28 > stop:
            raise ValueError("Truncated cloth draw group")
        mode, _, ref, n = unpack_from("<HHII", data, pos + 16)
        pos += 28
        if n > len(draws) or pos + 4 * n > stop:
            raise ValueError("Invalid cloth draw group")
        for draw in unpack_from(f"<{n}I", data, pos):
            if draw >= len(draws):
                raise ValueError("Unknown draw in cloth group")
            if draw == index:
                if driver is not None or mode != 1 or ref not in (0, 10000):
                    raise ValueError("Unsupported AOT2 cloth binding")
                driver = ref
        pos += 4 * n
    if driver is None or pos != stop:
        raise ValueError("Missing or incomplete AOT2 cloth binding")
    return driver


def _control_points(data, component, ref):
    if ref == 0:
        name, signature, kind = "NUNO", b"ONUN6200", 0x30001
    else:
        name, signature, kind = "NUNV", b"VNUN1100", 0x50001
    start, end = _chunk(data, component, name, signature)
    if end - start < 0x90:
        raise ValueError(f"Truncated {name} control points")
    section, length, entries, parent, count = unpack_from("<5I", data, start + 16)
    if (section != kind or entries != 1 or not parent & 0x80000000 or not 1 <= count <= 256
            or not 0x90 + count * 16 <= 16 + length <= end - start):
        raise ValueError(f"Unsupported {name} control point layout")
    points = np.frombuffer(data, "<f4", count * 4, start + 0x90).reshape(count, 4)
    if not np.isfinite(points).all() or not (points[:, 3] == 1).all():
        raise ValueError("Invalid AOT2 cloth control points")
    return points[:, :3].astype(np.float64), parent


def cloth_geometry(data, component, mesh):
    """Return (position, normal, UV, tangent4, parent, seam) or None for regular draws.

    The boolean seam mask marks ordinary weighted vertices within a cloth
    stream. Use their original BLENDINDICES / 3 and all four BLENDWEIGHT
    values. The remaining vertices use the first palette entry at weight 1.
    All returned vectors share the source parent space, including the seam.
    """
    attrs = mesh["attributes"]
    if attrs[0][1] != 3:
        return None
    start, end = _chunk(data, component, "G1MG", b"GM1G4400")
    ref = _driver(data, start, end, component, mesh)
    control, parent = _control_points(data, component, ref)
    palette = mesh["palette_raw"]
    if (not palette or palette[0][2] != parent
            or any(base != parent or not bone & 0x80000000 for _, base, bone in palette)):
        raise ValueError("Unexpected cloth palette basis")
    offset, count, stride = (mesh[k] for k in ("vertex_start_in_bin", "vertex_count", "vertex_stride"))
    if count < 1 or stride < 1 or not start <= offset < offset + count * stride <= end:
        raise ValueError("Invalid AOT2 cloth vertex range")

    def attribute(usage, kind):
        at, storage = attrs.get(usage, (-1, -1))
        dtype = np.dtype("u1" if kind == 5 else "<f4")
        size = 2 if kind == 1 else 4
        if storage != kind or not 0 <= at <= stride - size * dtype.itemsize:
            raise ValueError(f"Unsupported AOT2 cloth vertex attribute {usage}")
        values = np.ndarray((count, size), dtype=dtype, buffer=data, offset=offset + at,
                            strides=(stride, dtype.itemsize))
        if not np.isfinite(values).all():
            raise ValueError("Invalid cloth vertex data")
        return values if kind == 5 else values.astype(np.float64)

    # The VS tests dot(PSIZE, PSIZE) > 0. On that path the four index
    # vectors address control points and the float4s form a tensor product.
    indices = np.stack([attribute(k, 5) for k in (2, 4, 11, 1285)], axis=1)
    cloth = indices[:, 1].any(axis=1)
    seam = ~cloth
    joints = indices[seam, 0]
    if ((indices[cloth] >= len(control)).any() or (joints % 3).any()
            or (joints // 3 >= len(palette)).any()):
        raise ValueError("Invalid cloth control point or bone index")
    u, v, du, dv = (attribute(k, 3) for k in (0, 1, 7, 266))
    normal, tangent, uv = attribute(3, 3), attribute(6, 3), attribute(5, 1)
    pos = u[:, :3].copy()
    grid = control[indices[cloth]]

    def surface(a, b):
        return np.einsum("nijk,nj,ni->nk", grid, a[cloth], b[cloth])

    along_u, along_v = surface(du, v), surface(u, dv)
    # Keep the cross product unnormalized for the position displacement.
    cross = np.cross(along_v, along_u)
    pos[cloth] = surface(u, v) + normal[cloth, 3:4] * cross
    basis = np.stack((along_u, along_v, cross), axis=1)
    for vec in (normal, tangent):
        vec[cloth, :3] = np.einsum("nij,ni->nj", basis, vec[cloth, :3])
        length = np.linalg.norm(vec[:, :3], axis=1, keepdims=True)
        if (length < 1e-10).any() or not np.isfinite(length).all():
            raise ValueError("Invalid cloth direction")
        vec[:, :3] /= length
    return pos, normal[:, :3], uv, tangent, parent & 0x7FFFFFFF, seam
