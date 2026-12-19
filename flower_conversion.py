"""Convert local AOT2 headwear for the AOT3 link-bonus soldier."""

from dataclasses import dataclass
import math
import struct
import zlib


FLOWER_TEXTURE_TEMPLATE = 0x0021B1BC
HAIR_TEXTURE_TEMPLATE = 0x01E5D89C
SOLDIER_MODELS = {
    0xBEDF852F: 6,
    0xF59E058B: 6,
    0x32BDC9AA: 6,
    0x6FDD8DC9: 5,
}
SOLDIER_HOODS = {0xBEDF852F: 9, 0xF59E058B: 9, 0x32BDC9AA: 8, 0x6FDD8DC9: 7}
SOLDIER_SIMULATED_HOODS = {0xBEDF852F: 8, 0xF59E058B: 8}


def u32(data, off):
    return struct.unpack_from("<I", data, off)[0]


def texture_with_flower(template: bytes, source: bytes, metadata: dict) -> bytes:
    """Copy all seven original BC1 mip levels into a matching local AOT3 envelope."""
    texture = metadata["texture"]
    if (texture["width"], texture["height"], texture["mips"], texture["type"]) != (256, 256, 7, 0x59):
        raise ValueError("Unexpected AOT2 flower texture layout")
    if template[:8] != b"GT1G6600" or struct.unpack_from("<5I", template, 8) != (len(template), 32, 1, 10, 0):
        raise ValueError("Unexpected AOT3 accessor texture container")
    entry = 32 + u32(template, 32)
    if template[entry:entry + 4] != b"\x70\x59\x88\x00" or template[entry + 7] != 0x12:
        raise ValueError("AOT3 template does not match the original mips and BC format")
    extra = entry + 8
    if u32(template, extra) != 12 or struct.unpack_from("<H", template, extra + 10)[0] != 0x103:
        raise ValueError("Unexpected AOT3 texture descriptor")
    table = extra + 12
    magic, table_size, _, _, meta1, chunks, meta2, raw, total = struct.unpack_from("<9I", template, table)
    if (magic, meta1, chunks, meta2, raw) != (0x30303030, 0, 0, 7, 1):
        raise ValueError("AOT3 template does not contain a contiguous BC payload")
    cursor = table + 36
    for dimension in (256, 128, 64, 32, 16, 8, 4):
        expected = (dimension // 4) ** 2 * 8
        if struct.unpack_from("<2I", template, cursor) != (dimension // 2, expected):
            raise ValueError("AOT3 texture mip layout differs from AOT2")
        cursor += 16
    start, count = struct.unpack_from("<2I", template, cursor)
    if cursor + 8 != table + table_size or start != cursor + 8 or count != total or start + total != len(template):
        raise ValueError("AOT3 texture payload region is inconsistent")
    src_start = texture["bc1_start"]
    image = source[src_start:src_start + total]
    if len(image) != total:
        raise ValueError("AOT2 texture payload is truncated")
    return template[:start] + image


def texture_with_hair(template: bytes, mip_data: bytes) -> bytes:
    """Build the stock 512-square BC1 albedo stream using the eight AOT2 mips."""
    if template[:8] != b"GT1G6600" or struct.unpack_from("<5I", template, 8) != (len(template), 32, 1, 10, 0):
        raise ValueError("Unexpected AOT3 512-square texture container")
    start = 32 + u32(template, 32)
    if template[start:start + 4] != b"\x80\x59\x99\x00" or template[start + 7] != 0x10:
        raise ValueError("AOT3 hair template does not describe eight BC1 mips")
    if u32(template, start + 8) != 12 or template[start + 18:start + 20] != b"\x03\x01":
        raise ValueError("Unexpected AOT3 512-square albedo descriptor")
    stream = start + 20
    magic, table_size, _, window, main_mips, windows, tail_mips, tail_count, tail_size = struct.unpack_from("<9I", template, stream)
    if (magic, window, main_mips, windows, tail_mips, tail_count, tail_size) != (0x30303030, 65536, 1, 2, 7, 1, 43688):
        raise ValueError("Unexpected stock 512-square texture stream layout")
    if len(mip_data) != windows * window + tail_size:
        raise ValueError("The AOT2 hair texture has an unexpected BC payload size")
    entries = stream + 36 + 16 * (main_mips + tail_mips)
    first_payload = entries + 8 * (windows + tail_count)
    if first_payload != stream + table_size:
        raise ValueError("AOT3 albedo chunk table size mismatch")
    out = bytearray(template[:first_payload])
    for i in range(windows):
        pixels = mip_data[i * window:(i + 1) * window]
        encoded = zlib.compress(pixels)
        buf = struct.pack("<I", len(encoded)) + encoded if len(encoded) + 4 < window else pixels
        struct.pack_into("<2I", out, entries + 8 * i, len(out), len(buf))
        out.extend(buf)
    struct.pack_into("<2I", out, entries + 8 * windows, len(out), tail_size)
    out.extend(mip_data[-tail_size:])
    struct.pack_into("<I", out, 8, len(out))
    return bytes(out)


def headwear_texture_atlas(parts: tuple[tuple[bytes, dict], ...]) -> bytes:
    """Pack native BC1 mips into three quadrants without decompressing pixels."""
    streams = []
    for source, info in parts:
        if info["type"] != 0x59 or info["width"] != info["height"] or info["width"] not in (256, 512):
            raise ValueError("Expected square BC1 source textures for the atlas")
        at = info["bc1_start"]
        mips = {}
        for i in range(info["mips"]):
            side = max(1, info["width"] >> i)
            span = max(1, side // 4) ** 2 * 8
            mips[side] = source[at:at + span]
            if len(mips[side]) != span:
                raise ValueError("Truncated texture mip")
            at += span
        streams.append(mips)
    if len(streams) != 3:
        raise ValueError("The headwear atlas requires three textures")
    result = bytearray()
    for tile in (128, 64, 32, 16, 8, 4):
        blocks = tile // 4
        pitch = 8 * blocks
        flower, hat, hair = (stream[tile] for stream in streams)
        for first, second in ((flower, hat), (hair, bytes(len(hair)))):
            for i in range(blocks):
                row = slice(i * pitch, (i + 1) * pitch)
                result.extend(first[row] + second[row])
    result.extend(streams[2][4])
    return bytes(result)


@dataclass
class Section:
    kind: int
    count: int
    payload: bytes

    def pack(self):
        return struct.pack("<3I", self.kind, len(self.payload) + 12, self.count) + self.payload

    def append(self, record):
        self.count += 1
        self.payload += record


def split_model(model):
    if model[:8] != b"_M1G9300" or struct.unpack_from("<2I", model, 8) != (len(model), 24):
        raise ValueError("Unexpected AOT3 model container")
    chunks = []
    start = 24
    for _ in range(u32(model, 20)):
        length = u32(model, start + 8)
        if length < 12 or start + length > len(model):
            raise ValueError("AOT3 model chunk is out of bounds")
        chunks.append(model[start:start + length])
        start += length
    if start != len(model):
        raise ValueError("Unrecognized AOT3 model trailing data")
    return chunks


def sections_of(geometry):
    if geometry[:8] != b"GM1G5400" or u32(geometry, 8) != len(geometry):
        raise ValueError("Unexpected AOT3 geometry version")
    sections = {}
    start = 48
    for _ in range(u32(geometry, 44)):
        kind, length, count = struct.unpack_from("<3I", geometry, start)
        if length < 12 or start + length > len(geometry) or kind in sections:
            raise ValueError("Unexpected AOT3 geometry section")
        sections[kind] = Section(kind, count, geometry[start + 12:start + length])
        start += length
    if start != len(geometry):
        raise ValueError("Unrecognized geometry trailing data")
    return sections


def attributes_at(payload, index):
    start = 0
    for i in range(index + 1):
        buffers = u32(payload, start)
        fields_at = start + 4 + 4 * buffers
        fields = u32(payload, fields_at)
        end = fields_at + 4 + 8 * fields
        if i == index:
            return payload[start:end]
        start = end
    raise ValueError("Missing geometry attribute record")


def material_at(payload, index):
    start = 0
    for i in range(index + 1):
        span = 16 + 12 * u32(payload, start + 4)
        if i == index:
            return payload[start:start + span]
        start += span
    raise ValueError("Missing geometry material record")


def donor_vertices(attributes, source, metadata, shift, uv_transform):
    """Repack position, normals, UV, and tangent in the verified head layout."""
    if u32(attributes, 0) != 1:
        raise ValueError("The AOT3 head does not have one vertex stream")
    items = tuple(struct.iter_unpack("<HH4B", attributes[12:]))
    expected = ((0, 0, 2, 0, 0, 0), (0, 12, 11, 0, 1, 0))
    if items[:2] != expected:
        raise ValueError(f"Unexpected head vertex layout: {items!r}")
    model = metadata["model"]
    count = model["vertex_count"]
    if not 0 < count <= 65536 or model["vertex_stride"] <= 0:
        raise ValueError("Unexpected headwear vertex count or stride")
    if model["vertex_start_in_g1m"] < 0 or model["vertex_start_in_g1m"] + count * model["vertex_stride"] > len(source):
        raise ValueError("AOT2 headwear vertex buffer is out of bounds")
    stride = max(offset + {2: 12, 5: 4, 10: 4, 11: 8, 13: 4}[fmt] for _, offset, fmt, _, _, _ in items)
    if stride not in (48, 56):
        raise ValueError(f"Unexpected head vertex stride {stride}")
    result = bytearray(stride * count)
    for i in range(count):
        offset = model["vertex_start_in_g1m"] + i * model["vertex_stride"]
        point = struct.unpack_from("<3f", source, offset + model["position_f32x3"])
        normal = struct.unpack_from("<3f", source, offset + model["normal_f32x3"])
        uv = struct.unpack_from("<2f", source, offset + model["uv_f32x2"])
        tangent = struct.unpack_from("<4f", source, offset + model["tangent_f32x4"])
        base = i * stride
        for buffer, field, fmt, unused, semantic, layer in items:
            if buffer != 0 or unused != 0:
                raise ValueError("Unexpected AOT3 split vertex attributes")
            if (semantic, layer, fmt) == (0, 0, 2):
                struct.pack_into("<3f", result, base + field, *(value + delta for value, delta in zip(point, shift)))
            elif (semantic, layer, fmt) == (1, 0, 11):
                struct.pack_into("<4e", result, base + field, 1, 0, 0, 0)
            elif (semantic, layer, fmt) == (1, 1, 11) or (semantic, layer, fmt) == (2, 0, 5):
                pass  # All vertices bind to slot zero of the stock single-head-joint palette.
            elif (semantic, layer, fmt) == (3, 0, 11):
                struct.pack_into("<4e", result, base + field, *normal, 0)
            elif (semantic, layer, fmt) == (5, 0, 10):
                scale, u, v = uv_transform
                struct.pack_into("<2e", result, base + field, uv[0] * scale + u, uv[1] * scale + v)
            elif (semantic, layer, fmt) == (6, 0, 11):
                struct.pack_into("<4e", result, base + field, *tangent)
            elif (semantic, layer, fmt) == (10, 0, 13):
                result[base + field:base + field + 4] = source[offset + model["color_bytes"]:offset + model["color_bytes"] + 4]
            else:
                raise ValueError(f"Unsupported head attribute {(semantic, layer, fmt)}")
    return stride, result


def add_to_head_group(lod: Section, head_index, part_index):
    n_groups = sum(struct.unpack_from("<2I", lod.payload, 12))
    if lod.count != 1:
        raise ValueError("Unexpected number of head LOD blocks")
    base = 36
    found = False
    groups = []
    for _ in range(n_groups):
        cloth, _, _, count = struct.unpack_from("<HHII", lod.payload, base + 16)
        ids = struct.unpack_from(f"<{count}I", lod.payload, base + 28)
        record = lod.payload[base:base + 28 + 4 * count]
        if head_index in ids and cloth == 0:
            if found:
                raise ValueError("Multiple head LOD mesh groups")
            record = record[:24] + struct.pack("<I", count + 1) + record[28:] + struct.pack("<I", part_index)
            found = True
        groups.append(record)
        base += 28 + 4 * count
    if not found or base != len(lod.payload):
        raise ValueError("Unique rigid head mesh group was not found")
    lod.payload = lod.payload[:36] + b"".join(groups)


def soldier_with_parts(stock, pieces, head_index, texture_index):
    chunks = split_model(stock)
    groups = {chunk[:4]: i for i, chunk in enumerate(chunks)}
    geometry = chunks[groups[b"GM1G"]]
    parts = sections_of(geometry)
    if geometry != geometry[:48] + b"".join(section.pack() for section in parts.values()):
        raise ValueError("Unmodified G1MG did not round trip")
    material, shader, vertex, attributes, palette, index, submesh, lod = (parts[tag] for tag in range(0x10002, 0x1000A))
    if len(submesh.payload) != 56 * submesh.count:
        raise ValueError("Unrecognized AOT3 submesh descriptors")
    donor = list(struct.unpack_from("<14I", submesh.payload, 56 * head_index))
    if donor[8:10] != [1, 3] or donor[1] != head_index or donor[6] != 2 or donor[5] >= shader.count:
        raise ValueError("Unexpected AOT3 head submesh references")
    # Confirm the borrowed palette consists of one external joint.
    cursor = 0
    for _ in range(donor[2]):
        cursor += 4 + 12 * u32(palette.payload, cursor)
    if u32(palette.payload, cursor) != 1:
        raise ValueError("AOT3 head palette contains more than one bone")
    donor_material = bytearray(material_at(material.payload, donor[6]))
    if struct.unpack_from("<3H", donor_material, 16) != (14, 0, 1):
        raise ValueError("AOT3 head has an unexpected base-color material slot")
    struct.pack_into("<H", donor_material, 16, texture_index)
    donor_attr = attributes_at(attributes.payload, donor[1])
    converted = bytearray()
    indices = []
    vertex_count = 0
    header = bytearray(geometry[:48])
    bounds = struct.unpack_from("<6f", header, 20)
    for source, meta, shift, uv_transform in pieces:
        if len(shift) != 3 or not all(map(math.isfinite, shift)):
            raise ValueError("Invalid headwear position adjustment")
        model = meta["model"]
        count = model["vertex_count"]
        if not 0 < count <= 65536 or vertex_count + count > 65536:
            raise ValueError("AOT2 source indices exceed the vertex range")
        index_start = model["index_start_in_g1m"]
        index_count = model["index_count"]
        if not index_count or index_count % 3 or index_start < 0 or index_start + 2 * index_count > len(source):
            raise ValueError("Invalid AOT2 source index buffer")
        source_indices = source[index_start:index_start + 2 * index_count]
        local = [i for (i,) in struct.iter_unpack("<H", source_indices)]
        if max(local) >= count:
            raise ValueError("AOT2 source indices exceed the vertex range")
        stride, vertices = donor_vertices(donor_attr, source, meta, shift, uv_transform)
        indices.extend(vertex_count + i for i in local)
        converted.extend(vertices)
        vertex_count += count
        moved = (value + shift[i % 3] for i, value in enumerate(model["bounds"]))
        bounds = tuple(min(x, y) if i < 3 else max(x, y) for i, (x, y) in enumerate(zip(bounds, moved)))
    if not indices:
        raise ValueError("No headwear geometry to convert")
    packed_indices = struct.pack(f"<{len(indices)}H", *indices)
    add_to_head_group(lod, head_index, submesh.count)
    new_submesh = donor[:]
    new_submesh[1] = attributes.count
    new_submesh[6:8] = material.count, index.count
    new_submesh[10:14] = 0, vertex_count, 0, len(indices)

    # The AOT3 G1MF v0043 duplicates these G1MG counts. Validate the profile before updating them.
    summary = bytearray(chunks[groups[b"FM1G"]])
    if summary[:8] != b"FM1G3400":
        raise ValueError("Unexpected AOT3 summary chunk version")
    updates = {5: (material.count, 1),
               10: (vertex.count, 1), 11: (attributes.count, 1), 12: (attributes.count, 1),
               15: (index.count, 1), 16: (submesh.count, 1), 17: (submesh.count, 1),
               20: (submesh.count, 1)}
    for field, (old, change) in updates.items():
        at = 12 + field * 4
        if u32(summary, at) != old:
            raise ValueError(f"AOT3 summary count disagrees at field {field}")
        struct.pack_into("<I", summary, at, old + change)

    material.append(donor_material)
    attributes.append(donor_attr[:4] + struct.pack("<I", vertex.count) + donor_attr[8:])
    vertex.append(struct.pack("<4I", 0, stride, vertex_count, 0) + converted)
    index.append(struct.pack("<3I", len(indices), 16, 0) + packed_indices + bytes((-len(packed_indices)) % 4))
    submesh.append(struct.pack("<14I", *new_submesh))

    body = b"".join(section.pack() for section in parts.values())
    struct.pack_into("<I", header, 8, 48 + len(body))
    struct.pack_into("<6f", header, 20, *bounds)
    chunks[groups[b"FM1G"]] = summary
    chunks[groups[b"GM1G"]] = header + body
    result = b"".join(chunks)
    return stock[:8] + struct.pack("<I", 24 + len(result)) + stock[12:24] + result


def without_stock_headpieces(model, head, hood, *, simulated_hood=None):
    """Collapse dedicated index buffers while keeping mesh and cloth groups."""
    chunks = split_model(model)
    groups = {chunk[:4]: i for i, chunk in enumerate(chunks)}
    geometry = chunks[groups[b"GM1G"]]
    parts = sections_of(geometry)
    meshes = tuple(struct.iter_unpack("<14I", parts[0x10008].payload))
    indices = parts[0x10007]
    headpieces = {head, hood}
    if simulated_hood is not None:
        lod = parts[0x10009]
        pos = 36
        for _ in range(sum(struct.unpack_from("<2I", lod.payload, 12))):
            cloth, _, _, count = struct.unpack_from("<HHII", lod.payload, pos + 16)
            members = struct.unpack_from(f"<{count}I", lod.payload, pos + 28)
            if simulated_hood in members:
                if (cloth != 1 or lod.payload[pos:pos + 9] != b"@F1B09CC8" or
                        members != (simulated_hood,) or meshes[simulated_hood][6] != meshes[hood][6] or
                        simulated_hood in headpieces):
                    raise ValueError("Unexpected simulated hood material or geometry")
                headpieces.add(simulated_hood)
            pos += 28 + 4 * count
        if pos != len(lod.payload) or len(headpieces) != 3:
            raise ValueError("Unexpected simulated hood groups for this soldier LOD")
    target_buffers = {meshes[i][7]: meshes[i] for i in headpieces}
    if len(target_buffers) != len(headpieces) or sum(mesh[7] in target_buffers for mesh in meshes) != len(headpieces):
        raise ValueError("A stock headpiece index buffer is shared with another mesh")
    data = bytearray(indices.payload)
    pos = 0
    edited = set()
    for i in range(indices.count):
        count, width, _ = struct.unpack_from("<3I", data, pos)
        if width not in (8, 16, 32):
            raise ValueError("Unexpected soldier index buffer width")
        start = pos + 12
        size = width // 8
        end = start + count * size
        if end > len(data):
            raise ValueError("Soldier index buffer is out of bounds")
        if i in target_buffers:
            mesh = target_buffers[i]
            if mesh[9] != 3 or mesh[12:14] != (0, count) or not count or count % 3:
                raise ValueError("The stock headpiece does not use a dedicated triangle buffer")
            data[start:end] = data[start:start + size] * count
            edited.add(i)
        pos = (end + 3) & ~3
    if pos != len(data) or edited != set(target_buffers):
        raise ValueError("Expected all stock headpiece index buffers")
    indices.payload = data
    chunks[groups[b"GM1G"]] = geometry[:48] + b"".join(section.pack() for section in parts.values())
    result = b"".join(chunks)
    return model[:8] + struct.pack("<I", 24 + len(result)) + model[12:24] + result
