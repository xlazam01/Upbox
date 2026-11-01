"""Download the 3D models listed in models.toml into this folder and check their hashes. The files are not
committed (README.md), so run this once per checkout before a 3D view, a render or a STEP export.

    python hw/lib/UpBox.3dshapes/fetch.py [--check]

Models with a `url` are downloaded. Models behind a terms page (`page`, `manual`) are a manual step: the script
prints what to do and goes on. --check downloads nothing and only reports what is missing or differs.
Exit code 1 when a model is missing or its hash differs."""
import argparse
import hashlib
import os
import sys
import tomllib
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="download nothing, only report")
    args = ap.parse_args(argv)
    with open(os.path.join(HERE, "models.toml"), "rb") as f:
        models = tomllib.load(f)["models"]
    bad = 0
    for name, m in sorted(models.items()):
        path = os.path.join(HERE, name)
        if os.path.exists(path) and m.get("sha256") in (None, sha256(path)):   # no sha256 yet: a new manual model
            print(f"ok       {name}" + ("" if "sha256" in m else " (no sha256 recorded yet)"))
            continue
        if "url" in m and not args.check:
            with urllib.request.urlopen(m["url"], timeout=60) as r:
                data = r.read()
            if hashlib.sha256(data).hexdigest() != m["sha256"]:
                print(f"CHANGED  {name}: the source now serves another file; check its alignment, then update sha256")
                bad += 1
                continue
            with open(path, "wb") as f:
                f.write(data)
            print(f"fetched  {name}")
            continue
        state = "differs" if os.path.exists(path) else "missing"
        how = f"{m['page']}\n         {m['manual']}" if "page" in m else m["url"]
        print(f"{state:8} {name}: {how}")
        bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
