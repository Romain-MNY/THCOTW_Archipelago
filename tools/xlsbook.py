"""Dev-only: decode an ADF XLSBook (game spreadsheet) into lists of rows."""
import sys
sys.path.insert(0, __import__("os").path.join(__import__("os").path.dirname(__file__), "..", "worlds", "thehunter_cotw", "savegame"))
from adf import parse_adf  # noqa: E402


def sheets(data: bytes) -> dict:
    r = parse_adf(data).root
    pools = {0: r["BoolData"], 1: r["StringData"], 2: r["ValueData"]}
    out = {}
    for sh in r["Sheet"]:
        rows = []
        for y in range(sh["Rows"]):
            row = []
            for x in range(sh["Cols"]):
                ci = sh["CellIndex"][y * sh["Cols"] + x]
                c = r["Cell"][ci]
                pool = pools.get(c["Type"])
                row.append(pool[c["DataIndex"]] if pool is not None and c["DataIndex"] < len(pool) else None)
            rows.append(row)
        out[sh["Name"]] = rows
    return out
