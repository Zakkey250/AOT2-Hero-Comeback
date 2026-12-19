# AOT2 Hero Comeback

## Short description / 短い紹介文

Bring your AOT2: Final Battle hero's appearance and equipped blades, scabbards, and omni-directional mobility gear to the returning squad member in AOT3. Version 1.1.4 converts everything at startup and works with Outfit Framework.

『進撃の巨人２ -Final Battle-』の主人公の容姿と装備（ブレード・鞘・立体機動装置）を、『進撃の巨人３』の前作連動分隊員「彼」へ起動時に自動で引き継ぎます。1.1.4はOutfit Frameworkと併用できます。

## English

### Which version fits your setup?

- **Appearance and equipment, dynamic — 1.1.4 (recommended).** Automatic startup conversion of both appearance and the equipped AOT2 blade, scabbards, and mobility gear. Works with Outfit Framework. No File Mod or build step.
- **Appearance and equipment, previous — 1.1.3.** Superseded by 1.1.4. Includes the Mod Loader startup fixes; 1.1.4 adds the conversion-speed, timeout, cape-clearance, and memory-hardening changes.
- **Appearance only, dynamic — 1.1.0.** The previous update, for setups that want automatic appearance conversion and AOT3's battle equipment.
- **Original build-time File Mod — 1.0.0 (legacy).** The first release generated a File Mod with `Build Mod.cmd` and included equipment transfer. It is not needed with 1.1.4.

### What 1.1.4 does

- **Appearance at startup.** The plugin reads your local AOT2: Final Battle installation and save, converts the chosen appearance, and serves it to AOT3 from memory. Save any changes in AOT2 and relaunch AOT3 to see them.
- **Equipment at startup.** It reads the blade, scabbards, and omni-directional mobility gear equipped on the AOT2 protagonist and builds the equipment tables for the current launch. Temporary archive copies are written under `%LOCALAPPDATA%\AOT2HeroComeback\RuntimeCache` and served only to AOT3; the game's installed files and save files are not edited.
- **Startup compatibility fixes.** 1.1.4 reads `filemods.txt` itself instead of executing the Mod Loader UI planner, and adds each `aot3mods\mods\<mod>` folder to its private Python's module search path. Helper modules such as `modloader_strings` can therefore be imported.
- **Conversion timeout, speed, and cape clearance (1.1.4).** Equipment conversion now allows up to 180 seconds before fallback and shares repeated texture conversions in a cache (about 19 to 9 seconds for the tested Perfected-set conversion). The stock cape uses the larger M2621 arm colliders against the imported body. Texture sizes and vertex buffers are bounded before expansion/allocation.
- **Outfit Framework.** Tested with Outfit Framework 0.5.0. The 1.1.4 verification used the Framework B provider; the 1.1.0 release was verified with Framework A. The plugin follows whichever provider is active and merges the equipment-table rows with it. Enable only one Framework provider at a time. If the Framework rebuilds its packs, follow its restart message. [Outfit Framework](https://www.nexusmods.com/attackontitan3/mods/80)
- **Tested with two appearances.** Verified in the field with AOT2 slot 0 and with a synthetic different-appearance save derived from slot 1. Both retained the equipped Blazing gear set.
- **Settings.** `[Equipment] ImportEquipment=1` is the default. Set it to `0` to keep AOT3's battle equipment and import appearance only. `[Appearance] HideCapeAtHeadquarters` controls the cape at Corps Headquarters. `[AOT2] Slot` chooses the AOT2 slot.
- **Cape at headquarters.** The returning member's cape is hidden at Corps Headquarters by default. Set `HideCapeAtHeadquarters=0` to show it there.

### What's changed from 1.1.0 to 1.1.4

- 1.1.2 fixed the `No module named 'modloader_strings'` error from the Mod Loader UI planner by reading `filemods.txt` locally. 1.1.3 added the `aot3mods\mods\<mod>` folders to the private Python search path. 1.1.4 adds the shared texture cache, the 180-second startup wait, stock-cape collision clearance, and the Daybreak memory limits.
- The blade, scabbard, and mobility-gear transfer from 1.0.0 is restored in the dynamic startup model.
- The equipment tables are merged with the active Outfit Framework tables instead of replacing them, and are served from a per-launch temporary cache.
- A late file-import hook keeps the appearance and equipment resources in front of Outfit Framework's index hook, so both mods work together.
- The plugin falls back to appearance only if equipment conversion fails, and logs the reason.

### Requirements and updating

Windows Steam versions of AOT2: Final Battle and AOT3, a Final Battle save, and Mod Loader 1.0.24. Tested on AOT3 Build ID `26917873` and AOT2 build `4403644`. Follow **INSTALL.md** for a fresh installation and **UPGRADE.md** when coming from 1.1.3 or earlier. The 1.0.x File Mod `aot3mods\files\AOT2 Hero Comeback` is not needed by 1.1.4; move it out of `aot3mods\files` and keep a backup. [Mod Loader](https://www.nexusmods.com/attackontitan3/mods/13)

**Known issues.** Startup waits while conversion runs (about 25–30 seconds on the tested machine). Some outfits can clip through the chest harness. Intermittent AOT3 startup crashes have occurred with and without appearance conversion. Outfit Framework may log a harmless `sub-outfits: ... memory fault` line. See **KNOWN-ISSUES.md** for details and the information to include in a report.

## 日本語

### バージョンの選び方

- **容姿と装備を自動で引き継ぐ場合 — 1.1.4（推奨）。** 起動時に容姿と、AOT2で装備していたブレード・鞘・立体機動装置を自動で変換します。Outfit Frameworkと併用でき、File Modの生成や事前ビルドは不要です。
- **前回の容姿＋装備版 — 1.1.3。** 1.1.4に置き換えました。Mod Loaderの起動修正を含み、1.1.4で変換速度・待機時間・マントのクリアランス・メモリ対策を追加しています。
- **容姿だけを自動で引き継ぐ場合 — 1.1.0。** Outfit Frameworkとの併用を優先し、戦闘装備はAOT3側を使う旧更新版です。
- **初版の事前生成File Mod — 1.0.0（旧方式）。** `Build Mod.cmd` でFile Modを生成し、装備も引き継ぐ初版です。1.1.4では不要です。

### 1.1.4の内容

- **起動時の容姿変換。** 手元のAOT2 -Final Battle-とセーブから容姿を読み取り、メモリ上で変換してAOT3に渡します。AOT2で容姿を変更したら、セーブしてAOT3を再起動すると反映されます。
- **起動時の装備変換。** AOT2主人公が装備しているブレード・鞘・立体機動装置を読み取り、その起動用の装備テーブルを生成します。`%LOCALAPPDATA%\AOT2HeroComeback\RuntimeCache` に一時アーカイブを作成し、その起動のAOT3にだけ渡します。ゲーム本体のファイルとセーブは変更しません。
- **起動時の互換性修正。** 1.1.4はMod Loader UIのfilemodsプランナーを実行せず、`filemods.txt` を自分で読み取ります。さらに `aot3mods\mods\<mod>` の各フォルダーをプライベートPythonのモジュール検索パスへ追加し、`modloader_strings` などのヘルパーをインポートできるようにします。
- **変換タイムアウト・速度・マントのクリアランス（1.1.4）。** 装備変換はフォールバックまで最大180秒待ちます。繰り返しのテクスチャ変換はキャッシュを共有します（検証したPerfectedセットの変換で約19秒→約9秒）。AOT3標準マントはインポートした身体向けにM2621相当の大きい腕コライダーを使用します。テクスチャサイズと頂点バッファは展開・確保の前に制限されます。
- **Outfit Framework。** 0.5.0で動作を確認しました。1.1.4の検証ではFramework B、1.1.0ではFramework Aを使用しました。プラグインは有効な提供元を読み取り、そのテーブルと装備テーブルを統合します。提供元は1つだけ有効にしてください。Frameworkがパックを再生成したときは、表示される再起動メッセージに従ってください。 [Outfit Framework](https://www.nexusmods.com/attackontitan3/mods/80)
- **2種類の容姿で検証。** AOT2スロット0と、スロット1から作った別容姿の合成セーブの両方で、フィールドに装備のブレイジング一式が表示されることを確認しました。
- **設定。** `[Equipment] ImportEquipment=1` が既定です。`0` にするとAOT3側の戦闘装備のまま、容姿のみを引き継ぎます。`[Appearance] HideCapeAtHeadquarters` で兵団基地のマント表示を、`[AOT2] Slot` で使用するAOT2のスロットを指定できます。
- **兵団基地でのマント。** 「彼」のマントは兵団基地では既定で非表示です。基地でも着用させるには `HideCapeAtHeadquarters=0` にします。

### 1.1.0から1.1.4への変更点

- 1.1.2はMod Loader UIのfilemodsプランナーへの依存を取り除き、`filemods.txt` を自前で読み取るよう修正しました。1.1.3は `aot3mods\mods\<mod>` の各フォルダーをプライベートPythonの検索パスへ追加しました。1.1.4は共有テクスチャキャッシュ、180秒の起動待機、標準マントのコライダー拡大、Daybreakのメモリ上限を追加しました。
- 1.0.0にあったブレード・鞘・立体機動装置の引き継ぎを、起動時変換方式の中で復活させました。
- 装備テーブルはOutfit Frameworkのテーブルを置き換えるのではなく統合し、起動ごとの一時キャッシュから渡します。
- ファイル読み込みのフックをOutfit Frameworkの索引フックより後に設置し、容姿と装備のリソースを両方とも読み込めるようにしました。
- 装備の変換に失敗した場合は理由をログに記録し、容姿のみで続行します。

### 必要環境と更新

WindowsのSteam版AOT2 -Final Battle-とAOT3、Final Battleのセーブ、Mod Loader 1.0.24。AOT3のBuild ID `26917873`、AOT2のビルド `4403644` で検証しました。新規導入は **INSTALL.md**、1.1.3以前からの更新は **UPGRADE.md** を参照してください。1.0.xのFile Mod `aot3mods\files\AOT2 Hero Comeback` は1.1.4では不要です。`aot3mods\files` の外へバックアップして退避してください。 [Mod Loader](https://www.nexusmods.com/attackontitan3/mods/13)

**既知の問題。** 起動時に変換の完了を待つため、検証環境ではタイトルへ進むまで約25～30秒かかりました。衣装によっては胸元のベルトがめり込む場合があります。容姿変換の有無にかかわらず、AOT3本体の断続的な起動失敗が発生したことがあります。Outfit Frameworkのログに無害な `sub-outfits: ... memory fault` 行が出ることがあります。詳細と報告に必要な情報は **KNOWN-ISSUES.md** を参照してください。

## Credits and AI disclosure / クレジットとAIの使用

Game assets belong to their respective rights holders. Mod Loader is by AlystriaAI. Outfit Framework is by NefHelvet. OpenAI Codex was used to develop the original conversion and the 1.1.0 description. The 1.1.1 equipment transfer and Outfit Framework compatibility work, the 1.1.2/1.1.3 startup fixes, and the 1.1.4 improvements, were prepared with DeepSeek Harness. The existing cover was created with OpenAI ImageGen using gameplay screenshots as references.

ゲーム資産は各権利者に帰属します。Mod Loaderの作者はAlystriaAI、Outfit Frameworkの作者はNefHelvetです。元の変換実装と1.1.0の掲載文の作成にはOpenAI Codexを使用しました。1.1.1の装備引き継ぎとOutfit Framework対応、1.1.2/1.1.3の起動修正、1.1.4の改良にはDeepSeek Harnessを使用しました。既存の表紙はゲーム内スクリーンショットを参照し、OpenAI ImageGenで作成しました。
