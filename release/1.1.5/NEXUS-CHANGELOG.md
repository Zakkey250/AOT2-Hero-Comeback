# AOT2 Hero Comeback 1.1.5

## Changes from 1.1.4 / 1.1.4からの変更

## English

- **Optional `[BodyOverride] Height` setting.** The imported body height can now be changed from `HeroComebackRuntime.ini` without editing the AOT2 save. Use a value from 0.5 to 1.5, for example `Height=0.9`; leave it blank to use the AOT2 slider. The reporter found that a lower height gives the stock cape more clearance on tall avatars.
- **Smaller converted texture payload for faster loading and lower memory use.** Opaque color-adjusted textures and equipment reflectance maps are now re-encoded to BC1 instead of being left as uncompressed BGRA8. In the tested Blazing-set conversion this reduced converted asset payloads from 94.18 MB to 81.98 MB, and the memory container from 98,765,657 to 85,973,636 bytes. The difference on the test machine's conversion time was about 9.2 to 16.7 seconds; the startup wait remains 300 seconds. Low-end scene-loading time has not yet been independently measured.
- **Carried forward from 1.1.4:** 300-second startup wait, shared texture cache, stock-cape arm-collider clearance, Daybreak memory bounds, and the 1.1.2/1.1.3 Mod Loader startup fixes.
- **Tests.** 20 unit tests pass: `qa/test_filemod_order.py` (11), `qa/test_performance.py` (5), and `qa/test_body_override.py` (4).
- **Updating from 1.1.4.** Close AOT3, extract the 1.1.5 ZIP over the plugin files, and keep your existing settings. The new `[BodyOverride]` section is optional; an old INI without it continues to use the AOT2 height slider.

## 日本語

- **任意の `[BodyOverride] Height` 設定。** AOT2のセーブを編集せずに、`HeroComebackRuntime.ini` からインポートする身体の身長スケールを変更できます。0.5～1.5の範囲で、例えば `Height=0.9` と書きます。空欄ならAOT2のスライダー値を使用します。報告者によると、背の高いアバターでは身長を下げるとAOT3標準マントとのクリアランスが改善しました。
- **変換テクスチャの縮小による読み込み・メモリ負担の軽減。** 不透明な色調整済みテクスチャと装備の反射マップを、非圧縮BGRA8のままにせずBC1へ再エンコードするようにしました。検証したブレイジング一式では、変換リソースの合計が94.18 MBから81.98 MBへ、メモリコンテナーが98,765,657バイトから85,973,636バイトへ縮小しました。検証環境の変換時間は約9.2秒から約16.7秒に増えましたが、起動待機は300秒のままです。低性能環境でのシーン読み込み時間そのものはまだ独立に計測できていません。
- **1.1.4から引き継ぐ内容:** 300秒の起動待機、共有テクスチャキャッシュ、AOT3標準マントの腕コライダー拡大、Daybreakのメモリ上限、1.1.2/1.1.3のMod Loader起動修正。
- **テスト。** `qa/test_filemod_order.py`（11件）、`qa/test_performance.py`（5件）、`qa/test_body_override.py`（4件）の合計20件が成功しました。
- **1.1.4からの更新。** AOT3を終了し、1.1.5のZIPをプラグインファイルへ上書き展開してください。既存の設定はそのまま使えます。`[BodyOverride]` は任意で、古いINIにセクションがなくてもAOT2の身長スライダーを使います。
