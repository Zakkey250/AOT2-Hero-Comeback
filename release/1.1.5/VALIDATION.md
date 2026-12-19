# Validation — AOT2 Hero Comeback 1.1.5

## 1.1.5 body slider overrides, compressed textures, and loading-footprint work

Further reports:

- The 1.1.4 arm-collider enlargement made the cape clipping "more or less fixed" at AOT2 height 1.0; a small spot above the chest remained in the reporter's HQ/mission screenshots. At about 0.9 the cape looked like the mod's reference screenshots. The reporter later confirmed that Height=1.0 mostly fixed the clipping, that Height=1.7 glitched the whole character, and that AOT2's maximum height is 1.2.
- The reporter does not use Outfit Framework and uses a female avatar. They manually extended the INI body override to `width`/`chest`/`arm`/`height`/`leg` and to report applied values in the runtime log. Their version did not use the 1.1.5 package; the changes below incorporate it into unreleased 1.1.5.
- The reporter still saw very long scene loading times on a low-end system with AOT2 on an HDD (about 10 minutes per scene); this is now the largest reported bottleneck. The AOT2 cape is not used because it deforms badly under AOT3 cloth physics; Hero Comeback uses the AOT3 stock cape.

Changes:

- Extended the optional `[BodyOverride]` section to `width`, `chest`, `arm`, `height`, and `leg`. `runtime_session._body_overrides()` reads them (blank uses the AOT2 saved slider); width/chest/arm/leg accept 0.5–2.0 and height accepts 0.5–1.2, because the reporter's 1.7 test glitched the character. `prepare_for_game()` writes only the selected in-memory sliders for this launch and never edits the AOT2 save. The log now appends all five resulting values and an override list, for example `; body width=1.095, chest=1.000, arm=1.080, height=1.000, leg=1.080 (override: chest=1, height=1)`.
- Added a BC1 encoder in `appearance_textures.py` (`_encode_bc1_chain` / `_encode_bc1_mip`). Opaque color-adjusted BC1 albedos and equipment reflectance maps are re-encoded to BC1 instead of staying uncompressed BGRA8. Unsupported cases (normal maps, BC1 textures with alpha, non-BC1 sources, the stock hair template shape) remain on the previous path. The BC1 round-trip is validated by `unpack_texture()` for every packed texture.
- This is a loading-footprint change only; no hardware-specific speedup is claimed for low-end HDD systems.

Measurements and tests:

- The Blazing-set offline conversion went from 9.24 s / container 98,765,657 bytes (1.1.4 code) to 16.72 s / container 85,973,636 bytes (1.1.5 code). Converted asset payloads fell from 94.18 MB to 81.98 MB. BGRA8 texture payloads went from 35 textures / 34.40 MB to 17 textures / 12.91 MB, and BC1 payloads from 12 textures / 6.11 MB to 30 textures / 15.40 MB. Resource count stayed 129.
- The synthetic Perfected ultimate set with the height override 0.9 converted in 16.51 s, produced 129 resources, and reported `gear 真式刀身・極, 真式鞘・極, 真式装置・極`; its container was 84,721,285 bytes.
- `qa/test_filemod_order.py` (11), `qa/test_performance.py` (5), and new `qa/test_body_override.py` (8) pass: 24 tests total. The body tests cover a missing section, blank values, all five sliders, the reported example, unknown names, non-numeric input, the height cap, the wider range for the other sliders, and the exact log format.
- In-game 1.1.5 smoke of the BC1 texture build with the normal INI (height override blank, so the saved AOT2 slider was used) and Outfit Framework B:

```
01:50:18 [52904] Starting in-process AOT2 appearance and equipment conversion
01:50:37 [52904] Dynamic appearance and equipment provider ready
01:50:37 [52904] AOT2 slot 0000; 129 resources; index from Outfit Framework B; HQ cape hidden; gear ブレイジングブレイド, ブレイジングアクセル, ブレイジングマシーナリー
01:50:44 [52904] Opened converted AOT2 appearance from RAM
01:51:08 [52904] Loaded appearance with cape hidden (stage 30, hub 1)
```

- The game reached the headquarters scene and rendered without crashing after loading the BC1-recompressed textures. The game was then closed; the AOT3 save files matched the pre-test backup, the RuntimeCache was removed, and the ordinary INI was retained. The reporter's Height=0.9 visual comparison and the low-end load-time benefit have not been independently verified.
- The final BodyOverride/log change was smoke-launched separately with PID `36136`. Its log showed `08:41:20 [36136] Starting ...`, `08:41:38 ... provider ready`, and `AOT2 slot 0000; 129 resources; index from Outfit Framework B; HQ cape hidden; gear ブレイジングブレイド, ブレイジングアクセル, ブレイジングマシーナリー; body width=1.005, chest=1.465, arm=1.040, height=0.954, leg=1.060`, followed by `Opened converted AOT2 appearance from RAM` at `08:41:44`. No override was set in that INI. The game was closed after the conversion; saves were unchanged and the runtime cache was removed.
- A second final-build smoke set `chest=1` and `height=1.0` in the test INI (PID `50944`): `08:43:07` start, `08:43:26` provider ready (19 s), log `... body width=1.005, chest=1.000, arm=1.040, height=1.000, leg=1.060 (override: chest=1, height=1)`, and `08:43:31` opened the converted appearance. The test INI was then restored to blank overrides, the cache removed, and saves matched the backup. The applied values are verified by this log and the unit tests; a side-by-side in-game clip comparison at Height=1.0 was not repeated here.
- Final runtime files: `zzHeroComebackRuntime.dll` SHA-256 `F13FDA24E47A8B7E3EDE67BB74DA968C08F93D27D2CE68DE44077568DD00C535`; `HeroConverter.dll` `540254E22A8F4E391008055C5B47ECCD9B874AE016B7BDA7B140B2DE04103ACB`; `runtime_session.py` `5235F08CC74447243BF302CDDFC6678EE040FC3FAD645C7A0C5F570C14DD06EE`; `appearance_textures.py` `EE1AC93BB3DC60522CF45A729A32129A4BEAB22A58DEFDCACA829817FC80E7E0`.

---

# Previous validation — AOT2 Hero Comeback 1.1.4

## 1.1.4 conversion timeout, speed, cape clearance, and Daybreak hardening

Reports addressed:

- With equipment conversion enabled and the Perfected ultimate set, startup logged `Conversion timed out; using the original resource provider for this run`; setting `ImportEquipment=0` worked.
- With the cape shown and the default outfit, the cape clipped through the body, including during missions.
- Follow-up from the cape reporter: lowering the AOT2 height slider reduced the clipping. This points to the stock cape/cloth cage not following the imported body's height.
- Follow-up timeout report: on a low-end system (AOT2 on an HDD) conversion needed a little over one minute, and the reporter raised the DLL wait to 300,000 ms successfully. The reporter's `index from Attack on Titan 3` log line is the stock-provider path (no active Outfit Framework provider), not an error.

Changes:

- `runtime_appearance.cpp`: `StartupWaitMs` increased from 60,000 to 300,000 ms (5 minutes). The timeout log text is unchanged. An earlier 1.1.4 build used 180,000 ms; after the low-end follow-up the final 1.1.4 build uses 300,000 ms.
- Shared texture cache: `prepare_runtime_payload` passes one cache into both `prepare_appearance` and `equipment_converter`. `convert_texture` and `equipment_reflectance` key it by the compressed AOT2 texture payload and adjustment settings. A repeat returns the first converted bytes.
- Cape clearance: when cloth simulation is enabled, the stock-AOT3-cape path now also changes the cloth cage's arm colliders using `native_cloth_points(..., cape_clearance=True)` / `_enlarge_cape_arm_colliders`.
- Daybreak memory findings: `_levels()` rejects textures wider/taller than 4096 or with more than 64 MiB of decoded pixels before expansion; `flower_conversion.donor_vertices()` validates the count/stride/source bounds and allocates once; `soldier_with_parts()` checks the 65536-vertex and index-range limits before generating vertices; `equipment_blade._tangents()` validates an ndarray view and copies only when NaN repair is needed.

Tests and measurements:

- `qa/test_filemod_order.py` (11 tests) and new `qa/test_performance.py` (5 tests) pass. The new tests cover the dimension and decoded-size guards and verify that repeated texture payloads reuse one conversion result.
- Offline benchmark on the same machine, Python 3.14 development interpreter, synthetic Perfected ultimate set made by changing the real AOT2 slot 0 equipment item IDs to 87/87/87:
  - before the 1.1.4 changes: about 19.1 s; after: about 9.3 s;
  - report: `AOT2 slot 0000; 129 resources; index from Outfit Framework B; HQ cape hidden; gear 真式刀身・極, 真式鞘・極, 真式装置・極`.
- The normal Blazing save also converted offline after the changes in about 9.2 s with 129 resources and the three Blazing gear names. In the before/after comparison the `rdb` and `rdx` bytes were identical, and the path-independent `rdb`/`rdx`/container/`hq_models` lengths matched; the appearance model bytes changed where the added cape clearance was intended. The equipment archive embeds a per-process cache path, so its bytes and length are not comparable.
- In-game startup with the 1.1.4 build, `Slot=0` pointing at the synthetic Perfected-set save, `ImportEquipment=1`, and `HideCapeAtHeadquarters=0`. Launched AOT3 through Steam:

```
23:19:28 [43368] Starting in-process AOT2 appearance and equipment conversion
23:19:40 [43368] Installed the late CreateFileW/CreateFileA hooks for the AOT2 resource files
23:19:40 [43368] Dynamic appearance and equipment provider ready
23:19:40 [43368] AOT2 slot 0000; 129 resources; index from Outfit Framework B; HQ cape visible; gear 真式刀身・極, 真式鞘・極, 真式装置・極
23:19:46 [43368] Read effective resource index from RAM
23:19:46 [43368] Read effective container directory from RAM
23:19:46 [43368] Opened converted AOT2 appearance from RAM
```

- The conversion completed about 12 seconds after starting; there was no timeout fallback message in this run.
- The log above was captured with the initial 1.1.4 build (180,000 ms). After the follow-up, the final build was rebuilt with 300,000 ms and smoke-launched with the normal INI: PID `51672` started at `23:54:01`, reported `Dynamic appearance and equipment provider ready` and the Blazing gear at `23:54:13` (12 seconds), and opened the converted appearance from RAM at `23:54:19`. The game was then closed before loading a save; the AOT3 save files matched the pre-test backup.
- After selecting Continue and the load prompt, the game reached a forest mission screen. The returning AOT2 squad member was not visible in the captured view, so this run does not confirm the cape visually.
- The exact cape clipping from the report has not been reproduced in this startup check; the 1.1.4 arm-collider enlargement is a mitigation that needs confirmation with the affected outfit. The reported height dependence is not yet implemented as an automatic height-aware cape fit.
- Final runtime DLLs: `zzHeroComebackRuntime.dll` SHA-256 `F3D545DBBDA3F6F9C8ADD78DC3A517B64C67EF0F58B0CA3592D9C65673F26837`; `HeroConverter.dll` `A26122BC07ED2E7CB2276AD4D364691387603EBD509624267523937E939B02DB`. `runtime_session.py` is unchanged from 1.1.3.

---

# Previous validation — AOT2 Hero Comeback 1.1.3

## 1.1.3 mod helper search paths

A further report identified that Python files executed from `aot3mods\mods` can import helper modules that sit in their own mod folder, such as `modloader_strings`. 1.1.2 removed Hero Comeback's own execution of the Mod Loader UI planner, but did not add those folders to its private Python's `sys.path`. Modules executed later (Mod Loader, Game State, or Outfit Framework files) could therefore still fail to import a sibling helper.

1.1.3 applies the reported fix: at the start of `prepare_for_game()` (immediately after `game = Path(game_path)`), `runtime_session._add_mod_paths(game)` appends every direct subdirectory of `aot3mods\mods` to the private Python's `sys.path` if it is not already there. Folder names are processed in sorted order.

- Runtime DLLs are unchanged: `zzHeroComebackRuntime.dll` `4B32E1FCAE01841D256B579DF0F9902E8036978BA0EDA34372AA51071A1DC59D`, `HeroConverter.dll` `3591F092A02EC77FA64D956AE6FC3DF8E4E5C89D5BB3B2332CF1E36ED2C1EEE6`.
- The changed converter tool `runtime_session.py` has SHA-256 `C18A73A31E7BCA61AE360F56E8DE81F78478FA3D7A9B670C7708D97705B6C337`.
- `qa/test_filemod_order.py` now has 11 tests; all pass under Python 3.12 and the AOT3 Mod Loader bundled Python. New tests confirm that a helper module in `aot3mods\mods\aot3-modloader` becomes importable through `_add_mod_paths()`, and that a missing `mods` folder is ignored. The 1.1.2 regression for a Mod Loader UI module importing `modloader_strings` still passes.
- In-game startup: installed the 1.1.3 runtime and launched AOT3 through Steam. Process 41808 completed conversion and loaded the headquarters save:

```
22:13:20 [41808] Starting in-process AOT2 appearance and equipment conversion
22:13:46 [41808] Installed the late CreateFileW/CreateFileA hooks for the AOT2 resource files
22:13:46 [41808] Dynamic appearance and equipment provider ready
22:13:46 [41808] AOT2 slot 0000; 129 resources; index from Outfit Framework B; HQ cape hidden; gear ブレイジングブレイド, ブレイジングアクセル, ブレイジングマシーナリー
22:13:54 [41808] Opened converted AOT2 appearance from RAM
22:14:23 [41808] Loaded appearance with cape hidden (stage 30, hub 1)
```

- `screenshots\Setsuna-1.1.3-hq-startup.jpg` shows the converted white-hat/blue-flower character at headquarters in that startup check.
- The real AOT3 and AOT2 save files matched their pre-test backups after the run.
- Appearance and equipment behavior is unchanged; the 1.1.1 field and table-merge validation below still applies.

---

# Previous validation — AOT2 Hero Comeback 1.1.2

## 1.1.2 startup fix

Reported error:

```
No module named 'modloader_strings'
```

Cause and reproduction:

- `runtime_session.active_framework()` in 1.1.1 called `runpy.run_path()` on the installed Mod Loader UI's `aot3mods/mods/aot3-modloader/mlui_filemods.py` to read `filemods.txt`.
- Some Mod Loader builds make that UI file import a helper module such as `modloader_strings`. Hero Comeback's private Python does not put the Mod Loader UI folder on `sys.path`, so the import raised `ModuleNotFoundError` before conversion began. A regression harness with a fake `mlui_filemods.py` containing `import modloader_strings` reproduced the error on 1.1.1.
- 1.1.2 removes that dependency. `runtime_session.py` now reads `aot3mods/files/filemods.txt` itself with `_parse_filemod_order()` and `_resolve_filemod_order()`, implementing the same rules (on/off suffixes, leading `-`, comments, a later line wins, case-insensitive names, unlisted folders on, folder order). No Mod Loader UI module is imported.

Tests:

- `qa/test_filemod_order.py`: 9 tests pass under Python 3.12 and the AOT3 Mod Loader bundled Python. They cover the `filemods.txt` switches/order, a fake UI module that tries to import `modloader_strings`, unlisted folders, and unrelated active File Mods supplying a resource index.
- Parser results matched the installed Mod Loader 1.0.24 planner on representative inputs.
- Runtime DLLs are unchanged from 1.1.1: `zzHeroComebackRuntime.dll` `4B32E1FCAE01841D256B579DF0F9902E8036978BA0EDA34372AA51071A1DC59D`, `HeroConverter.dll` `3591F092A02EC77FA64D956AE6FC3DF8E4E5C89D5BB3B2332CF1E36ED2C1EEE6`. The changed converter tool `runtime_session.py` has SHA-256 `83CE049DA8BEC77D7C3B58A6776DFC7B4E723BA34BDF54ED9C55307BCD6B92F1`.
- In-game startup: installed the 1.1.2 tool update and launched AOT3 through Steam. Process 52196 completed conversion and loaded the headquarters save without the error:

```
21:40:04 [52196] Starting in-process AOT2 appearance and equipment conversion
21:40:33 [52196] Installed the late CreateFileW/CreateFileA hooks for the AOT2 resource files
21:40:33 [52196] Dynamic appearance and equipment provider ready
21:40:33 [52196] AOT2 slot 0000; 129 resources; index from Outfit Framework B; HQ cape hidden; gear ブレイジングブレイド, ブレイジングアクセル, ブレイジングマシーナリー
21:40:39 [52196] Opened converted AOT2 appearance from RAM
21:41:12 [52196] Loaded appearance with cape hidden (stage 30, hub 1)
```

- `screenshots\Setsuna-1.1.2-hq-startup.jpg` shows the converted white-hat/blue-flower character at headquarters in that startup check.
- The real AOT3 and AOT2 save files matched their pre-test backups after the run.
- Appearance and equipment behavior is unchanged; the 1.1.1 field and table-merge validation below still applies.

---

# Previous validation — AOT2 Hero Comeback 1.1.1

## Result

The final 1.1.1 runtime was verified in the real AOT3 game with Outfit Framework 0.5.0 active. Two different AOT2 appearances were tested: the real slot 0 appearance (white hat and black cape) and a synthetic different-appearance save derived from slot 1 (orange hair, no hat, green AOT3 cloak). In both runs the returning AOT2 squad member appeared in the field with the equipped Blazing blade set. AOT3 loaded the converted appearance and equipment resources from the plugin, and the equipment-table merge preserved the active Outfit Framework rows.

## Environment

- Windows Steam **Attack on Titan 3**, Build ID `26917873`, executable SHA-256 `7025ed923ee5561d4102f3bcb33739039347076d05e8f7625da41d4d374fee13`
- Windows Steam **Attack on Titan 2: Final Battle**, build `4403644`
- **AOT3 Mod Loader** 1.0.24 (loader API version 1)
- **Outfit Framework** 0.5.0, provider **Outfit Framework B** active
- AOT2 saved slot 0, equipped set: **Blazing Blade**, **Blazing Accel**, **Blazing Machinery**
- Runtime limits in the tested INI: `HideCapeAtHeadquarters=1`, `ImportEquipment=1`

## Final build identity

- `plugins\zzHeroComebackRuntime.dll` SHA-256: `4B32E1FCAE01841D256B579DF0F9902E8036978BA0EDA34372AA51071A1DC59D`
- `plugins\HeroComebackRuntime\HeroConverter.dll` SHA-256: `3591F092A02EC77FA64D956AE6FC3DF8E4E5C89D5BB3B2332CF1E36ED2C1EEE6`
- The final source, the build stage and the installed runtime files had matching SHA-256 hashes for the tools and DLLs before the launch.

## In-game launch

The final build was installed from the release stage and launched through Steam. The log entries below are from `plugins\HeroComebackRuntime.log` (process 31260):

```
17:35:16 [31260] Starting in-process AOT2 appearance and equipment conversion
17:35:42 [31260] Installed the late CreateFileW/CreateFileA hooks for the AOT2 resource files
17:35:42 [31260] Dynamic appearance and equipment provider ready
17:35:42 [31260] AOT2 slot 0000; 129 resources; index from Outfit Framework B; HQ cape hidden; gear ブレイジングブレイド, ブレイジングアクセル, ブレイジングマシーナリー
17:35:42 [31260] Served patched archive data0.arc from the runtime cache
17:35:42 [31260] Served patched archive ~ml_001_outfit_framework_b_filemod.arc from the runtime cache
17:35:47 [31260] Read effective resource index from RAM
17:35:47 [31260] Read effective container directory from RAM
17:35:47 [31260] Opened converted AOT2 appearance from RAM
17:39:03 [31260] Loaded appearance with cape visible (stage 40, hub 0)
```

The last line is written when the converted character model resources are loaded for the field save. The title/loading screens advanced to the field without the earlier save-load stall.

Outfit Framework's status and log for the same process:

```
folder Outfit Framework B
patched 1
sites 1
menu 1
subs 1
top 1
fail -
reason ok
```

Outfit Framework logged `sub-outfits: outfit type 6: memory fault: its Clothing rows stay` at 17:35:42 and still loaded the outfit and game normally. This is the known Framework log line described in `KNOWN-ISSUES.md`.

## Visual check

The field check was performed in the mission save after clicking `進む` on the loading screen. The returning member is the squad member labeled `セツナ`. The screenshots in `screenshots\` show:

- `Setsuna-1.1.1-equipment.png` — a crop centered on the returning member, showing the white hat, black cape, and the large Blazing blade on the back.
- `Setsuna-1.1.1-field.jpg` — the full field view with the player, squad members and the returning member.

The mounted camera angle covers part of the waist-mounted gear. The imported equipment route is the same one that was verified on foot in 1.0.0 with the blade, scabbards, and mobility gear. The 1.1.1 field check confirms the appearance and the blade, while the equipment tables include all seven route tables described below.

## Reproducibility check — different appearance

To confirm that conversion follows the selected save and is not cached from the first appearance, a different-appearance AOT2 save was synthesized from the real slot 1 save. The real save was only read. A test `SAVEDATA` directory held a slot 0 copy with two palette selections changed in the decoded appearance record:

- Hair palette `18 -> 22` (source swatch `874c46`, test swatch `ffb56c`)
- Inner clothing palette `35 -> 7` (source swatch `22341e`, test swatch `d33c41`)

The variant keeps slot 1's hair selection 63, has no accessory (no AOT2 hat) and no saved AOT2 cape part, and still equips Blazing Blade / Blazing Accel / Blazing Machinery (equipment IDs 116 / 115 / 115). The body checksum was recalculated and the save was re-encrypted. Generator: `qa/make_repro_variant.py`. Fixture: `SAVEDATA\Attack on Titan2_AOT2_PK_WIN0000.dat`, SHA-256 `c51259762c85b4e0dee3b04aa88b32831de74c2fa20d2c17163a345201b5d6d8`. Source slot 1 SHA-256: `0da54b13d71c920cf4d216a909d0e2400cb55dc410ffc345afd571bc038fa9fb`.

Offline conversion of the fixture produced `AOT2 slot 0000; 121 resources; index from Outfit Framework B; HQ cape hidden; gear ブレイジングブレイド, ブレイジングアクセル, ブレイジングマシーナリー` (the real slot 0 run produced 129 resources). In the game, `[AOT2] Slot=0` and `SaveDirectory=<test SAVEDATA>` were set temporarily. Process 49260 loaded the variant:

```
19:14:17 [49260] AOT2 slot 0000; 121 resources; index from Outfit Framework B; HQ cape hidden; gear ブレイジングブレイド, ブレイジングアクセル, ブレイジングマシーナリー
19:14:22 [49260] Opened converted AOT2 appearance from RAM
19:17:55 [49260] Loaded appearance with cape visible (stage 40, hub 0)
```

In the field the squad member labeled `セツナ` had short orange hair, no white hat, the AOT3 green cloak and red inner clothing, and the same large Blazing blade on the back. The appearance is clearly different from the slot 0 result, while the gear remains. See `Setsuna-1.1.1-variant-equipment.png`, `Setsuna-1.1.1-variant-field.jpg`, and `Setsuna-1.1.1-appearance-comparison.jpg`.

After the test the INI was restored to `Slot=` with no `SaveDirectory`, and the runtime cache was cleaned. The real AOT2 slot 0/1 saves and the AOT3 saves matched the pre-test backup hashes after both runs.

## Equipment table merge check

The final code was also checked offline against the AOT2 slot 0 save and the active Outfit Framework B provider, without changing the running game's cache:

- The redirect manifest contained two groups:
  - `data0.arc` → `00_data0.arc`
  - `outfit_framework_b_8f146046__entries.arc` and `~ml_001_outfit_framework_b_filemod.arc` → `01_outfit_framework_b_8f146046__entries.arc`
- Table 164, 187, 263 and 438 were changed only in the `data0.arc` copy. Each decrypted table matched the proven 1.0.0 reference entry byte-for-byte.
- Tables 166, 182 and 421 were changed only in the Outfit Framework B copy. For each table, every row outside the equipment route rows matched the unmodified Outfit Framework B table, and every route row matched the 1.0.0 reference entry:

  | Table | Changed rows | Result |
  | --- | --- | --- |
  | 166 | 57, 58, 59, 60, 61, 62, 75 | Route-only change; Framework rows preserved |
  | 182 | 450 | Route-only change; Framework rows preserved |
  | 421 | 1784, 1812, 1841, 1870, 1928, 1958, 2016 | Route-only change; Framework rows preserved |

- The stock `data0.arc` copies of tables 166, 182 and 421 were not chosen for patching; the winning copies are the Outfit Framework B ones.
- The runtime report for the offline check was `AOT2 slot 0000; 129 resources; index from Outfit Framework B; HQ cape hidden; gear ブレイジングブレイド, ブレイジングアクセル, ブレイジングマシーナリー`.

This confirms that the equipment transfer is merged with, rather than replacing, the active Outfit Framework tables.

## Scope and limits

- The final in-game checks used AOT2 slot 0 and the synthetic slot 1-derived variant, `ImportEquipment=1`, and Outfit Framework B. The appearance-only path (`ImportEquipment=0`) and Outfit Framework A were verified with earlier 1.0/1.1.0 builds; they were not re-launched for this 1.1.1 verification.
- Airborne mobility-gear clipping was not tested. The 1.0.0 equipment reference was checked on foot, including the scabbards and waist gear.
- AOT3's own startup crashes and the existing Outfit Framework log message are unrelated to the equipment merge and are listed in `KNOWN-ISSUES.md`.
- The AOT3 save was backed up before testing. AOT2 saves were read only.
- The real AOT3 and AOT2 save files matched the pre-test backups after the verification and reproducibility runs.
