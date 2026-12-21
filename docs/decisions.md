# Decisions made while building, and known small issues

Taken from the build notes, in order. Format: what was decided, why, and what it costs if wrong.
Later lines replace earlier ones: towers are now read per map icon (not the statistic), DLC gear is tagged in
`data/dlc.py`, and the profile check is the one under "Final".

## Decisions
- Setup: Ruling: work on main — user picked current branch via propose_branch — none.
- Setup: Ruling: repo-local git identity set (Mosca) since none existed — needed to commit — user may want other name.
- Ruling: T5 ships towers.json with empty list until T8; T10 lookout_towers auto-off when empty — spec §5.8 fallback — towers absent until filled.
- Task 1: Ruling: AP general test_no_failed_world_loads fails for pokemon_emerald/soe/zillion (their optional deps not installed); all else 121 pass — upstream, not ours — none for our world.
- Task 5: Ruling: T5 paused mid-way (waiting on archive scan for animal classes); doing T7 then T6 first — they need no full data tables — none if wrong, order only.
- Task 7: Ruling: ProfileRam takes profile_source callable (not a Profile) so it can re-locate from a fresh save read — plan asked for re-read on failed check — none. Ruling: live check (step 3) moved into the T8 game session to batch user time — risk: Win32 path untested until then.
- Task 6: Ruling: tracker pairs log entry to harvest by time only (closest harvested_at <= log ts within 600s, each harvest once), not by species — log species hash string is not known yet — wrong pair if two kills accepted within one window. Ruling: judge falls back to harvest reserve_id when log region hash unknown — region hash string not found yet — none.
- Task 11: Ruling: added seen_kills to RunState — KillTracker needs persisted seen set so restarts don't resend — none.
- Task 13: Ruling: refund counts only the gained amount (after-before), boxes rounded up; client removes the whole stack — fresh-reset profile has no prior locked gear — if player had locked ammo before, it is lost on removal.
- Task 9: Ruling: T9 deferred — its reserve/DLC choices come from reserves.json (T5) and it commits with T10 — none.
- Task 8: Ruling: fresh reset uses the game's own New Game menu (user confirmed it exists) instead of patching the profile — game makes a valid clean profile (lvl 0, start kit, $0) — runctl must still back up/restore the whole save folder; T12 changes from 'patch' to 'backup + prompt user to press New Game + verify level 0'.
- Task 8: Ruling: towers are numbered per reserve ('Tower: <Reserve> <n>'), detected by stat 2431309712 increase + reserve from found_icons_<id> — tower ids could not be mapped to names — players can't tell which tower is which check, only how many. Ruling (T7 follow-up): ProfileRam._find must tolerate partial ReadProcessMemory (one NotFound seen live) — fix with test in T14 work — rare failed grant, retried next tick.
- Task 8: Ruling: MP detection = game owns any UDP socket (7777 seen in MP, none in SP); /sp kept as override — client-joined lobby untested — if a joiner has no UDP bound, grants could run in MP.
- Task 5: Ruling: Reserve.region_hash -> region_hashes (set) — log RegionName is a sub-region loc key hash (e.g. australia_b_sub_01_name_uppercase) — none.
- Task 5: Ruling: tower counts only from codex leaf rows; 9 newer reserves have 0 so get no tower checks — codex has no counts for them — fewer tower checks than the game has.
- Task 5: Ruling: all equipment dlc="base" — no DLC field found for equipment — a DLC-only gun could be granted to a player without that DLC.
- Task 5: Ruling: placeholder ammo (no ammotunec classes or no compatible weapon) dropped; weapons kept only if some ammo fits — matches Mod Builder note on placeholder ammo — none.
- Task 5: Ruling: string table read by archive hash 0xB8D20A3C (path unknown) — found by content scan — breaks if a game update renames it; extractor is dev-only.
- Task 9: Ruling: starting_reserve uses option_random_owned (AP forbids option_random) — none.
- Task 10: Ruling: gun pool trimmed when bundles still exceed locations: one gun per uncovered animal class, then random extras; dropped guns stay shop-locked — base game has 68 locations vs 137 guns — fewer guns per seed.
- Task 10: Ruling: medal milestones need n killable species (diamond 2n); milestones whose need exceeds the species count are left out — avoids impossible checks — fewer medal checks on small reserve sets.
- Task 10: Ruling: slot_data adds cash_filler_amount and reserves — client needs them — none.
- Task 10: Ruling: setup_en.md referenced by WebWorld before T15 writes it — T15 creates it — webhost tutorial link broken until then.
- Task 12: Ruling: start_run(save_dir, state_dir) only backs up (no profile patch; start kit + cash come as AP start inventory via RAM); added is_fresh(); end_run returns ap_copy path and moves New-Game-only files into it — New Game ruling (T8) — none. Ruling: fixture profile_newgame_adf from spike New Game session (private).
- Task 14: Ruling: tick(ctx, save_dir, game_pid, is_sp, ram_factory) instead of mem_factory/now — tests need RAM + process fakes, not a clock — none.
- Task 14: Ruling: granted gear/reserves are recomputed from all items_received each tick (idempotent); only RAM grants use applied_index — judge must see received items even before they reach storage — none.
- Task 14: Ruling: Steam Cloud guard = loaded profile's (level, xp) equals the backed-up real profile's -> hold kills, towers and grants — start-kit-owned check impossible because the kit itself arrives via RAM — misses a restored profile if level/xp changed.
- Task 14: Ruling: medal milestones count at-or-better (a gold counts toward bronze/silver milestones); goal gold_trophies counts gold+diamond — friendlier, matches option text — easier milestones.
- Task 14: Ruling: tower credit goes to the first reserve whose claimed-icon count rose; none rose -> no credit — current reserve not readable yet — a tower can be missed.
- Task 14: Ruling: model.read_stat / count_claimed_icons written before their test (test passed on first run) — TDD slip, covered by fixture test now — none.
- Task 14: Ruling: a bundle interrupted by InventoryFull is retried whole; weapons are not duplicated but ammo boxes already given are given again — rare — a few extra ammo boxes.
- Task 15: steps 1-2 done (docs, apworld build, seed generated); step 3 live e2e waits for user. Ruling: options page shows the YAML bundle value even when generation forces bundling; slot_data.bundle is the truth — cosmetic.
- Ruling: DLC map is hand-kept in data/dlc.py from the wiki (DLC list + DLC-weapon chart), matched on item-name prefixes, because the game files carry no readable DLC tag — cost if wrong: a newly released pack gun counts as base until dlc.py is updated.
- Ruling: Maijo .44-40 Special put in Old West Weapon Pack (wiki has no page; Hween and Humphrey confirmed there) — cost if wrong: an owner of Goodnight Ranch but not the pack never gets it, or the reverse.
- Ruling: Multi-Class Weapon Pack (Richardsson, Alis, Joneros, Cassidy) is from the wiki weapon chart; it is missing from the wiki DLC list — cost if wrong: small.
- Ruling: Sundberg 454 (free anniversary gift) and the Caversham skins Grankin's/Gamekeeper count as base; PLACEHOLDER event guns tagged unavailable and never given — cost if wrong: small.
- Ruling: owned_weapon_packs defaults to none (base guns only), even for free packs like Bearclaw Lite — safest default; the player adds packs they own.
- Ruling: client keeps the global ammo_for for the shop-guard "granted" set (it may count unowned tracer ammo as allowed) — harmless, since the player cannot buy unowned DLC ammo.
- Ruling: points block searched only within WINDOW=0x10000 before each inventory copy (live distance 0x10A8, not hard-coded) — cost if wrong: a future game build that moves the blocks farther apart gives NotFound (no writes), not bad writes.
- Ruling: TestShortReads fixture moved its bad page from BASE+0x1000 to BASE+0x3000 — the old spot split PB's header across an unreadable page, which real memory cannot do; the test still reads across a short read — cost if wrong: small.
- Ruling: /startrun refuses while a run of any seed is active — cost if wrong: player must /endrun before switching seeds.
- Ruling: map-edge towers (coordinate > 15900) are test leftovers and dropped — cost if wrong: such a tower gives no check.
- Ruling: 2 boxes of EACH ammo type that comes with the start gun — cost if wrong: one box too many per extra type.
- Ruling: no wipe if the loaded profile is above level 5 — protects a real profile; cost if wrong: starter gear stays in a run whose client connects very late.
- Ruling: tritium sights model 7mm and r308 tagged Hunter Power Pack by caliber (not on the wiki), model r250 left out — cost if wrong: a sight missing or useless.
- Ruling: /startrun refuses when any slots/* profile is further along than the current one — cost if wrong: a player who deliberately restarted must type /startrun force.
- Final: Ruling: profile identity = no log entry older than /startrun, and New Game seen once — New Game clears the log (checked on 4 real AP saves) — a real profile with an EMPTY hunting log restored mid-run could still pass; and a player whose real profile is very low level who out-levels it before the client ever sees the run is held
- Final: Ruling: cash/points/ammo re-given only if the save file was not written after the grant (1 s margin) — RAM is all we can see — a crash in that margin can lose or double one filler item
- Final: Ruling (declined: Steam Cloud/OneDrive) — /endrun again + docs — player may need one extra command
- Final: Ruling (declined: RAM race with the game) — accepted by spec — a lost or odd item count, once
- Final: Ruling (declined: joining a lobby untested) — UDP rule + unknown = no writes — items could be written in a joined lobby if it uses no UDP
- Final: Ruling (declined: diamond = rank 0) — inferred, bronze..gold confirmed — diamond goal would not finish
- Final: Ruling (declined: DLC/price tables) — hand-kept, .44 Gaucho-type errors possible — a gun that does not show, or a wrong refund
- Final: Ruling (declined: anti-cheat/ToS) — user chose RAM grants; single-player only — account risk is the user's
- Final: Ruling (declined: forced bundling warning; better medals count lower) — spec §5.8 / documented — none

## Known small issues (not fixed)
- _valid does not compare level/xp
- tracker.used lost on restart
- interrupted bundle re-adds ammo boxes every 2 s while storage is full
- refund lost if add_cash fails after remove_item
- "could not find your profile" can repeat
- kills paired by time only, not species

## After the audit (2026-12-21)
- A kill with no harvest record does not count (waits 10 s for the record first). Replaces the old rule that trusted it. Cost: a good kill made while the client is closed can be lost if another kill follows it.
- After the starter wipe every locked gun, ammo and scope is taken back and refunded, whenever it was bought.
- One client at a time (client.lock). A damaged state.json is skipped, and /startrun refuses if its folder holds a backup.
- Tests use made-up saves (test/fixtures.py). Set COTW_FIXTURES to a folder of real saves to check the reader against the game's own files; do that after a game update.
- Removed: towers.json (built from tower_icons.json, same IDs), tools/live_ram.py, tools/compare_with_deca.py, unused seed and state fields.
- The client writes a log file (Archipelago logs folder, COTWClient_<time>.txt).

## Weapon kills (2026-12-21)
- Weapon Kill: <gun> for each gun in the seed (start gun too), YAML weapon_kills, on by default. Logic: the gun, ammo for it, and a reserve with an animal that ammo is legal on.
- A kill that used two guns counts for no gun (stops wound-with-one, finish-with-another). Still counts for the species.
- With weapon_kills each gun brings its own check, so no gun is trimmed from small seeds. Location IDs in a new block (0x3000); older IDs unchanged.

## YAML numbers (2026-12-21)
- owned_dlc and owned_weapon_packs take numbers (data/dlc.py RESERVE_IDS, PACK_IDS: release order, fixed for good, pinned by test_option_ids). Names still work for old YAMLs and the web options page. A new DLC gets the next free number.

## Which Steam account /startrun backs up (2026-12-21)
- The account typed (end of the Steam ID, or Steam name from Steam's config/loginusers.vdf), else the one logged in to Steam (registry HKCU Software\Valve\Steam\ActiveProcess ActiveUser), else ask. The Archipelago slot name cannot pick it: it has no link to a Steam account.

## Reserves list, tent, harvest check (2026-12-22)
- reserves replaces owned_dlc: the player picks the maps of the seed, base game included, numbered 1-20 in release order (Hirschfelden 1, Layton 2). owned_dlc stays as a hidden option that stops generation when not empty, so its old numbers are never read as new ones.
- The tent left owned_weapon_packs (numbers 1-19 unchanged). start_with_tent: true means the player owns the tent DLC.
- harvest_check (default on). Off: the integrity field is ignored; a harvest record is still needed, since only it holds the gun, ammo, scope and trophy rank. Older seeds have no harvest_check in slot_data and keep it on.
- Renamed at the user's request: reserves -> selected_reserve, owned_weapon_packs -> own_dlc (same numbers). owned_weapon_packs stays hidden and stops generation when not empty, so an old YAML never silently loses its DLC guns.
