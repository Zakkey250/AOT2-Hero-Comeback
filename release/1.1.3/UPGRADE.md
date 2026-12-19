# Update to AOT2 Hero Comeback 1.1.3

## English

1. Close AOT3. If you may want to roll back, back up the previous plugin files: `plugins\zzHeroComebackRuntime.dll`, `plugins\HeroComebackRuntime.ini`, and the `plugins\HeroComebackRuntime` directory.
2. If you used Hero Comeback 1.0.x, move the generated File Mod `aot3mods\files\AOT2 Hero Comeback` to a backup folder **outside** `aot3mods\files`. Version 1.1.3 does not need it. If you already moved it for 1.1.1 or 1.1.2, keep the backup.
3. Extract the 1.1.3 ZIP into the AOT3 game folder, allowing it to replace the plugin files. The result must contain `plugins\zzHeroComebackRuntime.dll`, `plugins\HeroComebackRuntime.ini`, and `plugins\HeroComebackRuntime\HeroConverter.dll`.
4. Keep your settings in `plugins\HeroComebackRuntime.ini`. No configuration change is needed for 1.1.3. `[Equipment] ImportEquipment=1` remains the default; set it to `0` for appearance-only import.
5. Keep Mod Loader and Outfit Framework in place. Enable only one Outfit Framework provider and let its setup finish. Launch AOT3 through Steam and wait for the startup conversion (about 25–30 seconds). Check that `plugins\HeroComebackRuntime.log` names the expected AOT2 slot, contains `Opened converted AOT2 appearance from RAM` and `Loaded appearance with cape visible`, and prints the gear names.

Version 1.1.2 removed the dependency on the Mod Loader UI's filemods planner. Version 1.1.3 additionally adds each folder under `aot3mods\mods` to the private Python's module search path. Helper modules imported by Mod Loader, Game State, or Outfit Framework files (for example `modloader_strings`) can now be found when those modules are executed. This addresses the further `No module named 'modloader_strings'` report. See **NEXUS-CHANGELOG.md** for details.

If Outfit Framework shows a message that outfit packs were prepared and asks for a restart, close AOT3 and start it again before checking the outfits. If you see an Outfit Framework log line containing `sub-outfits: ... memory fault`, see **KNOWN-ISSUES.md**; the game and outfit still load.

To roll back, close AOT3, remove the 1.1.3 plugin as described in **INSTALL.md**, and restore the previous plugin files (or the 1.0.x File Mod) from backup.

## 日本語

1. AOT3を終了します。元に戻せるように、`plugins\zzHeroComebackRuntime.dll`、`plugins\HeroComebackRuntime.ini`、`plugins\HeroComebackRuntime` フォルダーをゲーム外へバックアップします。
2. Hero Comeback 1.0.xを使用していた場合は、生成済みのFile Mod `aot3mods\files\AOT2 Hero Comeback` を `aot3mods\files` の外へ退避します。1.1.3では不要です。1.1.1または1.1.2で退避済みならそのバックアップを残してください。
3. 1.1.3のZIPをAOT3のゲームフォルダーへ展開し、プラグインを置き換えます。`plugins\zzHeroComebackRuntime.dll`、`plugins\HeroComebackRuntime.ini`、`plugins\HeroComebackRuntime\HeroConverter.dll` が配置されていれば正しい状態です。
4. `plugins\HeroComebackRuntime.ini` の設定はそのまま使えます。1.1.3で設定変更は不要です。`[Equipment] ImportEquipment=1` が既定であり、容姿のみにする場合は `0` にします。
5. Mod LoaderとOutfit Frameworkはそのまま残します。Outfit Frameworkの提供元は1つだけ有効にし、初回生成を終えてから起動してください。SteamからAOT3を起動し、起動時の変換（約25～30秒）を待ちます。`plugins\HeroComebackRuntime.log` にAOT2のスロット番号、`Opened converted AOT2 appearance from RAM`、`Loaded appearance with cape visible`、装備名が記録されていることを確認してください。

1.1.2はMod Loader UIのfilemodsプランナーへの依存を削除しました。1.1.3はさらに、`aot3mods\mods` の各フォルダーをプライベートPythonのモジュール検索パスへ追加します。Mod Loader、Game State、Outfit Frameworkのファイルがインポートするヘルパー（例: `modloader_strings`）を、それらのモジュール実行時に見つけられるようになります。これは追加で報告された `No module named 'modloader_strings'` への対応です。詳細は **NEXUS-CHANGELOG.md** を参照してください。

Outfit Frameworkがパックを準備した旨のメッセージを表示して再起動を求めた場合は、AOT3を閉じて再起動してから衣装を確認してください。Outfit Frameworkのログに `sub-outfits: ... memory fault` が含まれる場合は **KNOWN-ISSUES.md** を参照してください。ゲームと衣装はそのまま読み込まれます。

元に戻す場合は、AOT3を終了し、**INSTALL.md** の手順で1.1.3を取り外して、バックアップした旧プラグイン（または1.0.xのFile Mod）を復元します。
