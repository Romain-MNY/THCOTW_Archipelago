# theHunter: Call of the Wild for Archipelago

Play **theHunter: Call of the Wild** (Steam, Windows) in an [Archipelago](https://archipelago.gg) multiworld.
You start a fresh profile with one reserve and one gun. Every other reserve, gun, ammo type and scope is an
Archipelago item, and your kills, lookout towers and trophies send items to the other players.

**Download:** [latest release](https://github.com/Romain-MNY/THCOTW_Archipelago/releases/latest).
It has `thehunter_cotw.apworld` and a default YAML.

## How it works
- **Checks:** a **Clean Kill** of each species, a **Weapon Kill** with each gun in your seed, each **lookout tower**
  you claim, and **trophy milestones** (1/5/10/20 bronze, silver and gold, 1/2/5 diamonds).
- A kill is clean when it passes the game's harvest check and you used only gear you have received,
  in a reserve you have received. Iron sights are always allowed. With `harvest_check: false`, the harvest
  check no longer matters.
- **Items:** reserves, guns (with their ammo by default), ammo, scopes, an optional starting tent, and cash,
  skill points and perk points as filler. They go straight into your storage while you play.
- Locked gear bought in the shop is taken back and refunded.
- The client reads your kills and towers from the game's save files, and gives items by writing to the
  game's memory.

## Requirements
- theHunter: Call of the Wild on Steam, Windows.
- Archipelago 0.6.8 or newer.

## Install
1. Double-click `thehunter_cotw.apworld`, or use **Install APWorld** in the Archipelago Launcher.
2. Edit the YAML: your name, your goal, and the DLC you own. Gear and reserves from DLC you do not list
   are never in your seed.
3. Put the YAML in Archipelago's `Players` folder, then generate and host as usual.

## Play
1. Open **theHunter COTW Client** from the Launcher and connect.
2. **Close the game** and type `/startrun` *before* you pick New Game. Your whole save folder is backed up
   first, outside OneDrive.
3. Start the game, pick **New Game** and play **single-player**. Keep the client open while you hunt:
   the game keeps the details of your last kill only.
4. When you are done: close the game and type `/endrun`. Your real save comes back.

The client's **Tracker** tab shows your run with pictures:
- **Reserves:** each reserve of the run, unlocked or locked, and its animals, done or missing.
- **Equipment:** each gun (obtained, hunted with), then scopes. If your seed gives guns and ammo separately, it also shows
  the ammo and which guns you have ammo for.

Right-click something you have not received yet (a locked reserve, a gun, a scope, ammo) and click **Ask hint**: the client asks
the server where it is, like typing `!hint`, and shows you the answer in the Archipelago tab. It costs hint points as usual.

The pictures are read from your own game. If the game is not found, the tab shows names only.

Other commands: `/status` shows progress, `/sp` confirms single-player if items do not arrive.
Full guide: [setup](worlds/thehunter_cotw/docs/setup_en.md) and [game page](worlds/thehunter_cotw/docs/en_theHunter%20Call%20of%20the%20Wild.md).

## Options
| Option | Default | What it does |
|---|---|---|
| `goal` | `unique_species` | Win by clean kills on N species, or N gold-or-better trophies, or N diamonds. |
| `goal_amount` | 15 | N for the goal, up to 10000. Lowered to what your selected reserves can reach, so a huge number means every species. |
| `selected_reserve` | `[1, 2]` (base game) | Numbers of the reserves in your seed, base game included, for example `[1, 2, 14]`. The YAML lists them. |
| `own_dlc` | none | Numbers of the weapon packs you own. |
| `starting_reserve` | `random_owned` | The reserve you start in. |
| `bundle_ammo_with_weapon` | on | A gun comes with all its ammo. Off: guns and ammo are separate items. |
| `weapon_kills` | on | A check for the first clean kill with each gun. |
| `lookout_towers` | on | A check for each lookout tower claimed. |
| `medal_milestones` | on | Checks for trophy counts. |
| `start_with_tent` | off | You own the Tents & Ground Blinds DLC: start with a tent in your backpack. |
| `harvest_check` | on | Off: kills count without a green harvest check. Way easier. |
| `cash_filler_amount` | 5000 | Cash given by one Cash item. |

## Known limits
- Seeds made with 0.1.3 or older with `lookout_towers` off: the Tracker does not list reserves you have not received yet.
- **Single-player only.** Items are not given while the game is online.
- Items are written into the running game's memory. Use at your own risk.
- If you make two kills while the client is closed, only the last one can be checked.
- Tested on one PC so far. Please report problems in Issues and attach the client's log file
  (`COTWClient_<time>.txt` in Archipelago's `logs` folder).

If something goes wrong, your real save is in `%LOCALAPPDATA%\COTW_AP`. The setup guide explains how to
put it back by hand.

## For developers
- The world is in [`worlds/thehunter_cotw`](worlds/thehunter_cotw). Link or copy it into the `worlds` folder
  of an Archipelago source checkout.
- Tests, from the Archipelago folder: `python -m pytest worlds/thehunter_cotw/test`.
  They use made-up save files. To also check against real saves, set `COTW_FIXTURES` to a folder of them.
  Never commit real saves.
- Build the `.apworld`: `python tools/build_apworld.py`.
- The client uses only the Python standard library and Archipelago.
- Design notes: [docs/design.md](docs/design.md) and [docs/decisions.md](docs/decisions.md).

## License
[MIT](LICENSE): free to use, change and share, with no warranty.

## Credits
The save file reader was written from the file format. [deca](https://github.com/kk49/deca) was used as a
format reference only. Not affiliated with Expansive Worlds, Avalanche Studios or Archipelago.
