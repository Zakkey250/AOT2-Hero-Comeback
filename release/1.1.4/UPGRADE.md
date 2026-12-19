# Update to AOT2 Hero Comeback 1.1.4

## English

1. Close AOT3. If you may want to roll back, back up the previous plugin files: `plugins\zzHeroComebackRuntime.dll`, `plugins\HeroComebackRuntime.ini`, and the `plugins\HeroComebackRuntime` directory.
2. If you used Hero Comeback 1.0.x, keep the generated File Mod `aot3mods\files\AOT2 Hero Comeback` moved outside `aot3mods\files`. Version 1.1.4 does not need it.
3. Extract the 1.1.4 ZIP into the AOT3 game folder, allowing it to replace the plugin files. The result must contain `plugins\zzHeroComebackRuntime.dll`, `plugins\HeroComebackRuntime.ini`, and `plugins\HeroComebackRuntime\HeroConverter.dll`.
4. Keep your settings in `plugins\HeroComebackRuntime.ini`. No configuration change is needed for 1.1.4. `[Equipment] ImportEquipment=1` remains the default.
5. Keep Mod Loader and Outfit Framework in place. Enable only one Outfit Framework provider. Launch AOT3 through Steam and wait for the startup conversion. It normally takes about 10–30 seconds on the tested machine; 1.1.4 now allows up to 300 seconds before falling back. Check `plugins\HeroComebackRuntime.log` for the AOT2 slot and gear names.

Version 1.1.4 adds:

- Shared texture-conversion caching. Repeated requests for the same AOT2 texture and adjustment reuse the first result. An offline conversion of the Perfected ultimate set (IDs 87/87/87) dropped from about 19.1 seconds to about 9.3 seconds on the test machine.
- The startup wait was raised from 60 to 300 seconds (5 minutes), so equipment conversion is not abandoned early on a slower machine or with a large loadout.
- Stock-cape collision clearance for the imported AOT2 body (the larger M2621 arm colliders), intended to stop the cape clipping through the body.
- Daybreak memory-hardening changes: bounded texture dimensions/decoded size, vertex-data bounds checked before allocation, and a blade-tangent view validated before copying.

If Outfit Framework shows a message that outfit packs were prepared and asks for a restart, close AOT3 and start it again before checking the outfits.

## 日本語

1. AOT3を終了します。元に戻せるように、`plugins\zzHeroComebackRuntime.dll`、`plugins\HeroComebackRuntime.ini`、`plugins\HeroComebackRuntime` フォルダーをゲーム外へバックアップします。
2. Hero Comeback 1.0.xの生成済みFile Mod `aot3mods\files\AOT2 Hero Comeback` は `aot3mods\files` の外に退避したままにしてください。1.1.4では不要です。
3. 1.1.4のZIPをAOT3のゲームフォルダーへ展開し、プラグインを置き換えます。`plugins\zzHeroComebackRuntime.dll`、`plugins\HeroComebackRuntime.ini`、`plugins\HeroComebackRuntime\HeroConverter.dll` が配置されていれば正しい状態です。
4. `plugins\HeroComebackRuntime.ini` の設定はそのまま使えます。1.1.4で設定変更は不要です。`[Equipment] ImportEquipment=1` が既定です。
5. Mod LoaderとOutfit Frameworkはそのまま残します。Outfit Frameworkの提供元は1つだけ有効にしてください。SteamからAOT3を起動し、起動時変換を待ちます。検証環境では通常10～30秒ほどです。1.1.4はフォールバックまでの待機を300秒（5分）に延ばしました。`plugins\HeroComebackRuntime.log` にAOT2スロットと装備名が記録されていることを確認してください。

1.1.4の変更:

- テクスチャ変換の共有キャッシュを追加。同じAOT2テクスチャと同じ調整の再変換を避けます。Perfected ultimate set（ID 87/87/87）のオフライン変換は約19.1秒から約9.3秒へ短縮されました。
- 起動待機時間を60秒から300秒（5分）へ延長。遅い環境や大きな装備でも、変換を途中で打ち切られにくくします。
- インポートしたAOT2身体向けに、AOT3標準マントの腕コライダーをM2621相当へ拡大。マントが身体を突き抜ける問題への対策です。
- Daybreakのメモリ指摘への対策: テクスチャサイズ・展開後サイズの上限、頂点データの確保前の範囲検証、ブレード接線データのビュー検証。

Outfit Frameworkがパックを準備した旨のメッセージを表示して再起動を求めた場合は、AOT3を閉じて再起動してから衣装を確認してください。
