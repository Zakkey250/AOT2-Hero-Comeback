"""Read the blue flower from a local AOT2 Steam build 4403644 installation.

This exports a specific verified source part. It does not infer the active
save's accessory, change any game files, or write anything without --output.
"""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from struct import pack, unpack_from
import zlib


# Fingerprint the actual records. A matching folder name alone is insufficient.
MODEL_SHA256 = "5ac9c68c87c4674981ad456d21eecdb48efc3b4d3dad7b3450b941d6afae827e"
TEXTURE_SHA256 = "237dceb9e8bacd9d6eedb0a2038767c784a401f4294c750163eebaf7f3bd8f6c"


def record(path: Path, index: int) -> bytes:
    """Read one LINKDATA index, optionally expanding length-prefixed zlib blocks."""
    with path.open("rb") as stream:
        magic, count, unit, _ = unpack_from("<4I", stream.read(16))
        if magic != 0x77DF9 or unit != 256 or not 0 <= index < count:
            raise ValueError(f"unsupported LINKDATA header or index {index}")
        stream.seek(16 * (index + 1))
        start, size, expanded = unpack_from("<QII", stream.read(16))
        if not size or max(size, expanded) > 64 * 1024 * 1024:
            raise ValueError(f"unexpected entry size at {index}")
        stream.seek(start * unit)
        data = stream.read(size)
    if len(data) != size:
        raise ValueError(f"truncated record {index}")
    if expanded == 0:
        return data
    if unpack_from("<I", data)[0] != expanded:
        raise ValueError(f"expanded size differs at {index}")
    pos, buf = 4, bytearray()
    while pos + 4 <= size:
        length = unpack_from("<I", data, pos)[0]
        pos += 4
        if length == 0:
            if pos == size and len(buf) == expanded:
                return bytes(buf)
            break
        if pos + length > size:
            break
        decoder = zlib.decompressobj()
        buf.extend(decoder.decompress(data[pos:pos + length], expanded - len(buf) + 1))
        if not decoder.eof or decoder.unused_data or len(buf) > expanded:
            break
        pos += length
    raise ValueError(f"invalid zlib record {index}")


def blue_flower(install: Path) -> tuple[dict, dict[str, bytes]]:
    """Return source metadata and byte-exact records in memory."""
    folder = install / "LINKDATA"
    labels = record(folder / "LINKDATA_DEBUG.BIN", 51).decode("utf-8").splitlines()
    table = record(folder / "PATCH" / "LINKDATA_PATCH_000.BIN", 9)
    model_id = unpack_from("<H", table, 0xCB0 + 10 * 24)[0]
    if model_id != 992 or labels[model_id].split(",", 1)[1].strip() != "4910_HeroAccessory_010":
        raise ValueError("unexpected AOT2 accessory table")
    archive = folder / "LINKDATA_A.BIN"
    container, textures = record(archive, 828), record(archive, 1917)
    if (sha256(container).hexdigest() != MODEL_SHA256
            or sha256(textures).hexdigest() != TEXTURE_SHA256):
        raise ValueError("source records do not match the verified AOT2 build 4403644 part")

    # The last G1M has 8 bytes of padding in LINKDATA. Preserve these only in
    # the complete container. Individual G1Ms use their declared lengths.
    _, _, skeleton_start, mesh_start = unpack_from("<4I", container)
    skeleton_size = unpack_from("<I", container, skeleton_start + 8)[0]
    mesh_size = unpack_from("<I", container, mesh_start + 8)[0]
    skeleton = container[skeleton_start:skeleton_start + skeleton_size]
    mesh = container[mesh_start:mesh_start + mesh_size]
    stride, vertex_count = unpack_from("<2I", container, 0x3E08)
    index_count, index_bits = unpack_from("<2I", container, 0x10BD8)
    vb, ib = 0x3E14, 0x10BE4
    palette = unpack_from("<3I", container, 0x10BC0)
    head = palette[2] & 0x7FFFFFFF
    chain = []
    joint = head
    while joint >= 0:
        srt = unpack_from("<3fi8f", container, 0x800 + 48 * joint)
        chain.append(dict(index=joint, parent=srt[3], scale=srt[:3],
                          quaternion_xyzw=srt[4:8], translation=srt[8:11]))
        joint = srt[3]

    g1t_table, count = unpack_from("<2I", textures, 12)
    offsets = [g1t_table + o for o in unpack_from(f"<{count}I", textures, g1t_table)]
    texture_start = offsets[0]
    flags, fmt, wh = unpack_from("<3B", textures, texture_start)
    width, height, mips = 1 << (wh & 15), 1 << (wh >> 4), flags >> 4
    pixels = texture_start + 8 + unpack_from("<I", textures, texture_start + 8)[0]
    blocks = textures[pixels:offsets[1]]
    top_size = width * height // 2
    dds = pack("<4s7I44x2I4s20xI16x", b"DDS ", 124, 0xA1007, height, width,
               top_size, 0, mips, 32, 4, b"DXT1", 0x401008) + blocks
    files = {
        "flower.bin": container,
        "skeleton.g1m": skeleton,
        "flower.g1m": mesh,
        "flower.g1t": textures,
        "flower.dds": dds,
    }
    info = {
        "source_build": "Steam AOT2 4403644",
        "label": labels[model_id].strip(),
        "selection_table": "LINKDATA_PATCH_000.BIN[9] + 0xCB0 + 10*24",
        "archive": "LINKDATA_A.BIN",
        "model": {"index": 828, "skeleton_start": skeleton_start, "mesh_start": mesh_start,
                  "vertex_start_in_g1m": vb - mesh_start, "vertex_count": vertex_count,
                  "vertex_stride": stride, "position_f32x3": 0, "normal_f32x3": 12,
                  "color_bytes": 24, "uv_f32x2": 28, "tangent_f32x4": 36,
                  "index_start_in_g1m": ib - mesh_start, "index_count": index_count,
                  "index_bits": index_bits, "primitive": "triangle_list",
                  "bounds": unpack_from("<6f", container, 0x3B84)},
        "binding": {"palette_u32": palette, "parent_joint": head,
                    "matrix_g1mm": unpack_from("<16f", container, 0x3B30),
                    "skeleton_chain": chain},
        "texture": {"index": 1917, "g1t_slot": 0, "type": fmt, "format": "BC1",
                    "width": width, "height": height, "mips": mips, "bc1_start": pixels},
        "sha256": {key: sha256(value).hexdigest() for key, value in files.items()},
    }
    return info, files


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("install", type=Path, help="AOT2 root containing LINKDATA")
    parser.add_argument("--output", type=Path, help="new local output directory")
    parser.add_argument("--png", action="store_true", help="include a texture preview (Pillow)")
    args = parser.parse_args()
    if args.png and not args.output:
        parser.error("--png requires --output")
    info, files = blue_flower(args.install)
    if args.png:
        from io import BytesIO
        from PIL import Image
        out = BytesIO()
        with Image.open(BytesIO(files["flower.dds"])) as preview:
            preview.save(out, "PNG")
        files["flower.png"] = out.getvalue()
        info["sha256"]["flower.png"] = sha256(out.getvalue()).hexdigest()
    report = json.dumps(info, indent=2)
    if args.output:
        if args.output.resolve().is_relative_to(args.install.resolve()):
            parser.error("choose a separate local output directory outside the installation")
        args.output.mkdir(parents=True, exist_ok=False)
        for name, data in files.items():
            (args.output / name).write_bytes(data)
        (args.output / "flower.json").write_text(report + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
