# theHunter: Call of the Wild

## What is randomized?
Your gear and your hunting grounds. A run starts on a fresh **New Game** profile with one reserve, one gun and
its ammo. The gun and ammo are in your backpack, with a tent if you
turned on `start_with_tent`. Everything else arrives as Archipelago items, put **straight into your storage** while you play:

- **Reserves** ("Reserve: Emerald Coast Australia") — you may only hunt in reserves you have received.
- **Guns**, each with all its ammo. Turn `bundle_ammo_with_weapon` off to get guns and ammo as separate items.
- **Scopes and sights.**
- Filler: **Cash**, **Skill Points**, **Perk Points**.

Guns, scopes and ammo types you have not received cannot be bought: the client takes them back and refunds the price.
Ammo types you have received can be bought again freely.

## What are the checks?
- **Clean Kill: <species>** — the first kill of each species that passes the harvest check (all four icons green),
  made in a received reserve with received gun, ammo and scope (iron sights always allowed). With YAML
  `harvest_check: false`, the harvest check is skipped: any harvested kill counts, for every check and the goal.
  Keep the client open while you hunt: the game keeps the details of your last kill only, and a kill without details does not count.
- **Weapon Kill: <gun>** — the first clean kill with each gun in your seed (YAML `weapon_kills`, on by default).
  A kill that used two guns counts for neither gun, but still counts for the animal.
- **Tower: <reserve> #n** — each lookout tower you claim in a received reserve. Towers claimed earlier count once the reserve arrives.
- **Bronze/Silver/Gold Trophies: 1/5/10/20** and **Diamond Trophies: 1/2/5** — clean kills at that medal or better.

The client's **Tracker** tab shows which animals and guns are done and which are missing.

## Goal
Pick one in your YAML: `unique_species` (clean kills on N different species), `gold_trophies` or `diamond_trophies`.

## Important: your profile
`/startrun` backs up your whole save folder, then you pick **New Game**. `/endrun` puts your real save back
and keeps a copy of the AP save. Play **single-player** only: items are not given during multiplayer.
