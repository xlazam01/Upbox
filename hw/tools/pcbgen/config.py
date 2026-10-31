"""board.toml loading for pcbgen: placement tables that extend another table, and variant overlays.

A `[placement.<name>]` table may say `extends = "<other>"`. It starts from the other table (resolved first), then:
- `place` and `near` rows replace the parent's rows with the same `role`, and new roles are added;
- `copper` items replace the parent's item with the same `name`, and new ones are added;
- `drop` lists copper names and roles to remove from the parent;
- any other key replaces the parent's.

A variant file (`pcbgen --variant opt.toml`) is laid over board.toml before that. Tables merge key by key. Lists of
tables merge by their identity key (`[[block]]` by `sheet`, `[[part]]` and `[[hole]]` by `ref`, `[[keepout]]`,
`[[spine]]`, `[[plane]]`, `[[netclass]]` and `[[route]]` by `name`): a matching entry merges into the board's, `drop = true`
removes it, and a new one is added. Every other value replaces the board's.
"""
import copy
import os
import tomllib

KEYS = {"block": "sheet", "part": "ref", "hole": "ref", "keepout": "name", "spine": "name", "plane": "name",
        "netclass": "name", "route": "name", "bus": "name", "area": "name"}


def overlay(base, over):
    for k, v in over.items():
        if k in KEYS and isinstance(v, list) and isinstance(base.get(k), list):
            key = KEYS[k]
            items = base[k]
            for o in v:
                hit = next((i for i, b in enumerate(items) if b.get(key) == o.get(key)), None)
                if o.get("drop"):
                    if hit is None:
                        raise SystemExit(f"variant drops [[{k}]] {o.get(key)!r}, which board.toml doesn't have")
                    items.pop(hit)
                elif hit is None:
                    items.append(copy.deepcopy(o))
                else:
                    overlay(items[hit], o)
        elif isinstance(v, dict) and isinstance(base.get(k), dict):
            overlay(base[k], v)
        else:
            base[k] = copy.deepcopy(v)
    return base


def _by(rows, key, parent_rows, drop):
    out = [r for r in parent_rows if r.get(key) not in drop]
    for r in rows:
        hit = next((i for i, p in enumerate(out) if p.get(key) == r.get(key)), None)
        if hit is None:
            out.append(r)
        else:
            out[hit] = r
    return out


def resolve(tables):
    done = {}

    def get(name, seen=()):
        if name in done:
            return done[name]
        if name not in tables:
            raise SystemExit(f"[placement.{seen[-1]}] extends {name!r}, which doesn't exist")
        spec = tables[name]
        parent = spec.get("extends")
        if parent is None:
            done[name] = spec
            return spec
        if parent in seen + (name,):
            raise SystemExit(f"[placement.{name}] extends itself through {' -> '.join(seen + (name, parent))}")
        res = copy.deepcopy(get(parent, seen + (name,)))
        drop = set(spec.get("drop", []))
        for k, v in spec.items():
            if k in ("extends", "drop", "place", "near", "copper"):
                continue
            res[k] = v
        res["place"] = _by(spec.get("place", []), "role", res.get("place", []), drop)
        res["near"] = _by(spec.get("near", []), "role", res.get("near", []), drop)
        res["copper"] = _by(spec.get("copper", []), "name", res.get("copper", []), drop)
        done[name] = res
        return res

    return {name: get(name) for name in tables}


def load(project_dir, variant=None):
    with open(os.path.join(project_dir, "board.toml"), "rb") as f:
        cfg = tomllib.load(f)
    if variant:
        with open(variant, "rb") as f:
            overlay(cfg, tomllib.load(f))
    if "placement" in cfg:
        cfg["placement"] = resolve(cfg["placement"])
    return cfg
