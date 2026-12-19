"""Map the AOT2 blade states to the stock M8000 sword and grip palettes."""

import numpy as np

if __package__:
    from .appearance_skin import EXTERNAL, active_bones, pack_weights, vector_stream
else:
    from appearance_skin import EXTERNAL, active_bones, pack_weights, vector_stream


def _indices(data, mesh):
    dtype = "<u2" if mesh["index_bits"] == 16 else "<u4"
    idx = np.frombuffer(data, dtype=dtype, offset=mesh["index_start_in_bin"],
                        count=mesh["index_count"]).astype(np.int64)
    idx -= mesh["subtract_from_indices"]
    if idx.size % 3 or idx.min() < 0 or idx.max() >= mesh["vertex_count"]:
        raise ValueError("Invalid blade triangle span")
    return idx


def _tangents(data, mesh):
    offset, kind = mesh["attributes"][6]
    if kind != 3:
        raise ValueError("Unsupported blade tangent format")
    rows = np.ndarray((mesh["vertex_count"], 4), dtype="<f4", buffer=data,
                      offset=mesh["vertex_start_in_bin"] + offset,
                      strides=(mesh["vertex_stride"], 4))
    # Some +X grips include UV-degenerate triangles with NaN tangents.
    # Recover the direction from an identical seam vertex or, for model
    # 322, the adjacent corner with the same UV and matching normal.
    valid = np.isfinite(rows).all(axis=1)
    if valid.all():
        return rows.copy()
    rows = rows.copy()
    if not valid.all():
        match = np.column_stack([vector_stream(data, mesh, key, width)
                                 for key, width in ((0, 3), (3, 3), (5, 2))])
        for index in np.flatnonzero(~valid):
            copies = np.flatnonzero(valid & (match == match[index]).all(axis=1))
            if not len(copies):
                triangles = _indices(data, mesh).reshape(-1, 3)
                neighbors = np.unique(triangles[(triangles == index).any(axis=1)])
                close = np.isclose(match[:, 3:6], match[index, 3:6], atol=1e-5).all(axis=1)
                same_uv = (match[:, 6:] == match[index, 6:]).all(axis=1)
                copies = neighbors[(valid & close & same_uv)[neighbors]]
            if not len(copies) or not np.isfinite(rows[index, 3]):
                raise ValueError("Unrecoverable AOT2 blade tangent")
            rows[index, :3] = rows[copies[0], :3]
    return rows


def _fragment(indices, references, weights, root):
    # The two broken tips share one draw. Some AOT2 blades use the last
    # joint only, others blend the last two on each side. Never split by X.
    belongs = (references == root + 2) | (references == root + 3)
    selected = np.any(belongs & (weights > 0), axis=1)
    if np.any(selected[:, None] & ~belongs & (weights > 0)):
        raise ValueError("An AOT2 blade fragment is weighted across both hands")
    triangles = indices.reshape(-1, 3)
    sides = selected[triangles]
    if np.any(sides.any(axis=1) != sides.all(axis=1)):
        raise ValueError("An AOT2 blade triangle crosses both hands")
    vertices, compact = np.unique(triangles[sides[:, 0]].ravel(), return_inverse=True)
    return vertices, compact.ravel()


def _transfer(data, mesh, root, destination, palette, warp, fragment):
    indices = _indices(data, mesh)
    skin, weights = active_bones(mesh, data)
    rows = mesh["palette_raw"]
    # Decorations on some blades are local chains in the blade's reference
    # frame. The target has no corresponding joints, so keep their bind shape.
    refs = np.array([(joint if joint & EXTERNAL else frame) & ~EXTERNAL
                     for _, frame, joint in rows])[skin]
    if fragment:
        selected, indices = _fragment(indices, refs, weights, root)
        if not len(indices):
            return None
        refs, weights = refs[selected], weights[selected]
    else:
        selected = slice(None)
    joints = np.zeros_like(refs)
    for reference in np.unique(refs[weights > 0]):
        if reference == (23 if root == 84 else 24):
            # The grip's cord attachment shares its rigid placement.
            target = destination
        elif root <= reference <= root + 3:
            target = destination + int(reference) - root
        else:
            raise ValueError(f"Unexpected AOT2 blade joint {reference}")
        # The stock short blade has a single rigid palette entry.
        if target == destination + 2 and set(palette) == {destination + 1}:
            target = destination + 1
        if target not in palette:
            raise ValueError(f"Missing AOT3 blade joint {target}")
        joints[refs == reference] = palette[target]
    joints, weights = pack_weights(joints, weights)
    basis = warp[:3, :3]
    position = vector_stream(data, mesh, 0, 3)[selected] @ basis.T + warp[:3, 3]
    normal = vector_stream(data, mesh, 3, 3)[selected] @ np.linalg.inv(basis)
    uv = vector_stream(data, mesh, 5, 2)[selected]
    tangent = _tangents(data, mesh)[selected]
    direction = tangent[:, :3] @ basis.T
    for vectors in (normal, direction):
        length = np.linalg.norm(vectors, axis=1, keepdims=True)
        np.divide(vectors, length, out=vectors, where=length > 1e-10)
    return (position, normal, uv, np.column_stack((direction, tangent[:, 3])),
            joints * 3, weights), indices


def blade_draw(part, draw, info, files, rows, rig, source_rig):
    """Return (vertex fields, flat indices, texture bindings) or None for native cords.

    The two stock M8000 models share grip frames 21 and 17. Both source
    and target blade chains continue from them at the same physical spacing.
    Use a single rigid change of basis per hand to keep the grip, blade and
    broken pieces registered while retaining the blade's original weights.
    """
    if part == "Grip" and draw in (2, 3):
        return None
    if part == "Grip" and draw in (0, 1):
        component = (3, 0)[draw]
        fragment = False
    elif part == "Sword" and 0 <= draw < 6:
        component = (5, 2, 6, 6, 4, 1)[draw]
        fragment = draw in (2, 3)
    else:
        raise ValueError(f"Unknown M8000 blade state {part} {draw}")
    if len(info["models"]) != 7:
        raise ValueError("Unexpected AOT2 blade component count")
    meshes = info["models"][component]["meshes"]
    if part == "Grip":
        meshes = meshes[:1]  # The second draw is the simulated AOT2 cord.
    root, destination = ((84, 21), (80, 17))[draw % 2]
    offsets = (0,) if part == "Grip" else ((1,), (2, 3), (1, 2, 3))[draw // 2]
    palette = {joint: i for i, (_, _, joint) in enumerate(rows)}
    if (len(rows) != len(offsets) or any(selector for _, selector, _ in rows)
            or set(palette) != {destination + offset for offset in offsets}):
        raise ValueError(f"Unexpected M8000 {part} palette for draw {draw}")
    transform = rig[destination] @ np.linalg.inv(source_rig[root])
    streams, triangles = [], []
    bindings = None
    base = 0
    for mesh in meshes:
        frames = {frame for _, frame, _ in mesh["palette_raw"]}
        if len(frames) != 1 or not next(iter(frames)) & EXTERNAL:
            raise ValueError("Unsupported AOT2 blade coordinate frame")
        warp = transform @ source_rig[frames.pop() & ~EXTERNAL]
        result = _transfer(files["model.bin"], mesh, root, destination, palette, warp, fragment)
        if result is None:
            continue
        fields, indices = result
        maps = {use: slot for slot, _, use, _, _, _ in mesh["bindings"]}
        if 1 not in maps or (bindings is not None and bindings != maps):
            raise ValueError(f"Inconsistent blade materials for {part} draw {draw}")
        bindings = maps
        streams.append(fields)
        triangles.append(indices + base)
        base += len(fields[0])
    if not streams:
        raise ValueError(f"Missing AOT2 geometry for {part} draw {draw}")
    return tuple(np.concatenate(values) for values in zip(*streams)), np.concatenate(triangles), bindings
