# Tracker tab: design

Date: 2026-12-22. Branch: `tracker`. Status: waiting for approval.

## Why

While hunting, the player wants to see at a glance what is left to do in this run, without typing `/status`.

## What the player asked for

- Pictures of the animals in the run: which are done, which are missing.
- Pictures of the guns in the run: obtained or not, hunted with or not.
- Pictures of the reserves in the run: unlocked or not.
- Pictures of the scopes in the run: obtained or not.
- When guns and ammo are separate: "Compatible ammo: yes / no" on each gun, and the ammo itself at the bottom.
- One **Tracker** tab inside the Archipelago client. When it is selected, a second row of two tabs appears under the first:
  **Reserves**, with every species under its reserve, and **Equipment**, with the rest.
- Pictures read from the player's own game, not shipped with the mod.
- All tracker commits on the `tracker` branch.

## Goals

- Shows only what is in this run.
- Updates by itself within about 2 seconds of a change.
- A problem in the tracker never stops checks, items or messages.

## Not in this version

Lookout towers, trophy milestones, clicking a tile, a browser or phone version, a PopTracker pack.

No tent either: it is never received from a check. With `start_with_tent: true` it is in the starting kit; with `false` it is
not in the seed at all.

## What would make it a failure

- The game's pictures end up in the repo or in the `.apworld`.
- The client freezes or crashes because of a picture.
- It says "done" for something that still has a check to earn.

## What the player sees

One new tab, **Tracker**, next to Archipelago and Hints. While it is selected, a second row under it holds **Reserves** and
**Equipment**, each half the width. On any other tab that row is gone. Reserves is selected first; after that the client
remembers the last one used until it closes.

```
 [   Archipelago   ][      Hints      ][  * Tracker *   ]
 [      * Reserves *      ][       Equipment        ]
 ------------------------------------------------------------
 Goal  ######------  6 / 20 species      (All)(Missing)(Done)   <- stays in place
 ------------------------------------------------------------
 [picture] Hirschfelden Hunting Reserve                         <- scrolls
           Unlocked · 2 / 9 animals done
   [Fallow Deer ✔]  [Red Fox]  [Roe Deer]  ...

 [picture] Emerald Coast Australia            (dark)
           Locked · 0 / 14 animals done
   [Banteng]  [Magpie Goose]  ...
```

```
 [   Archipelago   ][      Hints      ][  * Tracker *   ]
 [        Reserves        ][     * Equipment *      ]
 ------------------------------------------------------------
                                         (All)(Missing)(Done)   <- stays in place
 ------------------------------------------------------------
 Guns   9 / 14 obtained, 4 / 14 hunted with                     <- scrolls
   [picture]              [picture]              [picture] (dark)
   Joneros .17HMR         Moradi Model 1894      Houyi Recurve Bow
   ✔ Obtained  ✔ Hunted   ✔ Obtained  – Hunted   – Obtained  – Hunted
   ✔ Compatible ammo: yes – Compatible ammo: no  ✔ Compatible ammo: yes     <- only when separate

 Scopes   4 / 12 obtained
   [picture] ✔ Obtained   [picture] – Obtained   ...

 Ammo   13 / 38 obtained                                        <- only when separate
   [picture] ✔ Obtained   [picture] – Obtained   ...
```

**Goal line.** On the Reserves page. The text follows the run's goal: `6 / 20 species`, `3 / 10 gold trophies` or `1 / 5 diamonds`. It counts
exactly what the win rule counts: the kills this client counted. After a reinstall it can be lower than the green tiles,
which also use the server's checks. The bar stops at full.

**Reserves.** One band each: picture, name, Unlocked or Locked, animals done out of animals in the run. Unlocked reserves
come first, then locked ones, each group by name. A locked reserve is dark and still lists its animals.

**Animals.** Tiles under their reserve, by name. Done: bright picture, green edge, tick. Missing: dark picture. An animal that
lives in two of the run's reserves shows under both. Section counts can therefore add up to more than the goal line.

**Guns.** First on the Equipment page, by name, with two marks each: Obtained and Hunted. Bright once obtained, green edge once
both are true. When guns and ammo are separate items, a line under the marks says "Compatible ammo: yes" or "no". The "no" is
orange on a gun the player has, because that gun cannot fire yet, and gray on a gun not obtained.

**Scopes.** Below the guns, by name, with one mark: Obtained.

**Ammo.** At the bottom, by name, with one mark: Obtained. Only when guns and ammo are separate items.

**Filter.** All, Missing, Done. Each page has its own. Bands always stay. A gun is Done with both Obtained and
Hunted, a scope or ammo with Obtained; anything else is Missing. A section with nothing to show says "Nothing here with this filter." The choice lasts until the client closes.

**Window size.** Tiles wrap to the width of the window. Equipment names get two lines, because scopes and ammo often differ
only at the end. A name that is still too long is cut with "…".

**Messages, on both pages:**

- Never connected: "Connect to a room to see your run."
- Connected: the board shows even before `/startrun`.
- Connection lost: the last board stays, with "Not connected. Showing the last known state." on the top line.
- Pictures not found: the board shows names on plain tiles, with one line: "Game pictures not found. Names only."
  The client looks again every minute, so pictures come back when Steam finishes an update.
- Right click on something not received yet (locked reserve, gun, scope, ammo): an "Ask hint" button at the mouse.
  A click on it sends `!hint <item>` and opens the Archipelago tab. Any other click closes it. Nothing on animals: they are
  never received. Nothing while offline.

## Rules

| Shown | True when |
|---|---|
| Animal is in the run | its Clean Kill check is in the seed, and it lives in a reserve of the run |
| Animal done | the client counted a clean kill of it, or the server has its check |
| Reserve is in the run | the seed lists it |
| Reserve unlocked | its item was received |
| Gun is in the run | the gun, alone or with ammo, is in the seed's items or the starting kit |
| Gun obtained | that item was received |
| Scope or ammo is in the run, obtained | it is in the seed's items or the starting kit; it was received |
| Guns and ammo are separate | the seed holds ammo items |
| Compatible ammo: yes | at least one received ammo fits the gun |
| Gun hunted | the client counted a kill made by that gun alone, or the server has its Weapon Kill check |

- "Or the server has its check" keeps the board right after a reinstall or on another PC. It also means that once the room
  releases or collects a check, it shows as done: nothing is left to earn there.
- Seeds made up to v0.1.3 can hold a Wild Haggis check. The haggis lives in no reserve now, so it is not shown.
- With `weapon_kills: false` the Hunted mark still works. The client counts those kills either way.
- Separate or bundled is read from the seed's items, not from the YAML. With `bundle_ammo_with_weapon: false` the generator
  still bundles when there are too many items for the checks, and then there is no ammo to show.
- A bundled gun is a gun with its ammo, so it needs no ammo line.
- When a seed has more scopes than it has room for, the rest are in the starting kit. They show as obtained.
- With `harvest_check: false`, done follows the same looser rule the client already uses. The tracker judges nothing itself.

**One addition to the seed.** Today the seed tells the client which reserves were received, not which ones are in the run.
New seeds will carry a `reserves` list (game keys). For older seeds the tracker uses the reserves whose tower checks are in the
seed plus those received. If `lookout_towers` was off in an older seed, locked reserves are missing from the board. That is
accepted.

## Pictures

- The repo gets one small table, `data/pictures.json`: for each species, gun, scope, ammo and reserve, the number that finds its picture
  in the game's archives. No image is stored or shipped.
- A dev tool makes that table from the game's own files. All 137 guns, 44 scopes, 116 ammo, 131 species and 20 reserves
  have one. A few pairs share a picture; that is how the game has it.
- At run time the client finds the game through Steam: the Steam folder from the registry, then every library in
  `libraryfolders.vdf`, then `steamapps/common/theHunterCotW/archives_win64`.
- It loads only this run's pictures, once, away from the window's thread, when the first board is ready. Tiles show their name
  until the picture arrives. A reserve that joins the board later (older seeds) gets its picture then.
- The pictures are in two graphics-card formats (BC1 and BC3) that Kivy takes as they are. Measured here: finding, reading and
  loading 286 of them took about one second in total.
- A picture that is missing, damaged, in another format, or refused by the graphics card leaves that tile with its name only.
- Game files are opened for reading only.

## Approaches

**Where it lives**
- *Tab in the client* (picked): nothing extra to open, already knows everything. Can't show messages and the board together.
- *Browser page*: second screen or phone, easier to polish. One more window, and a small web server to run.
- *PopTracker pack*: known tool. Must ship the pictures, its grids are fixed lists rather than this run's, and it sees
  only what the server sees.

**Where the pictures come from**
- *The player's own game* (picked): ships no art, stays small. Falls back to names if the game is not found.
- *Inside the `.apworld`*: simpler, but hands out the game's artwork.

**Layout**
- *Two pages, animals by reserve* (picked): shows what is left where the player stands, and keeps the long list of equipment
  apart. Repeats animals shared by reserves.
- *One wall*, *three pages*: no repeats, but do not answer "what can I hunt here?".

## How it is split

| File | Job |
|---|---|
| `client/board.py` | Turns seed data, received items, checks and run state into a plain description of the board. No window code, so every rule above is tested without one. |
| `client/pictures.py` | Finds the game folder and reads one picture's bytes, size and format. Standard library only. |
| `client/board_tab.py` | Draws the Tracker tab and its two pages with Kivy. Decides nothing. Imported only when there is a window. |
| `client/client.py` | Adds the Tracker tab through `make_gui`. |
| `data/pictures.json`, `tools/extract_pictures.py` | The table and the tool that makes it. |
| `__init__.py` | Adds `reserves` to the seed data. |

The pages share one description, rebuilt about once a second. A page redraws only when its part changed, keeping the scroll position. While
offline it keeps the last description, because the client forgets received items then. Connecting to another seed or slot starts
fresh. An error in the tracker is logged once and it keeps its last board.

## Constraints

- Standard library and Archipelago only at run time.
- No game pictures in git, in tests, in the README or in the `.apworld`. Tests use tiny made-up ones.
- The tracker never writes to the save folder, the game's memory or the game folder.
- Existing seeds keep working. Location and item IDs do not change.
- With no window (`--nogui`) nothing of the tab is loaded.

## How we know it works

- Tests for each line of the Rules table, the filter, the order, the goal text for all three goals, separate and bundled seeds, older seeds
  and offline.
- Tests for the Steam library list, a missing game folder, and a damaged or unknown picture.
- A test that every species, gun, scope, ammo and reserve has an entry in `pictures.json`.
- A test that opens the real client window with a fake run and finds the Tracker tab and both of its pages.
- By eye, on this PC: the real tab with the real game pictures, at a small and a large window size.

## Left to the builder

Exact colors and tile sizes: start from the mockup and the client's own theme. A run with all 20 reserves has over a hundred
animals and many repeats, so only the visible rows are drawn and their tiles are reused. A throwaway try in the real client
window scrolled at full speed that way, and the pictures looked clean at tile size. The client's font has no ✔ sign: ticks come
from the icon font Archipelago already ships.
