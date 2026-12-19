"""Resolve the selected AOT2 Final Battle blade loadout, without exporting assets.

Each entry in equipment(...)["parts"] is accepted by source_parts.read_part.
Save offsets in the result include the four-byte checksum/seed header.
"""

from hashlib import sha256
from pathlib import Path
from struct import unpack_from

if __package__:
    from .inspect_source import LAYOUTS, decode_body
    from .source_catalog import Catalog, PATCH, _checked, _u16, _u32, record
else:
    from inspect_source import LAYOUTS, decode_body
    from source_catalog import Catalog, PATCH, _checked, _u16, _u32, record


_EQUIPMENT_TABLE = "00c1be986438c67e5f896a82c2efd48f1c39ae811eb89d7654117d862bf6764a"
_EQUIPMENT_NAMES = "4568f20248d4ee87b895cdbbb5c5e1a6d02f308dac7f34905d1f456926432ce1"
# Ordered as the three selectors in the PK player row at +4, +5, +6.
# Each tuple is (role, model descriptor category, JP localization bank).
_ROLES = (("blade", 1807, 2), ("scabbard", 1302, 4), ("gear", 1819, 6))
_SLOTS = 99
_ITEM_SIZE = 64


def _loadout(body: bytes) -> tuple[int, int, list[dict]]:
    # B79600 first consumes the legacy snapshot via BA4150. Its inventory
    # is not the active one. The following 16-byte header precedes the
    # shared save (BA1990, B90070). Exclude the checksum/seed from indexes.
    header = 0x61C + 0x114740 - 4
    if (_u32(body, header + 4) or _u32(body, header + 12)
            or _u32(body, header + 8) != 0x160600):
        raise ValueError("unsupported AOT2 PK game data header")
    shared = header + 16
    # 10236B7 -> B8EDD0 -> 119E90: party member zero selects a character.
    # The shared block has 0x400 + 0x1E750 + 0x180 bytes, followed by
    # 47 legacy character rows (B946E0), then 128 bytes before B905C0.
    character = body[shared + 0x1EB50]
    inventory = shared + 0x1ECD0 + 47 * 0xE0 + 0x80
    if character >= 70:
        raise ValueError(f"invalid AOT2 PK equipment character {character}")
    # B796F3 / B79540: avatar, PK progress, then 70 serialized player
    # rows. B83170 copies 0x50 + 0x30 + 0x80 bytes per row, no vtable.
    avatar = LAYOUTS[0].name_offset - 0x1A0 - 4
    player = avatar + 0x2E0 + 0xC90 + character * 0x100
    if body[player] != character:
        raise ValueError("AOT2 PK equipment character row mismatch")
    result = []
    for bank, (role, _, _) in enumerate(_ROLES):
        # 1022CE9 queries 1139E0/1139D0/1139C0 for the slot, then
        # B7EC40/B7E7E0/B7E3B0 delegate to the *shared* inventory.
        # 116290/1161C0/1160F0 read signed IDs at 64-byte intervals.
        selector = player + 4 + bank
        index = body[selector]
        if index >= _SLOTS:
            raise ValueError(f"{role}: invalid equipped AOT2 inventory slot {index}")
        item = inventory + (bank * _SLOTS + index) * _ITEM_SIZE
        item_id, level, extended = unpack_from("<bBB", body, item)
        if item_id < 0:
            raise ValueError(f"{role}: empty equipped AOT2 inventory slot {index}")
        # 116250 clamps the reinforcement counter using the next byte.
        result.append(dict(equipment_id=item_id, inventory_slot=index,
                           slot_save_offset=selector + 4, item_save_offset=item + 4,
                           reinforcement=min(level, 198 if extended else 99),
                           reinforcement_extended=bool(extended)))
    return character, player + 4, result


def _name(names: bytes, bank: int, item_id: int) -> str:
    start = _u32(names, 4 + 4 * bank)
    if item_id >= _u32(names, start):
        raise ValueError("missing JP equipment name")
    offset, size = unpack_from("<II", names, start + 4 + item_id * 8)
    return names[start + offset:start + offset + size - 1].decode("utf-8")


def _part(catalog: Catalog, table: bytes, names: bytes, bank: int, item: dict) -> dict:
    role, category, name_bank = _ROLES[bank]
    item_id = item["equipment_id"]
    # C61608 and B56290..B5633A take the first u16 of each runtime row.
    # All three packed PATCH records use 112 bytes (the first bank
    # expands to 116 at runtime). +19 repeats the ID, +20 is FF for gaps.
    row = (128 * bank + item_id) * 112
    if not 0 <= item_id < 128 or table[row + 19] != item_id or table[row + 20] == 255:
        raise ValueError(f"{role}: unavailable AOT2 equipment {item_id}")
    model_id = _u16(table, row)
    # Same compact model descriptor layout as Catalog.part (RVA C8FFB9).
    desc_id = model_id if model_id < 0x4BC else model_id - 0xB4
    desc = 16 + desc_id * 1152
    if (desc_id >= _u32(catalog.descriptors, 0)
            or _u16(catalog.descriptors, desc + 18) != category
            or _u16(catalog.descriptors, desc + 22) not in (model_id, 0xFFFF)):
        raise ValueError(f"{role}: unexpected AOT2 model descriptor {model_id}")
    model, rva = catalog.models[model_id]
    archive, number = catalog.location(model)
    data = record(catalog.folder / archive, number)
    if b"_M1G7300" not in data or b"GM1G4400" not in data:
        raise ValueError(f"{role}: missing AOT2 equipment geometry")
    texture = _u16(catalog.descriptors, desc + 60)
    if texture >= len(catalog.textures):
        raise ValueError(f"{role}: missing AOT2 texture {texture}")
    tex_archive, tex_number = catalog.location(catalog.textures[texture])
    g1t = record(catalog.folder / tex_archive, tex_number)
    if g1t[:8] != b"GT1G0600":
        raise ValueError(f"{role}: missing AOT2 equipment textures")
    return {
        **item, "equipment_name": _name(names, name_bank, item_id),
        "equipment_table_offset": row, "id": model_id,
        "label": catalog.labels[model_id].split(",", 1)[1].strip(),
        "model_lookup_rva": rva, "model_archive": archive, "model_index": number,
        "model_sha256": sha256(data).hexdigest(), "texture_id": texture,
        "texture_archive": tex_archive, "texture_index": tex_number,
        "texture_sha256": sha256(g1t).hexdigest(),
    }


def equipment(install: Path, save_dir: Path, slot: int = 0) -> dict:
    """Return the PK player's blade, scabbard and gear, independent of gun loadout."""
    if not 0 <= slot <= 9999:
        raise ValueError("invalid AOT2 slot")
    layout = LAYOUTS[0]
    with (save_dir / layout.filename.format(slot=slot)).open("rb") as source:
        save = source.read(max(layout.sizes) + 1)
    if len(save) not in layout.sizes:
        raise ValueError("unsupported AOT2 PK save size")
    character, start, items = _loadout(decode_body(save, layout))
    catalog = Catalog(install)
    table = _checked(record(catalog.folder / PATCH, catalog.overrides[9]),
                     _EQUIPMENT_TABLE, "equipment table")
    names = _checked(record(catalog.folder / "REGION/LINKDATA_REGION_EDEN_JP.BIN", 6),
                     _EQUIPMENT_NAMES, "equipment localization")
    parts = {role: _part(catalog, table, names, bank, items[bank])
             for bank, (role, _, _) in enumerate(_ROLES)}
    return {"build": 4403644, "slot": slot, "character_id": character,
            "record_start": start, "parts": parts}
