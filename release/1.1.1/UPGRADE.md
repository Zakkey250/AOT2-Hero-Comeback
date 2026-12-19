# Update to AOT2 Hero Comeback 1.1.1

## English

1. Close AOT3. If you used Hero Comeback 1.0.x, move the generated File Mod `aot3mods\files\AOT2 Hero Comeback` to a backup folder **outside** `aot3mods\files`. Version 1.1.1 does not need it. Keep the backup if you may want to roll back.
2. Back up the previous plugin if you may want to return to it: `plugins\zzHeroComebackRuntime.dll`, `plugins\HeroComebackRuntime.ini`, and the `plugins\HeroComebackRuntime` directory.
3. Extract the 1.1.1 ZIP into the AOT3 game folder, allowing it to replace the plugin files. The result must contain `plugins\zzHeroComebackRuntime.dll`, `plugins\HeroComebackRuntime.ini`, and `plugins\HeroComebackRuntime\HeroConverter.dll`.
4. Transfer any settings you want into `plugins\HeroComebackRuntime.ini`. If you previously set a slot, save folder, or cape option, copy those values. The new `[Equipment] ImportEquipment=1` is enabled by default. Set it to `0` if you want the 1.1.0 appearance-only behavior.
5. Keep Mod Loader and Outfit Framework in place. Enable only one Outfit Framework provider and let its setup finish. Launch AOT3 through Steam and wait for the startup conversion (about 25–30 seconds). Check that `plugins\HeroComebackRuntime.log` names the expected AOT2 slot, contains `Opened converted AOT2 appearance from RAM` and `Loaded appearance with cape visible`, and prints the gear names. Then check the returning member in the field.

If Outfit Framework shows a message that outfit packs were prepared and asks for a restart, close AOT3 and start it again before checking the outfits. If you see an Outfit Framework log line containing `sub-outfits: ... memory fault`, see **KNOWN-ISSUES.md**; the game and outfit still load.

To return to 1.1.0 or 1.0.x, close AOT3, remove the 1.1.1 plugin as described in **INSTALL.md**, and restore the previous plugin files (or the 1.0.x File Mod) from backup. Older versions have the compatibility limits described in their documentation.

## 日本語

1. AOT3を終了します。Hero Comeback 1.0.xを使用していた場合は、生成済みのFile Mod `aot3mods\files\AOT2 Hero Comeback` を `aot3mods\files` の外へバックアップします。1.1.1では不要です。元に戻せるように残してください。
2. 旧版へ戻せるように、`plugins\zzHeroComebackRuntime.dll`、`plugins\HeroComebackRuntime.ini`、`plugins\HeroComebackRuntime` フォルダーをゲーム外へバックアップします。
3. 1.1.1のZIPをAOT3のゲームフォルダーへ展開し、プラグインを置き換えます。`plugins\zzHeroComebackRuntime.dll`、`plugins\HeroComebackRuntime.ini`、`plugins\HeroComebackRuntime\HeroConverter.dll` が配置されていれば正しい状態です。
4. 使用したい設定を `plugins\HeroComebackRuntime.ini` に反映します。以前にスロット、セーブの場所、マント表示を指定していた場合は、その値をコピーしてください。新しい `[Equipment] ImportEquipment=1` が既定で有効です。1.1.0と同じ容姿のみの動作にしたい場合は `0` にします。
5. Mod LoaderとOutfit Frameworkはそのまま残します。Outfit Frameworkの提供元は1つだけ有効にし、初回生成を終えてから起動してください。SteamからAOT3を起動し、起動時の変換（約25～30秒）を待ちます。`plugins\HeroComebackRuntime.log` にAOT2のスロット番号、`Opened converted AOT2 appearance from RAM`、`Loaded appearance with cape visible`、装備名が記録されていることを確認し、フィールドで「彼」を確認してください。

Outfit Frameworkがパックを準備した旨のメッセージを表示して再起動を求めた場合は、AOT3を閉じて再起動してから衣装を確認してください。Outfit Frameworkのログに `sub-outfits: ... memory fault` が含まれる場合は **KNOWN-ISSUES.md** を参照してください。ゲームと衣装はそのまま読み込まれます。

1.1.0または1.0.xへ戻す場合は、AOT3を終了し、**INSTALL.md** の手順で1.1.1を取り外して、バックアップした旧プラグイン（または1.0.xのFile Mod）を復元します。旧版の併用制限は旧版の説明に従います。
