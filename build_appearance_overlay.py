"""Build an AOT3 appearance overlay from the character selected in AOT2."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path

from appearance_cloth import cloth_geometry
from appearance_model import AppearanceDraw, assemble_model
from appearance_skin import avatar_adjustments, world_poses
from appearance_textures import convert_eye_texture, convert_texture, dye_stock_cape, palette_for_draw
from build_head_overlay import aot2_default_save_dir, aot2_selected_slot
from find_installations import AOT2, AOT3, find_installation
from flower_conversion import SOLDIER_MODELS
from source_avatar import profile
from source_parts import read_part
from target_archive import BUILD, ResourceDB
from target_overlay import render_group_changes, slots_for_parts, write_overlay


def prepare_appearance(aot2, db, selected, *, simulate_cloth=False, stock_cape=False, texture_cache=None):
    """Convert the selected model, render groups, and textures without writing files."""
    if texture_cache is None:
        texture_cache = {}
    textures = {}
    draws = []
    limitations = []
    cloth_draws = 0
    adjustments = avatar_adjustments(selected.get("sliders", {}), selected["gender"])
    source_parts = selected["parts"].copy()
    cape_dye = None
    if stock_cape:
        cape_palette = selected["palettes"]["cape"]
        if source_parts.pop("cape", None) is not None and cape_palette["selection"] != 0:
            cape_dye = cape_palette["swatch"]
            textures["stock_cape_dye"] = dye_stock_cape(db, cape_dye)
    for role, asset in source_parts.items():
        part, files = read_part(aot2, asset)
        skeleton = part["skeleton"]["joints"]
        poses = world_poses(skeleton)
        custom_poses = world_poses(skeleton, adjustments=adjustments)
        # AOT2 renders the first two body components and picks the third or
        # fourth according to whether the jacket is enabled (RVA 98936F).
        body_components = (0, 1, 2 if "jacket" in selected["parts"] else 3)
        for component_number, component in enumerate(part["models"]):
            if role == "body" and component_number not in body_components:
                continue
            for draw_number, mesh in enumerate(component["meshes"]):
                label = f"{role} [{component_number}:{draw_number}]"
                cloth = cloth_geometry(files["model.bin"], component, mesh) if mesh["bindings"] else None
                if not mesh["bindings"] or (mesh["attributes"].get(0, (None, None))[1] != 2 and cloth is None):
                    limitations.append(f"{label}: simulation vertex layout or no render texture")
                    continue
                if role == "eye" and component_number == 0 and draw_number == 1 and mesh["flags"] == 61:
                    continue  # The verified source highlight is composited into the iris albedo.
                if mesh["flags"] == 61:
                    limitations.append(f"{label}: transparent effect uses an AOT2 shader")
                    continue
                by_use = {}
                color_bank = palette_for_draw(part, files, component_number, draw_number)
                palette = selected["palettes"][color_bank]["adjustments"] if color_bank else None
                for slot, _, use, subtype, _, _ in mesh["bindings"]:
                    source_texture = part["textures"][slot]
                    if use not in (1, 3, 5) or (use == 3 and source_texture["type"] != 0x5B):
                        continue
                    bank = color_bank if use == 1 else None
                    packed_normal = use == 3 and subtype == 0
                    suffix = f"_{bank}" if bank else "_normal" if packed_normal else ""
                    ident = f"{role}_{slot}{suffix}"
                    if ident not in textures:
                        if role == "eye" and component_number == draw_number == 0 and use == 1:
                            textures[ident] = convert_eye_texture(db, part, files, adjustments=palette)
                        else:
                            textures[ident] = convert_texture(db, files["textures.g1t"], source_texture,
                                                              adjustments=palette if bank else None, normal=packed_normal,
                                                              cache=texture_cache)
                    by_use[use] = ident
                if 1 not in by_use:
                    raise ValueError(f"{label}: missing AOT2 albedo binding")
                skin = color_bank == "skin" and role in ("body", "inner", "jacket")
                draws.append(AppearanceDraw(role, files["model.bin"], component, mesh, skeleton, poses,
                                            custom_poses, by_use, cloth=cloth, exposed_skin=skin))
                cloth_draws += cloth is not None
    if {part.role for part in draws} != set(source_parts):
        raise ValueError("At least one selected appearance part has no transferable geometry")
    orders = slots_for_parts(*textures)
    models = {}
    collapsed = defaultdict(set)
    for key in SOLDIER_MODELS:
        lookup = {name: slots[key] for name, slots in orders.items()}
        models[key], fallback = assemble_model(db.blob(key), key, draws, lookup, simulate_cloth=simulate_cloth,
                                               stock_cape=stock_cape)
        for role, joints in fallback.items():
            collapsed[role].update(joints)
    replacements = models | render_group_changes(db, models)
    report = {
        "gender": selected["gender"], "slot": selected["slot"],
        "parts": {role: part["id"] for role, part in source_parts.items()},
        **({"stock_cape": True, "cape_dye_swatch": cape_dye} if stock_cape else {}),
        "converted_draws": len(draws), "source_cloth_draws": cloth_draws,
        "native_cloth_nearby": simulate_cloth,
        "textures": len(textures), "skipped_draws": limitations,
        "substituted_joints": {role: sorted(ids) for role, ids in collapsed.items() if ids},
    }
    return replacements, textures, report


def equipment_converter(aot2, db, equipped, *, texture_cache=None):
    from equipment_model import assemble_equipment

    if texture_cache is None:
        texture_cache = {}
    gear = {role: read_part(aot2, entry) for role, entry in equipped["parts"].items()}
    roles = {"Sword": "blade", "Grip": "blade", "Cylinder": "scabbard", "Sheath": "scabbard",
             "Panel": "blade", "Fan": "gear", "Launcher": "gear"}

    def convert(part, stock, add_map):
        info, files = gear[roles[part]]
        return assemble_equipment(db, stock, part, info, files, add_map, texture_cache=texture_cache)

    return convert


def build_profile(aot2, aot3, output, selected, *, equipped=None, simulate_cloth=False, stock_cape=False,
                  display_name="AOT2 Carryover"):
    output = output.resolve()
    if output.exists() or any(output.is_relative_to(root.resolve()) for root in (aot2, aot3)):
        raise ValueError("Choose a new output folder outside both games")
    db = ResourceDB(aot3)
    texture_cache = {}
    replacements, textures, report = prepare_appearance(aot2, db, selected, simulate_cloth=simulate_cloth,
                                                         stock_cape=stock_cape, texture_cache=texture_cache)
    overlay_options = {}
    if equipped is not None:
        from equipment_route import build_equipment_route

        convert = equipment_converter(aot2, db, equipped, texture_cache=texture_cache)
        resources, clones, entries = build_equipment_route(aot3, db, convert)
        replacements.update(resources)
        overlay_options.update(clones=clones, arc_entries=entries)
    result = write_overlay(aot3, output, replacements, textures=textures, display_name=display_name, **overlay_options)
    report["records_verified"] = result["verified_records"]
    if equipped is not None:
        report["equipment"] = {role: part["equipment_name"] for role, part in equipped["parts"].items()}
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new overlay directory outside both games and saves")
    parser.add_argument("--steam-dir", type=Path)
    parser.add_argument("--aot2-dir", type=Path)
    parser.add_argument("--aot3-dir", type=Path)
    parser.add_argument("--save-dir", type=Path)
    parser.add_argument("--slot", type=int)
    parser.add_argument("--name", default="AOT2 Carryover", help="display name for the generated file mod")
    parser.add_argument("--equipment", action="store_true", help="include the linked avatar's equipped gear")
    parser.add_argument("--cloth", action="store_true", help="bind nearby cape and clothes to AOT3 cloth simulation")
    parser.add_argument("--stock-cape", action="store_true", help="use the AOT3 cape and apply only a saved custom dye")
    args = parser.parse_args()
    try:
        aot2 = find_installation(AOT2, args.aot2_dir, args.steam_dir)
        aot3 = find_installation(AOT3, args.aot3_dir, args.steam_dir)
        if sha256(aot3.executables[0].read_bytes()).hexdigest() != BUILD:
            raise ValueError("This builder requires AOT3 Steam build 26917873")
        save_dir = args.save_dir or aot2_default_save_dir()
        if args.output.resolve().is_relative_to(save_dir.resolve()):
            raise ValueError("Choose a new output folder outside the source save directory")
        slot = aot2_selected_slot() if args.slot is None else args.slot
        selected = profile(aot2.root, save_dir, slot)
        equipped = None
        if args.equipment:
            from source_equipment import equipment
            equipped = equipment(aot2.root, save_dir, slot)
        report = build_profile(aot2.root, aot3.root, args.output, selected, equipped=equipped,
                               simulate_cloth=args.cloth, stock_cape=args.stock_cape, display_name=args.name)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
