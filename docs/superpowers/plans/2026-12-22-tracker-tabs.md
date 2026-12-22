# Tracker Tab Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Tracker tab in the Archipelago client, with a Reserves page and an Equipment page, that shows with the game's own pictures what is done and what is missing in the run.

**Architecture:** `board.py` turns seed data, received items, checks and run state into plain data. `pictures.py` reads pictures from the player's game. `board_tab.py` draws that data with Kivy and decides nothing. The window calls the first two about once a second.

**Tech Stack:** Python 3.11+ standard library, Archipelago 0.6.8+ (`CommonClient`, `kvui`, Kivy 2.3.1), unittest run by pytest.

**Spec:** `docs/superpowers/specs/2026-12-22-tracker-tab-design.md`

## Global Constraints

- Branch `tracker` only. No push, no merge, no release without the user's word.
- Standard library and Archipelago only at run time. `tools/` may read the game archives.
- No game pictures in git, tests, README or the `.apworld`. Tests use made-up bytes.
- The tracker never writes to the save folder, the game's memory or the game folder.
- Location and item IDs do not change. Seeds made with v0.1.0 to v0.1.3 keep working.
- An error in the tracker never stops checks, items or messages.
- Kivy is imported only when there is a window.
- Many files are CRLF: keep each file's line endings.
- Commits end with `Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>`.

Paths below are relative to `worlds/thehunter_cotw/` unless they start with `tools/`, `docs/` or `README.md`.

**TEST** means, from `D:/THCOTW_Archipelago/Archipelago` in Git Bash:
`COTW_FIXTURES=D:/THCOTW_Archipelago/fixtures ../.venv/Scripts/python -m pytest worlds/thehunter_cotw/test -q -p no:warnings </dev/null`

## Review Focus

1. Connection lost or slow reconnect: the client forgets its items then. The board must keep its last state, not go dark. (Task 4)
2. A seed from v0.1.3 or older, without `reserves`: reserves come from tower checks and received items. (Task 4)
3. `bundle_ammo_with_weapon: false`, but the generator bundled anyway: no ammo section and no ammo line. (Task 4)
4. Game not found, game updating, or a cut-off archive: names only, no crash. (Tasks 3 and 5)
5. A run with all 20 reserves in a narrow window: still scrolls smoothly. (Task 5)

---

### Task 1: The seed lists its reserves

**Files:**
- Modify: `__init__.py` (`fill_slot_data`)
- Test: `test/test_generation.py` (class `TestAllDlc`)

**Interfaces:**
- Produces: `slot_data["reserves"]`: sorted list of reserve keys, starting reserve included.

- [ ] **Step 1: Write the failing test** in `TestAllDlc`

```python
def test_client_is_told_every_reserve_of_the_run(self):
    self.assertEqual(self.world.fill_slot_data()["reserves"], ["australia", "finland", "nz"])
```

- [ ] **Step 2: Run** TEST with `-k TestAllDlc`. Expected: FAIL with `KeyError: 'reserves'`.
- [ ] **Step 3: Implement**: add `"reserves": sorted(self.reserves)` to the returned dict.
- [ ] **Step 4: Run** TEST with `-k test_generation`. Expected: all pass.
- [ ] **Step 5: Commit** `Seed data: list the reserves of the run`.

---

### Task 2: The picture table

**Files:**
- Create: `tools/extract_pictures.py`, `data/pictures.json` (made by the tool)
- Modify: `data/gamedata.py`
- Test: `test/test_gamedata.py`, `test/test_build.py`

**Interfaces:**
- Produces: `load_pictures() -> Dict[str, Dict[str, int]]` in `data/gamedata.py`. Tables `species`, `weapons`, `ammo`,
  `scopes`, `reserves`; each maps the game key to the picture's archive hash.

- [ ] **Step 1: Write the failing tests**

```python
class TestPictures(unittest.TestCase):
    def test_every_entry_has_a_picture(self):
        d, p = load_gamedata(), load_pictures()
        self.assertEqual(set(p), {"species", "weapons", "ammo", "scopes", "reserves"})
        for table in p:
            self.assertEqual(set(p[table]), set(getattr(d, table)), table)
            self.assertTrue(all(0 < h < 2 ** 32 for h in p[table].values()), table)

    def test_known_pictures(self):
        p = load_pictures()
        self.assertEqual(p["species"]["american_mink"], 2325765027)
        self.assertEqual(p["species"]["blacktail_deer"], 2770781046)                 # name differs in the game
        self.assertEqual(p["weapons"]["equipment_weapon_ba_airrifle_45_01"], 653462129)  # file name differs
        self.assertEqual(p["reserves"]["finland"], 772008564)                        # file name differs
```

In `test_build.py`, after the existing name checks:

```python
self.assertIn("thehunter_cotw/data/pictures.json", names)
self.assertEqual({os.path.splitext(n)[1] for n in names} - {".py", ".json", ".md"}, set())  # no game art
```

- [ ] **Step 2: Run** TEST with `-k "Pictures or test_build"`. Expected: FAIL, `load_pictures` cannot be imported.
- [ ] **Step 3: Write `tools/extract_pictures.py`.** Dev-only, no arguments, uses `arc.index()` and `arc.read()` from
  `tools/arc.py`. It needs two small helpers of its own, since deca is not required here: Jenkins lookup3 `hash32(str) -> int`,
  and an RTPC reader. RTPC layout: the root node is at offset 8; a node is `<IIHH` (name, data offset, property count, child
  count); properties are 9 bytes each, `<IIB` (name, raw, type), at the data offset; children are 12 bytes each and follow the
  properties, aligned to 4; type 1 is an integer, type 3 a zero-terminated string at `raw`. All paths are lower-cased with `\`
  turned to `/` before hashing.
  - **Guns, ammo, scopes:** `settings/hp_settings/equipment_data.bin`. A node with a non-empty string property `0x31E9A4E0`
    holds the picture path. The item is the string property on that same node that is a key in `equipment.json`, or its integer
    property equal to `hash32(key)`.
  - **Animals:** `settings/hp_settings/codex_data.bin`, every string `textures/ui/wildlife/codex_<name>.ddsc`. Compare with
    the species key, then its display name, letters only. Seven differ and are listed in the tool: `blacktail_deer` blacktail,
    `blue_wildebeest` wildebeest, `cape_buffalo` buffalo, `lesser_kudu` kudu, `siberian_musk_deer` muskdeer,
    `sidestriped_jackal` jackal, `whitetail_deer` whitetail.
  - **Reserves:** `settings/hp_settings/reserve_<reserve_id>.bin`, the one string that holds
    `textures/ui/select_reserve_image/`, from `textures` on.
  - Stop with an error that names the entry when one has no picture or its file is not in the archives.
  - Write with `indent=1, sort_keys=True`, like the other tables, and print the counts.
- [ ] **Step 4: Run the tool:** `.venv/Scripts/python tools/extract_pictures.py`.
  Expected: `131 species, 137 weapons, 116 ammo, 44 scopes, 20 reserves`.
- [ ] **Step 5: Add `load_pictures`** with the existing `_load`.
- [ ] **Step 6: Run** TEST with `-k "gamedata or test_build"`. Expected: all pass.
- [ ] **Step 7: Commit** `Table of where the game keeps its pictures`.

---

### Task 3: Read pictures from the player's game

**Files:**
- Create: `client/pictures.py`
- Test: `test/test_pictures.py`

**Interfaces:**
- Consumes: `commands._registry(key, name)`, `commands._VDF_LINE`.
- Produces:
  - `class Picture(NamedTuple)`: `width: int, height: int, fmt: str, data: bytes`; `fmt` is `"s3tc_dxt1"` or `"s3tc_dxt5"`
  - `parse_picture(d: bytes) -> Optional[Picture]`
  - `library_folders(vdf: str) -> List[str]`
  - `archives_folder() -> str` (empty when the game is not found)
  - `read_pictures(folder: str, hashes: Set[int]) -> Dict[int, Picture]`

**Formats.** Archive index `*.tab`: `b"TAB\0"`, 8 more bytes, then `<3I` entries (hash, offset, size) into the `.arc` of the
same name. Picture: `b"AVTX"`; `<I` at 8 is the format, 71 for dxt1 (8 bytes a block) or 77 for dxt5 (16 bytes a block); `<HH`
at 12 is width and height; `<I` at 32 is where the pixels start. Pixels needed: `((w+3)//4) * ((h+3)//4) * block`.

- [ ] **Step 1: Write the failing tests.** Helpers in the test file: `avtx(w, h, fmt, pixels)` builds a picture with its
  pixels at 128, and `archive(folder, name, {hash: bytes})` writes a `.tab` and `.arc` pair.

```python
def test_both_formats(self):
    self.assertEqual(parse_picture(avtx(8, 4, 71, b"a" * 16)), Picture(8, 4, "s3tc_dxt1", b"a" * 16))
    self.assertEqual(parse_picture(avtx(8, 4, 77, b"b" * 32)), Picture(8, 4, "s3tc_dxt5", b"b" * 32))

def test_unusable_pictures_are_left_out(self):
    good = avtx(8, 4, 71, b"a" * 16)
    for bad in (b"", b"AVTX", good[:-1], b"XXXX" + good[4:], avtx(8, 4, 98, b"a" * 32), avtx(0, 4, 71, b"")):
        self.assertIsNone(parse_picture(bad))

def test_steam_libraries(self):
    vdf = '"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"C:\\\\Steam"\n\t}\n\t"1"\n\t{\n\t\t"path"\t\t"D:\\\\Games"\n\t}\n}'
    self.assertEqual(library_folders(vdf), ["C:\\Steam", "D:\\Games"])

def test_game_in_the_second_library(self):
    # a Steam folder whose list names a second library that holds the game: archives_folder() returns that one

def test_game_not_found(self):
    # no Steam in the registry; Steam but no list; a list but no game: "" each time

def test_only_the_wanted_pictures(self):
    # two archives, three entries, two wanted: exactly those two come back

def test_damaged_archives_do_not_stop_the_others(self):
    # a .tab without its .arc, a .tab cut in the middle of an entry, an entry past the end of its .arc:
    # the good picture in another archive still comes back

def test_missing_folder(self):
    self.assertEqual(read_pictures("", {1}), {})
```

- [ ] **Step 2: Run** TEST with `-k test_pictures`. Expected: FAIL, no module `pictures`.
- [ ] **Step 3: Implement `client/pictures.py`.** `archives_folder` reads `Software\Valve\Steam`, `SteamPath`, then
  `steamapps/libraryfolders.vdf`; tries the Steam folder itself and then each library for
  `steamapps/common/theHunterCotW/archives_win64`. Open files with `"rb"` only. Catch `OSError` and `struct.error` per
  archive. Refuse a width or height of 0 or above 4096.
- [ ] **Step 4: Run** TEST with `-k test_pictures`. Expected: all pass.
- [ ] **Step 5: Try the real game,** from `Archipelago/`: read every hash in `load_pictures()` through `archives_folder()`.
  Expected: 448 entries, none missing, in about 2 seconds.
- [ ] **Step 6: Commit** `Read pictures from the player's own game`.

---

### Task 4: What the board says

**Files:**
- Create: `client/board.py`
- Modify: `client/client.py` (`medal_and_goal`)
- Test: `test/test_board.py`

**Interfaces:**
- Consumes: `slot_data["reserves"]` (Task 1); from `client.py`: `DATA`, `ITEM_NAMES`, `LOC_IDS`, `_KIND`, `granted_from`, `online`.
- Produces in `client.py`: `goal_count(run: RunState, slot: dict) -> Tuple[int, int]` (have, needed). `medal_and_goal` uses it
  too, so the win rule and the goal line cannot differ.
- Produces in `board.py`, all frozen dataclasses:

```python
class Mark:    text: str; on: bool; warn: bool = False
class Tile:    pic: Tuple[str, str]; name: str; bright: bool; done: bool; marks: Tuple[Mark, ...] = ()
class Section: title: str; note: str; tiles: Tuple[Tile, ...]; pic: Optional[Tuple[str, str]] = None; bright: bool = True
class Board:   goal: str; goal_part: float; reserves: Tuple[Section, ...]; equipment: Tuple[Section, ...]
class Row:     kind: str; section: Optional[Section] = None; tiles: Tuple[Tile, ...] = ()
```

  `pic` is (table, key) in `load_pictures()`. A section with a `pic` is a reserve band. `Row.kind` is `"band"`, `"title"`,
  `"tiles"` or `"empty"`.
  - `build(slot: dict, names: List[str], checked: Set[int], run: Optional[RunState]) -> Board`
  - `rows(sections: Tuple[Section, ...], show: str, columns: int) -> Tuple[Row, ...]`; `show` is `"All"`, `"Missing"` or `"Done"`
  - `class Feed` with `poll(ctx) -> Tuple[Optional[Board], str]`: the board to draw and the message for the top line

- [ ] **Step 1: Write the failing tests for `build`.** Use the real `DATA`; the seed is a small hand-made `slot` dict.

| Test | Asserts |
|---|---|
| `test_only_this_run` | reserves, animals and guns not in the slot do not appear |
| `test_animals_sit_under_each_reserve_they_live_in` | with `hirschfelden` and `nz`, Red Deer is in both sections |
| `test_animal_done_by_kill_or_by_check` | a `clean_kills` entry alone, and a checked ID alone, both give `done` and `bright` |
| `test_unlocked_reserves_first_then_by_name` | order, `bright`, notes `"Unlocked · 2 / 9 animals done"` and `"Locked · 0 / 14 animals done"` |
| `test_gun_marks` | not obtained: dark; obtained: bright; obtained and hunted: `done`. Hunted from `weapon_kills` alone and from the check alone |
| `test_hunted_mark_without_weapon_checks` | no Weapon Kill IDs in the slot: a `weapon_kills` entry still turns the mark on |
| `test_bundled_seed_has_no_ammo` | sections are Guns, Scopes; no mark starts with "Compatible" |
| `test_separate_seed_has_ammo_last` | sections are Guns, Scopes, Ammo |
| `test_compatible_ammo` | yes with one fitting ammo; `Mark("Compatible ammo: no", False, warn=True)` when the gun is owned; `warn=False` when it is not |
| `test_start_kit_counts_as_part_of_the_run` | a start gun and a start scope show as obtained |
| `test_old_seed_uses_towers_and_received_reserves` | no `reserves` key: towers give one, a received item gives another |
| `test_old_haggis_check_is_not_shown` | Wild Haggis ID in the slot with `scotland`: no such tile |
| `test_goal_text` | `"6 / 20 species"`, `"3 / 10 gold trophies"`, `"1 / 5 diamonds"`; `goal_part` stays at or below 1.0 |
| `test_no_run_state` | `run=None` (damaged state file): the board is built with no kills |

  Notes: `"9 / 14 obtained, 4 / 14 hunted with"` for Guns, `"4 / 12 obtained"` for Scopes and Ammo. Tiles are sorted by name.
  A section with no entries in the run is left out.

- [ ] **Step 2: Write the failing tests for `rows` and `Feed`**

```python
def test_rows_wrap_and_filter(self):
    # 7 tiles, 3 done, 3 columns.  All: title + 3 rows.  Done: title + 1 row.  Missing: title + 2 rows
    # nothing matches: title + one "empty" row.  columns=0 is treated as 1

def test_never_connected(self):
    self.assertEqual(Feed().poll(offline_ctx), (None, "Connect to a room to see your run."))

def test_offline_keeps_the_last_board(self):
    # poll online, then offline with items_received == []: same board, "Not connected. Showing the last known state."

def test_items_not_here_yet(self):
    # online, items_received == [] (every seed starts with some): the board stays as it was

def test_another_seed_starts_fresh(self):
    # a new (server_seed_name, slot) with no items yet: (None, "Connect to a room to see your run.")

def test_error_is_logged_once_and_keeps_the_board(self):
    # build raises on two polls: one log line, last board still returned
```

- [ ] **Step 3: Run** TEST with `-k test_board`. Expected: FAIL, no module `board`.
- [ ] **Step 4: Take `goal_count` out of `medal_and_goal`.** Run TEST with `-k client`. Expected: all pass.
- [ ] **Step 5: Implement `client/board.py`.** What is in the run comes from `slot["item_hash"]`, `slot["start_kit"]` and
  `slot["location_ids"]`. Decide by `_KIND` whether a name is a gun, a bundle, an ammo or a scope: `granted_from` also counts a
  bundle's ammo, which must not make an Ammo section.
- [ ] **Step 6: Run** TEST with `-k "test_board or client"`. Expected: all pass.
- [ ] **Step 7: Break three rules one at a time and see a test fail each time:** the check half of "done", the ammo rule, the
  offline rule. Put each back.
- [ ] **Step 8: Commit** `Work out what the tracker shows`.

---

### Task 5: The Tracker tab

**Files:**
- Create: `client/board_tab.py`, `test/board_window.py` (a script, not collected by pytest)
- Modify: `client/client.py` (`COTWContext.make_gui`)
- Test: `test/test_board_window.py`

**Interfaces:**
- Consumes: `Feed`, `Board`, `rows` (Task 4); `archives_folder`, `read_pictures` (Task 3); `load_pictures` (Task 2).
- Produces: `with_board(base: type) -> type`: the window class with the Tracker tab added.

- [ ] **Step 1: Write `test/board_window.py`.** Run as `python -m worlds.thehunter_cotw.test.board_window <folder> [--game]`.
  It opens the real window (`COTWContext.make_gui()`) with a fake online context and all 20 reserves, saves
  `reserves.png` and `equipment.png` in `<folder>`, prints one JSON line and closes. Without `--game` it uses no pictures.
  JSON keys: `tabs` (top row), `pages` (second row), `pages_on_hints` (second row while Hints is selected), `after_click`
  (selected top tab and page after a click on Equipment, then Hints, then Tracker), `rows_drawn`, `scroll_seconds` (60 steps,
  top to bottom), `scroll_kept` (scroll position is unchanged
  after one more kill), `narrow_ok` (at 500 pixels wide, no tile is outside the window).
- [ ] **Step 2: Write the failing tests** in `test/test_board_window.py`

```python
@unittest.skipUnless(os.environ.get("COTW_WINDOW"), "opens a real window")
def test_real_window(self):
    r = ...  # run the script in a subprocess with a 60 second limit, read its JSON line
    self.assertEqual(r["tabs"], ["Archipelago", "Hints", "Tracker"])
    self.assertEqual((r["pages"], r["pages_on_hints"]), (["Reserves", "Equipment"], []))
    self.assertEqual(r["after_click"], ["Tracker", "Equipment"])
    self.assertGreater(r["rows_drawn"], 0)
    self.assertLess(r["scroll_seconds"], 3)
    self.assertTrue(r["scroll_kept"] and r["narrow_ok"])

def test_client_still_opens_when_the_tracker_cannot(self):
    # with board_tab failing to import, make_gui() returns the plain window class and logs one line

def test_no_window_loads_no_tab_code(self):
    # after the --nogui launch of test_client_window, board_tab is not in sys.modules (run in a subprocess)
```

- [ ] **Step 3: Run** TEST with `COTW_WINDOW=1` and `-k board_window`. Expected: FAIL.
- [ ] **Step 4: Implement `client/board_tab.py` and `make_gui`.**
  - `with_board` overrides `build()`: call the base, then `add_client_tab("Tracker", content)`. Any exception there is logged and the plain window is returned.
  - The content is a second row of two tabs, Reserves and Equipment, over the selected page. Being inside the Tracker screen,
    the row shows only while Tracker is selected. Same look as the top row: 40 dp high, half the width each, divider between,
    selected one highlighted. Do not use `MDNavigationItemBase` for it: its kv rule calls `app.screens.switch_screens` on every
    click, which is the top row. Make a small item class of our own from `MDNavigationItem` that switches our own screen
    manager. Reserves is selected first; leaving Tracker and coming back keeps the page.
  - Each page: a fixed top line (goal text and bar on Reserves; message; All, Missing and Done buttons) over a `RecycleView`
    with a `RecycleBoxLayout`. Set `viewclass` and `key_size` on the layout, not on the view: set on the view before the
    layout exists, they are lost and nothing is drawn.
  - One row widget holds its tiles and reuses them. Building new tiles while scrolling took 7 seconds for 60 steps, reusing them 1.
  - The client's font has no `✔`. Take ticks from the icon font in `kivymd.fonts_path`,
    `materialdesignicons-webfont.ttf`, character `0xF012C`.
  - Columns: `max(1, width // dp(150))` on Reserves and `dp(185)` on Equipment. A picture is half as high as it is wide.
    Work rows out again when the width changes.
  - Dark pictures: draw at 28% strength. Colors: the client's theme, plus green `#4FAE68` for done and orange `#4D2F14` with
    text `#FFD0A1` for the ammo warning. Gun, scope and ammo names get two lines.
  - `Clock.schedule_interval` every second calls one shared `Feed.poll`; a page changes only when its part of the board, its
    message, its filter or its width changed.
  - Pictures: when a board first needs hashes not asked for yet, run `read_pictures` with `asyncio.to_thread`, then make the
    textures on the window's thread. Ask `gl_has_texture_format(fmt)` first. `Texture.create(size, colorfmt=fmt, mipmap=False)`,
    `blit_buffer(data, size=size, colorfmt=fmt)`, `flip_vertical()`. A texture that fails leaves its tile with the name only.
  - No game folder: "Game pictures not found. Names only." on the top line, unless a connection message is shown.
- [ ] **Step 5: Run** TEST with `COTW_WINDOW=1` and `-k board_window`. Expected: all pass.
- [ ] **Step 6: Look at it.** Run the script with `--game` into the scratch folder, open both pictures and compare with the
  mockup and the player's tab drawing: the second row sits right under the first, ticks are ticks, no cut-off text on two-line names, locked reserve dark, orange ammo line. Fix what is wrong.
- [ ] **Step 7: Run** the whole TEST. Expected: all pass, the window test skipped.
- [ ] **Step 8: Commit** `Tracker tab in the client`.

---

### Task 6: Docs and package check

**Files:**
- Modify: `README.md`, `docs/setup_en.md` and `docs/en_theHunter Call of the Wild.md` in the world folder, `docs/findings.md`

- [ ] **Step 1: README and setup guide:** a short "Tracker" part. What each page shows, that pictures come from the player's own
  game, that names show when the game is not found, and that seeds from v0.1.3 or older with towers off do not list locked reserves.
- [ ] **Step 2: Game page:** one line that names the Tracker tab. **Findings:** the picture format, the `0x31E9A4E0` property and
  the three source files.
- [ ] **Step 3: Build the package** with `tools/build_apworld.py` into the scratch folder. Expected: `pictures.json` inside, no
  image, no test file, under 200 KB.
- [ ] **Step 4: Try the built package:** in a clean Archipelago data folder in the scratch folder, load the world from the
  `.apworld` and call `load_pictures()`. Expected: 448 entries.
- [ ] **Step 5: Run** the whole TEST, and once more with `COTW_WINDOW=1`. Expected: all pass.
- [ ] **Step 6: Commit** `Docs: the Tracker tab`.

The player then tries it in a real run before anything is merged to `main`.
