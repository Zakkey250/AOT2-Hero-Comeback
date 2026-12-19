# AOT2 Hero Comeback 1.1.3

## Changes from 1.1.2 / 1.1.2からの変更

## English

- **Added mod helper paths (further `modloader_strings` fix).** At startup, Hero Comeback now appends each `aot3mods\mods\<mod>` folder to its private Python's module search path before running Mod Loader, Game State, or Outfit Framework code. Helper modules in those folders (for example `modloader_strings`) can now be imported. This supplements the 1.1.2 fix, which stopped executing the Mod Loader UI's filemods planner.
- **No change to appearance or equipment conversion.** The same 1.1.1 runtime DLLs and conversion behavior, Outfit Framework support, temporary equipment cache, and settings. The converter tool `runtime_session.py` contains the new search-path setup.
- **Tests.** `qa/test_filemod_order.py` has 11 tests. They include importing a helper module from `aot3mods\mods\aot3-modloader` after the new search-path setup, plus the 1.1.2 regression for a Mod Loader UI module importing `modloader_strings`.
- **Tested.** Windows Steam AOT3 Build ID `26917873`, AOT2 build `4403644`, Mod Loader 1.0.24, Outfit Framework 0.5.0 (Framework B). The 1.1.3 runtime was installed and started through Steam to confirm the startup conversion completes.
- **Updating from 1.1.2.** Close AOT3, extract the 1.1.3 ZIP over the plugin files, and keep your existing `HeroComebackRuntime.ini`. No settings need to be re-entered. See **INSTALL.md** and **UPGRADE.md**.

## 日本語

- **modヘルパーの検索パスを追加（`modloader_strings` の追加対応）。** 起動時、Hero ComebackはMod Loader、Game State、Outfit Frameworkのコードを実行する前に、`aot3mods\mods\<mod>` の各フォルダーをプライベートPythonのモジュール検索パスへ追加するようになりました。これらのフォルダーにあるヘルパーモジュール（例: `modloader_strings`）をインポートできます。これは、Mod Loader UIのfilemodsプランナーを実行しないようにした1.1.2の修正に追加するものです。
- **容姿・装備の変換内容は変更ありません。** 1.1.1と同じランタイムDLLと変換動作、Outfit Framework対応、装備用の一時キャッシュ、設定を維持しています。変換ツール `runtime_session.py` に検索パスの設定が追加されています。
- **テスト。** `qa/test_filemod_order.py` は11件のテストを持ちます。新しい検索パス設定後に `aot3mods\mods\aot3-modloader` のヘルパーモジュールをインポートできること、およびMod Loader UIが `modloader_strings` をインポートする1.1.2の回帰ケースを含みます。
- **検証環境。** WindowsのSteam版AOT3 Build ID `26917873`、AOT2ビルド `4403644`、Mod Loader 1.0.24、Outfit Framework 0.5.0（Framework B）。1.1.3ランタイムをインストールしてSteamから起動し、起動時変換が完了することを確認しました。
- **1.1.2からの更新。** AOT3を終了し、1.1.3のZIPをプラグインファイルに上書き展開してください。既存の `HeroComebackRuntime.ini` はそのまま使えます。設定の再入力は不要です。**INSTALL.md** と **UPGRADE.md** を参照してください。
