# theHunter: Call of the Wild — Setup

## Requirements
- theHunter: Call of the Wild on Steam (Windows).
- Archipelago 0.6.8 or newer, and `thehunter_cotw.apworld`.

## Install
1. Put `thehunter_cotw.apworld` in Archipelago's `custom_worlds` folder (or double-click it).
2. In your YAML, list the reserves to play under `selected_reserve` and the weapon packs you own under `own_dlc` by number, for example `selected_reserve: [1, 2, 14]` (the template lists every number; names work too). Gear from a pack you don't list is never given to you.
   If you own Tents & Ground Blinds, set `start_with_tent: true` to start with a tent in your backpack. Set `harvest_check: false` for an easier game: kills then count without a green harvest check.

## Start a run
1. Open **theHunter COTW Client** from the Archipelago Launcher and connect to the room.
2. **Close the game**, then type `/startrun`. Do this **before** you pick New Game. Your save folder is backed up outside OneDrive.
   If this PC has saves for more than one Steam account, the client backs up the one logged in to Steam. If Steam is closed, it lists the accounts: type `/startrun` and your Steam name (or the last digits of the ID).
3. Start the game. If Steam asks about cloud saves, keep the **local** files. Pick **New Game** and play single-player.
4. Leave the client open (one window only): it reads your kills from the save files and puts received items in your storage.
   If items do not arrive, type `/sp` to confirm you are in single-player. This ends when you restart the game or its network use changes.
5. When you connect, the client names your starting reserve and gear. `/status` shows progress and the reserves you may hunt in. If something goes wrong, the client's messages are saved in Archipelago's `logs` folder (`COTWClient_...txt`).

## Tracker
The **Tracker** tab of the client has two pages. **Reserves** lists each reserve of your run with its animals: bright with a tick
is done, dark is missing. **Equipment** lists your guns (obtained, hunted with) and scopes, plus the ammo if your seed gives guns
and ammo separately. **All**, **Missing** and **Done** filter the page. Right-click a
reserve, gun, scope or ammo you do not have yet and click **Ask hint** to use a hint on it; the answer is in the Archipelago tab. The pictures come from your own game, found through Steam;
without it you see names only. Seeds made with 0.1.3 or older with `lookout_towers` off do not list locked reserves.

## End a run
**Close the game**, then type `/endrun` (it also works when the room is gone). Your real save comes back; the AP save is kept next to the backup in
`%LOCALAPPDATA%\COTW_AP`. On your next launch, if Steam asks about cloud saves, keep the **local** files.

If Steam puts the run's save back anyway, close the game and type `/endrun again`.

### Restore by hand
If the client cannot do it: close the game, open `%LOCALAPPDATA%\COTW_AP`, open the folder of your run and copy everything
inside its `backup_<date>` folder into `Documents\Avalanche Studios\COTW\Saves\<your Steam ID>`, replacing the files there.
