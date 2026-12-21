"""Zip worlds/thehunter_cotw into thehunter_cotw.apworld (no tests, no caches)."""
import json
import os
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = "thehunter_cotw"
SKIP = {"test", "__pycache__"}


def build(out: str = os.path.join(ROOT, NAME + ".apworld")) -> str:
    src = os.path.join(ROOT, "worlds", NAME)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for folder, dirs, files in os.walk(src):
            dirs[:] = sorted(d for d in dirs if d not in SKIP)
            for f in sorted(files):
                path = os.path.join(folder, f)
                name = f"{NAME}/" + os.path.relpath(path, src).replace(os.sep, "/")
                if f == "archipelago.json":  # same fields the Launcher's "Build APWorlds" adds
                    with open(path, encoding="utf-8") as m:
                        z.writestr(name, json.dumps({**json.load(m), "version": 7, "compatible_version": 7}))
                else:
                    z.write(path, name)
    return out


if __name__ == "__main__":
    print("built", build())
