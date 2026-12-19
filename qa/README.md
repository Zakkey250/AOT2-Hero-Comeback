# QA helpers

`make_repro_variant.py` creates a synthetic AOT2: Final Battle save with a
different appearance for reproducibility testing. It reads the real slot 1
save without modifying it and writes a slot 0 copy to the directory passed as
`--output-dir`.

```powershell
py -3 -B qa\make_repro_variant.py --output-dir <test SAVEDATA directory>
```

It changes only two palette selections in the decoded appearance record
(hair palette 18 -> 22, inner clothing palette 35 -> 7), recalculates the
checksum, and re-encrypts the body. It verifies the result with the project's
own `profile()` and `equipment()` readers.

To use the fixture, temporarily set `[AOT2] Slot=0` and
`SaveDirectory=<test SAVEDATA>` in `plugins\HeroComebackRuntime.ini`, launch
AOT3, and restore the INI after the test. The runtime log should report
`121 resources` instead of the normal slot 0 `129 resources`. See
`release/1.1.1/VALIDATION.md` for the recorded test.

Do not point `--output-dir` at the real AOT2 save directory. The test must not
change the user's saves. Do not commit fixture saves, logs, or game data to
the repository.

`test_filemod_order.py` contains regression tests for reading
`aot3mods/files/filemods.txt` without executing the Mod Loader UI's
`mlui_filemods.py`. That dependency caused the 1.1.1 startup error
`No module named 'modloader_strings'` on Mod Loader builds whose UI imports
that helper. Run from the repository root:

```powershell
py -3 -B -m unittest qa.test_filemod_order
```

The same test file covers `_add_mod_paths` (1.1.3), which adds every
`aot3mods/mods/<mod>` folder to the private Python's module search path so
helper imports such as `modloader_strings` resolve when Mod Loader, Game
State, or Outfit Framework files are executed.

`test_performance.py` covers the 1.1.4 Daybreak changes: the bounded texture
dimension/decoded-size checks, and reuse of a cached texture conversion for
the same payload and adjustment settings. Run all unit tests from the
repository root with:

```powershell
py -3 -B -m unittest discover -s qa -p "test_*.py"
```

`test_body_override.py` covers the optional 1.1.5 `[BodyOverride] Height`
setting: blank means "use the AOT2 height slider", numeric values such as
0.9 and 1.0 are accepted, and non-numeric, out-of-range, NaN and infinite
values are rejected. The setting only changes the in-memory selected slider;
it never edits the AOT2 save.
