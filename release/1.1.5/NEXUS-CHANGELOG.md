# AOT2 Hero Comeback 1.1.5

## Changes from 1.1.4 / 1.1.4からの変更

## English

- **Optional `[BodyOverride]` body sliders.** The imported body's `width`, `chest`, `arm`, `height`, and `leg` can now be changed from `HeroComebackRuntime.ini` without editing the AOT2 save. Width/chest/arm/leg accept 0.5–2.0. Height accepts 0.5–1.2; the reporter found that 1.7 glitched the whole character, so height is capped at the AOT2 maximum of 1.2. Leave a value blank to use the AOT2 slider. Example: `height=0.9` gives the stock cape more clearance on tall avatars. The runtime log now reports the applied body values and any override, for example `; body width=1.095, chest=1.000, arm=1.080, height=1.000, leg=1.080 (override: chest=1, height=1)`.
- **Smaller converted texture payload for faster loading and lower memory use.** Opaque color-adjusted textures and equipment reflectance maps are now re-encoded to BC1 instead of being left as uncompressed BGRA8. In the tested Blazing-set conversion this reduced converted asset payloads from 94.18 MB to 81.98 MB, and the memory container from 98,765,657 to 85,973,636 bytes. The difference on the test machine's conversion time was about 9.2 to 16.7 seconds; the startup wait remains 300 seconds. Low-end scene-loading time has not yet been independently measured.
- **Carried forward from 1.1.4:** 300-second startup wait, shared texture cache, stock-cape arm-collider clearance, Daybreak memory bounds, and the 1.1.2/1.1.3 Mod Loader startup fixes.
- **Tests.** 24 unit tests pass: `qa/test_filemod_order.py` (11), `qa/test_performance.py` (5), and `qa/test_body_override.py` (8).
- **Updating from 1.1.4.** Close AOT3, extract the 1.1.5 ZIP over the plugin files, and keep your existing settings. The new `[BodyOverride]` section is optional; an old INI without it continues to use the AOT2 height slider.

## 日本語

- **任意の `[BodyOverride]` 体型スライダー。** AOT2のセーブを編集せずに、`HeroComebackRuntime.ini` からインポートする身体の `width`・`chest`・`arm`・`height`・`leg` を変更できます。width/chest/arm/legは0.5～2.0、heightは0.5～1.2までです。報告者によると身長1.7ではキャラクター全体が異常になったため、heightはAOT2の最大値1.2に制限しています。空欄ならAOT2のスライダー値を使用します。例: `height=0.9` で背の高いアバターの標準マントに余裕ができます。ログには適用後の体型値と上書き内容が `; body width=1.095, chest=1.000, arm=1.080, height=1.000, leg=1.080 (override: chest=1, height=1)` のように出力されます。
- **変換テクスチャの縮小による読み込み・メモリ負担の軽減。** 不透明な色調整済みテクスチャと装備の反射マップを、非圧縮BGRA8のままにせずBC1へ再エンコードするようにしました。検証したブレイジング一式では、変換リソースの合計が94.18 MBから81.98 MBへ、メモリコンテナーが98,765,657バイトから85,973,636バイトへ縮小しました。検証環境の変換時間は約9.2秒から約16.7秒に増えましたが、起動待機は300秒のままです。低性能環境でのシーン読み込み時間そのものはまだ独立に計測できていません。
- **1.1.4から引き継ぐ内容:** 300秒の起動待機、共有テクスチャキャッシュ、AOT3標準マントの腕コライダー拡大、Daybreakのメモリ上限、1.1.2/1.1.3のMod Loader起動修正。
- **テスト。** `qa/test_filemod_order.py`（11件）、`qa/test_performance.py`（5件）、`qa/test_body_override.py`（8件）の合計24件が成功しました。
- **1.1.4からの更新。** AOT3を終了し、1.1.5のZIPをプラグインファイルへ上書き展開してください。既存の設定はそのまま使えます。`[BodyOverride]` は任意で、古いINIにセクションがなくてもAOT2の身長スライダーを使います。
