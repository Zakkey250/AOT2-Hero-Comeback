"""Locate both AOT Steam installs, including installs in additional libraries."""

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re


@dataclass(frozen=True)
class Game:
    name: str
    app_id: int
    executables: tuple[str, ...]
    archive: str


@dataclass(frozen=True)
class Installation:
    root: Path
    executables: tuple[Path, ...]
    build_id: str | None


AOT2 = Game("AOT2", 601050, ("AOT2_JP.exe", "AOT2_AS.exe", "AOT2_EU.exe"),
            "LINKDATA/LINKDATA_A.BIN")
AOT3 = Game("AOT3", 2916700, ("AOT3.exe",), "asset/fdata/release/root.rdb")
TOKEN = re.compile(r'\s+|//[^\r\n]*|[{}]|"(?:[^"\\]|\\.)*"|[^\s{}"/]+')


def read_vdf(path: Path) -> dict:
    tokens = []
    source = path.read_text(encoding="utf-8-sig")
    end = 0
    for match in TOKEN.finditer(source):
        if match.start() != end:
            raise ValueError(f"Malformed KeyValues token in {path.name}")
        end = match.end()
        token = match[0]
        if not token.isspace() and not token.startswith("//"):
            tokens.append(token)
    if end != len(source):
        raise ValueError(f"Malformed KeyValues token in {path.name}")

    def unquote(token):
        if not token.startswith('"'):
            return token
        return re.sub(r'\\(["\\])', r'\1', token[1:-1])

    def pairs(position, nested=False):
        result = {}
        while position < len(tokens):
            key = tokens[position]
            position += 1
            if key == "}" and nested:
                return result, position
            if key in ("{", "}") or position >= len(tokens):
                break
            value = tokens[position]
            position += 1
            if value == "}":
                break
            if value == "{":
                value, position = pairs(position, nested=True)
            else:
                value = unquote(value)
            result[unquote(key).casefold()] = value
        else:
            if not nested:
                return result, position
        raise ValueError(f"Malformed KeyValues object in {path.name}")

    return pairs(0)[0]


def steam_locations() -> tuple[Path, ...]:
    if os.name != "nt":
        return ()
    import winreg

    roots = []
    keys = (
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath", 0),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath", winreg.KEY_WOW64_32KEY),
    )
    for hive, key, value, view in keys:
        try:
            with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | view) as registry:
                location, _ = winreg.QueryValueEx(registry, value)
            if isinstance(location, str) and location:
                roots.append(Path(location))
        except OSError:
            continue
    return tuple(dict.fromkeys(roots))


def steam_libraries(steam_roots):
    libraries = dict.fromkeys(path.resolve() for path in steam_roots)
    for steam in steam_roots:
        library_file = steam / "steamapps" / "libraryfolders.vdf"
        if not library_file.is_file():
            continue
        folders = read_vdf(library_file).get("libraryfolders", {})
        if not isinstance(folders, dict):
            raise ValueError(f"Unexpected Steam library list at {library_file}")
        for number, entry in folders.items():
            if not number.isdecimal():
                continue
            location = entry.get("path") if isinstance(entry, dict) else entry
            if isinstance(location, str) and Path(location).is_absolute():
                libraries[Path(location).resolve()] = None
    return tuple(libraries)


def check_installation(game: Game, root: Path, build_id=None) -> Installation:
    root = root.resolve()
    executables = tuple(root / name for name in game.executables if (root / name).is_file())
    if not executables or not (root / game.archive).is_file():
        raise ValueError(f"{root} is missing the {game.name} executable or game archive")
    return Installation(root, executables, build_id)


def find_installation(game: Game, override: Path | None = None,
                      steam_root: Path | None = None) -> Installation:
    if override is not None:
        return check_installation(game, override)

    candidates = {}
    for library in steam_libraries((steam_root,) if steam_root else steam_locations()):
        apps = library / "steamapps"
        manifest = apps / f"appmanifest_{game.app_id}.acf"
        if not manifest.is_file():
            continue
        state = read_vdf(manifest).get("appstate", {})
        if not isinstance(state, dict) or state.get("appid") != str(game.app_id):
            continue
        directory = state.get("installdir")
        if not isinstance(directory, str) or directory in ("", ".", "..") or re.search(r"[/\\:]", directory):
            continue
        root = apps / "common" / directory
        try:
            installation = check_installation(game, root, state.get("buildid"))
        except ValueError:
            continue
        candidates[installation.root] = installation
    if not candidates:
        raise ValueError(f"{game.name} was not found. Supply --{game.name.lower()}-dir.")
    if len(candidates) != 1:
        paths = ", ".join(map(str, candidates))
        raise ValueError(f"Multiple {game.name} installs found ({paths}). Supply --{game.name.lower()}-dir.")
    return next(iter(candidates.values()))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steam-dir", type=Path)
    parser.add_argument("--aot2-dir", type=Path)
    parser.add_argument("--aot3-dir", type=Path)
    args = parser.parse_args()
    installs = {}
    try:
        for game, override in ((AOT2, args.aot2_dir), (AOT3, args.aot3_dir)):
            found = find_installation(game, override, args.steam_dir)
            installs[game.name] = {"root": str(found.root), "build_id": found.build_id,
                                   "executables": [str(path) for path in found.executables]}
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(installs, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
