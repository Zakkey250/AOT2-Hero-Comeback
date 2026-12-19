"""Build the AOT2 flower trial overlay from assets already installed locally."""

import argparse
import hashlib
from pathlib import Path

from find_installations import AOT2, AOT3, find_installation
from flower_conversion import (
    FLOWER_TEXTURE_TEMPLATE,
    SOLDIER_MODELS,
    soldier_with_parts,
    texture_with_flower,
)
from source_flower import blue_flower
from target_archive import BUILD, ResourceDB
from target_overlay import FLOWER_SLOTS, write_overlay


def build(steam_dir, aot2_dir, aot3_dir, output, shift):
    aot2 = find_installation(AOT2, aot2_dir, steam_dir)
    aot3 = find_installation(AOT3, aot3_dir, steam_dir)
    output = output.resolve()
    if any(output.is_relative_to(game.root) for game in (aot2, aot3)):
        raise ValueError("Choose a new overlay folder outside both installed games")
    if output.exists():
        raise ValueError(f"The overlay already exists: {output}")
    if hashlib.sha256(aot3.executables[0].read_bytes()).hexdigest() != BUILD:
        raise ValueError("This trial requires AOT3 Steam build 26917873")

    source, pieces = blue_flower(aot2.root)
    db = ResourceDB(aot3.root)
    texture = texture_with_flower(db.blob(FLOWER_TEXTURE_TEMPLATE), pieces["flower.g1t"], source)
    models = {}
    for key, head_mesh in SOLDIER_MODELS.items():
        flower = (pieces["flower.g1m"], source, shift, (1., 0., 0.))
        models[key] = soldier_with_parts(db.blob(key), (flower,), head_mesh, FLOWER_SLOTS[key])
    return write_overlay(aot3.root, output, models, flower=texture)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new local overlay directory outside the two installs")
    parser.add_argument("--steam-dir", type=Path)
    parser.add_argument("--aot2-dir", type=Path)
    parser.add_argument("--aot3-dir", type=Path)
    parser.add_argument("--shift", type=float, nargs=3, default=(3.0, 0.0, 0.0),
                        metavar=("X", "Y", "Z"), help="trial offset in AOT3 model units")
    args = parser.parse_args()
    try:
        build(args.steam_dir, args.aot2_dir, args.aot3_dir, args.output, args.shift)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Built the local flower trial under {args.output.resolve()}")


if __name__ == "__main__":
    main()
