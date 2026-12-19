"""Build the AOT3 link-bonus soldier's headwear trial from local AOT2 assets."""

import argparse
import ctypes
import hashlib
from pathlib import Path
import struct

from find_installations import AOT2, AOT3, find_installation
from flower_conversion import (
    FLOWER_TEXTURE_TEMPLATE,
    HAIR_TEXTURE_TEMPLATE,
    SOLDIER_HOODS,
    SOLDIER_MODELS,
    SOLDIER_SIMULATED_HOODS,
    headwear_texture_atlas,
    soldier_with_parts,
    texture_with_flower,
    texture_with_hair,
    without_stock_headpieces,
)
from source_avatar import avatar
from source_flower import blue_flower
from target_archive import BUILD, ResourceDB
from target_overlay import slots_for_parts, write_overlay


def aot2_default_save_dir():
    documents = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, documents) != 0:
        raise OSError("Could not resolve Documents. Supply --save-dir.")
    return Path(documents.value) / "KoeiTecmo/Attack on Titan2_AOT2/SAVEDATA"


def aot2_selected_slot():
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Koeitecmo\Attack on Titan2_AOT2\System") as key:
            value, kind = winreg.QueryValueEx(key, "SaveDataSlot")
    except FileNotFoundError:
        return 0
    if kind != winreg.REG_DWORD or value > 9999:
        raise ValueError("Unsupported AOT2 SaveDataSlot value. Supply --slot.")
    return value


def with_bounds(source: bytes, metadata: dict) -> dict:
    mesh = dict(metadata)
    points = []
    for i in range(mesh["vertex_count"]):
        at = mesh["vertex_start_in_g1m"] + i * mesh["vertex_stride"] + mesh["position_f32x3"]
        points.append(struct.unpack_from("<3f", source, at))
    xyz = tuple(zip(*points))
    mesh["bounds"] = tuple(map(min, xyz)) + tuple(map(max, xyz))
    return {"model": mesh}


def build(aot2, aot3, output, save_dir, slot, single_texture=False, *, hide_simulated_hood=False):
    output = output.resolve()
    if any(output.is_relative_to(game.root) for game in (aot2, aot3)) or output.exists():
        raise ValueError("Choose a new overlay folder outside both installed games")
    if hashlib.sha256(aot3.executables[0].read_bytes()).hexdigest() != BUILD:
        raise ValueError("This trial requires AOT3 Steam build 26917873")

    data, original = avatar(aot2.root, save_dir, slot)
    if data["parts"].get("accessory", {}).get("id") != 992:
        raise ValueError("The selected AOT2 profile does not equip the verified blue flower")
    flower, flower_files = blue_flower(aot2.root)
    db = ResourceDB(aot3.root)
    template = db.blob(FLOWER_TEXTURE_TEMPLATE)
    room_for = slots_for_parts("flower", "hat", "hair")
    originals = {mesh["name"]: mesh for mesh in data["meshes"]}
    for name in ("hair", "hat"):
        if len(originals[name]["texture_slots"]) != 5:
            raise ValueError(f"Unexpected source material for {name}")

    source_textures = {item["slot"]: item for item in data["textures"]}
    hat_info = source_textures[originals["hat"]["texture_slots"][0]]
    hair_info = source_textures[originals["hair"]["texture_slots"][0]]
    if (hair_info["type"], hair_info["width"], hair_info["height"], hair_info["mips"]) != (0x59, 512, 512, 8):
        raise ValueError("Unexpected AOT2 hair albedo layout")
    original_albedos = original["hair.g1t"]
    hat_source = {"texture": {**hat_info, "bc1_start": hat_info["offset"]}}
    transforms = dict.fromkeys(room_for, (1., 0., 0.))
    if single_texture:
        pixels = headwear_texture_atlas(((flower_files["flower.g1t"], flower["texture"]),
                                       (original_albedos, hat_source["texture"]),
                                       (original_albedos, {**hair_info, "bc1_start": hair_info["offset"]})))
        textures = {"flower": texture_with_flower(template, pixels, {"texture": {**flower["texture"], "bc1_start": 0}})}
        room_for = dict.fromkeys(room_for, room_for["flower"])
        transforms = {"flower": (.5, 0., 0.), "hat": (.5, .5, 0.), "hair": (.5, 0., .5)}
    else:
        textures = {
            "flower": texture_with_flower(template, flower_files["flower.g1t"], flower),
            "hat": texture_with_flower(template, original_albedos, hat_source),
            "hair": texture_with_hair(db.blob(HAIR_TEXTURE_TEMPLATE),
                                      original_albedos[hair_info["offset"]:hair_info["offset"] + hair_info["size"]]),
        }

    headwear = original["hair.g1m"]
    pieces = {
        "flower": (flower_files["flower.g1m"], flower),
        "hat": (headwear, with_bounds(headwear, originals["hat"])),
        "hair": (headwear, with_bounds(headwear, originals["hair"])),
    }
    models = {}
    for key, head in SOLDIER_MODELS.items():
        edited = db.blob(key)
        if single_texture:
            batch = [(asset, info, (0., 0., 0.), transforms[name]) for name, (asset, info) in pieces.items()]
            edited = soldier_with_parts(edited, batch, head, room_for["flower"][key])
        else:
            for name, (asset, info) in pieces.items():
                piece = (asset, info, (0., 0., 0.), transforms[name])
                edited = soldier_with_parts(edited, (piece,), head, room_for[name][key])
        simulated_hood = SOLDIER_SIMULATED_HOODS.get(key) if hide_simulated_hood else None
        models[key] = without_stock_headpieces(edited, head, SOLDIER_HOODS[key], simulated_hood=simulated_hood)
    return write_overlay(aot3.root, output, models, **textures)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--steam-dir", type=Path)
    parser.add_argument("--aot2-dir", type=Path)
    parser.add_argument("--aot3-dir", type=Path)
    parser.add_argument("--save-dir", type=Path)
    parser.add_argument("--slot", type=int)
    parser.add_argument("--single-texture", action="store_true", help="use one albedo resource for compatibility testing")
    parser.add_argument("--hide-simulated-hood", action="store_true", help="also hide the close-range cloth hood")
    args = parser.parse_args()
    try:
        aot2 = find_installation(AOT2, args.aot2_dir, args.steam_dir)
        aot3 = find_installation(AOT3, args.aot3_dir, args.steam_dir)
        save_dir = args.save_dir or aot2_default_save_dir()
        slot = aot2_selected_slot() if args.slot is None else args.slot
        build(aot2, aot3, args.output, save_dir, slot, args.single_texture,
              hide_simulated_hood=args.hide_simulated_hood)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Built the local hair, hat and flower trial under {args.output.resolve()}")


if __name__ == "__main__":
    main()
