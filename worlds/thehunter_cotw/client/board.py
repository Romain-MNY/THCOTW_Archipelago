"""What the Tracker tab shows, as plain data. No window code here: board_tab.py draws it."""
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Set, Tuple

from ..locations import kill_location, tower_location, weapon_location
from ..items import reserve_item
from .client import _KIND, DATA, ITEM_NAMES, LOC_IDS, goal_count, granted_from, logger, online
from .state import RunState

NOT_CONNECTED = "Connect to a room to see your run."
OFFLINE = "Not connected. Showing the last known state."
BROKEN = "The tracker hit a problem. The Archipelago tab has the details."
GOALS = {"gold_trophies": "gold trophies", "diamond_trophies": "diamonds"}

_KILL_ID = {k: LOC_IDS[kill_location(DATA, k)] for k in DATA.species}
_GUN_ID = {k: LOC_IDS[weapon_location(DATA, k)] for k in DATA.weapons}
_TOWER_RESERVE = {LOC_IDS[tower_location(DATA, k)]: t.reserve for k, t in DATA.towers.items()}


@dataclass(frozen=True)
class Mark:
    text: str
    on: bool
    warn: bool = False


@dataclass(frozen=True)
class Tile:
    pic: Tuple[str, str]  # table and key in data/pictures.json
    name: str
    bright: bool
    done: bool
    marks: Tuple[Mark, ...] = ()
    hint: str = ""  # what to ask the server for a missing item; empty: nothing to ask


@dataclass(frozen=True)
class Section:
    title: str
    note: str
    tiles: Tuple[Tile, ...]
    pic: Optional[Tuple[str, str]] = None  # only reserves have one
    bright: bool = True
    hint: str = ""


@dataclass(frozen=True)
class Board:
    goal: str
    goal_part: float
    reserves: Tuple[Section, ...]
    equipment: Tuple[Section, ...]


@dataclass(frozen=True)
class Row:
    kind: str  # "band" (a reserve), "title", "tiles" or "empty"
    section: Optional[Section] = None
    tiles: Tuple[Tile, ...] = ()


def _by_kind(names: Iterable[str]) -> Dict[str, Set[str]]:
    """Game keys by kind. A bundle is its gun: its ammo is not an item of its own."""
    out: Dict[str, Set[str]] = {"reserve": set(), "weapon": set(), "ammo": set(), "scope": set()}
    for n in names:
        kind, key = _KIND.get(n, ("", ""))
        kind = "weapon" if kind == "bundle" else kind
        if kind in out:
            out[kind].add(key)
    return out


def _by_name(tiles: Iterable[Tile]) -> Tuple[Tile, ...]:
    return tuple(sorted(tiles, key=lambda t: t.name))


def build(slot: dict, names: List[str], checked: Set[int], run: Optional[RunState]) -> Board:
    """`names`: items received. `checked`: location IDs the server has."""
    run = run or RunState.new("", "", 0, "")
    items = [*slot.get("item_hash", ()), *slot.get("start_kit", ())]
    here, got = _by_kind(items), _by_kind(names)
    ask = {_KIND[n][1]: f"!hint {n}" for n in items if n in _KIND}  # a gun may be its bundle
    ids = set(slot.get("location_ids", ()))

    # seeds up to v0.1.3 do not list their reserves
    reserves = slot.get("reserves") or got["reserve"] | {_TOWER_RESERVE[i] for i in ids if i in _TOWER_RESERVE}
    killed = {s for s, _ in run.clean_kills} | {k for k, i in _KILL_ID.items() if i in checked}
    bands = []
    for key in reserves:
        if key not in DATA.reserves:
            continue
        tiles = _by_name(Tile(("species", k), s.name, k in killed, k in killed) for k, s in DATA.species.items()
                         if key in s.reserves and _KILL_ID[k] in ids)
        unlocked = key in got["reserve"]
        bands.append(Section(DATA.reserves[key].name, f"{'Unlocked' if unlocked else 'Locked'} · "
                             f"{sum(t.done for t in tiles)} / {len(tiles)} animals done", tiles, ("reserves", key), unlocked,
                             "" if unlocked else f"!hint {reserve_item(DATA, key)}"))

    hunted = set(run.weapon_kills) | {k for k, i in _GUN_ID.items() if i in checked}
    loaded = {g for a in granted_from(names).ammo for g in DATA.ammo[a].weapons}
    guns = []
    for k in here["weapon"]:
        own = k in got["weapon"]
        marks = [Mark("Obtained", own), Mark("Hunted", k in hunted)]
        if here["ammo"]:  # guns and ammo are separate items in this seed
            marks.append(Mark(f"Compatible ammo: {'yes' if k in loaded else 'no'}", k in loaded, own and k not in loaded))
        guns.append(Tile(("weapons", k), DATA.weapons[k].name, own, own and k in hunted, tuple(marks),
                         "" if own else ask[k]))
    equipment = [Section("Guns", f"{len(here['weapon'] & got['weapon'])} / {len(guns)} obtained, "
                                 f"{len(here['weapon'] & hunted)} / {len(guns)} hunted with", _by_name(guns))]
    for title, kind, table, data in (("Scopes", "scope", "scopes", DATA.scopes), ("Ammo", "ammo", "ammo", DATA.ammo)):
        tiles = _by_name(Tile((table, k), data[k].name, k in got[kind], k in got[kind], (Mark("Obtained", k in got[kind]),),
                              "" if k in got[kind] else ask[k])
                         for k in here[kind])
        equipment.append(Section(title, f"{sum(t.done for t in tiles)} / {len(tiles)} obtained", tiles))

    have, amount = goal_count(run, slot)
    return Board(f"{have} / {amount} {GOALS.get(slot.get('goal', ''), 'species')}", min(1.0, have / max(1, amount)),
                 tuple(sorted(bands, key=lambda s: (not s.bright, s.title))), tuple(s for s in equipment if s.tiles))


def rows(sections: Tuple[Section, ...], show: str, columns: int) -> Tuple[Row, ...]:
    """The sections cut into rows of `columns` tiles. `show`: All, Missing or Done."""
    columns, out = max(1, columns), []
    for s in sections:
        out.append(Row("band" if s.pic else "title", s))
        tiles = [t for t in s.tiles if show == "All" or t.done == (show == "Done")]
        out += [Row("tiles", s, tuple(tiles[i:i + columns])) for i in range(0, len(tiles), columns)] or [Row("empty", s)]
    return tuple(out)


class Feed:
    """The board to draw now, and the message for the top line."""

    def __init__(self):
        self.board: Optional[Board] = None
        self._room, self._logged = None, False

    def poll(self, ctx) -> Tuple[Optional[Board], str]:
        try:
            if not online(ctx):  # the client has forgotten its items: keep what was known
                return self.board, OFFLINE if self.board else NOT_CONNECTED
            room = ctx.server_seed_name, ctx.slot
            if room != self._room:
                self.board, self._room = None, room
            if ctx.items_received:  # every seed starts with some: none means they are still on their way
                self.board = build(ctx.slot_data, [ITEM_NAMES.get(i.item, "") for i in ctx.items_received],
                                   ctx.checked_locations, ctx.run)
            return self.board, "" if self.board else NOT_CONNECTED
        except Exception:
            if not self._logged:
                self._logged = True
                logger.exception("Tracker failed")
            return self.board, BROKEN
