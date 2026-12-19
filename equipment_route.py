"""Give actor kind 98 private models while preserving the AOT3 equipment states."""

import struct

from target_archive import ArchiveSet
from target_overlay import CHARACTER_EDITOR, FACE_REF, _idok, _ktid
from flower_conversion import u32


COMMON = 0x2082AD97
FIELD = 0x97485E9B
PARTS = ("Sword", "Grip", "Panel", "Fan", "Launcher", "Cylinder", "Sheath")
ORIGINAL = (0, 29, 58, 87, 116, 145, 174)
PRIVATE = (17, 45, 74, 103, 132, 162, 191)
CHARACTERS = (1784, 1812, 1841, 1870, 1928, 1958, 2016)
MODELS = (57, 58, 59, 60, 61, 62, 75)
KIND, CONFIG, SET = 98, 450, 2

# data0.arc table identity and row width in Steam build 26917873.
TABLES = {
    164: (0xF970955133D3D0C0, 36, 1150),
    166: (0xD2BEBA4EF1D84D5D, 16, 1222),
    182: (0xC5F698C753B1B585, 20, 451),
    187: (0x3D822EE4755B8D89, 24, 100),
    263: (0x84B4F8B11BC2E7AF, 68, 237),
    421: (0xF1542C7DB0CB9F1B, 120, 2109),
    438: (0xF0F8E60E67F94DC8, 10, 3),
}


def _slice(buf, width, row):
    return buf[width * row:width * (row + 1)]


def _at(buf, offset, width=2):
    return int.from_bytes(buf[offset:offset + width], "little")


def _put(buf, offset, value, width=4):
    buf[offset:offset + width] = value.to_bytes(width, "little")


class ObjectDB:
    def __init__(self, blob):
        self.blob = blob
        self.rows = {k: (p, n, b, u32(blob, p + 16)) for k, p, n, b in _idok(blob)}
        self.added = {}

    def record(self, key, category):
        start, size, payload, kind = self.rows[key]
        if kind != category:
            raise ValueError(f"Unexpected AOT3 object type for {key:#x}")
        return self.blob[start:start + size], payload - start

    def add(self, key, donor, category):
        if key in self.rows or key in self.added:
            raise ValueError("Private AOT3 object ID already exists")
        row, offset = self.record(donor, category)
        row = bytearray(row)
        _put(row, 12, key)
        self.added[key] = row
        return row, offset

    def pack(self):
        header = bytearray(self.blob[:u32(self.blob, 8)])
        data = bytearray()
        for key in sorted(self.rows.keys() | self.added.keys()):
            if key in self.added:
                copy = self.added[key]
                data.extend(copy)
                data.extend(bytes(-len(copy) % 4))
            else:
                start, size, _, _ = self.rows[key]
                data.extend(self.blob[start:start + ((size + 3) & ~3)])
        _put(header, 16, len(self.rows) + len(self.added))
        _put(header, 24, len(header) + len(data))
        result = bytes(header + data)
        if set(self.rows) | set(self.added) != {i for i, _, _, _ in _idok(result)}:
            raise ValueError("Equipment object database does not round trip")
        return result


def _private_id(part, suffix):
    return _ktid(f"AOT2Carryover_M0570_{part}_{suffix}")


def _new_route(tables):
    kinds, models, profiles, defaults, parts, characters, sets = (tables[k] for k in TABLES)
    if (kinds[36 * KIND + 0x1C] != 99 or 98 in kinds[0x1C::36]
            or defaults[98 * 24:99 * 24] != b"\xff" * 24
            or bytes(defaults[99 * 24:]) != b"\0\0" + b"\xff" * 22
            or CONFIG in (v for (v,) in struct.iter_unpack("<H", defaults))
            or profiles[CONFIG * 20 + 0x0D] != 0 or profiles[0x0D] != 0
            or SET in profiles[0x0D::20] or tuple(sets[2:9]) != ORIGINAL
            or sets[SET * 10:SET * 10 + 9] != b"\xff" * 9):
        raise ValueError("Stock linked equipment configuration changed")
    kinds[36 * KIND + 0x1C] = 98
    _put(defaults, 98 * 24, CONFIG, 2)
    profiles[CONFIG * 20:(CONFIG + 1) * 20] = profiles[:20]
    profiles[CONFIG * 20 + 0x0D] = SET
    sets[SET * 10:(SET + 1) * 10] = sets[:10]
    sets[SET * 10 + 2:SET * 10 + 9] = bytes(PRIVATE)
    region = 12
    for src, dst, actor_model, model in zip(ORIGINAL, PRIVATE, CHARACTERS, MODELS):
        first = _at(parts, src * 68 + 0x2A)
        original_model = _at(characters, first * 120 + 0x66)
        if (any(dst in sets[i + 2:i + 9] for i in range(0, SET * 10, 10))
                or any(_at(parts, dst * 68 + o) != 0xFFFF for o in (0x2A, 0x2C))
                or any(_at(parts, i * 68 + o) == actor_model for i in range(237) for o in (0x2A, 0x2C))
                or any(_at(kinds, i * 36 + 0x0A) == actor_model for i in range(1150))
                or _at(characters, actor_model * 120 + 0x66) != 0xFFFF
                or any(_at(characters, i * 120 + 0x66) == model for i in range(2109))
                or any(_slice(models, 16, model)[:region])):
            raise ValueError("Reserved equipment table row is in use")
        parts[dst * 68:(dst + 1) * 68] = _slice(parts, 68, src)
        _put(parts, dst * 68 + 0x2A, actor_model, 2)
        characters[actor_model * 120:(actor_model + 1) * 120] = _slice(characters, 120, first)
        _put(characters, actor_model * 120 + 0x66, model, 2)
        models[model * 16:(model + 1) * 16] = _slice(models, 16, original_model)
        yield original_model, model


def prepare_equipment_route(db, stock_tables, convert):
    """Prepare equipment resources and copies of the supplied decoded tables."""
    tables = {}
    for i, (_, width, count) in TABLES.items():
        data = stock_tables[i]
        if len(data) != width * count:
            raise ValueError(f"Unexpected AOT3 equipment table {i}")
        tables[i] = bytearray(data)
    common, field, editor = (ObjectDB(db.blob(k)) for k in (COMMON, FIELD, CHARACTER_EDITOR))
    clones = {}

    def clone(key, donor, payload):
        if key in clones or key in db.entries or key in db.names:
            raise ValueError("Private AOT3 equipment resource ID is already in use")
        clones[key] = donor, payload

    for part, (src, dest) in zip(PARTS, _new_route(tables), strict=True):
        a, b = struct.unpack_from("<II", tables[166], src * 16)
        first, _ = common.record(a, 0xD186CEEB)
        obj = u32(first, 0x6C)
        second, _ = common.record(obj, 0xC4B9B28D)
        lod = u32(second, 0x4A4)
        near, _ = field.record(b, 0xC4B9B28D)
        first_mesh = u32(near, 0x3FC)
        distances, at = editor.record(lod, 0x7EDA1FC0)
        original_lods = struct.unpack_from("<4I", distances, at)
        if original_lods[0] != first_mesh or len(distances) != at + 16:
            raise ValueError(f"Unexpected AOT3 equipment LODs for {part}")
        all_lods = {}
        for level, record in enumerate(original_lods):
            if record in all_lods:
                continue
            group = f"LOD{level}"
            edited, pos = editor.add(_private_id(part, group), record, 0xD40B3C8F)
            all_lods[record] = _private_id(part, group)
            model = u32(edited, pos)
            tex_link = u32(edited, pos + 8)
            ref, start = editor.record(tex_link, 0x3059B9C3)
            tex_key = u32(ref, start)
            table = bytearray(db.blob(tex_key))
            if [i for i, _ in struct.iter_unpack("<II", table)] != list(range(len(table) // 8)):
                raise ValueError(f"Non-contiguous texture bindings in {part}")
            assigned = {}

            def add_map(label, image):
                if label not in assigned:
                    texture = _private_id(part, f"map_{label}")
                    reference = _private_id(part, f"ref_{label}")
                    if texture not in clones:
                        template, _ = editor.record(FACE_REF, 0xFF7DBFD4)
                        original = u32(template, 48)
                        copy, payload = editor.add(reference, FACE_REF, 0xFF7DBFD4)
                        _put(copy, payload, texture)
                        clone(texture, original, image)
                    assigned[label] = len(table) // 8
                    table.extend(struct.pack("<II", assigned[label], reference))
                return assigned[label]

            clone(_private_id(part, f"{group}_mesh"), model, convert(part, db.blob(model), add_map))
            _put(edited, pos, _private_id(part, f"{group}_mesh"))
            if assigned:
                _put(edited, pos + 8, _private_id(part, f"{group}_texture_link"))
                link, start = editor.add(_private_id(part, f"{group}_texture_link"), tex_link, 0x3059B9C3)
                _put(link, start, _private_id(part, f"{group}_texture_table"))
                clone(_private_id(part, f"{group}_texture_table"), tex_key, bytes(table))
        lod_copy, at = editor.add(_private_id(part, "lod_set"), lod, 0x7EDA1FC0)
        struct.pack_into("<4I", lod_copy, at, *(all_lods[record] for record in original_lods))
        first_copy, _ = common.add(_private_id(part, "object"), a, 0xD186CEEB)
        _put(first_copy, 0x6C, _private_id(part, "subobject"))
        second_copy, _ = common.add(_private_id(part, "subobject"), obj, 0xC4B9B28D)
        _put(second_copy, 0x4A4, _private_id(part, "lod_set"))
        near_copy, _ = field.add(_private_id(part, "field_object"), b, 0xC4B9B28D)
        _put(near_copy, 0x3FC, all_lods[first_mesh])
        struct.pack_into("<II", tables[166], dest * 16,
                         _private_id(part, "object"), _private_id(part, "field_object"))
    replacements = {COMMON: common.pack(), FIELD: field.pack(), CHARACTER_EDITOR: editor.pack()}
    return replacements, clones, tables


def build_equipment_route(game, db, convert):
    """Build the existing File Mod representation of the equipment changes."""
    arcs = ArchiveSet(game)
    stock_tables = {i: arcs.entry(0, i, expected_hash=key) for i, (key, _, _) in TABLES.items()}
    replacements, clones, tables = prepare_equipment_route(db, stock_tables, convert)
    arc_entries = dict(arcs.mod_entry(i, bytes(data)) for i, data in tables.items())
    return replacements, clones, arc_entries
