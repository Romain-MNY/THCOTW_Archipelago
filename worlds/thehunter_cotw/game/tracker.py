"""Find new kills by pairing hunting-log entries with harvest records."""
from dataclasses import dataclass
from typing import Dict, List, Optional

from ..savegame.model import Harvest, LogEntry

PAIR_WINDOW = 600  # seconds between kill (harvested_at) and accept (log timestamp)


@dataclass(frozen=True)
class Kill:
    log: LogEntry
    harvest: Optional[Harvest]


class KillTracker:
    def __init__(self, run_start: int, seen: Optional[set] = None):
        self.run_start = run_start
        self.seen = set(seen or ())  # log timestamps already reported
        self.harvests: Dict[int, Harvest] = {}  # harvested_at -> Harvest (LastHarvest gets overwritten)
        self.used: set = set()

    def update(self, log: List[LogEntry], last: Optional[Harvest], saved: List[Harvest]) -> List[Kill]:
        for h in ([last] if last else []) + list(saved):
            self.harvests.setdefault(h.harvested_at, h)
        new = sorted((e for e in log if e.timestamp >= self.run_start and e.timestamp not in self.seen),
                     key=lambda e: e.timestamp)
        kills = []
        for e in new:
            self.seen.add(e.timestamp)
            kills.append(Kill(e, self._pair(e)))
        return kills

    def _pair(self, e: LogEntry) -> Optional[Harvest]:
        best = None
        for at, h in self.harvests.items():
            if at in self.used or not (0 <= e.timestamp - at <= PAIR_WINDOW):
                continue
            if best is None or at > best.harvested_at:
                best = h
        if best:
            self.used.add(best.harvested_at)
        return best
