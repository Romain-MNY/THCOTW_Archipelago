"""Dev-only: collect the ammunition files (.ammotunec) hidden inside the game's packed bundles.

Needs deca (kk49, GPL-3.0); deca is never shipped. Unpacks about 15 GB: takes about 6 minutes.
usage: python tools/scan_ammo.py <deca_python_dir> <ammo.json>    then give ammo.json to extract_gamedata.py
"""
import collections
import io
import json
import multiprocessing
import sys

import arc

SUFFIX = b".ammotunec"


def scan(job):
    """The ammunition files in one archive (key -> hex), and how many bundles could not be read."""
    deca_dir, path, entries = job
    if deca_dir not in sys.path:
        sys.path.insert(0, deca_dir)
    from deca.ff_aaf import extract_aaf
    from deca.ff_sarc import FileSarc
    from deca.file import ArchiveFile

    out, bad = {}, 0
    with open(path, "rb") as f:
        for offset, size in entries:
            f.seek(offset)
            if f.read(4) != b"AAF\0":
                continue
            f.seek(offset)
            raw = f.read(size)
            try:
                d = extract_aaf(ArchiveFile(io.BytesIO(raw)))
                d = d if isinstance(d, (bytes, bytearray)) else d.read()
                if SUFFIX not in d:
                    continue
                bundle = FileSarc()
                bundle.header_deserialize(ArchiveFile(io.BytesIO(d)))
                for e in bundle.entries:
                    if e.v_path and e.v_path.endswith(SUFFIX) and e.length:
                        key = e.v_path.decode().rsplit("/", 1)[-1][:-len(SUFFIX)]
                        out.setdefault(key, d[e.offset:e.offset + e.length].hex())
            except Exception:  # a bundle deca cannot read: counted
                bad += 1
    return out, bad


def main(deca_dir: str, out_path: str) -> None:
    files = collections.defaultdict(list)
    for path, offset, size in arc.index().values():
        files[path].append((offset, size))
    out, bad = {}, 0
    with multiprocessing.Pool(4) as pool:
        for found, failed in pool.imap(scan, [(deca_dir, p, sorted(e)) for p, e in files.items()]):
            out, bad = {**found, **out}, bad + failed
    if not out:
        raise SystemExit("no ammunition file found: nothing written")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f)
    print(len(out), "ammunition files,", bad, "bundles could not be read")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
