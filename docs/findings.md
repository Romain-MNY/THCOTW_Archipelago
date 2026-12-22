# Spike findings (Task 8)

## 2026-12-21 — T7 live RAM check: PASS
- `tools/live_ram.py` (since removed) found 2 aligned points blocks and 2 aligned inventory blocks in a running game (single-player, Hirschfelden).
- `cash 1`: in-game cash 128940 → 128941 (user confirmed).
- `item 2195774815 10` (9.3x74R polymer-tip, already owned): amount went up by 10 in storage (user confirmed).
- One `locate()` call raised NotFound, and the next call worked. A chunk read probably failed partway; see the T7 follow-up in the ledger.

## Step 1 — Item persists after quit: PASS
- The 7mm Mag soft-point (2851750641), added live in the earlier session, is in `EquipmentOwned` of the saved profile after quitting.
- Cash +1 persisted: the profile after quit shows the new cash.

## Step 3 — Lookout towers: FOUND
The user claimed "Rathenfeldt Northern lookout point" (Hirschfelden), then quit. Diff of the save folder against a snapshot taken just before:
- `statistics_adf`: the stat with name hash **2431309712** went 2 → 3. It appears 3 times in `StatsData` (idx 51/273/392), all equal. The user confirms 3 towers claimed in Hirschfelden. It is unknown whether the counter is total or per-reserve.
- `found_icons_0` (0 = Hirschfelden reserve id): one icon went State 1 → 2, plus 16 newly revealed icons (State 0). There are 9 icons at State 2 but only 3 towers, so State 2 is not tower-only.
- `collectibles_adf`: +1 u64 id in `Collectables`. Icon ids and collectible ids do not match.
- XP +100 (stat 258).

**Rule chosen:** a tower is claimed when stat 2431309712 increases. Credit goes to the reserve whose `found_icons_<reserve_id>` gained a State-2 icon in the same tick, or to the player's current reserve if that is unclear. Locations are numbered per reserve: "Tower: <Reserve> <n>", n = 1..codex tower count. The fresh New Game profile starts at 0.

## Step 2 — Medal mapping: CONFIRMED bronze=3, silver=2, gold=1 (diamond=0 by pattern, not yet seen)
| Date | Species | Shown medal | ScoreRank / log TrophyScore | Score | Integrity |
|---|---|---|---|---|---|
| 2026-12-20 | Saltwater croc | bronze (earlier session) | 3 | 335 | 0 |
| 2026-12-21 | Saltwater croc | SILVER (screenshot) | 2 | 845.23 | 8 (vital organ icon red) |
| 2026-12-21 | Saltwater croc | SILVER (screenshot, all 4 icons green) | 2 | 751.30 | 0 (log only; LastHarvest already overwritten by the next kill) |
| 2026-12-21 | Saltwater croc | silver (not shown) | 2 | 661.86 | 0, 2 shots |
| 2026-12-21 | Banteng (class 9) | GOLD (screenshot, all 4 icons green) | 1 | 114.41 | 0 |
- A failed harvest check seems to lower the medal: 845 shows silver, while an earlier 765 croc is rank 1. The judge uses the shown rank.
- Integrity is non-zero on failure; 8 = the vital-organ icon (the first croc's 1 was a different icon).
## Step 4 — Multiplayer detection: FOUND
- Multiplayer (private hosted lobby): the game process owns **UDP 0.0.0.0:7777**.
- Single-player (New Game session): the game process owns **no UDP socket** (only 17 TCP :443 connections).
- `socialconfig` is server-fetched tuning JSON, not a session flag.
- **Rule:** a UDP socket owned by `theHunterCotW_F.exe` (GetExtendedUdpTable / netstat) means multiplayer, so RAM grants are paused. `/sp` stays as a manual override. Not tested: joining someone else's lobby (as a client).
## Step 5 — Fresh reset: New Game — PASS
- New Game profile: Level 1, Xp 0, skill 0, perk 0, cash 0, 66 owned items (start kit + DLC gifts), spent arrays all 0.
- New Game rewrites almost every save file: hunting_log, statistics, found_icons_*, collectibles, trophy_lodges, missions, fog of war, animal_population_*, regions, codex_seen. It also creates new files for ids 18-22. `achievements_adf` is untouched.
- **Restore rule:** copy back every backup file AND move away files that are not in the backup.

## T15 — packaging and generation (2026-12-21)
- `tools/build_apworld.py` builds `thehunter_cotw.apworld` (27 files, no tests or caches).
- Solo seed, default-ish YAML (Emerald Coast owned, start Australia): generation OK. It warned "too many items for locations; bundling ammo with weapons", and leftover scopes went to Starting Items, as designed.
- Note: Generate.py run headless needs `ModuleUpdate.update_ran = True`; otherwise it waits on a pip prompt for other worlds' optional packages.
- Live e2e (T15 Step 3): PENDING with the user.

## Step 3 correction — towers (2026-12-21, live)
- Stat 2431309712 is a **lifetime** total, not per profile: after a New Game the game restored it (and level, XP and other stats) from the real profile, 0 -> 3. The Emerald Coast tower never showed in it. Do not use it.
- `settings/lookout_linked_pois.linked_pois` (ADF) lists every tower: `List[].Id` = lookout POI ids, `POIList[]` = {Id, Type, Position, ReserveId, ToolTipId}. These ids are the `IconData[].Id` in `found_icons_<reserve_id>`.
- **New rule:** a tower is claimed when its own icon is at State 2. Checked: Hirschfelden before/after gives 2 -> 3 (user says 3); Emerald Coast run gives 1 (user says 1).
- Entries at the map edge (|x| or |z| > 15900) are leftover test towers and are dropped. 236 real towers in all 20 reserves. Layton has 16, not the codex's 17.

## Step 15 live results (2026-12-21, Layton seed 60508767393788920128)
- Tower check: PASS (Layton #1 -> Rangemaster 338 + Ammo in storage).
- Received filler: PASS (Cash 0 -> 5000 in both live copies and in the save).
- Clean kill: PASS (Whitetail Deer -> .44 Gaucho Magnum + Ammo; user confirms a clean harvest).
- Shop refund: PASS (compound_bow_60lb_02 taken back, $6000 refunded, absent from the save, cash 6326).
- Still open: items surviving a game restart, `/endrun` typed in the client.

## Live test, part 2 (2026-12-21)
- Items survive a game restart: PASS (user). `/endrun` typed in the client: PASS (it verifies every file against the backup; level 37, $156321).
- After `/endrun` the client did nothing to the real profile while the game was open.
- .44 Gaucho Magnum was granted and saved (EquipmentOwned) but the game never shows it. `equipment_data` property 0xCFF03E33 is nonzero on gear hidden until a DLC or reward unlocks it. Base-game guns with it: .44 Gaucho, Grankin's Shotgun, Rangemaster 338 Championship. All three are now left out, and pack scopes got their DLC tag.
- New Game hands out .243 + scope, 12G, .357 and .270 Stradivarius, with three of them equipped. The client removes all guns, ammo and scopes before the first grant.
- `EquipmentBackPack[1024]` follows `EquipmentAmount` in the save (Owned + 0x2000). `InventorySlot` holds what is in hand, at no fixed offset: not cleared. **To check live:** does the equipped starter gun leave the hands?
- Starter wipe: PASS live. AP save holds only the bow and 20 arrows; the game emptied the weapon slots itself.
- Live bug: New Game picked before `/startrun` -> the level 1 profile was backed up as the real save. Real save restored from the 19:17 backup and verified. `/startrun` now refuses a new-game profile, or one behind the game's own `slots/*` saves (`/startrun force` overrides).

## Backpack and tents (2026-12-21)
- `EquipmentBackPack[1024]` follows `EquipmentAmount`: a packed list, no doubles, only owned hashes (5 real saves). Adding a hash there puts the item in the backpack: PASS live (Caversham 12G + 12 Ga Buckshot).
- Live: tent from `start_with_tent` can be placed and fast travelled to; the client does not give a second one.
- Tents are normal items in equipment_data group 0xCAA5145E: `equipment_tent_01`..`05` (camo, green, pink, simple camo, white), 6 kg, not hidden. DLC owners get one of each in storage with every New Game. A placed tent leaves `EquipmentOwned`.

## Pictures (2026-12-22)
- `data/pictures.json` is made by `tools/extract_pictures.py`: 332 entries. Ammo was left out on 2026-12-22: it always comes with its gun.
- Guns and scopes: `equipment_data.bin`, string property 0x31E9A4E0 on the item's own node. Species: `codex_data.bin`, `textures/ui/wildlife/codex_*.ddsc`. Reserves: `reserve_<id>.bin`, `textures/ui/select_reserve_image/*.ddsc`.
- `.ddsc`: `AVTX`, u32 format at 8 (71 = BC1/dxt1, 77 = BC3/dxt5), u16 width and height at 12, u32 start of the pixels at 32. No smaller sizes inside. Not compressed in the archives.
- Kivy takes both formats as they are (`s3tc_dxt1`, `s3tc_dxt5`). `blit_buffer` leaves GL error 1280 behind; the pictures are right.
- Kivy `RecycleView`: set `key_viewclass` and `key_size` on its layout. The client's font has no tick sign; the icon font of KivyMD has.
