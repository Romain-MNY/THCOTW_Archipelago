"""Dev-only live check: locate profile blocks in the running game and optionally edit.

usage (from repo root, game in a reserve, single-player):
  .venv/Scripts/python tools/live_ram.py show
  .venv/Scripts/python tools/live_ram.py cash 1
  .venv/Scripts/python tools/live_ram.py item <hash> <amount>
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "Archipelago"))
from worlds.thehunter_cotw.game.memory import Win32Memory  # noqa: E402
from worlds.thehunter_cotw.game.ram import CASH, PERK, SKILL, ProfileRam  # noqa: E402
from worlds.thehunter_cotw.savegame.model import read_profile  # noqa: E402

SAVE = os.path.expandvars(r"%USERPROFILE%\OneDrive\Documents\Avalanche Studios\COTW\Saves")
save_dir = os.path.join(SAVE, next(d for d in os.listdir(SAVE) if d.isdigit() and
                                   os.path.exists(os.path.join(SAVE, d, "thp_player_profile_adf"))))
mem = Win32Memory.attach()
if mem is None:
    sys.exit("game not running")
ram = ProfileRam(mem, lambda: read_profile(save_dir))
ram.locate()
print("points blocks", [hex(a) for a in ram.points], "inventory", [hex(a) for a in ram.inventory])
for a in ram.points:
    print(hex(a), "cash", ram._u32(a + CASH), "skill", ram._u32(a + SKILL), "perk", ram._u32(a + PERK))
cmd = sys.argv[1] if len(sys.argv) > 1 else "show"
if cmd == "cash":
    ram.add_cash(int(sys.argv[2]))
elif cmd == "item":
    ram.add_item(int(sys.argv[2]), int(sys.argv[3]))
print("done", cmd)
