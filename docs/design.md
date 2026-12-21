# theHunter: Call of the Wild — Archipelago integration: design

Date: 2026-12-20. Status: draft for approval (builder check done).

## 1. Intent

Make theHunter: Call of the Wild (COTW, PC/Steam) playable as one game in an
[Archipelago](https://github.com/ArchipelagoMW/Archipelago) multiworld. The player hunts
for checks (clean kills, lookout towers, medal milestones) and receives weapons, ammo,
scopes and reserves from other players' worlds, plus filler (cash, skill points, perk points).

The game must enforce this for real, as far as practical: received items appear in the
player's storage while they play, and guns/scopes cannot be bought outside the randomizer.

## 2. Goals, non-goals, anti-goals

Goals
- An `.apworld` (Python) that generates COTW slots: items, locations, regions/logic, options.
- A client that connects COTW to the Archipelago server: detects checks from save files,
  gives items live into the running game, blocks shop purchases of locked gear.
- Works on the current Steam build without patching game code.

Non-goals (v1)
- Multiplayer sessions. All RAM writes happen in single-player only.
- Console versions, Epic/MS Store builds (may work, untested).
- Hunting lodges as checks (user decided: too much).
- Mission / hunt-club / collectible checks.

Anti-goals (would be a failure even if it technically works)
- Corrupting or losing the player's real save. Every write path must have a backup first.
- A client that breaks on every small game patch (no hard-coded addresses or code offsets).
- Getting stuck: generation must guarantee the player can always make a clean kill with
  what they have.

## 3. Proven facts (spikes, 2026-12-20, on the user's own install)

Save location: `Documents\Avalanche Studios\COTW\Saves\<steamid64>\`. Also `slots\0..2\`
subfolders with full save copies (purpose unconfirmed).

Save file format: 32-byte header (`SAVE`…, `COMP`, u32 decompressed size) + zlib stream.
Decompressed data = 5-byte prefix + Avalanche ADF (` FDA`). `kk49/deca`'s `Adf` class parses
it. Files are rewritten while the game runs: reads must retry on partial/locked files.

Kill data
- `trophy_lodges_adf` → `LastHarvest` (last accepted kill) and `SavedHarvests` (kills the
  player chose "save harvest" on). Each record: species `Type` hash, `HarvestReserve`
  (reserve id, e.g. 16 = Emerald Coast), `HarvestedAt` (unix time), `ScoreRank`
  (medal rank), `TrophyScore`, `IntegrityCheckResult`, and `ProjectileHitInfo[]` with one
  entry per hit: `WeaponHash`, `AmmoHash`, `ScopeHash` (0 = no scope / iron sights),
  `ShotDistance`, `OrgansHit`.
- `IntegrityCheckResult == 0` ⇔ in-game "harvest check" all green (seen on 3 clean kills;
  a 4-shot kill gave 1, an older one gave 8 — likely a bitmask of failed checks).
- `hunting_log_adf` → rolling list of recent kills: species hash, region hash, score,
  medal, timestamp (accept time). No weapon. Old entries drop off.
- `LastHarvest` holds only one kill: two accepted kills between client polls lose the
  first one's weapon details.

Player profile (`thp_player_profile_adf`)
- `Level, Xp, SkillPoints, PerkPoints, SkillPointsSpent[16], PerkPointsSpent[16], Cash, …`
  contiguous; `EquipmentUnlocked[1024]`, `EquipmentOwned[1024]` (item hashes, 0 = empty),
  `EquipmentAmount[1024]` (parallel; ammo amount = bullets), `EquipmentBackPack[1024]`,
  `GivenDLCItems[16]`.
- Editing the save while the game runs is lost (game overwrites from RAM). Editing with
  the game fully closed persists.

Live RAM (process `theHunterCotW_F.exe`, plain Win32 `ReadProcessMemory`/`WriteProcessMemory`,
no admin needed)
- The profile lives in RAM with the same layout as the save, 2 live 8-aligned copies
  (plus unaligned file-buffer copies that must not be written).
- Locate by fingerprint taken from the current save, not by code addresses:
  - points/cash: P = bytes of `SkillPointsSpent+PerkPointsSpent` (128 B).
    Level P-20, Xp P-16, SkillPoints P-12, PerkPoints P-8, Cash P+128
    (RAM has 4 bytes padding that the file does not).
  - inventory: O = first 16 hashes of `EquipmentOwned`. `Owned[1024]` at O,
    `Amount[1024]` at O+4096.
- Proven live: +cash (shop updated at once and value was saved on quit), +skill point,
  +perk point (player spent it), new item into first empty `Owned` slot + amount (showed
  in storage at once). Not yet proven: that the added item persists after quit.

Shop data lives in `settings/hp_settings/equipment_data.bin` (game archives; dropzone
override is a known modding path). Not used in v1.

## 4. Approaches considered

A. **Python apworld + CommonClient-based client; save-file reads for checks; RAM writes
   for items/filler.** Chosen. Python is what Archipelago worlds are written in; the
   client gets the standard text window, connect dialog and tracker for free; one
   `.apworld` to install; no game files modified.
B. Same, embedding full deca. Rejected: drags in numba/numpy/PySide-era pins that are hard
   to ship inside an apworld. Use deca only as a reference/dev tool; write a small ADF
   reader for the few files needed.
C. Memory-only client (read kills from RAM too). Rejected: save files already carry
   everything needed for checks; RAM structures for kills are unknown and patch-fragile.

Shop blocking:
- B1 **Take back and refund (chosen, user agreed).** Client watches `Owned` in RAM; any
  gun or scope (or locked ammo type) that appears without being granted by Archipelago is
  removed and its price is added back to `Cash`.
- A1 Dropzone `equipment_data.bin` with prohibitive prices. Possible later polish; breaks
  on game updates and conflicts with other mods.

## 5. The design

### 5.1 Items

| Item | Effect in game | Notes |
|---|---|---|
| Weapon | Hash added to `Owned`, amount 1 | One per weapon model. |
| Ammo type | Hash added to `Owned`, amount = one shop box | Unlocks that ammo type for buying. |
| Weapon + its ammo (bundle) | Weapon + all its ammo types | Used when YAML `bundle_ammo_with_weapon: yes`. |
| Scope | Hash added to `Owned` | Iron sights (`ScopeHash 0`) always allowed. |
| Reserve | Unlocks reserve in logic and in the client's rules | See 5.4. |
| Cash (filler) | `Cash += N` live | |
| Skill point (filler) | `SkillPoints += 1` live | |
| Perk point (filler) | `PerkPoints += 1` live | |

Progression items: weapons, ammo, scopes, reserves. Filler: cash, skill points, perk points.

### 5.2 Locations (checks)

1. **Clean kill per species**: first kill of species S with `IntegrityCheckResult == 0`,
   made with received weapon + ammo (+ scope or none) in a received reserve. One check per
   species, any reserve.
2. **Lookout towers**: one check per tower per reserve, when discovered. Detection source
   not yet found (likely `found_icons_<reserve>`); needs a spike.
3. **Medal milestones** (all species together, clean kills only):
   bronze 1/5/10/20, silver 1/5/10/20, gold 1/5/10/20, diamond 1/2/5.
   Medal = `ScoreRank` mapping (to confirm: which rank number is which medal).

A kill that breaks the rules (unreceived gear or reserve, failed harvest check) sends no
check; the client prints why.

### 5.3 Goal (YAML, one of)

- `unique_species`: X distinct species with a clean, valid kill.
- `trophies`: X trophies of gold-or-better, or X diamonds (option picks which and how many).

### 5.4 Player options (YAML)

- `goal`, `goal_amount` (see 5.3).
- `bundle_ammo_with_weapon`: yes (default)/no.
- `owned_dlc`: list of reserves / weapon packs the player owns. Generation only uses those.
- `starting_reserve`: random among owned, or a fixed one.
- Medal milestones on/off (my call: on by default).

### 5.5 Start and end of a run (user chose: fresh reset of the main profile)

COTW has one profile per Steam account. `slots\0..2` are the game's own rotating
backups made ~15 s after each launch, not separate saves. So an AP run takes over the
main profile and gives it back afterwards.

- **Start run** (game closed, client checks the process): copy the whole save folder to
  a backup outside OneDrive (client data dir, per seed). Then reset the profile to fresh:
  `EquipmentOwned/Amount/BackPack` = starting kit only, `Level` 1, `Xp` 0, `SkillPoints` /
  `PerkPoints` 0, `SkillPointsSpent` / `PerkPointsSpent` zeroed, along with whatever the
  `Skills` data needs to match (to check in a spike), and `Cash` = a small start amount
  (my call: same as a new profile, figure TBD). `GivenDLCItems` stays so DLC freebies
  are not re-given. Trophy lodge, hunting log and other world files stay. The run start
  time filters old kills.
- **End run** (command, game closed): restore the backup. Progress made in the AP profile
  is dropped. My call: also keep a copy of the AP profile, so an unfinished seed can be
  resumed by swapping back.
- The save folder is synced by OneDrive and Steam Cloud. Do resets and restores with the
  game closed, and tell the player to let Steam sync before the next launch. The client
  checks after launch that the profile it expects is the one the game loaded (for example
  level 1 on a fresh run).
- Starting kit (generator): one owned reserve, plus one weapon + matching ammo that can
  clean-kill at least one species in that reserve. Scope: none (iron sights).

### 5.6 Client loop

- Wait for `theHunterCotW_F.exe`; detect single-player vs multiplayer (method TBD); do no
  RAM writes in multiplayer.
- Poll save files every few seconds (retry on partial writes):
  new `hunting_log` entry → match by time to `LastHarvest`/`SavedHarvests` → judge → send
  check. If weapon details are lost (two kills between polls), the kill does not count.
- Received items: queue; when in a single-player session, locate RAM blocks by fingerprint
  (re-locate after any save change), write. Re-check that granted items are still there.
- Shop guard (B1): diff `Owned` each poll; remove + refund ungranted guns/scopes/ammo types.
  Buying more of an unlocked ammo type is allowed.
- Keep a local state file per slot: items already applied, checks sent, so restarts do
  not double-apply.

### 5.7 Data tables (built once, shipped with the apworld)

- Hash → name for species, reserves, weapons, ammo, scopes (from game files via deca,
  or hand-built from observed hashes).
- Species → reserves where they live.
- Ammo → weapon; ammo → species it is ethical/legal for (the in-game "right ammo" class).
- Shop prices for refunds and box sizes.
- Lookout towers per reserve.

### 5.8 Rules settled after review (builder's calls marked "my call")

- **Ammo items are permanent buying unlocks** (user decided). The grant adds one shop box.
  The client tracks unlocked ammo types in its own state, not by whether the hash is in
  `Owned` (it may disappear when the amount hits 0). It never refills ammo by itself.
  The shop guard allows buying any unlocked type, even if it reappears after running out.
- **Scopes are "useful", not progression** (my call). No rule needs a scope: iron sights
  always work. A kill made with an ungranted scope still gives no check.
- **Clean kill = every hit** in `ProjectileHitInfo` used granted weapon + ammo + (scope
  or none) (my call). This stops "wound with locked gear, finish with granted gear".
  The reserve check always uses `hunting_log` region, so it still works if weapon
  details are lost. A kill whose details are lost does not count.
- **Offline kills count** if they happened after the run started (by timestamp) (my call).
  Kills from before the run never count.
- **Diamond logic** (my call): diamond milestones and a diamond goal need at least
  2× the target in reachable diamond-capable species. Gold the same with 1×.
  Option validation lowers impossible goal amounts and warns.
- **Too many items for the locations** (my call): fill order is reserves, weapons, ammo,
  then scopes. If there's still too much, force `bundle_ammo_with_weapon` on, then put
  the leftover scopes in the starting inventory. If tower detection fails, towers are
  turned off and this same rule handles it.
- **Multiplayer detection fallback** (my call): if a session can't be identified for
  sure, the client holds RAM writes and asks the player to confirm single-player
  ("/sp" command, valid for that session).

## 6. Constraints

- No game-code patching; no fixed addresses. Fingerprint from save each time.
- Single-player only for RAM writes.
- Always back up the save before any save-file write.
- Archipelago world API and CommonClient conventions of the current AP release.

## 7. Left to the builder

- Package layout, ADF reader implementation (port only what is needed from deca),
  polling interval, state-file format, UI text.
- How to extract data tables (deca on game archives vs. hand collection).
- Tests: unit tests for ADF reader and kill judging on the captured spike saves.

## 8. Open items needing spikes

- Lookout tower detection in saves.
- Granted item persists after quit (expected yes).
- `ScoreRank` → medal mapping; `IntegrityCheckResult` bits.
- Detecting multiplayer vs single-player session.
- Fresh reset: which fields make a valid level-1 profile (skills/perks data, start cash);
  the game must load it without complaint.
