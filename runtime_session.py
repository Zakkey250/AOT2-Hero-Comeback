"""Build the AOT3 appearance buffers directly from local AOT2 data."""

import configparser
from hashlib import sha256
import json
import math
import os
from pathlib import Path, PureWindowsPath
import runpy
import shutil
import struct
import sys
import zlib

from appearance_model import hide_stock_cape
from build_head_overlay import aot2_default_save_dir, aot2_selected_slot
from equipment_route import TABLES
from find_installations import AOT2, AOT3, find_installation
from flower_conversion import SOLDIER_MODELS
from runtime_payload import prepare_runtime_payload
from source_avatar import profile
from source_equipment import equipment
from target_archive import BUILD, ArchiveSet, ResourceDB
from target_overlay import FACE_ALBEDO, _record


CONTAINER = 0xFA10C271
RELEASE = Path("asset/fdata/release")
COMPRESSED = 0x400000


class EffectiveAssets:
    def __init__(self, game, folder):
        self.stock = ResourceDB(game)
        self.index = self.stock if game == folder else ResourceDB(folder)
        self.framework_index = None
        if self.index is not self.stock:
            builder = game / "aot3mods/mods/outfit-framework/outfit_framework_build.py"
            framework = runpy.run_path(str(builder))
            if framework.get("VERSION") != "0.5.0":
                raise ValueError("Unsupported Outfit Framework version")
            self.framework_index = framework["Game"](str(folder))
        self.entries = {**self.stock.entries, **self.index.entries}
        self.names = self.stock.names

    def blob(self, key):
        if self.framework_index is not None and self.index.records.get(key) != self.stock.records.get(key):
            return self.framework_index.file(key)
        return self.stock.blob(key)


def _parse_filemod_order(text):
    """Read aot3mods/files/filemods.txt with the Mod Loader's documented rules.

    A line is "Name : 1" (on) or "Name : 0" (off); a leading "-" switches it
    off, "#" starts a comment, and a later line about the same name wins
    without moving the first position. Names match case-insensitively.
    """
    out = []
    for line in (text or "").splitlines():
        line = line.split("#", 1)[0].strip().lstrip("\ufeff").strip()
        if not line:
            continue
        on = True
        if line.startswith("-"):
            on, line = False, line[1:].strip()
        if ":" in line:
            name, value = line.rsplit(":", 1)
            if value.strip() in ("0", "1"):
                on, line = on and value.strip() == "1", name.strip()
        if not line:
            continue
        for row in out:
            if row[0].lower() == line.lower():
                row[1] = on
                break
        else:
            out.append([line, on])
    return out


def _resolve_filemod_order(folders, lines):
    """Folders in filemods.txt order, then unlisted folders (on) in name order."""
    folders = sorted(folders, key=str.lower)
    used, out = set(), []
    for name, on in lines:
        for folder in folders:
            if folder not in used and folder.lower() == name.lower():
                used.add(folder)
                out.append({"name": folder, "on": on, "listed": True})
                break
    out += [{"name": folder, "on": True, "listed": False}
            for folder in folders if folder not in used]
    return out


def active_framework(game):
    files = game / "aot3mods/files"
    if not files.is_dir():
        return game
    # Do not execute the Mod Loader UI's mlui_filemods.py here. Some Mod
    # Loader builds make that file import UI-only helpers (for example
    # modloader_strings), which are not on the embedded Python's sys.path.
    # Parse the one file we need (filemods.txt) with the same rules instead.
    try:
        text = (files / "filemods.txt").read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        text = ""
    order = _parse_filemod_order(text)
    active = [row["name"] for row in _resolve_filemod_order(
        [p.name for p in files.iterdir() if p.is_dir() and not p.name.startswith(".")], order) if row["on"]]
    providers = [name for name in active if name in ("Outfit Framework A", "Outfit Framework B")]
    if len(providers) > 1:
        raise ValueError("Both Outfit Framework providers are active")
    for name in active:
        if name not in providers and any((files / name / RELEASE / filename).is_file()
                for filename in ("root.rdb", "root.rdx", f"0x{CONTAINER:08x}.fdata")):
            raise ValueError(f"{name} supplies an unsupported resource index or the Hero container")
    if not providers:
        return game
    folder = files / providers[0]
    for name in ("rdb", "rdx"):
        if (folder / RELEASE / f"root.{name}").read_bytes() != (folder / f"ofw/ofw_index_{name}.bin").read_bytes():
            raise ValueError("Outfit Framework's effective index is incomplete")
    return folder


def effective_equipment_tables(game, arcs):
    """Read the tables after stock archives and the active File Mods are layered."""
    tables = {}
    for index, (key, width, count) in TABLES.items():
        layers = arcs._reader.layers(str(game), key)
        if not layers:
            raise ValueError(f"Equipment table {key:016x} is missing from the mounted archives")
        data = arcs._reader.decrypt_entry(layers[-1]["raw"], arcs._context)
        if len(data) != width * count:
            raise ValueError(f"Equipment table {key:016x} has an unexpected size")
        tables[index] = data
    return tables


def build_equipment_archive(game, arcs, modified):
    """Write temporary archives for the tables that each archive wins.

    The game mounts the stock archives first and the Mod Loader's virtual
    archives after them. For each of the seven tables, only the archive that
    wins that order is copied and changed. A stock table that an active File Mod
    overrides stays stock, while the mod's other entries and resources remain
    unchanged. The temporary files are generated for this launch under the
    user's LocalAppData and are never written to the game.
    """
    replacements = {}
    for index, table in modified.items():
        key = TABLES[index][0]
        replacements[key] = arcs.mod_entry(index, table, verify=False)[1]
    candidates = []
    known = {}

    def add(path, aliases):
        if not path.is_file():
            return
        normalized = {alias.lower() for alias in aliases}
        if path in known:
            known[path].update(normalized)
            return
        entry = (path, normalized)
        known[path] = entry[1]
        candidates.append(entry)

    for path in sorted((game / "asset/archive").glob("*.arc"), key=lambda entry: entry.name.lower()):
        add(path, [path.name])
    status = game / "aot3_filemods.status.json"
    if status.is_file():
        try:
            info = json.loads(status.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            info = {}
        targets = {}
        for override in info.get("overrides", []):
            target = override.get("target")
            if not target:
                continue
            path = Path(target)
            if path.suffix.lower() != ".arc":
                continue
            requested = PureWindowsPath(override.get("path", "")).name
            if not requested:
                continue
            targets[requested.lower()] = (path, {path.name, requested})
        for name in info.get("archives", []):
            entry = targets.get(name.lower())
            if entry:
                add(*entry)
        if not info.get("archives"):
            for path, aliases in targets.values():
                add(path, aliases)
    tables = {}
    for path, _ in candidates:
        try:
            tables[path] = arcs._reader.arc_table(str(path)) or {}
        except OSError:
            tables[path] = {}
    winners = {}
    for key in replacements:
        winner = None
        for path, _ in candidates:
            if key in tables[path]:
                winner = path
        if winner is not None:
            winners.setdefault(winner, set()).add(key)
    won = set().union(*winners.values()) if winners else set()
    if won != set(replacements):
        missing = ", ".join(f"{key:016x}" for key in sorted(set(replacements) - won))
        raise ValueError(f"No mounted archive supplies the equipment table(s) {missing}")
    groups = []
    for path, aliases in candidates:
        if path not in winners:
            continue
        data = path.read_bytes()
        selected = {key: replacements[key] for key in winners[path]}
        patched, found = ArchiveSet.patch_archive_data(data, selected)
        if found != set(winners[path]):
            raise ValueError(f"Equipment tables were not all found in {path.name}")
        groups.append((sorted(aliases), patched))
    if not groups:
        raise ValueError("No mounted archive contains the equipment tables")
    local = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local"))
    root = local / "AOT2HeroComeback" / "RuntimeCache"
    root.mkdir(parents=True, exist_ok=True)
    current = str(os.getpid())
    for child in root.iterdir():
        if child.is_dir() and child.name != current:
            shutil.rmtree(child, ignore_errors=True)
    run = root / current
    shutil.rmtree(run, ignore_errors=True)
    run.mkdir(parents=True, exist_ok=True)
    manifest = bytearray(b"AOT2RED1")
    manifest += struct.pack("<I", len(groups))
    for index, (aliases, payload) in enumerate(groups):
        target = run / f"{index:02d}_{Path(aliases[0]).name}"
        target.write_bytes(payload)
        manifest += struct.pack("<I", len(aliases))
        for alias in aliases:
            encoded = alias.encode("utf-8")
            manifest += struct.pack("<I", len(encoded)) + encoded
        encoded = str(target).encode("utf-8")
        manifest += struct.pack("<I", len(encoded)) + encoded
    return bytes(manifest)


def stream_bytes(aot2, aot3, selected, *, hide_cape_at_hq=False, save_dir=None, slot=None, import_equipment=True):
    if sha256((aot3 / "AOT3.exe").read_bytes()).hexdigest() != BUILD:
        raise ValueError("Unsupported Steam AOT3 executable")
    provider = active_framework(aot3)
    assets = EffectiveAssets(aot3, provider)
    equipped = None
    equipment_tables = None
    arcs = None
    equipment_error = None
    if import_equipment:
        source_slot = selected["slot"] if slot is None else slot
        source_dir = Path(save_dir) if save_dir else aot2_default_save_dir()
        try:
            equipped = equipment(aot2, source_dir, source_slot)
            arcs = ArchiveSet(aot3)
            equipment_tables = effective_equipment_tables(aot3, arcs)
        except Exception as error:
            equipment_error = f"{type(error).__name__}: {error}"
            equipped = None
            equipment_tables = None
            arcs = None
    build_archive = None
    if arcs is not None:
        def build_archive(tables):
            return build_equipment_archive(aot3, arcs, tables)
    payload = prepare_runtime_payload(aot2, assets, selected, equipped=equipped,
                                      equipment_tables=equipment_tables, strict_equipment=False,
                                      archive_builder=build_archive)
    equipment_error = payload.equipment_error or equipment_error
    equipment_archive = payload.equipment_archive
    index = assets.index
    rdx = (index.root / "root.rdx").read_bytes()
    mounts = list(struct.iter_unpack("<HHI", rdx))
    new_index = max((number for number, _, _ in mounts), default=-1) + 1
    if any(name == CONTAINER for _, _, name in mounts) or new_index >= 0x10000:
        raise ValueError("The memory container identifier is already in use")
    rdx += struct.pack("<HHI", new_index, 0xFFFF, CONTAINER)
    records = dict(index.records)
    container = bytearray(struct.pack("<8sQ", b"PDRK0000", 16))
    hq_models = bytearray()
    for key, payload_bytes in sorted(payload.resources.items()):
        donor = payload.donor_ids.get(key, key if key in index.records else FACE_ALBEDO)
        template = bytearray(index.records[donor])
        if (struct.unpack_from("<Q", template, 16)[0] != 13 or
                template[52:-13] != assets.stock.records[donor][52:-13]):
            raise ValueError(f"Unsupported resource locator for {donor:#x}")
        raw = _record(assets.stock, donor, key, payload_bytes)
        container.extend(bytes(-len(container) % 16))
        if hide_cape_at_hq and key in SOLDIER_MODELS:
            hidden = hide_stock_cape(payload_bytes, key)
            if len(hidden) != len(payload_bytes) or hidden == payload_bytes:
                raise ValueError(f"Invalid headquarters cape variant for {key:#x}")
            head = bytearray(raw[:-len(payload_bytes)])
            struct.pack_into("<I", head, 48, zlib.crc32(hidden))
            hq_models.extend(struct.pack("<QQ", len(container), len(raw)))
            hq_models.extend(head)
            hq_models.extend(hidden)
        struct.pack_into("<Q", template, 24, len(payload_bytes))
        struct.pack_into("<I", template, 36, key)
        flags, = struct.unpack_from("<I", template, 44)
        struct.pack_into("<I", template, 44, flags & ~COMPRESSED)
        struct.pack_into("<HIIHB", template, len(template) - 13,
                         0x0401, len(container), len(raw), new_index, 0)
        records[key] = bytes(template)
        container.extend(raw)
    rdb = bytearray(index.header)
    struct.pack_into("<I", rdb, 16, len(records))
    for key in sorted(records):
        record = records[key]
        rdb.extend(record)
        rdb.extend(bytes(-len(record) % 4))
    if equipment_error:
        equipment_status = f"gear unavailable: {equipment_error[:180]}"
    elif equipment_archive:
        equipment_status = "gear " + ", ".join(payload.equipment.values())
    elif not import_equipment:
        equipment_status = "gear disabled"
    else:
        equipment_status = "gear not found"
    report = (f"AOT2 slot {selected['slot']:04d}; {len(payload.resources)} resources; "
              f"index from {provider.name}; HQ cape {'hidden' if hide_cape_at_hq else 'visible'}; "
              f"{equipment_status}")
    return bytes(rdb), rdx, bytes(container), equipment_archive, bytes(hq_models), report


def _add_mod_paths(game):
    """Make sibling helper modules importable from the Mod Loader's mod folders.

    Some Mod Loader / Game State / Outfit Framework files import helper modules
    that sit in their own aot3mods/mods/<mod> directory. Our embedded Python's
    sys.path contains only the private runtime folders, so add the mod folders
    before any of those modules are executed.
    """
    mods_root = game / "aot3mods/mods"
    if mods_root.is_dir():
        for sub in sorted(mods_root.iterdir()):
            if sub.is_dir() and str(sub) not in sys.path:
                sys.path.append(str(sub))


BODY_SLIDERS = {"width": "0x9c", "chest": "0xa0", "arm": "0xa8", "height": "0xac", "leg": "0xb0"}


def _body_overrides(options):
    """Return the ordered nonblank [BodyOverride] values keyed by slider name."""
    applied = {}
    if not options.has_section("BodyOverride"):
        return applied
    for name in BODY_SLIDERS:
        text = options.get("BodyOverride", name, fallback="").strip()
        if not text:
            continue
        try:
            value = float(text)
        except ValueError:
            raise ValueError(f"BodyOverride {name} must be a number such as 0.9") from None
        # AOT2's saved height range tops out at 1.2. A report of 1.7 glitched the
        # whole character, so keep height stricter while the other body sliders
        # retain the wider 0.5-2.0 range accepted by the reporter's patch.
        upper = 1.2 if name == "height" else 2.0
        if not math.isfinite(value) or not 0.5 <= value <= upper:
            raise ValueError(f"BodyOverride {name} must be between 0.5 and {upper:g}")
        applied[name] = value
    return applied


def _body_report(selected, overrides):
    """Append the numeric body sliders and any INI overrides to the runtime report."""
    text = "; body " + ", ".join(
        f"{name}={selected['sliders'][key]:.3f}"
        for name, key in BODY_SLIDERS.items() if selected["sliders"].get(key) is not None)
    if overrides:
        text += " (override: " + ", ".join(f"{name}={value:g}" for name, value in overrides.items()) + ")"
    return text


def prepare_for_game(game_path):
    """Called once by the in-process DLL without a shell or temporary files."""
    game = Path(game_path)
    _add_mod_paths(game)
    options = configparser.ConfigParser(interpolation=None)
    options.read(game / "plugins/HeroComebackRuntime.ini", encoding="utf-8-sig")
    folder = options.get("AOT2", "GameDirectory", fallback="").strip()
    aot2 = find_installation(AOT2, Path(folder) if folder else None).root
    save = options.get("AOT2", "SaveDirectory", fallback="").strip()
    slot = options.get("AOT2", "Slot", fallback="").strip()
    slot = int(slot) if slot else aot2_selected_slot()
    selected = profile(aot2, Path(save) if save else aot2_default_save_dir(), slot)
    overrides = _body_overrides(options)
    if overrides:
        selected = dict(selected)
        selected["sliders"] = dict(selected["sliders"])
        for name, value in overrides.items():
            selected["sliders"][BODY_SLIDERS[name]] = value
    hide_cape = options.getboolean("Appearance", "HideCapeAtHeadquarters", fallback=True)
    import_equipment = options.getboolean("Equipment", "ImportEquipment", fallback=True)
    result = list(stream_bytes(aot2, game, selected, hide_cape_at_hq=hide_cape, save_dir=save, slot=slot,
                               import_equipment=import_equipment))
    result[-1] += _body_report(selected, overrides)
    return tuple(result)
