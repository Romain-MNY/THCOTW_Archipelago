# theHunter: Call of the Wild Archipelago World Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An `.apworld` that makes COTW one game in an Archipelago multiworld: checks come from save files, and items, filler and the shop block happen live in game RAM.

**Architecture:** A Python world package `thehunter_cotw` holds the generator (options, items, locations, rules) plus a Windows client built on Archipelago's `CommonClient`. The client reads Avalanche ADF save files with a small stdlib-only reader. It judges kills in pure-Python logic, and writes to RAM through a backend interface that tests replace with a fake. Game data such as hashes, names, species and ammo classes lives in JSON tables that ship with the world.

**Tech Stack:** Python 3.12 (stdlib only in shipped code: `zlib`, `struct`, `ctypes`, `json`), Archipelago (latest release tag at setup time), pytest/unittest. `kk49/deca` is used only as a dev tool, never shipped.

**Spec:** `docs/design.md` (approved 2026-12-20). Read it first: §3 holds the proven byte layouts this plan relies on.

## Global Constraints

- Shipped code uses the stdlib and Archipelago only. No numpy, deca or pymem at runtime.
- Client is Windows-only and targets process `theHunterCotW_F.exe`. Saves are in `Documents\Avalanche Studios\COTW\Saves\<steamid64>\`.
- No hard-coded RAM addresses or code offsets. RAM blocks are found by a fingerprint from the current save and checked again before every write.
- RAM writes go only to 8-aligned copies of a block, and only in single-player (spec §5.8: `/sp` fallback).
- Before any save-file write: the game is not running, and the whole save folder is backed up outside OneDrive.
- Fixtures in `fixtures/` are the user's real saves. Never publish them. Keep them out of any public repo.
- Game name in AP: `theHunter Call of the Wild`. World folder: `worlds/thehunter_cotw`.

## Review Focus

1. **Save file read mid-write** (truncated or locked). Expected: the tick is skipped, no crash, retried next poll. Covered by a test in Task 2.
2. **Game restarted during a session**, so the RAM blocks moved. Expected: the fingerprint check fails before the write, the block is located again, and nothing is written to stale addresses. Covered by a test in Task 7.
3. **Client restarted or reconnected.** Expected: items already applied are not applied again (no double cash). Covered by tests in Tasks 11 and 14.
4. **Item already owned, or inventory full.** Expected: no duplicate `Owned` entry. Ammo adds to its amount, and a full inventory raises `InventoryFull`, which leaves the item queued. Covered by a test in Task 7.
5. **Ammo of an unlocked type bought again after it ran out** (hash gone, then back). Expected: no refund. Covered by a test in Task 13.

---

## File Structure

```
D:\THCOTW_Archipelago\
  Archipelago\                      # upstream clone (gitignored), dev + tests only
  worlds\thehunter_cotw\            # the world package (junction into Archipelago\worlds)
    __init__.py                     # World, WebWorld, client Component registration
    options.py  items.py  locations.py  rules.py
    data\  species.json reserves.json equipment.json towers.json  (+ gamedata.py loader)
    savegame\  savefile.py adf.py model.py
    game\      judge.py tracker.py memory.py ram.py shopguard.py
    client\    state.py runctl.py client.py
    docs\en_theHunter Call of the Wild.md  setup_en.md
    test\      (AP WorldTestBase tests + pure unit tests)
  fixtures\    real save files from the spikes (private)
  tools\       dev-only scripts (deca extraction, live spike helpers)
  spike\       old throwaway spike code (reference only)
```

---

### Task 1: Repo and dev environment

**Files:**
- Create: `.gitignore`, `worlds/thehunter_cotw/__init__.py` (empty stub), `worlds/thehunter_cotw/test/__init__.py`, `tools/dev_setup.ps1`

- [ ] **Step 1:** `git init` in `D:\THCOTW_Archipelago`. `.gitignore` covers: `Archipelago/`, `save_backups/`, `spike/`, `fixtures/` (private, see Global Constraints), `__pycache__/`, `*.apworld`.
- [ ] **Step 2:** In `tools/dev_setup.ps1`, clone `https://github.com/ArchipelagoMW/Archipelago` into `Archipelago\` at the latest release tag, create a venv, install `Archipelago\requirements.txt` + pytest, and make a directory junction `Archipelago\worlds\thehunter_cotw` → `worlds\thehunter_cotw`.
- [ ] **Step 3:** Run `python -m pytest Archipelago/test/general -x -q` from the venv. Expected: PASS (the stub world is not registered yet, so this proves the AP setup works).
- [ ] **Step 4:** Commit: `git add .gitignore tools worlds && git commit -m "dev setup"`.

---

### Task 2: Save file container

**Files:**
- Create: `worlds/thehunter_cotw/savegame/savefile.py`
- Test: `worlds/thehunter_cotw/test/test_savefile.py`

**Interfaces:**
- Produces: `class SaveBusy(Exception)`; `read_save(path: str, retries: int = 3, delay: float = 0.2) -> bytes` (returns the ADF bytes, i.e. decompressed data minus the 5-byte prefix); `write_save(path: str, adf: bytes, template_path: str) -> None` (copies the 32-byte header from template with the size fields updated, prefix restored, zlib level 9).

- [ ] **Step 1: Failing tests.** Tests find fixtures via env var `COTW_FIXTURES` (default `D:/THCOTW_Archipelago/fixtures`) and are skipped if it is missing.
  - `test_reads_profile`: `read_save(fixtures/profile_lvl37_adf)[:4] == b' FDA'`.
  - `test_roundtrip`: `write_save(tmp, adf, template)`, then `read_save(tmp) == adf`.
  - `test_truncated_raises_busy`: write the first 100 bytes of a fixture to tmp, so `read_save(tmp, retries=2, delay=0)` raises `SaveBusy`.
- [ ] **Step 2:** Run `pytest worlds/thehunter_cotw/test/test_savefile.py -v`. Expected: FAIL (import error).
- [ ] **Step 3:** Implement per spec §3. The header holds `b"SAVE"`, a u32 decompressed size at bytes 8 and 24, and `b"COMP"` at byte 16. Assert those. `zlib.error`, `PermissionError` and a size mismatch all lead to a retry, then `SaveBusy`.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit `"save file container"`.

---

### Task 3: Minimal ADF reader with field offsets

**Files:**
- Create: `worlds/thehunter_cotw/savegame/adf.py`
- Test: `worlds/thehunter_cotw/test/test_adf.py`, dev-only `tools/compare_with_deca.py`

**Interfaces:**
- Produces: `parse_adf(data: bytes) -> AdfDoc`. `AdfDoc.root: dict` is the first instance as nested dicts and lists of Python ints, floats and strs. `AdfDoc.offset_of(path: tuple) -> int` gives the byte offset of a scalar or array start, for example `("Cash",)` or `("EquipmentOwned", 0)`. It is used for in-place patches; there is no serializer.

- [ ] **Step 1: Failing tests** (values taken from the spike saves):
  - profile: `root["Level"] == 37`, `root["Xp"] == 133948`, `root["SkillPoints"] == 0`, `root["PerkPoints"] == 1`, `root["Cash"] == 129940`, `len(root["EquipmentOwned"]) == 1024`, `sum(1 for h in root["EquipmentOwned"] if h) == 130`, `doc.offset_of(("Cash",)) == 265 - 5`. The spec's 265 counts the 5-byte prefix that `read_save` strips.
  - `trophy_noscope_adf`: `LastHarvest.HarvestedAt == 1797802590`, `IntegrityCheckResult == 0`, `len(ProjectileHitInfo) == 1`, shot `ScopeHash == 0`, `WeaponHash == 1114073058`, `AmmoHash == 1763087831`.
  - `trophy_two_crocs_adf`: `LastHarvest.HarvestedAt == 1797800882`, `IntegrityCheckResult == 1`, 4 shots; `SavedHarvests[-1].HarvestedAt == 1797801019`, `ScoreRank == 3`, `HarvestReserve == 16`.
  - `hunting_log_two_crocs_adf`: `HarvestHistory[0] == {"SpeciesName": 2731264150, "TrophyScore": 3, "Timestamp": 1797801030, "RegionName": 2947824762, ...}`.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Port only what these files need from deca's `ff_adf.py`: the header, the type table, the name table, and the instance walk for primitives, structs, arrays, inline arrays, strings and the `ADF_HashTable…` types found in `trophy_lodges_adf`. Track the data offset of each value. Deca is GPL-3.0: rewrite the code from the format, don't copy-paste it, and note the reference in the module docstring.
- [ ] **Step 4:** `tools/compare_with_deca.py <file>` dumps both parsers and diffs them (dev venv with deca). Run it on all 4 fixtures. Expected: no differences in the fields above.
- [ ] **Step 5:** Run the tests. Expected: PASS. Commit `"adf reader"`.

---

### Task 4: Save model (typed views)

**Files:**
- Create: `worlds/thehunter_cotw/savegame/model.py`
- Test: `worlds/thehunter_cotw/test/test_model.py`

**Interfaces:**
- Consumes: `read_save`, `parse_adf`.
- Produces (frozen dataclasses):
  - `Shot(weapon: int, ammo: int, scope: int, distance: float)`
  - `Harvest(species_hash: int, reserve_id: int, harvested_at: int, score_rank: int, trophy_score: float, integrity: int, shots: tuple[Shot, ...])`
  - `LogEntry(species_hash: int, region_hash: int, timestamp: int, medal_rank: int, score: float)`
  - `Profile(level, xp, skill_points, perk_points, cash: int, owned: tuple[int, ...], amounts: tuple[int, ...], spent_fingerprint: bytes, owned_fingerprint: bytes)`. Here `spent_fingerprint` is 128 bytes (SkillPointsSpent + PerkPointsSpent) and `owned_fingerprint` is the first 16 owned hashes packed `<16I`.
  - `read_harvests(save_dir) -> tuple[Harvest | None, list[Harvest]]` gives (last, saved). `read_hunting_log(save_dir) -> list[LogEntry]` returns newest first. `read_profile(save_dir) -> Profile`.
- [ ] **Step 1:** Write failing tests that mirror the Task 3 values through the dataclasses, plus `len(profile.spent_fingerprint) == 128`.
- [ ] **Step 2:** Run, implement, run until PASS. Commit `"save model"`.

---

### Task 5: Game data tables

**Files:**
- Create: `worlds/thehunter_cotw/data/{species,reserves,equipment,towers}.json`, `worlds/thehunter_cotw/data/gamedata.py`, `tools/extract_gamedata.py` (dev-only, deca on `D:\SteamLibrary\steamapps\common\theHunterCotW\archives_win64`)
- Test: `worlds/thehunter_cotw/test/test_gamedata.py`

**Interfaces:**
- Produces: `load_gamedata() -> GameData` with
  - `species: dict[str, Species(key, name, harvest_hash, log_hash, animal_class: int, reserves: frozenset[str], max_medal: int)]`. `max_medal` uses the same rank numbers as the save (0 = diamond, see Task 8).
  - `reserves: dict[str, Reserve(key, name, reserve_id: int, region_hash: int, dlc: str)]`. `dlc` is `"base"` or the DLC name.
  - `weapons / ammo / scopes: dict[str, Equip(key, name, hash, dlc, price: int)]`. `Ammo` adds `weapons: frozenset[str]`, `class_min: int`, `class_max: int` and `box_size: int`.
  - `towers: dict[str, Tower(key, name, reserve: str, detect: dict)]`. `detect` follows the Task 8 findings.
  - lookup helpers `by_hash(h) -> key | None`, `species_by_harvest_hash`, `species_by_log_hash`, `reserve_by_id`, `reserve_by_region_hash`.
- [ ] **Step 1: Failing tests.** Every species reserve exists. Every ammo has at least one weapon. All hashes are unique per kind. Spot checks: `1114073058` → "Arzyna .300 Mag Tactical"; `1763087831` → ".300 Magnum Polymer-Tip Bullet"; `2851750641` → "7mm Magnum Soft-Point" (name as the game shows it); `3772279743` is a scope; reserve id `16` → "Emerald Coast"; species harvest hash `1443188410` and log hash `2731264150` → Saltwater Crocodile, class 8; `region_hash 2947824762` → Emerald Coast.
- [ ] **Step 2:** Run. Expected: FAIL.
- [ ] **Step 3:** Fill the tables. Equipment (names, prices, box sizes, ammo classes, weapon links) comes from `equipment_data.bin` through `tools/extract_gamedata.py`. Species↔reserve and animal class can be typed by hand from the in-game codex if the archive route fails. Hashes not found in game files are matched from save observations. Record the source of each table in a `"_source"` key.
- [ ] **Step 4:** Run. Expected: PASS. Commit `"game data tables"`.

---

### Task 6: Kill tracking and judging

**Files:**
- Create: `worlds/thehunter_cotw/game/tracker.py`, `worlds/thehunter_cotw/game/judge.py`
- Test: `worlds/thehunter_cotw/test/test_judge.py`

**Interfaces:**
- Consumes: `Harvest`, `LogEntry`, `GameData`.
- Produces:
  - `MEDAL = {0: "diamond", 1: "gold", 2: "silver", 3: "bronze", 4: None}`. This is provisional; Task 8 confirms it.
  - `Granted(weapons: set[str], ammo: set[str], scopes: set[str], reserves: set[str])`.
  - `Kill(log: LogEntry, harvest: Harvest | None)`. `KillTracker(run_start: int)` with `.update(log: list[LogEntry], last: Harvest | None, saved: list[Harvest]) -> list[Kill]`. It returns only kills it has not seen before with `log.timestamp >= run_start`. It remembers harvests by `harvested_at`, because `LastHarvest` gets overwritten. It pairs each log entry with the harvest of the same species whose `harvested_at <= log.timestamp` and is the closest within 600 s; otherwise `harvest=None`.
  - `Verdict(ok: bool, species: str | None, medal: str | None, reasons: list[str])`. `judge(kill: Kill, granted: Granted, data: GameData) -> Verdict` applies spec §5.2 and §5.8: reserve (from the log region) granted; harvest check `integrity == 0`; every shot's weapon, ammo and scope (0 = always OK) granted; when `harvest is None`, gear and integrity are trusted but the reserve is still checked.
- [ ] **Step 1: Failing tests** (built from fixture values):
  - The `hunting_log_two_crocs` entry at 1797800897 pairs with the harvest at 1797800882, and the one at 1797801030 with 1797801019.
  - The 4-shot croc (integrity 1) gives `ok False` with reason `"harvest check failed"`.
  - The clean croc with everything granted gives `ok True`, species `"saltwater_crocodile"`, medal `"bronze"`.
  - The same croc without `.300 Magnum Polymer-Tip` granted gives `ok False` with reason `"ammo not received: .300 Magnum Polymer-Tip Bullet"`.
  - Mixed shots (one ungranted weapon among 3) give `ok False`.
  - No-scope shot with no scopes granted gives `ok True`.
  - A kill with `timestamp < run_start` is never returned. Calling `update` twice with the same input returns `[]` the second time.
  - `harvest=None` with the reserve not granted gives `ok False`.
- [ ] **Step 2:** Run, implement, run until PASS. Commit `"kill tracking and judging"`.

---

### Task 7: RAM access

**Files:**
- Create: `worlds/thehunter_cotw/game/memory.py` (Win32 backend), `worlds/thehunter_cotw/game/ram.py`
- Test: `worlds/thehunter_cotw/test/test_ram.py` (with `FakeMemory`)

**Interfaces:**
- Produces:
  - `class MemoryBackend(Protocol)`: `regions() -> Iterable[tuple[int, int]]`, `read(addr, n) -> bytes`, `write(addr, data: bytes) -> None`.
  - `Win32Memory.attach(exe="theHunterCotW_F.exe") -> Win32Memory | None` and `.pid`. It walks only committed `PAGE_READWRITE` regions, as in `spike/memscan_core.py`.
  - `class ProfileRam(mem, profile: Profile)`: `.locate()` (raises `NotFound`), `.add_cash(n)`, `.add_skill_points(n)`, `.add_perk_points(n)`, `.owned() -> list[tuple[int, int]]`, `.add_item(h, amount)`, `.remove_item(h) -> int` (returns the removed amount), `class InventoryFull(Exception)`.
  - Offsets come from spec §3. Points/cash: P = `spent_fingerprint` match, Level P-20, Xp P-16, SkillPoints P-12, PerkPoints P-8, Cash P+128. Inventory: O = `owned_fingerprint` match, Owned at O, Amount at O+4096, 1024 slots. Only matches with `addr % 8 == 0` are used. Before each write, every copy is checked (level and xp at P-20/P-16 match the last values read, and the slot before a target holds what we expect); if a check fails, call `locate()` again from a fresh `read_profile`.
  - `add_item`: if the hash is already owned, add the amount (ammo) or do nothing (other items); otherwise write into the first zero slot (amount first, then hash). `remove_item` shifts the later entries of both arrays left by one slot.
- [ ] **Step 1: Failing tests with `FakeMemory`** (a bytearray with two 8-aligned copies of a profile block and one copy at an odd offset):
  - `add_cash(1000)` changes both aligned copies and leaves the odd copy alone.
  - `add_item` of a new hash fills the first zero slot with the amount in both copies. `add_item` of an owned ammo hash adds to its amount and creates no new entry. A full inventory raises `InventoryFull`.
  - `remove_item` shifts the later entries left.
  - Review Focus 2: move the blocks inside the fake after `locate()`; the next write re-locates, and the old addresses stay unchanged.
- [ ] **Step 2:** Run, implement, run until PASS.
- [ ] **Step 3: Live check with the user** (game in reserve, single-player): `tools/live_ram.py` locates the blocks, prints the values and adds $1 when the user confirms. Expected: the shop shows +$1.
- [ ] **Step 4:** Commit `"ram access"`.

---

### Task 8: Open spikes (user in the loop)

**Files:**
- Create: `docs/findings.md`. Update: `data/towers.json`, `game/judge.py` (`MEDAL`), spec §8 (mark each item resolved).

Each step is a short live session with the user. Write the result in `docs/findings.md` with date and evidence.

- [ ] **Step 1: Item persists.** Add an item live with `tools/live_ram.py`, user quits, read the profile. Expected: the hash is in `EquipmentOwned`.
- [ ] **Step 2: Medal mapping.** Collect `ScoreRank` values for harvests whose medal the user reports (at least bronze, silver and gold; diamond if possible). Confirm or correct `MEDAL`.
- [ ] **Step 3: Lookout towers.** Snapshot the save folder, user climbs one new tower and quits, then diff all files with the ADF reader (`found_icons_<n>` first). Record the field and value rule in `towers.json` `detect`. If no source is found, set `"towers_supported": false` in findings; Task 10 then disables the option.
- [ ] **Step 4: Multiplayer detection.** Compare processes, save fields (`socialconfig`, `playerinformation_adf`) and RAM between a single-player and a multiplayer session. Write down a reliable signal, or "none" (then `/sp` is required).
- [ ] **Step 5: Fresh reset.** With the game closed and a backup made, patch a copy of the profile to Level 1, Xp 0, points 0, spent arrays 0, start kit only, cash = the value a brand-new profile has (ask the user or check online). User launches. Expected: the game loads a valid level-1 profile and the skill/perk screens are consistent. Record exactly which fields were needed, including any `Skills` data. Restore the backup afterwards.
- [ ] **Step 6:** Commit `"spike findings"`.

---

### Task 9: Options

**Files:**
- Create: `worlds/thehunter_cotw/options.py`
- Test: covered in Task 10

**Interfaces:**
- Produces: `@dataclass class COTWOptions(PerGameCommonOptions)` with:
  - `goal: Goal` (Choice: `unique_species` (default), `gold_trophies`, `diamond_trophies`) and `goal_amount: GoalAmount` (Range 1–60, default 15).
  - `bundle_ammo_with_weapon: BundleAmmo` (Toggle, default off).
  - `owned_dlc: OwnedDlc` (OptionSet over DLC names from `gamedata`, default empty = base game).
  - `starting_reserve: StartingReserve` (Choice: `random` plus each reserve key).
  - `medal_milestones: MedalMilestones` (DefaultOnToggle) and `lookout_towers: LookoutTowers` (DefaultOnToggle).
  - `cash_filler_amount: CashFiller` (Range 1000–20000, default 5000). This is the builder's call; the spec leaves the amount open.
- [ ] **Step 1:** Implement. Commit together with Task 10.

---

### Task 10: Items, locations, rules, world

**Files:**
- Create: `worlds/thehunter_cotw/items.py`, `locations.py`, `rules.py`; fill `__init__.py`
- Test: `worlds/thehunter_cotw/test/test_generation.py` (`WorldTestBase`)

**Interfaces:**
- Consumes: `load_gamedata()`, `COTWOptions`.
- Produces:
  - Item names: weapon `name`, ammo `name`, scope `name`, `"<weapon name> + Ammo"` (bundle), `"Reserve: <reserve name>"`, `"Cash"`, `"Skill Point"`, `"Perk Point"`.
  - Location names: `"Clean Kill: <species name>"`, `"Tower: <reserve name> - <tower name>"`, `"<Medal> Trophies: <n>"` for bronze/silver/gold `n ∈ {1,5,10,20}` and diamond `n ∈ {1,2,5}`.
  - IDs: base `0xC07_0000`; items and locations are numbered in sorted key order inside fixed blocks per kind, so IDs stay stable when tables grow.
  - Classification: reserves, weapons, ammo and bundles = progression; scopes = useful; filler = filler.
  - `fill_slot_data() -> dict`: `{"version": 1, "goal", "goal_amount", "bundle", "start_kit": [item keys], "start_reserve", "item_hash": {item name: [hashes]}, "location_ids"}`.
- Rules (spec §5.2, §5.8):
  - `can_kill(S)`: any reserve R in `S.reserves ∩ owned DLC` with "Reserve: R", plus any ammo A with `A.class_min <= S.animal_class <= A.class_max`, A received, and one of `A.weapons` received. With bundles, the bundle item covers both.
  - `"Clean Kill: S"` requires `can_kill(S)`.
  - `"<Medal> Trophies: n"` requires `can_kill` for at least `n` species with `max_medal <= medal rank` (gold: 1×n, diamond: 2×n, per spec).
  - Goal `unique_species`: `can_kill` for `goal_amount` species. Trophy goals use the medal rule with `goal_amount`.
  - Towers in reserve R require "Reserve: R".
- Generation:
  - Pick the start reserve (option or random among owned), then a start weapon + ammo that can kill at least one species there, put in start inventory (`multiworld.push_precollected`).
  - Pool overflow: if progression + useful items > locations, turn bundling on, then push leftover scopes to precollected (spec §5.8). Fill the rest with filler at a 60/20/20 ratio of cash/skill/perk (builder's call).
  - In `generate_early`, lower `goal_amount` to the maximum reachable and warn.
- [ ] **Step 1: Failing tests:**
  - `TestDefault(WorldTestBase)` with default options passes the AP base generation tests.
  - `TestBaseGameNoBundle` with `owned_dlc` empty and bundle off: item count ≤ location count.
  - `TestStartKit`: some species is `can_kill` with only the precollected items.
  - `TestGoalClamp`: `goal_amount 60` on base game gets clamped and generation succeeds.
  - `TestTowersOff`: `lookout_towers` off means no `"Tower:"` locations.
- [ ] **Step 2:** Run `pytest worlds/thehunter_cotw/test -v` from inside `Archipelago\`. Expected: FAIL.
- [ ] **Step 3:** Implement. Register the world with `game = "theHunter Call of the Wild"` and a `WebWorld` with the setup guide from Task 15.
- [ ] **Step 4:** Run. Expected: PASS. Commit `"world generation"`.

---

### Task 11: Client run state

**Files:**
- Create: `worlds/thehunter_cotw/client/state.py`
- Test: `worlds/thehunter_cotw/test/test_state.py`

**Interfaces:**
- Produces: `RunState(seed: str, slot: str, run_start: int, applied_index: int, pending: list[int], checks_sent: set[int], unlocked_ammo: set[str], granted: Granted, sp_confirmed_pid: int | None, backup_dir: str)`, plus `load(path) -> RunState` and `save(path)`, which writes a temp file and then replaces the real one. It lives in `%LOCALAPPDATA%\COTW_AP\<seed>_<slot>\state.json`, outside OneDrive.
- [ ] **Step 1:** Failing tests: save then load roundtrips. Review Focus 3: after `applied_index = 5` is saved and loaded, items with index < 5 are not queued again.
- [ ] **Step 2:** Implement, PASS, commit `"run state"`.

---

### Task 12: Run start / end

**Files:**
- Create: `worlds/thehunter_cotw/client/runctl.py`
- Test: `worlds/thehunter_cotw/test/test_runctl.py` (temp copies of fixtures)

**Interfaces:**
- Consumes: `read_save`, `write_save`, `parse_adf().offset_of`, Task 8 Step 5 findings.
- Produces: `class GameRunning(Exception)`; `is_game_running() -> bool`; `start_run(save_dir, state_dir, start_kit_hashes: list[tuple[int, int]], start_cash: int) -> str` (returns the backup path); `end_run(save_dir, backup_dir, keep_ap_copy=True)`. Both raise `GameRunning` when the game is running.
- [ ] **Step 1:** Failing tests: after `start_run` on a temp copy, `read_profile` shows level 1, xp 0, points 0, only the kit hashes owned, cash = start cash; the backup folder matches the original byte for byte. `end_run` restores the original bytes and leaves an `ap_copy` folder. With `is_game_running` patched to True, both raise `GameRunning`.
- [ ] **Step 2:** Implement with in-place patches through `offset_of`, using the exact field list from findings. PASS. Commit `"run start and end"`.

---

### Task 13: Shop guard

**Files:**
- Create: `worlds/thehunter_cotw/game/shopguard.py`
- Test: `worlds/thehunter_cotw/test/test_shopguard.py`

**Interfaces:**
- Produces: `Action(kind: Literal["remove_refund"], hash: int, refund: int)`; `check_owned(prev: dict[int, int], now: dict[int, int], granted: Granted, unlocked_ammo: set[str], data: GameData) -> list[Action]`. New weapon or scope hashes that were not granted, and new ammo hashes whose type is not unlocked, give `remove_refund` with a refund of `price` (ammo: `price` per box × ceil(amount / box_size)). Hashes the client itself just granted are in `granted` before the diff runs.
- [ ] **Step 1:** Failing tests: an ungranted weapon appears → one action with the table price. A granted weapon appears → no action. Review Focus 5: unlocked ammo gone, then back → no action. Locked ammo appears with 40 bullets, box 20 → refund 2 × price. Unknown hash (not in the tables, e.g. a cosmetic) → no action.
- [ ] **Step 2:** Implement, PASS, commit `"shop guard"`.

---

### Task 14: Client

**Files:**
- Create: `worlds/thehunter_cotw/client/client.py`; modify `__init__.py` to register `Component("theHunter COTW Client", func=launch_client, component_type=Type.CLIENT)`.
- Test: `worlds/thehunter_cotw/test/test_client_tick.py`

**Interfaces:**
- Consumes: everything above.
- Produces: `class COTWContext(CommonContext)` with `game = "theHunter Call of the Wild"` and `items_handling = 0b111`. Commands: `/startrun`, `/endrun`, `/sp`, `/status`. `async tick(ctx) -> None` makes one poll and takes injectable `save_dir`, `mem_factory` and `now` so tests can run it.
- A tick does this, in order:
  1. If the game is not running, return.
  2. On a new PID, drop the RAM handles and clear `sp_confirmed_pid`. Check that the loaded profile is the AP one: the start-kit hashes are owned and the level is at or below what the run allows. If not, warn ("Steam Cloud may have restored your old save") and hold all writes.
  3. Read the save; `SaveBusy` ends the tick early.
  4. Kills go through `KillTracker.update` and `judge`. OK kills add `"Clean Kill: S"` and medal counts give milestone locations; `ctx.send_msgs LocationChecks` for new ones. Rejected kills print their reasons.
  5. Towers per `towers.json` `detect`.
  6. Goal reached → `StatusUpdate CLIENT_GOAL`.
  7. If a single-player session is confirmed (signal from findings, or `/sp` for this PID): apply `ctx.items_received[state.applied_index:]` through `ProfileRam` (gear, then filler), advancing and saving `applied_index` after each item. Run the shop guard and perform its actions.
- [ ] **Step 1:** Failing tests with fakes: a new clean croc in the fake save sends exactly one `LocationChecks`, and the same input again sends nothing. Received items 0..2 are applied once; restart the context from saved state and they are not applied again (Review Focus 3). Without SP confirmation no RAM writes happen and the items stay pending. `SaveBusy` makes the tick return with no messages (Review Focus 1).
- [ ] **Step 2:** Implement, PASS, commit `"client"`.

---

### Task 15: Docs, packaging and end-to-end run

**Files:**
- Create: `worlds/thehunter_cotw/docs/en_theHunter Call of the Wild.md`, `worlds/thehunter_cotw/docs/setup_en.md`, `tools/build_apworld.ps1` (zips `worlds/thehunter_cotw` to `thehunter_cotw.apworld`, with no `test/` and no `__pycache__`)
- [ ] **Step 1:** Write the game page (what's randomized, checks, goal, the warning that a run resets the profile and restores it at the end) and the setup guide (install the apworld, open the client, `/startrun` with the game closed, let Steam sync, play single-player, `/endrun`).
- [ ] **Step 2:** Build the apworld and generate a solo seed with a default YAML through the AP launcher. Expected: generation succeeds.
- [ ] **Step 3: Live run with the user.** Host locally, `/startrun`, launch, then check:
  - the start kit is present;
  - one clean kill sends its check;
  - one received item and one cash filler show up live;
  - a bought gun is taken back and refunded;
  - `/endrun` restores the real profile.
  Write the results in `docs/findings.md`.
- [ ] **Step 4:** Commit `"docs, packaging, e2e"`.
