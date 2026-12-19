# Update to AOT2 Hero Comeback 1.1.5

## English

1. Close AOT3. Back up the previous plugin files if you may want to roll back: `plugins\zzHeroComebackRuntime.dll`, `plugins\HeroComebackRuntime.ini`, and the `plugins\HeroComebackRuntime` directory.
2. Extract the 1.1.5 ZIP into the AOT3 game folder, allowing it to replace the plugin files. The result must contain `plugins\zzHeroComebackRuntime.dll`, `plugins\HeroComebackRuntime.ini`, and `plugins\HeroComebackRuntime\HeroConverter.dll`.
3. Keep your settings in `plugins\HeroComebackRuntime.ini`. No existing setting needs to change. `[Equipment] ImportEquipment=1` remains the default.
4. Optional: add the new section if you want to adjust the imported body sliders without editing the AOT2 save:

   ```ini
   [BodyOverride]
   width=
   chest=
   arm=
   height=0.9
   leg=
   ```

   Leave a value blank to use the AOT2 save. Width/chest/arm/leg accept 0.5–2.0; height accepts 0.5–1.2. Do not set height above 1.2: the reporter found that 1.7 glitched the whole character, and 1.2 is AOT2's maximum. A height around 0.9 was reported to work well for the stock AOT3 cape on a tall avatar; height 1.0 also mostly worked. The log now shows the applied body values and any overrides, e.g. `; body width=1.095, chest=1.000, arm=1.080, height=1.000, leg=1.080 (override: chest=1, height=1)`.
5. Launch AOT3 through Steam and wait for the startup conversion. 1.1.5 re-encodes opaque color-adjusted textures and equipment reflectance maps from uncompressed BGRA8 to BC1, reducing the converted resource payload by about 13%. Conversion may therefore take longer than 1.1.4 on the same machine (about 9.2 to 16.7 seconds in the test machine); the startup wait remains 300 seconds.

Version 1.1.5 also includes all 1.1.4 fixes: the 300-second wait, shared texture caching, stock-cape arm-collider clearance, and the Daybreak memory hardening.

## 日本語

1. AOT3を終了します。元に戻せるように、`plugins\zzHeroComebackRuntime.dll`、`plugins\HeroComebackRuntime.ini`、`plugins\HeroComebackRuntime` フォルダーをバックアップします。
2. 1.1.5のZIPをAOT3のゲームフォルダーへ展開し、プラグインファイルを置き換えます。`plugins\zzHeroComebackRuntime.dll`、`plugins\HeroComebackRuntime.ini`、`plugins\HeroComebackRuntime\HeroConverter.dll` が配置されていれば正しい状態です。
3. `plugins\HeroComebackRuntime.ini` の既存設定はそのまま使えます。`[Equipment] ImportEquipment=1` が既定です。
4. 任意で、AOT2のセーブを編集せずに体型を変更したい場合は、次のセクションを追加します。

   ```ini
   [BodyOverride]
   width=
   chest=
   arm=
   height=0.9
   leg=
   ```

   空欄ならAOT2に保存された値を使います。width/chest/arm/legは0.5～2.0、heightは0.5～1.2です。heightを1.2より大きくしないでください。報告者によると1.7でキャラクター全体が異常になり、1.2がAOT2の最大値です。背の高いアバターではheight=0.9がAOT3標準マントとの組み合わせで良好だったとの報告があります。1.0でもほぼ問題なかったとのことです。ログには適用後の体型値と上書き内容が `; body width=1.095, chest=1.000, arm=1.080, height=1.000, leg=1.080 (override: chest=1, height=1)` のように出力されます。
5. SteamからAOT3を起動し、起動時変換を待ちます。1.1.5は不透明な色調整済みテクスチャと装備の反射マップを非圧縮BGRA8からBC1へ再エンコードし、変換リソースを約13%削減します。そのため同じマシンでも1.1.4より変換に時間がかかる場合があります（検証環境では約9.2秒→約16.7秒）。起動待機は300秒のままです。

1.1.5には1.1.4の修正（300秒の起動待機、共有テクスチャキャッシュ、AOT3標準マントの腕コライダー拡大、Daybreakのメモリ対策）も含まれます。
