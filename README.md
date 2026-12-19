# AOT2 Hero Comeback

Source code for **AOT2 Hero Comeback 1.1.5**, an unofficial mod for the Windows Steam version of *Attack on Titan 3*. At startup it transfers the *Attack on Titan 2: Final Battle* protagonist's appearance and equipped gear — blades, scabbards, and omni-directional mobility gear — to the returning AOT2 squad member (「彼」).

[Installation](release/1.1.5/INSTALL.md) · [Upgrading](release/1.1.5/UPGRADE.md) · [Known issues](release/1.1.5/KNOWN-ISSUES.md) · [Validation](release/1.1.5/VALIDATION.md)

## Features (1.1.5)

- **Dynamic startup conversion.** The plugin reads the local AOT2: Final Battle installation and save, converts the selected appearance in memory, and builds the equipment tables for that launch.
- **Fixed the `No module named 'modloader_strings'` startup errors (1.1.2/1.1.3).** Hero Comeback reads `filemods.txt` itself instead of executing the Mod Loader UI module, and adds each `aot3mods/mods/<mod>` folder to its private Python search path so helper imports such as `modloader_strings` resolve.
- **Conversion timeout, speed, cape clearance, and memory limits (1.1.4).** The startup wait is now 300 seconds (5 minutes); repeated texture conversions share a cache; the stock cape uses the larger M2621 arm colliders; and texture/vertex buffers are bounded before expansion/allocation.
- **Body slider overrides and compressed textures (1.1.5).** `[BodyOverride]` supports `width`, `chest`, `arm`, `height`, and `leg` and changes only the imported body without editing the AOT2 save. Width/chest/arm/leg accept 0.5–2.0; height accepts 0.5–1.2. The runtime log prints the applied body values and overrides. Opaque color-adjusted textures and reflectance maps are re-encoded to BC1, shrinking the tested converted payload by about 13%.
- **Equipment transfer restored.** Blades, scabbards, and omni-directional mobility gear equipped in AOT2 are imported. AOT3 supplies the equipment behavior and animations.
- **Outfit Framework compatible.** Tested with Outfit Framework 0.5.0 (Framework B for the 1.1.5 verification; Framework A for 1.1.0). The plugin follows the active Framework provider and merges the equipment tables with it.
- **No game files edited.** Temporary equipment-table archives are written under `%LOCALAPPDATA%\AOT2HeroComeback\RuntimeCache` and served only to AOT3. Appearance resources are served from memory.
- **Settings.** `[Equipment] ImportEquipment=1` is the default; set it to `0` for appearance-only import. `[Appearance] HideCapeAtHeadquarters`, `[AOT2] Slot`, and the `[BodyOverride]` sliders are also available.
- **Tested with two appearances.** Verified in the field with AOT2 slot 0 and with a synthetic different-appearance save derived from slot 1. Both retained the equipped Blazing gear set.

This repository contains **source code and documentation only**. The installable release package — runtime DLLs, the bundled Python runtime, and the user documents — is distributed separately (Nexus Mods). No game assets or save data are included.

## Requirements

- Windows Steam versions of *Attack on Titan 2: Final Battle* and *Attack on Titan 3*
- AOT3 **Mod Loader 1.0.24** (loader API version 1)
- Tested AOT3 Build ID `26917873`, AOT2 build `4403644`
- Optional: Outfit Framework 0.5.0. Enable only one Framework provider at a time.

See [release/1.1.5/KNOWN-ISSUES.md](release/1.1.5/KNOWN-ISSUES.md) before installing.

## Source layout

| Path | Contents |
| --- | --- |
| `runtime_appearance.cpp` | Native Mod Loader plugin: IAT hooks, conversion worker, memory handles, Outfit Framework re-hook. |
| `runtime_bridge.cpp`, `runtime_bridge.h` | Embedded Python bridge (`HeroConverter.dll`). |
| `runtime_session.py` | Startup conversion flow, settings, effective equipment tables, temporary archive manifest. |
| `runtime_payload.py`, `equipment_route.py` | Appearance/equipment payload assembly and the AOT2 equipment route. |
| `appearance_*.py`, `target_*.py`, `source_*.py`, `flower_conversion.py` | Game-format readers, model/texture conversion, appearance and equipment tooling. |
| `target_archive.py`, `archive_cipher.py` | AOT3 archive reader and AES-256-CBC/tail transform implementation. |
| `build_runtime.ps1` | Builds `zzHeroComebackRuntime.dll`, `HeroConverter.dll`, and the bundled runtime/tools into a stage directory. |
| `runtime_settings.ini` | Source template for the user INI. |
| `release/1.1.5/` | Installation, upgrade, known issues, validation, Nexus text, and gameplay screenshots. |
| `qa/make_repro_variant.py` | Local reproducibility helper that creates a synthetic different-appearance AOT2 save. |
| `qa/test_filemod_order.py` | Regression tests for `filemods.txt` parsing and the Mod Loader UI dependency fix. |
| `qa/test_performance.py` | Tests for the bounded texture decoder and shared texture cache added in 1.1.4. |
| `qa/test_body_override.py` | Tests for the optional `[BodyOverride]` sliders and runtime body log added in 1.1.5. |

## Building

The build is for Windows x64 and uses MSVC plus the private Python runtime included with AOT3 Mod Loader.

Prerequisites:

- Visual Studio C++ build tools with `cl.exe` available after `vcvars64.bat`
- PowerShell 7 (`pwsh`)
- A Windows Python 3.12 development install (headers and import library)
- NumPy 2.4.6 in that Python environment (`pip install -r requirements.txt`)
- AOT3 Mod Loader's bundled Python at `<AOT3>\aot3mods\runtime\python`

Run from the repository root. The stage directory must not already exist.

```powershell
cmd /c "call `"<vcvars64.bat>`" >nul && pwsh -NoProfile -ExecutionPolicy Bypass -File build_runtime.ps1 -Stage .\stage -PythonRuntime `"<AOT3>\aot3mods\runtime\python`" -PythonDev `"<Python312>`" -NumPySite `"<Python312>\Lib\site-packages`""
```

The result is under `stage\plugins\`: `zzHeroComebackRuntime.dll`, `HeroComebackRuntime.ini`, and the `HeroComebackRuntime\` folder containing `HeroConverter.dll`, Python, NumPy, and the runtime tools. For a local test, copy those into the AOT3 `plugins\` folder while AOT3 is closed. Back up the previous plugin files first.

## Implementation notes for contributors

- **Early and late hooks are both required.** Early hooks in `DllMain` intercept archive opens and wait for conversion. Outfit Framework's plugin installs its own `CreateFileW/CreateFileA` hook in `AOT3Plugin_Init`; `InstallLateRootHooks()` wraps that current hook just before the state becomes Ready. Without the late hook, Outfit Framework intercepts `root.rdb` / `root.rdx` and the converted appearance/equipment resources are not used.
- **The Mod Loader does not call `AOT3Plugin_EarlyLoad`.** It only uses the export to classify the plugin. `DllMain` calls it directly.
- **Do not execute the Mod Loader UI's `mlui_filemods.py`.** 1.1.2+ reads `filemods.txt` locally. 1.1.3+ also calls `_add_mod_paths(game)` at the start of `prepare_for_game` so modules executed from `aot3mods/mods` can import sibling helpers such as `modloader_strings`. Keep both when changing startup code.
- **Patch only the winning archive for each equipment table.** Stock `data0` is not patched for tables overridden by the active Outfit Framework provider. The merged tables are served from temporary archive copies; appearance stays in memory. Do not reintroduce the earlier in-memory pseudo-file archives for full archives (the game stalls).
- **Do not treat the temporary cache or startup wait as a hang.** Conversion takes about 15–35 seconds on the tested machine and the wait now allows up to 300 seconds (5 minutes). Temporary archives are removed at a later launch.
- **Do not disable the Outfit Framework plugin to test Hero Comeback.** Its builder will switch its file mod off and may rebuild the framework providers. The supported configuration is Hero Comeback 1.1.5 plus Outfit Framework enabled.
- **Never commit or publish game files, extracted data, saves, logs, or the local QA dumps.** Keep test saves in a separate `SAVEDATA` directory and point `[AOT2] SaveDirectory` at it for tests.

## Validation and QA

The final runtime was verified in AOT3 with Outfit Framework B on the real AOT2 slot 0 and on a synthetic different-appearance save derived from slot 1. See [release/1.1.5/VALIDATION.md](release/1.1.5/VALIDATION.md) for log excerpts, table-merge checks, and screenshot names.

The reproducibility fixture generator is [qa/make_repro_variant.py](qa/make_repro_variant.py). It reads the real AOT2 slot 1 save without modifying it and writes a slot 0 copy to a directory you specify. Never point `--output-dir` at the real save directory.

Run the parser regression tests with `py -3 -B -m unittest qa.test_filemod_order`. They include a fake Mod Loader UI module importing `modloader_strings`, the case that caused the 1.1.1 startup error. `py -3 -B -m unittest discover -s qa -p "test_*.py"` runs those plus the texture-cache, texture-limit, and `[BodyOverride]` tests.

## License and credits

The source code in this repository is licensed under the [MIT License](LICENSE). Game assets, game names, trademarks, and gameplay screenshots belong to their respective rights holders and are not covered by the MIT License. This is an unofficial fan project, not affiliated with or endorsed by the game's rights holders.

- **AOT3 Mod Loader** by AlystriaAI
- **Outfit Framework** by NefHelvet
- OpenAI Codex assisted the original conversion work and the 1.1.0 documentation.
- DeepSeek Harness assisted the 1.1.1 equipment transfer, Outfit Framework compatibility, validation, the 1.1.2/1.1.3 startup fixes, and the 1.1.4/1.1.5 improvements.

## 日本語

Windows版 Steam『進撃の巨人３』向けの非公式MOD、**AOT2 Hero Comeback 1.1.5** のソースコードです。起動時に『進撃の巨人２ -Final Battle-』の主人公の容姿と装備（ブレード・鞘・立体機動装置）を読み取り、AOT3の前作連動分隊員「彼」へ反映します。

- 動的な起動時変換。容姿はメモリ上、装備は起動ごとの一時アーカイブから渡します。ゲーム本体のファイルとセーブは変更しません。
- 1.1.2で `No module named 'modloader_strings'` の起動エラーを修正。Mod Loader UIのfilemodsプランナーを実行せず、`filemods.txt` を自分で読み取ります。1.1.3ではさらに `aot3mods\mods` の各フォルダーをプライベートPythonの検索パスへ追加しました。1.1.4では起動待機を300秒（5分）に延長し、テクスチャ変換キャッシュ、標準マントのコライダー拡大、メモリ上限を追加しました。1.1.5では `[BodyOverride]` の体型スライダー、体型ログ、BC1再エンコードによる変換テクスチャ縮小を追加しました。
- Outfit Framework 0.5.0との併用に対応。有効な提供元を1つだけ使用してください。
- 導入・更新・既知の問題: [INSTALL.md](release/1.1.5/INSTALL.md) / [UPGRADE.md](release/1.1.5/UPGRADE.md) / [KNOWN-ISSUES.md](release/1.1.5/KNOWN-ISSUES.md)
- 検証内容: [VALIDATION.md](release/1.1.5/VALIDATION.md)
- ビルド: Visual StudioのC++ビルドツール、PowerShell 7、Python 3.12開発環境、NumPy 2.4.6、AOT3 Mod Loader同梱Pythonが必要です。手順は上記 **Building** を参照してください。
- ライセンス: ソースコードは [MIT License](LICENSE)。ゲーム資産・商標・スクリーンショットは各権利者に帰属し、MITライセンスの対象ではありません。非公式ファンプロジェクトです。
