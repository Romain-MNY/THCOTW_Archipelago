"""Find new kills by pairing hunting-log entries with harvest records."""
import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

from ..savegame.model import Harvest, LogEntry

RECORD_WAIT = 10   # seconds a kill waits for its harvest record to reach the disk
PAIR_WINDOW = 600  # seconds between kill (harvested_at) and accept (log timestamp)


@dataclass(frozen=True)
class Kill:
    log: LogEntry
    harvest: Optional[Harvest]


class KillTracker:
    def __init__(self, run_start: int, seen: Optional[set] = None,
                 clock: Callable[[], float] = time.monotonic):
        self.clock = clock
        self.waiting: Dict[int, float] = {}  # log timestamp -> when it was first seen without a record
        self.run_start = run_start
        self.seen = set(seen or ())  # log timestamps already reported
        self.harvests: Dict[int, Harvest] = {}  # harvested_at -> Harvest (LastHarvest gets overwritten)
        self.used: set = set()

    def remember(self, last: Optional[Harvest], saved: List[Harvest]) -> None:
        for h in ([last] if last else []) + list(saved):
            self.harvests.setdefault(h.harvested_at, h)

    def update(self, log: List[LogEntry], last: Optional[Harvest], saved: List[Harvest]) -> List[Kill]:
        self.remember(last, saved)
        new = sorted((e for e in log if e.timestamp >= self.run_start and e.timestamp not in self.seen),
                     key=lambda e: e.timestamp)
        kills = []
        for e in new:
            h, now = self._pair(e), self.clock()
            if h is None and now - self.waiting.setdefault(e.timestamp, now) < RECORD_WAIT:
                continue
            self.seen.add(e.timestamp)
            kills.append(Kill(e, h))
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
