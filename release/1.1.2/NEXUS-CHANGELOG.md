# AOT2 Hero Comeback 1.1.2

## Changes from 1.1.1 / 1.1.1からの変更

## English

- **Fixed the startup error `No module named 'modloader_strings'`.** 1.1.1 executed the Mod Loader UI's `mlui_filemods.py` to read `filemods.txt`. On Mod Loader builds whose UI file imports a helper named `modloader_strings`, that import is not visible to Hero Comeback's private Python runtime, so conversion stopped before it started. 1.1.2 reads `filemods.txt` itself with the same documented rules and no longer executes the Mod Loader UI module.
- **No change to appearance or equipment conversion.** The same 1.1.1 runtime DLLs and conversion behavior, Outfit Framework support, temporary equipment cache, and settings. Only the startup compatibility check changed.
- **Regression tests.** `qa/test_filemod_order.py` covers the `filemods.txt` switches/order, the case where a Mod Loader UI module tries to import `modloader_strings`, and unrelated active file mods that supply a resource index. The parser was also compared with the Mod Loader 1.0.24 planner on representative inputs.
- **Tested.** Windows Steam AOT3 Build ID `26917873`, AOT2 build `4403644`, Mod Loader 1.0.24, Outfit Framework 0.5.0 (Framework B). The 1.1.2 runtime was installed and started through Steam to confirm that the startup conversion completes with the new parser. The 1.1.1 validation of appearance and Blazing equipment with two different appearance saves still applies (the conversion DLLs are unchanged).
- **Updating from 1.1.1.** Close AOT3, extract the 1.1.2 ZIP over the plugin files, and keep your existing `HeroComebackRuntime.ini`. No settings need to be re-entered. See **INSTALL.md** and **UPGRADE.md**.

## 日本語

- **起動時の `No module named 'modloader_strings'` エラーを修正しました。** 1.1.1は `filemods.txt` を読むためにMod Loader UIの `mlui_filemods.py` を実行していました。Mod LoaderのビルドによってはそのUIファイルが `modloader_strings` というヘルパーをインポートし、Hero Comeback同梱のプライベートPythonからは見えないため、変換の開始前に停止していました。1.1.2は同じ規則で `filemods.txt` を自分で読み取り、Mod Loader UIモジュールを実行しません。
- **容姿・装備の変換内容は変更ありません。** 1.1.1と同じランタイムDLLと変換動作、Outfit Framework対応、装備用の一時キャッシュ、設定を維持しています。変わったのは起動時の互換性チェックだけです。
- **回帰テスト。** `qa/test_filemod_order.py` は `filemods.txt` のスイッチと順序、Mod Loader UIが `modloader_strings` をインポートしようとする場合、リソース索引を供給する無関係な有効File Modの検出を確認します。代表的な入力ではMod Loader 1.0.24のプランナーとも結果を比較しました。
- **検証環境。** WindowsのSteam版AOT3 Build ID `26917873`、AOT2ビルド `4403644`、Mod Loader 1.0.24、Outfit Framework 0.5.0（Framework B）。1.1.2ランタイムをインストールしてSteamから起動し、新しいパーサーで起動時変換が完了することを確認しました。2種類の容姿で容姿とブレイジング装備を確認した1.1.1の検証は、変換DLLが同一のためそのまま適用されます。
- **1.1.1からの更新。** AOT3を終了し、1.1.2のZIPをプラグインファイルに上書き展開してください。既存の `HeroComebackRuntime.ini` はそのまま使えます。設定の再入力は不要です。**INSTALL.md** と **UPGRADE.md** を参照してください。
