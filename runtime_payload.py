"""Prepare Hero Comeback resources for a runtime loader without an output folder."""

from dataclasses import dataclass, field
from pathlib import Path

from build_appearance_overlay import equipment_converter, prepare_appearance
from equipment_route import TABLES, prepare_equipment_route
from target_overlay import prepare_resource_changes


@dataclass(frozen=True)
class EquipmentRowChange:
    table: int
    offset: int
    before: bytes
    after: bytes


@dataclass(frozen=True)
class RuntimePayload:
    resources: dict[int, bytes]
    donor_ids: dict[int, int]
    equipment_rows: tuple[EquipmentRowChange, ...]
    equipment_tables: dict[int, bytes] = field(default_factory=dict)
    equipment_archive: bytes = b""
    equipment_error: str | None = None
    equipment: dict[str, str] = field(default_factory=dict)


def prepare_runtime_payload(aot2: Path, assets, selected: dict, *, equipped=None, equipment_tables=None,
                            strict_equipment=True, archive_builder=None):
    """Use the supplied AOT3 assets and, for gear, its already decoded tables.

    An in-game loader can supply the effective resource view and table snapshots
    after other installed mods have loaded. This function owns its output bytes
    and leaves the data supplied by the caller untouched.

    With strict_equipment=False, an unsupported AOT2 loadout leaves appearance
    conversion intact and returns the reason in equipment_error.
    """
    if (equipped is None) != (equipment_tables is None):
        raise ValueError("Equipment conversion requires both the AOT2 loadout and decoded AOT3 tables")

    texture_cache = {}
    appearance, textures, _ = prepare_appearance(aot2, assets, selected, simulate_cloth=True, stock_cape=True,
                                                 texture_cache=texture_cache)
    resources = dict(appearance)
    clones = None
    rows = []
    editable = {}
    equipment = {}
    archive = b""
    error = None
    prepared = False
    if equipped is not None:
        try:
            convert = equipment_converter(aot2, assets, equipped, texture_cache=texture_cache)
            gear_resources, clones, editable = prepare_equipment_route(assets, equipment_tables, convert)
            resources.update(gear_resources)
            for index, table in editable.items():
                _, width, count = TABLES[index]
                for offset in range(0, width * count, width):
                    end = offset + width
                    before = bytes(equipment_tables[index][offset:end])
                    after = bytes(table[offset:end])
                    if before != after:
                        rows.append(EquipmentRowChange(index, offset, before, after))
            if archive_builder is not None:
                archive = archive_builder(editable)
            equipment = {role: part["equipment_name"] for role, part in equipped["parts"].items()}
            resources, donors = prepare_resource_changes(assets, resources, textures, clones)
            prepared = True
        except Exception as exception:
            if strict_equipment:
                raise
            error = f"{type(exception).__name__}: {exception}"
            resources = dict(appearance)
            clones = None
            rows = []
            editable = {}
            equipment = {}
            archive = b""
    if not prepared:
        resources, donors = prepare_resource_changes(assets, resources, textures, clones)
    tables = {index: bytes(table) for index, table in editable.items()}
    return RuntimePayload(resources, donors, tuple(rows), tables, archive, error, equipment)
