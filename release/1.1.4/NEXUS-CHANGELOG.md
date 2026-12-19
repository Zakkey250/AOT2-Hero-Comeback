# AOT2 Hero Comeback 1.1.4

## Changes from 1.1.3 / 1.1.3からの変更

## English

- **Equipment conversion timeout fixed.** The startup wait before falling back to the original resource provider was raised from 60 to 300 seconds (5 minutes). This addresses `Conversion timed out; using the original resource provider for this run` with equipment conversion enabled, including the Perfected ultimate set (`Perfected Blade/Scabbard/Gear - Ultimate`).
- **Faster conversion.** Repeated AOT2 texture conversions now share a cache across the appearance and equipment passes. On the test machine the Perfected ultimate set conversion dropped from about 19.1 seconds to about 9.3 seconds with the same output lengths; the Blazing set also converted in about 9.2 seconds.
- **Partial cape clipping mitigation.** The stock AOT3 cape now uses the larger M2621 arm colliders against the imported AOT2 body when cloth simulation is enabled. This targets the reported cape cutting through the body with the default outfit. The reporter found that lowering the AOT2 height reduces the clipping; a height-aware cape fit is not yet included, so tall avatars may still see clipping.
- **Daybreak memory-hardening.** Texture dimensions are limited to 4096 and a decoded texture to 64 MiB before expansion. AOT2 headwear vertex buffers are bounds-checked and sized once before allocation, and their index/65536-vertex limits are checked earlier. Blade tangent data is validated as a view and copied only when repair is needed.
- **Tests.** `qa/test_filemod_order.py` (11 tests) and `qa/test_performance.py` (5 tests) pass. The offline Perfected-set conversion completed with 129 resources and gear `真式刀身・極, 真式鞘・極, 真式装置・極`.
- **Updating from 1.1.3.** Close AOT3, extract the 1.1.4 ZIP over the plugin files, and keep your existing `HeroComebackRuntime.ini`. No settings need to be re-entered.

## 日本語

- **装備変換のタイムアウトを修正。** 元のリソース提供元へフォールバックするまでの起動待機を60秒から300秒（5分）へ延ばしました。装備変換を有効にしたときの `Conversion timed out; using the original resource provider for this run`、Perfected ultimate set（`Perfected Blade/Scabbard/Gear - Ultimate`）の報告に対応します。
- **変換を高速化。** 同じAOT2テクスチャの変換結果を容姿・装備の間で共有するキャッシュを追加しました。検証環境ではPerfected ultimate setの変換が約19.1秒から約9.3秒へ短縮され、出力サイズは同じでした。ブレイジング一式も約9.2秒で変換されました。
- **マントのめり込み対策（部分的な緩和）。** AOT3標準マントの布シミュレーションで、インポートしたAOT2身体に対してM2621相当の大きめの腕コライダーを使うようにしました。デフォルト衣装でマントが身体を突き抜けるという報告への対策です。報告者によるとAOT2の身長を下げるとめり込みが減るため、身長に追従するマント形状の対応はまだ未実装です。背の高いアバターではめり込みが残る可能性があります。
- **Daybreakのメモリ指摘への対策。** テクスチャの辺を4096以下、展開後を64 MiB以下に制限してから展開します。AOT2ヘッドウェアの頂点バッファは確保前に範囲を検証し、必要なサイズで1回だけ確保します。頂点数の上限とインデックス範囲の検証も前倒ししました。ブレードの接線データはビューで検証し、修復が必要な場合だけコピーします。
- **テスト。** `qa/test_filemod_order.py`（11件）と `qa/test_performance.py`（5件）が成功しました。Perfectedセットのオフライン変換は129リソース、装備 `真式刀身・極, 真式鞘・極, 真式装置・極` で完了しました。
- **1.1.3からの更新。** AOT3を終了し、1.1.4のZIPをプラグインファイルへ上書き展開してください。既存の `HeroComebackRuntime.ini` はそのまま使えます。設定の再入力は不要です。
