"""Transfer one AOT2 2D texture into a private AOT3 GT1G6600 stream.

Pass the complete files["textures.g1t"] and one info["textures"][slot] from
source_parts.read_part. Register the returned bytes via target_overlay.
The caller chooses the material binding. Matching a block format does not
guarantee matching shader semantics for a normal map or a recoloring mask.
"""

import hashlib
import struct
import zlib

if __package__:
    from .flower_conversion import FLOWER_TEXTURE_TEMPLATE, HAIR_TEXTURE_TEMPLATE
else:
    from flower_conversion import FLOWER_TEXTURE_TEMPLATE, HAIR_TEXTURE_TEMPLATE


# AOT3 build 26917873, format table at RVA 0x3ad4b20, stride 28.
# BC1, BC2, BC3, BC4, BC5, BC7. AOT2 and AOT3 use the same type IDs.
_BLOCK_BYTES = {0x59: 8, 0x5A: 16, 0x5B: 16, 0x5C: 8, 0x5D: 16, 0x5F: 16}
_BGRA8 = 0x01
_WINDOW = 65536
_TABLE = 56
_PAD = 0xBAADBAAD
_MAX_SIDE = 4096
_MAX_DECODED_BYTES = 64 * 1024 * 1024

# AOT2_JP build 4403644, C8F89C..C8FEEF fills the runtime float4 vector.
# C8EA2B..C8EA36 subsequently copies slot 0 to offset 0xB0 (slot 11).
_PALETTES = ("hair", "skin", "cape", "jacket", "color_4", "accessory", "color_6",
             "color_7", "pupil", "inner", "inner_secondary", "hair")


def palette_for_draw(info, files, model_index, draw_index):
    """Return a profile['palettes'] key or None, independent of outfit and sex."""
    model = info["models"][model_index]
    shader = model["meshes"][draw_index]["shader"]
    data = files["model.bin"]
    start = model["chunks_in_bin"]["G1MG"] + 48
    tag, size, count = struct.unpack_from("<III", data, start)
    if tag != 0x10001 or size != 16 + count * 64 or not 0 <= shader < count:
        raise ValueError("Unexpected AOT2 shader color table")
    # RVA C891D2..C8924E: draw +0x0C selects the 64-byte record.
    # Runtime +0x4C from the table includes 16 bytes before the first row.
    slot = struct.unpack_from("<H", data, start + 76 + shader * 64)[0]
    if slot == 0xFFFF or not model["meshes"][draw_index]["texture_slots"]:
        return None
    if slot >= len(_PALETTES):
        raise ValueError(f"Unsupported AOT2 shader color slot {slot}")
    return _PALETTES[slot]


def has_hsv_adjustment(info, files, model_index, draw_index):
    """Check the selected draw's G1MG parameter list, even for shared albedos."""
    model = info["models"][model_index]
    params = model["meshes"][draw_index]["parameters"]
    data = files["model.bin"]
    start = model["chunks_in_bin"]["G1MG"]
    pos = start + 48
    limit = start + struct.unpack_from("<I", data, start + 8)[0]
    for _ in range(struct.unpack_from("<I", data, start + 44)[0]):
        kind, size, count = struct.unpack_from("<3I", data, pos)
        end = pos + size
        if size < 12 or end > limit:
            raise ValueError("Invalid AOT2 G1MG section")
        if kind == 0x10003:
            if not 0 <= params < count:
                raise ValueError("Missing draw parameter list")
            pos += 12
            for index in range(params + 1):
                fields = struct.unpack_from("<I", data, pos)[0]
                pos += 4
                for _ in range(fields):
                    size, name_bytes = struct.unpack_from("<II", data, pos)
                    first = pos + 16
                    if size < 16 + name_bytes or pos + size > end:
                        raise ValueError("Invalid AOT2 material parameter")
                    if index == params and data[first:first + name_bytes].rstrip(b"\0") == b"wtHSVAdj":
                        if size != 16 + name_bytes + 16:
                            raise ValueError("Unexpected wtHSVAdj parameter width")
                        return True
                    pos += size
            return False
        pos = end
    raise ValueError("Missing AOT2 material parameters")


def _hsv_rgb(rgb, hsv, srgb):
    """AOT2 DX11 shader [45] PS offset 35762, wtHSVAdj at cb0[163].xyz."""
    import numpy as np

    rgb = rgb.astype(np.float32) / 255
    if srgb:
        rgb = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    v = rgb.max(axis=-1)
    delta = v - rgb.min(axis=-1)
    s = np.divide(delta, v, out=np.zeros_like(v), where=v != 0)
    r, g, b = np.moveaxis(rgb, -1, 0)
    diff = np.where(v == r, g - b, np.where(v == g, b - r, r - g))
    h = np.divide(diff, delta, out=np.zeros_like(v), where=delta != 0)
    h += np.where(v == r, 0, np.where(v == g, 2, 4))
    h = (h / 6 + np.clip(hsv[0], 0, 1)) % 1
    s = np.clip(s + hsv[1], 0, 1)
    v *= hsv[2]
    phase = (h[..., None] * 6 + np.array((0, 4, 2), dtype=np.float32)) % 6
    shape = np.clip(np.abs(phase - 3) - 1, 0, 1)
    rgb = np.clip(v[..., None] * (1 + s[..., None] * (shape - 1)), 0, 1)
    if srgb:
        rgb = np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * rgb ** (1 / 2.4) - 0.055)
    return np.rint(rgb * 255).astype(np.uint8)


def _expand(header, image, levels, hsv, normal):
    """Bake BC1/BC3 colors or decode the AOT2 sNMap channel convention."""
    import numpy as np

    fmt = header[1]
    if normal:
        if fmt != 0x5B or header[19]:
            raise ValueError("Expected an AOT2 linear BC3 normal map")
    elif fmt not in (0x59, 0x5B) or len(hsv) != 3 or not np.isfinite(hsv).all():
        raise ValueError("Color adjustment requires a BC1/BC3 albedo and three finite values")
    width, height = 1 << (header[2] & 15), 1 << (header[2] >> 4)
    result = bytearray()
    pos = 0
    # Decode four endpoint/interpolated colors per block before applying
    # the nonlinear operation. Limit temporary arrays to 64 block rows.
    pixels = np.arange(16, dtype=np.uint32)
    for pitch, rows, *_ in levels:
        columns = pitch // _BLOCK_BYTES[fmt]
        for row in range(0, rows, 64):
            nrows = min(64, rows - row)
            count = nrows * columns
            blocks = np.frombuffer(image, "<u8", nrows * pitch // 8, pos).reshape(count, -1)
            pos += nrows * pitch
            packed = blocks[:, -1]
            ends = packed[:, None] >> np.array((0, 16), dtype=np.uint64) & 0xFFFF
            r, g, b = ends >> 11, (ends >> 5) & 63, ends & 31
            colors = np.empty((count, 4, 3), dtype=np.uint16)
            colors[:, :2] = np.stack(((r << 3) | (r >> 2), (g << 2) | (g >> 4),
                                      (b << 3) | (b >> 2)), axis=2)
            c0, c1 = colors[:, 0], colors[:, 1]
            colors[:, 2] = (2 * c0 + c1) // 3
            colors[:, 3] = (c0 + 2 * c1) // 3
            indices = ((packed >> 32).astype(np.uint32)[:, None] >> (2 * pixels)) & 3
            if fmt == 0x59:
                three = ends[:, 0] <= ends[:, 1]
                colors[three, 2] = (c0[three] + c1[three]) // 2
                colors[three, 3] = 0
                alpha = np.where(three[:, None] & (indices == 3), 0, 255)
            else:
                w = blocks[:, 0]
                a0, a1 = w & 255, (w >> 8) & 255
                alpha_table = np.empty((count, 8), dtype=np.uint8)
                alpha_table[:, 0], alpha_table[:, 1] = a0, a1
                for i in range(1, 7):
                    low = ((5 - i) * a0 + i * a1) // 5 if i < 5 else (0 if i == 5 else 255)
                    alpha_table[:, i + 1] = np.where(a0 > a1, ((7 - i) * a0 + i * a1) // 7, low)
                values = (w[:, None] >> (16 + pixels.astype(np.uint64) * 3)) & 7
                alpha = alpha_table[np.arange(count)[:, None], values]
            bgra = np.empty((count, 16, 4), dtype=np.uint8)
            if normal:
                # DX11 shader [45] sNMap t4 samples R,G,A and multiplies
                # R by A before decoding tangent-space XY. M0570's kidsnmh
                # stores the direction in RGB with an opaque alpha.
                rg = colors[np.arange(count)[:, None], indices, :2].astype(np.float32)
                x = rg[:, :, 0] * alpha * (2 / (255 * 255)) - 1
                y = rg[:, :, 1] * (2 / 255) - 1
                z = np.sqrt(np.maximum(0, 1 - x*x - y*y))
                bgra[:, :, :3] = np.rint((np.stack((z, y, x), axis=2) + 1) * 127.5)
                bgra[:, :, 3] = 255
            else:
                corrected = _hsv_rgb(colors, hsv, header[19])
                bgra[:, :, :3] = corrected[np.arange(count)[:, None], indices, ::-1]
                bgra[:, :, 3] = alpha
            raster = bgra.reshape(nrows, columns, 4, 4, 4).transpose(0, 2, 1, 3, 4)
            raster = raster.reshape(nrows * 4, columns * 4, 4)
            result.extend(raster[:height - row * 4, :width].tobytes())
        width, height = max(width >> 1, 1), max(height >> 1, 1)
    return memoryview(result)


def _levels(header):
    """Return raster pitch, block rows, tile counts, and block height."""
    flags, fmt, wh = header[:3]
    width, height = 1 << (wh & 15), 1 << (wh >> 4)
    mips = flags >> 4
    if flags & 15 or not 1 <= mips <= max(width, height).bit_length():
        raise ValueError("Expected one 2D image with a valid mip count")
    if width > _MAX_SIDE or height > _MAX_SIDE:
        raise ValueError("Texture dimensions exceed the supported limit")
    if sum(max(1, width >> i) * max(1, height >> i) * 4 for i in range(mips)) > _MAX_DECODED_BYTES:
        raise ValueError("Decoded texture exceeds the supported memory limit")
    if (fmt != _BGRA8 and fmt not in _BLOCK_BYTES) or header[19] not in (0, 1):
        raise ValueError(f"Unsupported G1T block format or color space {fmt:#x}")
    if fmt in (0x5C, 0x5D) and header[19]:
        raise ValueError("BC4/BC5 do not support sRGB")
    levels = []
    for i in range(mips):
        if fmt == _BGRA8:
            pitch = max(1, width >> i) * 4
            rows = max(1, height >> i)
            levels.append((pitch, rows, pitch // 512, rows // 128, 1))
        else:
            pitch = max(1, width >> (i + 2)) * _BLOCK_BYTES[fmt]
            rows = max(1, height >> (i + 2))
            levels.append((pitch, rows, pitch // 1024, rows // 64, 4))
    return levels


def _encode_bc1_mip(pixels, block_columns, block_rows):
    import numpy as np

    height, width, _ = pixels.shape
    padded_height, padded_width = block_rows * 4, block_columns * 4
    if (padded_height, padded_width) != (height, width):
        pixels = np.pad(pixels, ((0, padded_height - height), (0, padded_width - width), (0, 0)), mode="edge")
    blocks = (pixels.reshape(block_rows, 4, block_columns, 4, 4)
              .transpose(0, 2, 1, 3, 4).reshape(-1, 16, 4))
    output = bytearray()
    # Limit temporary arrays so a large 2048-square texture stays compact.
    for first in range(0, len(blocks), 8192):
        chunk = blocks[first:first + 8192]
        red, green, blue = (chunk[:, :, 2].astype(np.int32), chunk[:, :, 1].astype(np.int32),
                            chunk[:, :, 0].astype(np.int32))

        def endpoint(values, bits):
            high = (values.max(axis=1) * ((1 << bits) - 1) + 127) // 255
            low = (values.min(axis=1) * ((1 << bits) - 1) + 127) // 255
            return high, low

        rh, gh, bh = endpoint(red, 5), endpoint(green, 6), endpoint(blue, 5)
        high = (rh[0] << 11) | (gh[0] << 5) | bh[0]
        low = (rh[1] << 11) | (gh[1] << 5) | bh[1]
        bad = high <= low
        low = np.where(bad, np.where(low >= 0xFFFF, 0xFFFE, low), low)
        high = np.where(bad, np.where(low >= 0xFFFF, 0xFFFF, low + 1), high)

        def expand(code):
            r, g, b = (code >> 11) & 31, (code >> 5) & 63, code & 31
            return np.stack(((r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)), axis=1)

        palette = np.empty((len(chunk), 4, 3), dtype=np.int32)
        palette[:, 0], palette[:, 1] = expand(high), expand(low)
        palette[:, 2] = (2 * palette[:, 0] + palette[:, 1]) // 3
        palette[:, 3] = (palette[:, 0] + 2 * palette[:, 1]) // 3
        rgb = chunk[:, :, (2, 1, 0)].astype(np.int32)
        distance = ((rgb[:, :, None, :] - palette[:, None, :, :]) ** 2).sum(axis=3)
        indices = distance.argmin(axis=2).astype(np.uint64)
        packed = (indices << (np.arange(16, dtype=np.uint64) * 2)).sum(axis=1)
        words = high.astype(np.uint64) | (low.astype(np.uint64) << 16) | (packed << 32)
        output.extend(words.astype("<u8").tobytes())
    return bytes(output)


def _encode_bc1_chain(header, image):
    """Re-encode an opaque BGRA8 mip chain expanded by _expand() as BC1."""
    import numpy as np

    width = 1 << (header[2] & 15)
    height = 1 << (header[2] >> 4)
    mips = header[0] >> 4
    raw = np.frombuffer(image, dtype=np.uint8)
    offset = 0
    output = bytearray()
    for i in range(mips):
        current_width, current_height = max(1, width >> i), max(1, height >> i)
        pixels = raw[offset:offset + current_width * current_height * 4].reshape(current_height, current_width, 4)
        offset += current_width * current_height * 4
        output.extend(_encode_bc1_mip(pixels, max(1, current_width >> 2), max(1, current_height >> 2)))
    if offset != len(raw):
        raise ValueError("Expanded texture mip length does not match its header")
    return bytes(output)


def _source(source, info):
    if len(source) < 32 or source[:8] != b"GT1G0600":
        raise ValueError("Expected a complete AOT2 GT1G0600 texture archive")
    length, table, count, platform = struct.unpack_from("<4I", source, 8)
    slot = info.get("slot", info.get("g1t_slot"))
    if (length != len(source) or platform != 10 or not isinstance(slot, int)
            or not 0 <= slot < count or not 28 <= table <= length - 4 * count):
        raise ValueError("Invalid AOT2 texture table or slot")
    pos = table + struct.unpack_from("<I", source, table + 4 * slot)[0]
    end = (table + struct.unpack_from("<I", source, table + 4 * (slot + 1))[0]
           if slot + 1 < count else length)
    start = pos + 20
    if not table + count * 4 <= pos < start <= end <= length or source[pos + 8:pos + 12] != b"\x0c\0\0\0":
        raise ValueError("Invalid AOT2 texture descriptor")
    header = source[pos:start]
    flags, fmt, wh = header[:3]
    if ((info["type"], info["width"], info["height"], info["mips"],
         info.get("offset", info.get("bc1_start")), info.get("size", end - start))
            != (fmt, 1 << (wh & 15), 1 << (wh >> 4), flags >> 4, start, end - start)):
        raise ValueError("AOT2 texture metadata does not match the selected slot")
    levels = _levels(header)
    if sum(pitch * rows for pitch, rows, *_ in levels) != end - start:
        raise ValueError("AOT2 mip payload length mismatch")
    return header, memoryview(source)[start:end], levels


def _descriptors(levels):
    # The small mip chain always has one locator, including a zero-length
    # locator when every mip is tiled. Its page count can exceed one.
    tiled, windows, tail = 0, 0, 0
    records = bytearray()
    for pitch, rows, nx, ny, block in levels:
        if nx and ny:
            records.extend(struct.pack("<4I", nx, ny, 0, windows))
            tiled += 1
            windows += nx * ny
        else:
            records.extend(struct.pack("<4I", pitch // block, pitch * rows, _PAD, _PAD))
            tail += pitch * rows
    size = 36 + len(records) + 8 * (windows + 1)
    return (struct.pack("<9I", 0x30303030, size, 128, _WINDOW, tiled, windows,
                        len(levels) - tiled, (tail + _WINDOW - 1) // _WINDOW, tail)
            + records)


def _windows(levels):
    """Yield the source offset, row pitch and tile row size in raster order."""
    pos = 0
    for pitch, rows, nx, ny, _ in levels:
        if not nx or not ny:
            break
        tile_pitch = pitch // nx
        for y in range(ny):
            for x in range(nx):
                yield pos + (rows // ny) * pitch * y + tile_pitch * x, pitch, tile_pitch
        pos += pitch * rows


def _cache_key(source, info, adjustments, normal):
    offset, size = info.get("offset", info.get("bc1_start")), info.get("size")
    if not isinstance(offset, int) or not isinstance(size, int) or size < 0:
        return None
    payload = memoryview(source)[offset:offset + size]
    hsv = tuple(adjustments) if adjustments is not None else None
    return (hashlib.sha1(payload).digest(), hsv, bool(normal))


def convert_texture(db, source: bytes, info: dict, *, adjustments=None, normal=False,
                    cache=None) -> bytes:
    """Transfer a texture, optionally baking the selected draw's wtHSVAdj.

    Without an adjustment all source blocks are bit-identical. Adjusted
    albedos and tangent-space normals (usage 3, normal=True) use 8-bit
    BGRA to avoid recompressing the converted pixels. Use normal=True for
    (usage, subtype) = (3, 0) only. The eye's (3, 8) already stores RGB
    normals with height in alpha, as sampled by DX11 fragment shader [28].
    """
    import numpy as np

    key = None
    if cache is not None:
        cached_key = _cache_key(source, info, adjustments, normal)
        if cached_key is not None:
            key = ("convert",) + cached_key
            if key in cache:
                return cache[key]
    header, image, levels = _source(source, info)
    if normal and adjustments is not None:
        raise ValueError("Do not apply a color adjustment to a normal map")
    hsv = tuple(adjustments)[:3] if adjustments is not None else (0, 0, 1)
    if normal or hsv != (0, 0, 1):
        image = _expand(header, image, levels, hsv, normal)
        if not normal and header[1] == 0x59 and (np.frombuffer(image, dtype=np.uint8)[3::4] == 255).all():
            image = _encode_bc1_chain(header, image)
            return _pack_texture(db, header, image)
        header = header[:1] + bytes([_BGRA8]) + header[2:]
    result = _pack_texture(db, header, image)
    if key is not None:
        cache[key] = result
    return result


def equipment_reflectance(db, source, albedo, cache=None):
    """Give the AOT3 metal shader tinted reflectance in the AOT2 albedo UVs."""
    import numpy as np

    key = None
    if cache is not None:
        cached_key = _cache_key(source, albedo, None, False)
        if cached_key is not None:
            key = ("reflect",) + cached_key
            if key in cache:
                return cache[key]
    header, image, levels = _source(source, albedo)
    pixels = np.frombuffer(_expand(header, image, levels, (0, 0, 1), False),
                           dtype=np.uint8).reshape(-1, 4).copy()
    srgb = pixels[:, :3].astype(np.float32) / 255
    linear = np.where(srgb <= .04045, srgb / 12.92, ((srgb + .055) / 1.055) ** 2.4)
    # AOT2's specular mask carries material flags in RGB. AOT3's RFR
    # expects linear reflected color, so use the transferred base color.
    pixels[:, :3] = np.rint((.035 + .7 * linear) * 255).astype(np.uint8)
    pixels[:, 3] = 255
    bc1_header = bytearray(header)
    bc1_header[1], bc1_header[19] = 0x59, 0
    if bytes(bc1_header[:3]) != b"\x80\x59\x99":
        compressed = _encode_bc1_chain(bytes(bc1_header), pixels.astype(np.uint8).tobytes())
        return _pack_texture(db, bytes(bc1_header), compressed)
    desc = bytearray(header)
    desc[1], desc[19] = _BGRA8, 0
    result = _pack_texture(db, desc, pixels.tobytes())
    if key is not None:
        cache[key] = result
    return result


def dye_stock_cape(db, swatch):
    """Apply the saved color swatch in the stock cape's own texture space."""
    import numpy as np

    texture = db.blob(0xDC69019D)  # M0100HeroM_manteau_kidsalb
    header = texture[36:_TABLE]
    if header[:3] != b"\x90\x59\xaa" or header[19] != 1:
        raise ValueError("Unexpected AOT3 cape albedo atlas")
    target = np.frombuffer(bytes.fromhex(swatch), dtype="u1")
    if target.size != 3:
        raise ValueError("Expected an RGB cape swatch")

    def linear(rgb):
        rgb = rgb.astype(np.float32) / 255
        return np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)

    levels = _levels(header)
    pixels = np.frombuffer(_expand(header, unpack_texture(texture), levels, (0, 0, 1), False),
                           dtype="u1").copy()
    target = linear(target[::-1])
    luma = np.array((.0722, .7152, .2126), dtype=np.float32)
    reference = None
    offset, size = 0, 1024
    for _ in levels:
        end = offset + size * size * 4
        atlas = pixels[offset:end].reshape(size, size, 4)
        colors = atlas[:, :, :3]
        lum = linear(colors) @ luma
        b, g, r = np.moveaxis(colors.astype(np.int16), -1, 0)
        green = g - np.maximum(r, b)
        if reference is None:
            reference = np.median(lum[(atlas[:, :, 3] > 0) & (green >= 5)])
            if not 0 < reference <= 1:
                raise ValueError("AOT3 cape atlas has no green fabric to recolor")
        linear_dye = np.minimum((lum / reference)[:, :, None] * target, 1)
        dye = np.where(linear_dye <= .0031308, linear_dye * 12.92,
                       1.055 * linear_dye ** (1 / 2.4) - .055) * 255
        coords = (np.arange(size) + .5) / size
        x, y = coords[None, :], coords[:, None]
        # The cape shares its atlas with the fastener and the embroidered
        # emblem. Keep the metal and thread colors across the mip chain.
        button = (x < .107) & (y < .108)
        emblem = (.363 < x) & (x < .499) & (.691 < y) & (y < .850)
        coverage = np.where(button, 0, np.where(emblem, np.clip((green - 1) / 6, 0, 1), 1))
        colors[:] = np.rint(colors + (dye - colors) * coverage[:, :, None]).astype("u1")
        offset, size = end, max(1, size // 2)
    if offset != pixels.size:
        raise ValueError("AOT3 cape atlas mip length mismatch")
    return _pack_texture(db, header[:1] + bytes([_BGRA8]) + header[2:], pixels.tobytes())


def _eye_uv_matrix(meshes, model):
    """Recover the highlight UV transform only from matching source meshes."""
    import numpy as np

    uvs, indices = [], []
    for draw in meshes:
        if draw["attributes"].get(5, (None, None))[1] != 1 or draw["index_bits"] not in (16, 32):
            raise ValueError("Unexpected AOT2 iris vertex format")
        uv = np.ndarray((draw["vertex_count"], 2), dtype="<f4", buffer=model,
                        offset=draw["vertex_start_in_bin"] + draw["attributes"][5][0],
                        strides=(draw["vertex_stride"], 4))
        index = np.frombuffer(model, dtype="<u2" if draw["index_bits"] == 16 else "<u4",
                              count=draw["index_count"], offset=draw["index_start_in_bin"])
        uvs.append(uv)
        indices.append(index.astype(np.int64) - draw["subtract_from_indices"])
    if (uvs[0].shape != uvs[1].shape or not np.array_equal(*indices)
            or not all(np.isfinite(uv).all() for uv in uvs)):
        raise ValueError("The iris and highlight have different topology or invalid UVs")
    coords = np.column_stack((uvs[0], np.ones(len(uvs[0]))))
    matrix, _, rank, _ = np.linalg.lstsq(coords, uvs[1], rcond=None)
    if rank != 3 or np.max(np.abs(coords @ matrix - uvs[1])) > 1e-5:
        raise ValueError("AOT2 iris and highlight UVs do not share an affine mapping")
    return matrix


def convert_eye_texture(db, info, files, *, adjustments=None) -> bytes:
    """Bake the eye's separate highlight into its dyed iris as a static approximation.

    M0570 has no transparent mesh group. Keep the iris alpha at every mip,
    compositing the source white glint in linear light after pupil dyeing.
    """
    import numpy as np

    meshes = info["models"][0]["meshes"]
    if len(info["models"]) != 1 or [m["flags"] for m in meshes] != [53, 61]:
        raise ValueError("Expected one AOT2 iris and its separate highlight")
    matrix = _eye_uv_matrix(meshes, files["model.bin"])
    images = []
    for draw in meshes:
        slot, _, usage, subtype, *_ = draw["bindings"][0]
        if (usage, subtype) != (1, 1):
            raise ValueError("Expected an AOT2 eye color binding")
        images.append(_source(files["textures.g1t"], info["textures"][slot]))
    (iris, pixels, levels), (glint, gloss, gloss_levels) = images
    if (iris[:3], iris[19], glint[:3], glint[19]) != (b"\x60\x59\x77", 1, b"\x10\x5b\x77", 0):
        raise ValueError("Unexpected iris or highlight texture layout")
    hsv = tuple(adjustments)[:3] if adjustments is not None else (0, 0, 1)
    base = _expand(iris, pixels, levels, hsv, False)
    white = _expand(glint, gloss, gloss_levels, (0, 0, 1), False)
    rgba = np.frombuffer(white, dtype="u1").reshape(128, 128, 4)
    if not (rgba[:, :, :3] == 255).all():
        raise ValueError("Expected a white AOT2 eye highlight")
    # Sample its alpha bilinearly at iris texel centers with a transparent border.
    y, x = np.mgrid[:128, :128]
    xy = (np.stack(((x + .5) / 128, (y + .5) / 128, np.ones_like(x)), axis=2) @ matrix) * 128 - .5
    u, v = np.moveaxis(np.clip(xy, -1, 128), -1, 0)
    x, y = np.floor(u).astype(int), np.floor(v).astype(int)
    a = np.pad(rgba[:, :, 3].astype(np.float64) / 255, ((1, 2), (1, 2)))
    top = a[y + 1, x + 1] * (1 - (u - x)) + a[y + 1, x + 2] * (u - x)
    bottom = a[y + 2, x + 1] * (1 - (u - x)) + a[y + 2, x + 2] * (u - x)
    alpha = top * (1 - (v - y)) + bottom * (v - y)
    result = bytearray()
    pos = 0
    for _ in levels:
        size = alpha.size * 4
        raster = np.frombuffer(base[pos:pos + size], dtype="u1").reshape(*alpha.shape, 4)
        rgb = raster[:, :, :3].astype(np.float64) / 255
        linear = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)
        mixed = linear + (1 - linear) * alpha[:, :, None]
        encoded = np.where(mixed <= .0031308, mixed * 12.92, 1.055 * mixed ** (1 / 2.4) - .055)
        raster[:, :, :3] = np.rint(encoded * 255)
        result.extend(raster.tobytes())
        pos += size
        alpha = alpha.reshape(len(alpha) // 2, 2, len(alpha) // 2, 2).mean(axis=(1, 3))
    return _pack_texture(db, iris[:1] + bytes([_BGRA8]) + iris[2:], result)


def _pack_texture(db, header, image):
    levels = _levels(header)
    # Keep the original output for the already tested 512-square hair layout.
    key = HAIR_TEXTURE_TEMPLATE if header[:3] == b"\x80\x59\x99" else FLOWER_TEXTURE_TEMPLATE
    template = db.blob(key)
    if (template[:8] != b"GT1G6600" or len(template) < _TABLE + 36
            or struct.unpack_from("<7I", template, 8) != (len(template), 32, 1, 10, 0, 0, 4)
            or template[44:48] != b"\x0c\0\0\0" or template[54:56] != b"\x03\x01"):
        raise ValueError("Unexpected AOT3 texture stream template")
    out = bytearray(template[:_TABLE])
    out[36:39], out[55] = header[:3], header[19]
    out.extend(_descriptors(levels))
    cursor = len(out)
    windows = struct.unpack_from("<I", out, _TABLE + 20)[0]
    out.extend(bytes(8 * (windows + 1)))
    for pos, pitch, span in _windows(levels):
        tile = b"".join(image[r:r + span] for r in range(pos, pos + (_WINDOW // span) * pitch, pitch))
        compressed = zlib.compress(tile)
        if len(compressed) + 4 < _WINDOW:
            tile = struct.pack("<I", len(compressed)) + compressed
        struct.pack_into("<II", out, cursor, len(out), len(tile))
        cursor += 8
        out.extend(tile)
    tail = image[windows * _WINDOW:]
    struct.pack_into("<II", out, cursor, len(out), len(tail))
    out.extend(tail)
    struct.pack_into("<I", out, 8, len(out))
    if unpack_texture(out) != image:
        raise ValueError("AOT3 stream readback differs from the supplied pixels")
    return bytes(out)


def unpack_texture(data: bytes) -> bytes:
    """Validate and reconstruct a GT1G6600 texture as contiguous mip data."""
    if (len(data) < _TABLE + 36 or data[:8] != b"GT1G6600" or
            struct.unpack_from("<5I", data, 8) != (len(data), 32, 1, 10, 0) or
            struct.unpack_from("<I", data, 32)[0] != 4 or
            data[44:48] != b"\x0c\0\0\0" or data[54] != 3):
        raise ValueError("Expected one complete AOT3 GT1G6600 stream")
    levels = _levels(data[36:_TABLE])
    descriptors = _descriptors(levels)
    if data[_TABLE:_TABLE + len(descriptors)] != descriptors:
        raise ValueError("Unexpected AOT3 mip or tile descriptors")
    cursor = _TABLE + len(descriptors)
    start = _TABLE + struct.unpack_from("<I", descriptors, 4)[0]
    if start > len(data):
        raise ValueError("Truncated AOT3 tile table")
    image = bytearray()
    for pitch, rows, nx, ny, _ in levels:
        if not nx or not ny:
            break
        for _ in range(ny):
            tiles = []
            for _ in range(nx):
                offset, size = struct.unpack_from("<II", data, cursor)
                cursor += 8
                end = start + size
                if offset != start or not 4 < size <= _WINDOW or end > len(data):
                    raise ValueError("Invalid AOT3 tile span")
                tile = data[start:end]
                start = end
                if size < _WINDOW:
                    if struct.unpack_from("<I", tile)[0] != size - 4:
                        raise ValueError("Invalid AOT3 compressed tile length")
                    stream = zlib.decompressobj()
                    tile = stream.decompress(tile[4:], _WINDOW + 1)
                    if not stream.eof or stream.unused_data or len(tile) != _WINDOW:
                        raise ValueError("Invalid AOT3 compressed tile")
                tiles.append(tile)
            span = pitch // nx
            for row in range(0, _WINDOW, span):
                for tile in tiles:
                    image.extend(tile[row:row + span])
    offset, size = struct.unpack_from("<II", data, cursor)
    if (offset != start or start + size != len(data)
            or size != struct.unpack_from("<I", descriptors, 32)[0]):
        raise ValueError("Invalid AOT3 mip tail")
    image.extend(data[start:])
    return bytes(image)
