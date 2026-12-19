# AOT2 Hero Comeback 1.1.5

## English

### What this version does

Version 1.1.5 imports the AOT2: Final Battle protagonist's **appearance and equipped gear** (blades, scabbards, and omni-directional mobility gear) for the returning AOT2 squad member in AOT3. It keeps the 1.1.0 startup conversion model: no File Mod is generated and no `Build Mod.cmd` step is needed.

Appearance is served from memory. For equipment, the plugin builds temporary copies of the affected equipment-table archives for the current launch under `%LOCALAPPDATA%\AOT2HeroComeback\RuntimeCache`, merges them with any active Outfit Framework tables, and serves those copies only to AOT3. The game's installed files and save files are not edited. Temporary copies for older launches are removed at the next launch.

### Install

1. Install the Windows Steam versions of **Attack on Titan 2: Final Battle** and **Attack on Titan 3**, and use the **AOT3 Mod Loader 1.0.24** distribution. The supported AOT3 Steam Build ID is `26917873`. AOT2 was tested with build `4403644`. [Mod Loader](https://www.nexusmods.com/attackontitan3/mods/13)
2. In AOT2, save the appearance and equipment loadout you want to transfer, then exit AOT2. Close AOT3. If you have Hero Comeback 1.1.4 or earlier, follow **UPGRADE.md** first.
3. Open **AOT3 → Properties → Installed Files → Browse** in Steam and extract the ZIP there. The result must contain `plugins\zzHeroComebackRuntime.dll`, `plugins\HeroComebackRuntime.ini`, and `plugins\HeroComebackRuntime\HeroConverter.dll`.
4. Launch AOT3 normally through Steam. Conversion runs during startup and AOT3 waits for it (about 15–35 seconds on the tested machine; up to 300 seconds on a slow system). No Mod Loader File Mod needs to be enabled for Hero Comeback.
5. Check the returning squad member from AOT2. The hero should have the AOT2 appearance and, with the default settings, the equipped AOT2 blade, scabbards, and mobility gear. Open `plugins\HeroComebackRuntime.log` and look for the AOT2 slot number, `Opened converted AOT2 appearance from RAM`, `Loaded appearance with cape visible`, and the printed gear names if something is missing.

### Settings

Edit `plugins\HeroComebackRuntime.ini` while AOT3 is closed. Changes take effect on the next AOT3 launch.

- `[Equipment] ImportEquipment=1` imports the equipped AOT2 blade, scabbards, and mobility gear. Set it to `0` to keep AOT3's battle equipment and import appearance only (the 1.1.0 behavior). If equipment conversion encounters a problem, the plugin logs the reason and continues with appearance only.
- `[Appearance] HideCapeAtHeadquarters=1` hides the returning member's cape at Corps Headquarters. Set it to `0` to show the cape there.
- `[AOT2] Slot=` uses the slot selected in AOT2 when left blank. `Slot=1` selects the second slot. `GameDirectory` and `SaveDirectory` can override automatic detection of the AOT2 game folder and its `SAVEDATA` folder.
- `[BodyOverride]` is optional. It accepts `width`, `chest`, `arm`, `height`, and `leg` values and changes only the imported body without editing the AOT2 save. Width/chest/arm/leg accept 0.5–2.0; height accepts 0.5–1.2 (above 1.2 can glitch the character). Leave a value blank to use the AOT2 slider. Example: `height=0.9` can give the stock cape more clearance on a tall avatar. The runtime log prints the applied body values and overrides.

### Outfit Framework

Outfit Framework 0.5.0 can remain enabled. Enable exactly one Framework provider (`Outfit Framework A` or `Outfit Framework B`). The plugin follows whichever provider is active and merges the equipment-table rows with that provider. If Outfit Framework rebuilds its packs and shows a message asking you to close and restart, follow that message. See **KNOWN-ISSUES.md** for a harmless Outfit Framework log message that can appear.

### Uninstall

Close AOT3 and move these out of the game folder:

- `plugins\zzHeroComebackRuntime.dll`
- `plugins\HeroComebackRuntime.ini`
- `plugins\HeroComebackRuntime` (the private runtime directory)
- `plugins\HeroComebackRuntime.log` (optional)

You can also delete `%LOCALAPPDATA%\AOT2HeroComeback\RuntimeCache` while AOT3 is closed; it is recreated at the next launch.

---

## 日本語

### このバージョンの内容

1.1.5は、『進撃の巨人２ -Final Battle-』の主人公の**容姿と装備**（ブレード・鞘・立体機動装置）を、『進撃の巨人３』の前作連動分隊員「彼」に引き継ぎます。1.1.0の起動時変換方式を維持しており、File Modの生成や `Build Mod.cmd` の実行は不要です。

容姿はメモリ上から読み込みます。装備は、起動ごとに `%LOCALAPPDATA%\AOT2HeroComeback\RuntimeCache` へ装備テーブル用アーカイブの一時コピーを作成し、有効なOutfit Frameworkのテーブルと統合して、その起動のAOT3にだけ渡します。ゲーム本体のファイルとセーブは変更しません。古い起動の一時コピーは次回起動時に削除されます。

### 新規導入

1. WindowsのSteam版 **『進撃の巨人２ -Final Battle-』**、**『進撃の巨人３』**、**AOT3 Mod Loader 1.0.24** を用意します。対応するAOT3のSteam Build IDは `26917873`、AOT2は `4403644` で検証しました。 [Mod Loader](https://www.nexusmods.com/attackontitan3/mods/13)
2. AOT2で引き継ぐ容姿と装備を保存して終了し、AOT3も終了します。Hero Comeback 1.1.4以前を導入済みの場合は、先に **UPGRADE.md** を確認してください。
3. Steamの **AOT3 → プロパティ → インストール済みファイル → 参照** からゲームフォルダーを開き、ZIPを展開します。`plugins\zzHeroComebackRuntime.dll`、`plugins\HeroComebackRuntime.ini`、`plugins\HeroComebackRuntime\HeroConverter.dll` が配置されていれば正しい展開先です。
4. Steamから普段どおりAOT3を起動します。起動時に変換が実行され、AOT3は完了まで待ちます（検証環境で約15～35秒、遅い環境では最大300秒）。Hero Comeback用のMod Loader File Modを有効にする必要はありません。
5. 前作連動の分隊員「彼」を確認します。既定ではAOT2の容姿に加え、装備していたAOT2のブレード・鞘・立体機動装置が表示されます。反映されない場合は `plugins\HeroComebackRuntime.log` でAOT2のスロット番号、`Opened converted AOT2 appearance from RAM`、`Loaded appearance with cape visible`、装備名の行を確認してください。

### 設定

AOT3を終了して `plugins\HeroComebackRuntime.ini` を編集します。変更は次回のAOT3起動時に反映されます。

- `[Equipment] ImportEquipment=1` で、AOT2で装備していたブレード・鞘・立体機動装置を引き継ぎます。`0` にするとAOT3側の戦闘装備のまま容姿だけを引き継ぎます（1.1.0と同じ動作）。装備の変換で問題が発生した場合は、理由をログに記録し、容姿のみで続行します。
- `[Appearance] HideCapeAtHeadquarters=1` で兵団基地にいる「彼」のマントを隠します。基地でも着用させるには `0` にします。
- `[AOT2] Slot=` は空欄ならAOT2で最後に選んだスロットを使います。`Slot=1` は2番目のスロットです。自動検出で見つからない場合は `GameDirectory` と `SaveDirectory` でAOT2のゲームフォルダーと `SAVEDATA` フォルダーを指定できます。
- `[BodyOverride]` は任意です。`width`・`chest`・`arm`・`height`・`leg` を指定でき、AOT2のセーブを編集せずにインポートする身体だけを変更します。width/chest/arm/legは0.5～2.0、heightは0.5～1.2です（1.2超はキャラクターが異常になる場合があります）。空欄ならAOT2のスライダー値を使用します。例: `height=0.9` で背の高いアバターの標準マントに余裕ができます。実行時ログには適用後の体型値と上書き内容が出力されます。

### Outfit Framework

Outfit Framework 0.5.0は有効のまま使えます。`Outfit Framework A` と `Outfit Framework B` のうち、有効にするのは1つだけにしてください。プラグインは有効な提供元を読み取り、そのテーブルと装備テーブルを統合します。Outfit Frameworkがパックを再生成して「ゲームを閉じて再起動するよう」求めるメッセージを表示した場合は、その指示に従ってください。通常の動作でも表示される可能性があるOutfit Frameworkのログ行は **KNOWN-ISSUES.md** を参照してください。

### アンインストール

AOT3を終了し、ゲームフォルダーから以下を退避します。

- `plugins\zzHeroComebackRuntime.dll`
- `plugins\HeroComebackRuntime.ini`
- `plugins\HeroComebackRuntime`（同梱ランタイムのフォルダー）
- `plugins\HeroComebackRuntime.log`（任意）

AOT3を閉じている間に `%LOCALAPPDATA%\AOT2HeroComeback\RuntimeCache` を削除してもかまいません。次回起動時に再作成されます。
