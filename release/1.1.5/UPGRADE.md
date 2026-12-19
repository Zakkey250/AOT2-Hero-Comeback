# Update to AOT2 Hero Comeback 1.1.5

## English

1. Close AOT3. Back up the previous plugin files if you may want to roll back: `plugins\zzHeroComebackRuntime.dll`, `plugins\HeroComebackRuntime.ini`, and the `plugins\HeroComebackRuntime` directory.
2. Extract the 1.1.5 ZIP into the AOT3 game folder, allowing it to replace the plugin files. The result must contain `plugins\zzHeroComebackRuntime.dll`, `plugins\HeroComebackRuntime.ini`, and `plugins\HeroComebackRuntime\HeroConverter.dll`.
3. Keep your settings in `plugins\HeroComebackRuntime.ini`. No existing setting needs to change. `[Equipment] ImportEquipment=1` remains the default.
4. Optional: add the new section if you want to adjust the imported body height without editing the AOT2 save:

   ```ini
   [BodyOverride]
   Height=0.9
   ```

   Values must be from 0.5 to 1.5. Leave `Height=` blank to use the height saved in AOT2. A height around 0.9 was reported to work well for the stock AOT3 cape on a tall avatar; `Height=1.0` also roughly matched the default.
5. Launch AOT3 through Steam and wait for the startup conversion. 1.1.5 re-encodes opaque color-adjusted textures and equipment reflectance maps from uncompressed BGRA8 to BC1, reducing the converted resource payload by about 13%. Conversion may therefore take longer than 1.1.4 on the same machine (about 9.2 to 16.7 seconds in the test machine); the startup wait remains 300 seconds.

Version 1.1.5 also includes all 1.1.4 fixes: the 300-second wait, shared texture caching, stock-cape arm-collider clearance, and the Daybreak memory hardening.

## 日本語

1. AOT3を終了します。元に戻せるように、`plugins\zzHeroComebackRuntime.dll`、`plugins\HeroComebackRuntime.ini`、`plugins\HeroComebackRuntime` フォルダーをバックアップします。
2. 1.1.5のZIPをAOT3のゲームフォルダーへ展開し、プラグインファイルを置き換えます。`plugins\zzHeroComebackRuntime.dll`、`plugins\HeroComebackRuntime.ini`、`plugins\HeroComebackRuntime\HeroConverter.dll` が配置されていれば正しい状態です。
3. `plugins\HeroComebackRuntime.ini` の既存設定はそのまま使えます。`[Equipment] ImportEquipment=1` が既定です。
4. 任意で、AOT2のセーブを編集せずに身長を変更したい場合は、次のセクションを追加します。

   ```ini
   [BodyOverride]
   Height=0.9
   ```

   値は0.5～1.5です。空欄ならAOT2に保存された身長スライダーを使います。報告者によると、背の高いアバターでは0.9がAOT3標準マントとの組み合わせで良好でした。1.0でもほぼ問題ないとの報告があります。
5. SteamからAOT3を起動し、起動時変換を待ちます。1.1.5は不透明な色調整済みテクスチャと装備の反射マップを非圧縮BGRA8からBC1へ再エンコードし、変換リソースを約13%削減します。そのため同じマシンでも1.1.4より変換に時間がかかる場合があります（検証環境では約9.2秒→約16.7秒）。起動待機は300秒のままです。

1.1.5には1.1.4の修正（300秒の起動待機、共有テクスチャキャッシュ、AOT3標準マントの腕コライダー拡大、Daybreakのメモリ対策）も含まれます。
