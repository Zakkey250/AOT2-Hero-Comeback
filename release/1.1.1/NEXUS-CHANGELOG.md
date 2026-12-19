# AOT2 Hero Comeback 1.1.1

## Changes from 1.1.0 / 1.1.0からの変更

## English

- **Equipment is back.** 1.1.0 imported appearance only. 1.1.1 restores the blade, scabbards, and omni-directional mobility gear equipped in AOT2, while keeping the 1.1.0 startup conversion. No File Mod or `Build Mod.cmd` step is needed.
- **Outfit Framework compatibility.** With Outfit Framework 0.5.0 enabled, the converted appearance and equipment resources are used while the Framework's outfits remain active. The plugin installs its resource hook after the Framework's index hook; 1.1.0 was verified with Framework A, and 1.1.1 was verified with Framework B. Enable only one Framework provider at a time.
- **Dynamic equipment tables.** For each launch, equipment-table archives are built under `%LOCALAPPDATA%\AOT2HeroComeback\RuntimeCache`, merged with the active Outfit Framework tables, and served only to AOT3. The game's installed files and saves are not edited; only the archive that wins each table is patched.
- **Fallback.** If equipment conversion fails, the reason is written to `plugins\HeroComebackRuntime.log` and the launch continues with the appearance-only result. `[Equipment] ImportEquipment=0` selects appearance-only deliberately.
- **Two appearances tested.** Windows Steam AOT3 Build ID `26917873`, AOT2 build `4403644`, Mod Loader 1.0.24, Outfit Framework 0.5.0. The returning member was checked in the field with AOT2 slot 0 (white hat, black cape, Blazing blade), and with a synthetic different-appearance save derived from slot 1 (orange hair, no hat, green cloak, same Blazing gear).
- **Updating from 1.1.0 or 1.0.x.** Move the old generated file mod out of `aot3mods\files` and follow **UPGRADE.md**. See **KNOWN-ISSUES.md** for the startup wait, temporary cache, and existing AOT3 crash reports.

## 日本語

- **装備の引き継ぎが復活しました。** 1.1.0は容姿のみでした。1.1.1では、AOT2で装備していたブレード・鞘・立体機動装置を復元し、1.1.0の起動時変換方式を維持しています。File Modの生成や `Build Mod.cmd` の実行は不要です。
- **Outfit Frameworkとの併用。** Outfit Framework 0.5.0を有効にしたまま、変換後の容姿・装備リソースとFrameworkの衣装を両方使えます。プラグインはFrameworkの索引フックより後にリソースフックを設置します。1.1.0はFramework A、1.1.1はFramework Bで検証しました。Frameworkの提供元は1つだけ有効にしてください。
- **装備テーブルの動的生成。** 起動ごとに `%LOCALAPPDATA%\AOT2HeroComeback\RuntimeCache` へ装備テーブル用アーカイブを作成し、有効なOutfit Frameworkのテーブルと統合して、その起動のAOT3にだけ渡します。ゲーム本体のファイルとセーブは変更せず、各テーブルで最後に有効になるアーカイブだけを書き換えます。
- **フォールバック。** 装備の変換に失敗した場合は理由を `plugins\HeroComebackRuntime.log` に記録し、容姿のみの結果で起動を続けます。`[Equipment] ImportEquipment=0` で意図的に容姿のみにできます。
- **2種類の容姿で検証。** WindowsのSteam版AOT3 Build ID `26917873`、AOT2ビルド `4403644`、Mod Loader 1.0.24、Outfit Framework 0.5.0。フィールドで、AOT2スロット0の「彼」（白い帽子・黒いマント・ブレイジングブレード）と、スロット1から作った別容姿の合成セーブ（オレンジ色の髪・帽子なし・緑マント・同じブレイジング一式）の両方を確認しました。
- **1.1.0または1.0.xからの更新。** 生成済みの旧File Modを `aot3mods\files` の外へ退避し、**UPGRADE.md** に従ってください。起動時の待ち時間、一時キャッシュ、既存のAOT3起動失敗については **KNOWN-ISSUES.md** を参照してください。
