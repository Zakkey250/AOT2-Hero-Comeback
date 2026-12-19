"""Build a new Mod Loader file overlay from local AOT3 FDATA resources.

The overlay path names the mod folder, e.g. aot3mods/files/CarryoverLab.
No stock file is edited. Changed IDRK payloads are stored uncompressed with
their own CRC32. A new texture is resolved by KTID, without altering any
existing texture binding or requiring its name in the debug name database.
"""

from hashlib import sha256
from pathlib import Path
import re
import struct
from tempfile import TemporaryDirectory
import zlib

if __package__:
    from .flower_conversion import sections_of, split_model
    from .target_archive import ResourceDB
else:
    from flower_conversion import sections_of, split_model
    from target_archive import ResourceDB


MODELS = (0xBEDF852F, 0xF59E058B, 0x32BDC9AA, 0x6FDD8DC9)
BINDINGS = (0x6A9BAF2C, 0x0BAD3A50)
RENDER_GROUPS = (0xC5CF16AD, 0xC5CF16AD, 0x39AD5B28, 0x76CD1F47)
CHARACTER_EDITOR = 0xB290631C
FACE_ALBEDO = 0x3ED6B52F
FACE_REF = 0x0FA1C598
PARTS = ("flower", "hat", "hair")
BASE_SLOTS = (64, 63)
COMPRESSED = 0x400000
RELEASE = Path("asset/fdata/release")


def _ktid(name: str) -> int:
    value = 0
    for b in reversed(name.encode("utf8")):
        value = ((value + (b if b < 128 else b - 256)) * 31) & 0xFFFFFFFF
    return value


def slots_for_parts(*parts: str) -> dict[str, dict[int, int]]:
    """Per-model texture slots, legacy parts first, then others in input order."""
    if any(not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_]+", name) for name in parts):
        raise ValueError("Use letters, digits or underscores for texture names")
    if len(parts) != len(set(parts)) or len(parts) + max(BASE_SLOTS) > 0x10000:
        raise ValueError("Duplicate texture name or too many material slots")
    selected = [name for name in PARTS if name in parts]
    selected.extend(name for name in parts if name not in PARTS)
    return {
        name: {key: BASE_SLOTS[int(lod != 0)] + i for lod, key in enumerate(MODELS)}
        for i, name in enumerate(selected)
    }


PART_NAMES = {name: f"AOT2Carryover_M0570_{name.title()}_kidsalb" for name in PARTS}
PART_KTIDS = {name: _ktid(f"R_G1T［{label}］") for name, label in PART_NAMES.items()}
PART_REFS = {name: _ktid(label) for name, label in PART_NAMES.items()}
PART_SLOTS = slots_for_parts(*PARTS)
FLOWER_KTID = PART_KTIDS["flower"]
FLOWER_REF = PART_REFS["flower"]
FLOWER_SLOTS = PART_SLOTS["flower"]


def _identifiers(names):
    """Keep the released headwear IDs and namespace all other private maps."""
    labels = {name: PART_NAMES.get(name, f"AOT2Carryover_M0570_Map_{name}") for name in names}
    ktids = {name: _ktid(f"R_G1T［{label}］") for name, label in labels.items()}
    refs = {name: _ktid(label) for name, label in labels.items()}
    keys = set(ktids.values()) | set(refs.values())
    if len(keys) != 2 * len(labels) or keys & {0, 0xFFFFFFFF}:
        raise ValueError("Private texture identifier collision")
    return ktids, refs


def _u32(data, off):
    return struct.unpack_from("<I", data, off)[0]


def _put(data, off, val):
    struct.pack_into("<I", data, off, val)


def _idok(data: bytes):
    """Yield key, position, size and payload start for sorted CE IDOK objects."""
    if data[:8] != b"_DOK0000" or _u32(data, 24) != len(data):
        raise ValueError("Invalid CharacterEditor table")
    pos, last = _u32(data, 8), -1
    for _ in range(_u32(data, 16)):
        sig, length, key, _, count = struct.unpack_from("<8sIIII", data, pos)
        start = pos + 24 + 12 * count
        if sig != b"IDOK0000" or key <= last or not start <= pos + length <= len(data):
            raise ValueError(f"Invalid CharacterEditor record at {pos:#x}")
        yield key, pos, length, start
        last = key
        pos = (pos + length + 3) & ~3
    if pos != len(data):
        raise ValueError("Invalid CharacterEditor end")


def _lod_draw_counts(model):
    geometry = next(chunk for chunk in split_model(model) if chunk[:4] == b"GM1G")
    sections = sections_of(geometry)
    lod = sections[0x10009]
    if lod.count != 1:
        raise ValueError("Expected exactly one M0570 LOD record per model")
    counts = []
    order = []
    pos = 36
    for _ in range(sum(struct.unpack_from("<2I", lod.payload, 12))):
        count = _u32(lod.payload, pos + 24)
        order.extend(struct.unpack_from(f"<{count}I", lod.payload, pos + 28))
        counts.append(count)
        pos += 28 + 4 * count
    if pos != len(lod.payload) or sorted(order) != list(range(sections[0x10008].count)):
        raise ValueError("M0570 LOD does not enumerate every draw exactly once")
    return counts


def render_group_changes(db, models):
    """Update the external draw ranges used to render M0570's G1MG groups."""
    ce = db.blob(CHARACTER_EDITOR)
    users = []
    for _, pos, size, payload in _idok(ce):
        if _u32(ce, pos + 16) == 0xD40B3C8F and payload + 20 <= pos + size:
            group = _u32(ce, payload + 16)
            if group in RENDER_GROUPS:
                users.append((_u32(ce, payload), group))
    if sorted(users) != sorted(zip(MODELS, RENDER_GROUPS)):
        raise ValueError("Unexpected users of the M0570 render-group resources")

    changes = {}
    for key, group in zip(MODELS, RENDER_GROUPS):
        old, new = _lod_draw_counts(db.blob(key)), _lod_draw_counts(models[key])
        table = bytearray(db.blob(group))
        start = 16 if group == RENDER_GROUPS[0] else 0
        if len(table) != (628 if start else 320) or (start and struct.unpack_from("<3I", table) != (16, 10, 10)):
            raise ValueError("Unexpected M0570 render-group header")
        cursor = 0
        for pos in range(start, start + 320, 32):
            end = cursor + _u32(table, pos + 20)
            if cursor == end or end > len(old) or _u32(table, pos + 8) != sum(old[cursor:end]):
                raise ValueError(f"M0570 render-group table disagrees with model {key:#x}")
            _put(table, pos + 8, sum(new[cursor:end]))
            cursor = end
        if cursor != len(old) or cursor != len(new):
            raise ValueError("M0570 render-group table does not cover all LOD groups")
        if group in changes and table != changes[group]:
            raise ValueError("LODs sharing a M0570 table disagree on draw counts")
        changes[group] = bytes(table)
    return changes


def _part_changes(db: ResourceDB, textures: dict[str, bytes], ce: bytes) -> dict[int, bytes]:
    slots = slots_for_parts(*textures)
    ktids, refs = _identifiers(slots)
    keys = set(ktids.values()) | set(refs.values())
    if any(k in db.entries or k in db.names for k in keys):
        raise ValueError("New texture identifier collision")
    for name, texture in textures.items():
        if (len(texture) < 44 or texture[:8] != b"GT1G6600" or _u32(texture, 8) != len(texture)
                or _u32(texture, 16) != 1):
            raise ValueError(f"Expected one complete AOT3 GT1G6600 texture for {name}")
    objects = {k: (p, n, b) for k, p, n, b in _idok(ce)}
    if keys & objects.keys():
        raise ValueError("New CharacterEditor identifier collision")
    p, n, b = objects[FACE_REF]
    if n != 56 or b != p + 48 or _u32(ce, p + 16) != 0xFF7DBFD4 or _u32(ce, b) != FACE_ALBEDO:
        raise ValueError("Unexpected texture reference template")
    # Ensure each binding table serves only the target model and its LODs.
    users = {}
    for p0, n0, b0 in objects.values():
        if _u32(ce, p0 + 16) == 0xD40B3C8F and b0 + 12 <= p0 + n0:
            ref = _u32(ce, b0 + 8)
            if ref in objects:
                table = _u32(ce, objects[ref][2])
                if table in BINDINGS:
                    users[_u32(ce, b0)] = table
    if users != dict(zip(MODELS, (BINDINGS[0],) + (BINDINGS[1],) * 3)):
        raise ValueError("Unexpected users of the M0570 texture tables")
    updated = bytearray(ce)
    # Insert from high to low ID so the original offsets remain valid.
    for name in sorted(slots, key=refs.get, reverse=True):
        ref = refs[name]
        rec = bytearray(ce[p:p + n])
        _put(rec, 12, ref)
        _put(rec, 48, ktids[name])
        insert = next((off for k, (off, _, _) in objects.items() if k > ref), len(ce))
        updated[insert:insert] = rec
    _put(updated, 16, len(objects) + len(slots))
    _put(updated, 24, len(updated))
    changes = {ktids[name]: textures[name] for name in slots}
    changes[CHARACTER_EDITOR] = bytes(updated)
    for key, length in zip(BINDINGS, BASE_SLOTS):
        old = db.blob(key)
        if [i for i, _ in struct.iter_unpack("<II", old)] != list(range(length)):
            raise ValueError(f"Unexpected M0570 binding table {key:#x}")
        changes[key] = old + b"".join(
            struct.pack("<II", length + i, refs[name]) for i, name in enumerate(slots)
        )
    return changes


def _record(db, old_key, key, new_data):
    raw = db.raw(old_key)
    if new_data is None:
        return raw
    payload = len(raw) - struct.unpack_from("<Q", raw, 16)[0]
    head = bytearray(raw[:payload])
    size = len(new_data)
    if not size or size + payload > 0xFFFFFFFF:
        raise ValueError("Resource does not fit the FDATA locator")
    struct.pack_into("<QQQ", head, 8, payload + size, size, size)
    _put(head, 36, key)
    _put(head, 44, _u32(head, 44) & ~COMPRESSED)
    _put(head, 48, zlib.crc32(new_data))
    return head + new_data


def _update_locator(rdb, obj, key, offset, record):
    start = obj.rdb_offset
    end = start + obj.rdb_length
    index = bytearray(rdb[start:end])
    if (index[-13:-11] != b"\x01\x04" or index[52:-13] != record[52:len(record) - struct.unpack_from("<Q", record, 16)[0]]):
        raise ValueError(f"Unsupported FDATA locator or metadata for {key:#x}")
    index[24:32] = record[24:32]
    _put(index, 36, key)
    _put(index, 44, (_u32(index, 44) & ~COMPRESSED) | (_u32(record, 44) & COMPRESSED))
    struct.pack_into("<II", index, len(index) - 11, offset, len(record))
    if key != _u32(rdb, start + 36):
        return index + bytes((-len(index)) % 4)
    rdb[start:end] = index
    return None


def _pack(db, release, changes, donors):
    rdb = bytearray((db.root / "root.rdb").read_bytes())
    paths = {db.entries[k].path for k in changes if k in db.entries}
    extra_by_path = {}
    for key in sorted(changes.keys() - db.entries.keys()):
        original = donors.get(key, FACE_ALBEDO)
        source = db.entries[original]
        extra_by_path.setdefault(source.path, []).append((key, original))
    paths.update(extra_by_path)
    additions = {}
    for path in sorted(paths):
        entries = sorted((obj.offset, k) for k, obj in db.entries.items() if obj.path == path)
        dest = release / path.relative_to(db.root)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with path.open("rb") as src, dest.open("xb") as out:
            header = src.read(16)
            if header != struct.pack("<8sQ", b"PDRK0000", 16):
                raise ValueError(f"Unsupported FDATA header: {path.name}")
            out.write(header)
            for original, key in entries:
                pad = -src.tell() % 16
                if src.tell() + pad != original or src.read(pad) != bytes(pad):
                    raise ValueError(f"Unindexed data or nonzero padding at {key:#x}")
                obj = db.entries[key]
                src.seek(original + obj.length)
                record = _record(db, key, key, changes.get(key))
                out.write(bytes(-out.tell() % 16))
                _update_locator(rdb, obj, key, out.tell(), record)
                out.write(record)
            if src.read(1):
                raise ValueError(f"Unindexed FDATA tail: {path.name}")
            for key, original in extra_by_path.get(path, ()):
                record = _record(db, original, key, changes[key])
                out.write(bytes(-out.tell() % 16))
                additions[key] = _update_locator(rdb, db.entries[original], key, out.tell(), record)
                out.write(record)
    pos = _u32(rdb, 8)
    for key, added in sorted(additions.items()):
        while pos < len(rdb) and _u32(rdb, pos + 36) < key:
            pos = (pos + _u32(rdb, pos + 8) + 3) & ~3
        if pos < len(rdb) and _u32(rdb, pos + 36) == key:
            raise ValueError("Duplicate RDB key")
        rdb[pos:pos] = added
        pos += len(added)
        _put(rdb, 16, _u32(rdb, 16) + 1)
    (release / "root.rdb").write_bytes(rdb)
    return paths, rdb


def _verify(db, stage, paths, index, changes, textures, donors):
    check = ResourceDB(stage, rdx_source=db.root / "root.rdx")
    if (check.root / "root.rdb").read_bytes() != index or check.entries.keys() != db.entries.keys() | changes.keys():
        raise ValueError("RDB readback mismatch")
    for new, original in donors.items():
        if check.entries[new].type_id != db.entries[original].type_id:
            raise ValueError(f"Incorrect resource type for clone {new:#x}")
    checked = 0
    for path in paths:
        copy = check.root / path.relative_to(db.root)
        entries = sorted((obj.offset, k) for k, obj in check.entries.items() if obj.path == copy)
        with copy.open("rb") as src:
            if src.read(16) != struct.pack("<8sQ", b"PDRK0000", 16):
                raise ValueError("Output FDATA header mismatch")
            for offset, k in entries:
                pad = -src.tell() % 16
                if src.read(pad) != bytes(pad) or src.tell() != offset:
                    raise ValueError(f"FDATA alignment mismatch for {k:#x}")
                actual = check.raw(k)
                if k in changes:
                    if check.blob(k) != changes[k]:
                        raise ValueError(f"Decoded readback mismatch for {k:#x}")
                elif actual != db.raw(k):
                    raise ValueError(f"Unrelated FDATA record changed: {k:#x}")
                checked += 1
                src.seek(offset + len(actual))
            if src.read(1):
                raise ValueError(f"Trailing data in {copy.name}")
    if textures:
        parts = slots_for_parts(*textures)
        ktids, refs = _identifiers(parts)
        ce = check.blob(CHARACTER_EDITOR)
        links = {k: b for k, _, _, b in _idok(ce)}
        for name in parts:
            if refs[name] not in links or _u32(ce, links[refs[name]]) != ktids[name]:
                raise ValueError(f"New texture IDOK not resolved for {name}")
        for k, slot in zip(BINDINGS, BASE_SLOTS):
            old, new = db.blob(k), check.blob(k)
            added = list(struct.iter_unpack("<II", new[slot * 8:]))
            expected = [(slot + i, refs[name]) for i, name in enumerate(parts)]
            if new[:slot * 8] != old or added != expected:
                raise ValueError(f"Binding readback failed for {k:#x}")
    return checked


def prepare_resource_changes(db, replacements, textures, clones=None):
    """Prepare the decoded resources and donor types shared by the two delivery paths."""
    changes = {key: bytes(value) for key, value in replacements.items()}
    if set(changes) - db.entries.keys():
        raise ValueError("Every replacement must refer to an indexed FDATA resource")
    donors = {}
    for key, (original, payload) in (clones or {}).items():
        if key in db.entries or key in db.names or key in (0, 0xFFFFFFFF) or original not in db.entries:
            raise ValueError(f"Invalid new FDATA resource {key:#x}")
        changes[key] = bytes(payload)
        donors[key] = original
    if textures:
        ce = changes.pop(CHARACTER_EDITOR, None)
        extra = _part_changes(db, textures, ce if ce is not None else db.blob(CHARACTER_EDITOR))
        if changes.keys() & extra.keys():
            raise ValueError("Provided replacements conflict with generated texture references")
        changes.update(extra)
    if not changes:
        raise ValueError("No resources to replace")
    return changes, donors


def write_overlay(game: Path, overlay: Path, replacements: dict[int, bytes], *,
                  flower: bytes | None = None, hat: bytes | None = None, hair: bytes | None = None,
                  textures: dict[str, bytes] | None = None,
                  clones: dict[int, tuple[int, bytes]] | None = None,
                  arc_entries: dict[int, bytes] | None = None, display_name="AOT2 Carryover") -> dict:
    """Write only to a new folder. Inputs are decoded resources indexed by KTID.

    Each named texture gets a private G1T and a slot in both M0570 tables.
    Patch materials using slots_for_parts(*textures)[name][model_ktid].
    Clones inherit their type and archive from the given existing resource.
    Arc entries contain complete encoded payloads in the stock on-disk format.
    Legacy flower, hat and hair keyword arguments are accepted as before.
    """
    game, overlay = Path(game).resolve(), Path(overlay).resolve()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _.-]{0,63}", display_name):
        raise ValueError("Invalid File Mod display name")
    if overlay.exists() or overlay == game or overlay.is_relative_to(game / "asset"):
        raise FileExistsError("Choose a new mod folder outside the game's asset tree")
    db = ResourceDB(game)
    selected = {name: bytes(tex) for name, tex in zip(PARTS, (flower, hat, hair)) if tex is not None}
    if textures is not None:
        if selected.keys() & textures.keys():
            raise ValueError("Texture provided both by keyword and in textures")
        selected.update({name: bytes(tex) for name, tex in textures.items()})
    changes, donors = prepare_resource_changes(db, replacements, selected, clones)
    overlay.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=overlay.parent, prefix=".carryover-") as work:
        stage = Path(work) / "stage"
        paths, index = _pack(db, stage / RELEASE, changes, donors)
        checked = _verify(db, stage, paths, index, changes, selected, donors)
        if arc_entries:
            files = stage / "entries"
            files.mkdir()
            lines = ["[FileMod]", f"Name={display_name}", "", "[ArcEntries]"]
            for key, payload in sorted(arc_entries.items()):
                name = f"{key:016x}.bin"
                (files / name).write_bytes(payload)
                lines.append(f"0x{key:016x} = entries\\{name}")
            (stage / "filemod.ini").write_text("\n".join(lines) + "\n", encoding="utf-8")
        hashes = {p.relative_to(stage).as_posix(): sha256(p.read_bytes()).hexdigest()
                  for p in sorted(stage.rglob("*")) if p.is_file()}
        if overlay.exists():
            raise FileExistsError(overlay)
        stage.rename(overlay)
    return {"verified_records": checked, "sha256": hashes,
            "ktids": [f"0x{k:08x}" for k in sorted(changes)]}
