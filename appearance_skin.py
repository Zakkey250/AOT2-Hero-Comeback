"""Read AOT2 blend weights and retarget them to the linked AOT3 soldier."""

from math import cos, radians, sin
from struct import unpack_from

import numpy as np


# Body joints with corresponding roles in the two avatar rigs.
PRIMARY_JOINTS = {0: 0, 1: 1, 2: 2, 3: 3, 4: 5, 5: 6, 6: 8,
                  **{i: i + 2 for i in range(7, 23)}}
# The three phalanges of each finger are stored as alternating left/right
# pairs. AOT3 has additional metacarpals on the index, middle and ring fingers.
FINGER_JOINTS = {
    source + offset: target + offset
    for source, target in ((28, 32), (34, 40), (40, 48), (46, 54), (52, 60))
    for offset in range(6)
}
WRIST_JOINTS = (21, 22)
EXTERNAL = 0x80000000


def local_matrix(joint):
    q = np.asarray(joint["quaternion_xyzw"], dtype=np.float64)
    length = np.linalg.norm(q)
    if length < 1e-10 or not np.isfinite(length):
        raise ValueError("Invalid bind rotation")
    x, y, z, w = q / length
    rotation = np.asarray(((1 - 2 * (y*y + z*z), 2 * (x*y - z*w), 2 * (x*z + y*w)),
                           (2 * (x*y + z*w), 1 - 2 * (x*x + z*z), 2 * (y*z - x*w)),
                           (2 * (x*z - y*w), 2 * (y*z + x*w), 1 - 2 * (x*x + y*y))))
    out = np.eye(4)
    out[:3, :3] = rotation * joint["scale"]
    out[:3, 3] = joint["translation"]
    return out


def target_joints(chunk):
    if chunk[:8] != b"SM1G2300":
        raise ValueError("Unrecognized AOT3 skeleton")
    start = unpack_from("<I", chunk, 12)[0]
    count = unpack_from("<H", chunk, 20)[0]
    if start + 48 * count > len(chunk):
        raise ValueError("Truncated AOT3 skeleton")
    result = {}
    for i in range(count):
        row = unpack_from("<3fi8f", chunk, start + 48 * i)
        result[i] = dict(parent=row[3], scale=row[:3], quaternion_xyzw=row[4:8], translation=row[8:11])
    return result


def world_poses(joints, outer=None, adjustments=None):
    result = {}
    visiting = set()

    def resolve(i):
        if i in result:
            return result[i]
        if i in visiting:
            raise ValueError("Cyclic bind hierarchy")
        visiting.add(i)
        j = joints[i]
        bind = local_matrix(j)
        if adjustments and i in adjustments:
            edit = adjustments[i]
            angle = radians(edit.get("rotation_z", 0.0))
            twist = np.asarray(((cos(angle), -sin(angle), 0.), (sin(angle), cos(angle), 0.), (0., 0., 1.)))
            if angle:
                base_scale = np.asarray(j["scale"])
                if np.any(abs(base_scale) < 1e-10):
                    raise ValueError("Cannot rotate a singular source joint")
                bind[:3, :3] = ((bind[:3, :3] / base_scale) @ twist) * base_scale
            bind[:3, :3] *= edit.get("scale", 1.0)
            bind[:3, 3] *= edit.get("translation_scale", 1.0)
            bind[:3, 3] += edit.get("translation", 0.0)
        parent = j["parent"]
        if parent != -1:
            parent &= 0xFFFFFFFF
            if parent & EXTERNAL:
                if outer is None or (parent & ~EXTERNAL) not in outer:
                    raise ValueError("Unresolved external bind parent")
                bind = outer[parent & ~EXTERNAL] @ bind
            else:
                bind = resolve(parent) @ bind
        result[i] = bind
        visiting.remove(i)
        return bind

    for i in joints:
        resolve(i)
    return result


def avatar_adjustments(sliders, gender):
    """Apply the verified appearance adjustments of AOT2 C8FF10."""
    def field(offset, neutral=0.0):
        value = sliders.get(f"{offset:#04x}", neutral)
        if not np.isfinite(value) or (neutral == 1.0 and value <= 0.0):
            raise ValueError(f"Invalid AOT2 appearance slider at {offset:#x}")
        return value

    def ratio(offset):
        return field(offset, 1.0)

    one = (1.0, 1.0, 1.0)
    head = ratio(0x98)
    tilt = field(0x38)
    eyeball = (ratio(0x28), ratio(0x2C), 1.0)
    iris = (ratio(0x48) * ratio(0x4C), ratio(0x48) * ratio(0x50), 1.0)
    lips = (ratio(0x78), ratio(0x7C), 1.0)
    data = {
        6: ((head,) * 3, (0., 0., 0.)),
        191: ((1., ratio(0x18), 1.), (0., -(field(0x1C) + field(0x34)), 0.)),
        200: (eyeball, (0., -field(0x34), field(0x30))),
        201: (eyeball, (0., -field(0x34), -field(0x30))),
        206: (iris, (field(0x54), field(0x58), 0.)),
        210: (iris, (-field(0x54), field(0x58), 0.)),
        220: ((ratio(0x68), 1., 1.), (0., -field(0x6C), 0.)),
        225: (lips, (0., -field(0x80), 0.)),
        235: (lips, (0., field(0x80) - field(0x8C), 0.)),
    }
    data.update({joint: (one, (0., field(0x88), 0.)) for joint in (227, 230, 236, 237)})
    data[234] = (one, (0., -field(0x8C), 0.))
    moves = {joint: dict(scale=np.asarray(scale), translation=np.asarray(translation))
             for joint, (scale, translation) in data.items()}

    def scale(joints, vector):
        for joint in joints:
            edit = moves.setdefault(joint, {})
            edit["scale"] = edit.get("scale", np.ones(3)) * vector

    for joint, angle in ((200, tilt), (201, -tilt), (206, -tilt), (210, tilt)):
        moves[joint]["rotation_z"] = angle
    width = ratio(0x9C)
    scale((15, 16), (1., 1., (1. + width) / 2))
    if width > 1.0:
        y = 1. + 0.4 * (width - 1.)
        scale((4,), (1., y, width))
        scale((5, 15, 16, 110, 111, 138, 169, 180), (1., 1. / y, 1. / width))
    elif width < 1.0:
        scale((3,), (1., width, width))
        scale((4, 88), (1., 1. / width, 1. / width))
    chest = ratio(0xA0)
    scale((110, 111), (chest, 1.2 * chest, chest))
    arm = ratio(0xA8)
    scale((17, 18), (1., arm, arm))
    scale((21, 22), (1., 1. / arm, 1. / arm))
    leg = ratio(0xB0)
    scale((7, 8), (1., leg, leg))
    scale((11, 12), (1., 1. / leg, 1. / leg))
    if gender == 1:
        for joint, value in ((15, (-.0084, .0018, -1.0764)), (16, (-.0084, .0018, 1.0764)),
                             (17, (-2.1586, 0., 0.)), (18, (-2.1586, 0., 0.)),
                             (19, (-.0105, 0., 0.)), (20, (-.0105, 0., 0.)),
                             (21, (-.012, 0., 0.)), (22, (-.012, 0., 0.))):
            moves.setdefault(joint, {})["translation"] = np.asarray(value)
    height = ratio(0xAC)
    scale((2,), (height,) * 3)
    moves.setdefault(1, {})["translation_scale"] = (1., height * (4.0154 * height**2 - .9966 * height**3
                                                                    - 6.0392 * height + 4.0206), 1.)
    for joint in (88, 102, 103):
        moves.setdefault(joint, {})["translation_scale"] = (1., .4543 * height**2 - 1.4142 * height + 1.9602, 1.)
    return moves


def active_bones(mesh, raw_vertices, cloth_seam=None):
    """Return the bone-palette indices and normalized weights used by each vertex."""
    count = mesh["vertex_count"]
    weights = np.zeros((count, 4), dtype=np.float64)
    indices = np.zeros((count, 4), dtype=np.int64)
    n = mesh["weight_count"]
    stride, start = mesh["vertex_stride"], mesh["vertex_start_in_bin"]
    attributes = mesh["attributes"]
    if cloth_seam is None:
        if not 0 <= n <= 3 or (n and attributes.get(1, (0, -1))[1] != n - 1):
            raise ValueError("Unexpected source weights")
    else:
        n = 4  # On the seams the cloth shader reads four explicit weights.
        if attributes.get(1, (0, -1))[1] != 3:
            raise ValueError("Unexpected AOT2 cloth seam weights")
    if 2 in attributes:
        offset, kind = attributes[2]
        if kind != 5:
            raise ValueError("Unexpected AOT2 joint indices")
        encoded = np.ndarray((count, 4), dtype="u1", buffer=raw_vertices, offset=start + offset, strides=(stride, 1))
        slots = min(n + 1, 4)
        used = encoded[:, :slots] if cloth_seam is None else encoded[cloth_seam]
        if np.any(used % 3):
            raise ValueError("AOT2 joint index does not start on a matrix row")
        if cloth_seam is None:
            indices[:, :slots] = used // 3
        else:
            indices[cloth_seam] = used // 3
    elif n or len(mesh["palette_raw"]) != 1:
        raise ValueError("Missing AOT2 joint indices")
    if n:
        encoded = np.ndarray((count, n), dtype="<f4", buffer=raw_vertices,
                             offset=start + attributes[1][0], strides=(stride, 4))
        if cloth_seam is None:
            weights[:, :n] = encoded
        else:
            weights[:, 0] = 1.0
            weights[cloth_seam] = encoded[cloth_seam]
    if cloth_seam is None:
        weights[:, n] = 1.0 - weights[:, :n].sum(axis=1)
    if not np.isfinite(weights).all() or (weights < -0.0001).any() or (weights > 1.0001).any():
        raise ValueError("Invalid AOT2 blend weights")
    weights = weights.clip(0.0, 1.0)
    total = weights.sum(axis=1, keepdims=True)
    if (total <= 0.0).any():
        raise ValueError("AOT2 vertex has no active skin weights")
    weights /= total
    indices[weights == 0.0] = 0
    if indices.max() >= len(mesh["palette_raw"]):
        raise ValueError("AOT2 palette index is outside the draw palette")
    return indices, weights


def vector_stream(data, mesh, semantic, width, fill=None):
    if semantic not in mesh["attributes"]:
        if fill is None:
            raise ValueError(f"Missing AOT2 vertex attribute {semantic}")
        return np.broadcast_to(fill, (mesh["vertex_count"], width)).copy()
    offset, kind = mesh["attributes"][semantic]
    color = semantic == 10
    if kind != (13 if color else width - 1):
        raise ValueError(f"Unrecognized AOT2 vertex attribute {semantic} type {kind}")
    dtype, step = ("u1", 1) if color else ("<f4", 4)
    rows = np.ndarray((mesh["vertex_count"], width), dtype=dtype, buffer=data,
                      offset=mesh["vertex_start_in_bin"] + offset, strides=(mesh["vertex_stride"], step))
    if not np.isfinite(rows).all():
        raise ValueError(f"Non-finite AOT2 vertex attribute {semantic}")
    return rows.copy()


def _ancestor(joint, skeleton, component, mapping):
    visited = set()
    while joint != -1:
        joint &= 0xFFFFFFFF
        if joint in visited:
            raise ValueError("Cyclic AOT2 palette hierarchy")
        visited.add(joint)
        if joint & EXTERNAL:
            number = joint & ~EXTERNAL
            if number in mapping:
                return number
            parent = skeleton[number]["parent"]
            joint = -1 if parent == -1 else EXTERNAL | (parent & 0xFFFFFFFF)
        else:
            joint = component[joint]["parent"]
    raise ValueError("No transferable ancestor for a weighted AOT2 joint")


def pack_weights(joints, weights):
    """Merge joints that share a destination and preserve unit weight in float16."""
    joints, weights = joints.copy(), weights.copy()
    for slot in range(1, weights.shape[1]):
        for earlier in range(slot):
            duplicate = (joints[:, slot] == joints[:, earlier]) & (weights[:, earlier] > 0.0)
            weights[duplicate, earlier] += weights[duplicate, slot]
            weights[duplicate, slot] = 0.0
    order = np.argsort(-weights, axis=1, kind="stable")
    weights = np.take_along_axis(weights, order, axis=1) * 2048
    joints = np.take_along_axis(joints, order, axis=1)
    units = np.floor(weights).astype(np.int16)
    remainders = np.argsort(units - weights, axis=1, kind="stable")
    missing = 2048 - units.sum(axis=1)
    if ((missing < 0) | (missing >= weights.shape[1] + 1)).any():
        raise ValueError("Animation weights do not sum to one")
    for rank in range(weights.shape[1]):
        rows = np.flatnonzero(missing > rank)
        units[rows, remainders[rows, rank]] += 1
    joints[units == 0] = 0
    return joints, units / 2048


def retarget_mesh(data, mesh, component, skeleton, source_poses, custom_poses, target_poses, mapping, cloth=None):
    """Build bind vertices in the destination rig and retain joint/weight pairs."""
    if cloth is None:
        position = vector_stream(data, mesh, 0, 3)
        normal = vector_stream(data, mesh, 3, 3)
        texcoord = vector_stream(data, mesh, 5, 2)
        tangent = vector_stream(data, mesh, 6, 4, (1., 0., 0., 1.))
        seam = None
    else:
        position, normal, texcoord, tangent, parent, seam = cloth
        frame = EXTERNAL | parent
        palette = mesh["palette_raw"]
        if not palette or palette[0][1:] != (frame, frame) or any(row[1] != frame for row in palette):
            raise ValueError("AOT2 cloth palette does not match the reconstructed coordinate frame")
    skin, weights = active_bones(mesh, data, seam)
    points = np.zeros_like(position, dtype=np.float64)
    normals = np.zeros_like(points)
    tangents = np.zeros_like(points)
    target_skin = np.zeros_like(skin)
    fallback = set()
    local_stock = local_custom = None
    for source_index in np.unique(skin[weights > 0]):
        matrix, frame, reference = mesh["palette_raw"][source_index]
        ancestor = _ancestor(reference, skeleton, component["joints"], mapping)
        destination = mapping[ancestor]
        finger = FINGER_JOINTS.get(reference & ~EXTERNAL) if reference & EXTERNAL else None
        if finger is None and reference != (EXTERNAL | ancestor):
            fallback.add(reference & ~EXTERNAL)
        # The inverse bind is relative to the palette's reference frame. The
        # knee-strap draws use their own lower-leg frame even for external joints.
        inverse_bind = np.asarray(component["matrices_g1mm"][matrix]).reshape((4, 4)).T
        if reference & EXTERNAL:
            number = reference & ~EXTERNAL
            bind = source_poses[number]
            adjusted = custom_poses[number]
        else:
            if local_stock is None:
                local_stock = world_poses(component["joints"], source_poses)
            if local_custom is None:
                local_custom = world_poses(component["joints"], custom_poses)
            bind = local_stock[reference]
            adjusted = local_custom[reference]
        if frame & EXTERNAL and not np.allclose(bind @ inverse_bind, source_poses[frame & ~EXTERNAL], atol=1e-3, rtol=1e-4):
            raise ValueError("AOT2 joint inverse bind disagrees with its coordinate frame")
        space = adjusted @ inverse_bind
        # The customized arm has already moved the source wrist. Remove that
        # motion before placing the palm and fingers at the AOT3 wrist so
        # the animated joints remain inside the imported hand.
        source_frame = custom_poses[ancestor] if ancestor in WRIST_JOINTS else source_poses[ancestor]
        warp = target_poses[destination] @ np.linalg.solve(source_frame, space)
        mask = (skin == source_index) & (weights > 0)
        rows, columns = np.nonzero(mask)
        values = weights[rows, columns, None]
        basis = warp[:3, :3]
        np.add.at(points, rows, (position[rows] @ basis.T + warp[:3, 3]) * values)
        np.add.at(normals, rows, (normal[rows] @ np.linalg.inv(basis)) * values)
        np.add.at(tangents, rows, (tangent[rows, :3] @ basis.T) * values)
        # Keep the imported hand in the wrist's bind frame so the source
        # finger lengths and thumb angle survive. The destination finger's
        # inverse bind matrix then applies only its animation delta.
        target_skin[rows, columns] = destination if finger is None else finger
    for directions in (normals, tangents):
        lengths = np.linalg.norm(directions, axis=1, keepdims=True)
        np.divide(directions, lengths, out=directions, where=lengths > 1e-10)
    target_skin, weights = pack_weights(target_skin, weights)
    return points, normals, texcoord, np.column_stack((tangents, tangent[:, 3])), target_skin, weights, fallback
