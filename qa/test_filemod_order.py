"""Regression tests for reading aot3mods/files/filemods.txt without the Mod Loader UI.

Run from the repository root with:
    py -3 -B -m unittest qa.test_filemod_order
"""

from pathlib import Path
import importlib
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from runtime_session import (  # noqa: E402
    _add_mod_paths,
    _parse_filemod_order,
    _resolve_filemod_order,
    active_framework,
)


class ParseOrderTests(unittest.TestCase):
    def test_switches_comments_and_unmarked_lines(self):
        self.assertEqual(
            _parse_filemod_order("# comment\nA : 1\nB : 0\nC\n"),
            [["A", True], ["B", False], ["C", True]],
        )

    def test_later_line_wins_and_keeps_first_position(self):
        self.assertEqual(
            _parse_filemod_order("Foo : 0\nBar : 1\nFoo : 1\n- Baz : 1\nQuux : 0\n"),
            [["Foo", True], ["Bar", True], ["Baz", False], ["Quux", False]],
        )

    def test_names_match_case_insensitively(self):
        self.assertEqual(
            _parse_filemod_order("Alpha : 1\nBeta : 0\nalpha : 0\n"),
            [["Alpha", False], ["Beta", False]],
        )

    def test_byte_order_mark_and_inline_comment(self):
        self.assertEqual(
            _parse_filemod_order("\ufeffOutfit Framework B : 1 # on\nOutfit Framework A : 0\n"),
            [["Outfit Framework B", True], ["Outfit Framework A", False]],
        )


class ResolveOrderTests(unittest.TestCase):
    def test_listed_order_then_unlisted_folders_on_in_name_order(self):
        folders = ["Outfit Framework B", "zeta", "Alpha"]
        rows = _resolve_filemod_order(folders, [["alpha", False]])
        self.assertEqual(
            rows,
            [
                {"name": "Alpha", "on": False, "listed": True},
                {"name": "Outfit Framework B", "on": True, "listed": False},
                {"name": "zeta", "on": True, "listed": False},
            ],
        )

    def test_unlisted_folders_default_to_on(self):
        self.assertEqual(
            _resolve_filemod_order(["b", "a"], []),
            [
                {"name": "a", "on": True, "listed": False},
                {"name": "b", "on": True, "listed": False},
            ],
        )


class ActiveFrameworkRegressionTests(unittest.TestCase):
    @staticmethod
    def _provider_game(root: Path) -> Path:
        provider = root / "aot3mods/files/Outfit Framework B"
        (provider / "asset/fdata/release").mkdir(parents=True)
        (provider / "ofw").mkdir(parents=True)
        for name in ("rdb", "rdx"):
            data = f"index-{name}".encode("ascii")
            (provider / f"asset/fdata/release/root.{name}").write_bytes(data)
            (provider / f"ofw/ofw_index_{name}.bin").write_bytes(data)
        (root / "aot3mods/files/filemods.txt").write_text("Outfit Framework B : 1\n", encoding="utf-8")
        return provider

    def test_does_not_execute_modloader_ui_module(self):
        # This is the reported failure: some Mod Loader UI files import a
        # sibling helper (modloader_strings) that is not on our embedded
        # Python's sys.path. active_framework must not execute that UI file.
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "game"
            provider = self._provider_game(root)
            (root / "aot3mods/mods/aot3-modloader").mkdir(parents=True)
            (root / "aot3mods/mods/aot3-modloader/mlui_filemods.py").write_text(
                "import modloader_strings\n", encoding="utf-8")
            self.assertEqual(active_framework(root), provider)

    def test_provider_folder_unlisted_still_counts_as_on(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "game"
            provider = self._provider_game(root)
            (root / "aot3mods/files/filemods.txt").write_text("# no entries\n", encoding="utf-8")
            self.assertEqual(active_framework(root), provider)

    def test_active_unrelated_file_mod_supplying_index_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "game"
            self._provider_game(root)
            other = root / "aot3mods/files/Other"
            (other / "asset/fdata/release").mkdir(parents=True)
            (other / "asset/fdata/release/root.rdb").write_bytes(b"conflict")
            with self.assertRaisesRegex(ValueError, "unsupported resource index"):
                active_framework(root)


class ModPathTests(unittest.TestCase):
    def test_mod_folders_are_added_to_sys_path(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "game"
            modloader = root / "aot3mods/mods/aot3-modloader"
            modloader.mkdir(parents=True)
            (root / "aot3mods/mods/outfit-framework").mkdir(parents=True)
            (modloader / "modloader_strings.py").write_text("HELPER_VALUE = 42\n", encoding="utf-8")

            old_path = list(sys.path)
            old_module = sys.modules.pop("modloader_strings", None)
            try:
                _add_mod_paths(root)
                self.assertIn(str(modloader), sys.path)
                module = importlib.import_module("modloader_strings")
                self.assertEqual(module.HELPER_VALUE, 42)
            finally:
                sys.path[:] = old_path
                sys.modules.pop("modloader_strings", None)
                if old_module is not None:
                    sys.modules["modloader_strings"] = old_module

    def test_missing_mods_folder_is_ignored(self):
        with tempfile.TemporaryDirectory() as temp:
            old_path = list(sys.path)
            try:
                _add_mod_paths(Path(temp) / "game")
                self.assertEqual(sys.path, old_path)
            finally:
                sys.path[:] = old_path


if __name__ == "__main__":
    unittest.main()
