#!/usr/bin/env python3
"""Class option lists (option_lists.py, Table#2568 S6): one API resource per `class-options` feature key."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parents[1]
sys.path.insert(0, str(SCRIPTS))
from option_lists import build_option_lists  # noqa: E402
from generate_api import served_option_lists  # noqa: E402

failures = []


def eq(name, got, want):
    if got != want:
        failures.append(f"{name}: got {got!r}, want {want!r}")


def option(slug, cls, key, subclass=None):
    return {"slug": slug, "class": cls, "subclass": subclass, "feature": {"key": key, "name": key, "level": 1}}


def data(extra=None):
    en = [option("blessed-warrior", "paladin", "fighting-style"), option("druidic-warrior", "ranger", "fighting-style"),
          option("quickened-spell", "sorcerer", "metamagic"), option("trip", "rogue", "cunning-strike", "thief")]
    return {("srd52", "en", "class-options"): en,
            ("srd52", "ru", "class-options"): [dict(o, name="ru") for o in en],
            ("srd52", "en", "spells"): [], **(extra or {})}


all_data = data()
lists, errors = build_option_lists(all_data, {"feats"})
eq("lists: names per version", lists, {"srd52": {"fighting-style", "metamagic", "cunning-strike"}})
eq("lists: no errors", errors, [])
eq("lists: two classes share one feature key",
   [(o["slug"], o["class"]) for o in all_data.get(("srd52", "en", "fighting-style"), [])],
   [("blessed-warrior", "paladin"), ("druidic-warrior", "ranger")])
eq("lists: a subclass option keeps its subclass", [o["subclass"] for o in all_data.get(("srd52", "ru", "cunning-strike"), [])], ["thief"])
eq("lists: the ru list holds the ru record", [o.get("name") for o in all_data.get(("srd52", "ru", "metamagic"), [])], ["ru"])
for o in all_data.get(("srd52", "en", "metamagic"), []):
    o["slug"] = "changed"
eq("lists: a list record is a copy, class-options is untouched", all_data[("srd52", "en", "class-options")][2]["slug"],
   "quickened-spell")
eq("lists: class-options stays served", len(all_data[("srd52", "en", "class-options")]), 4)

spells_key = [option("x", "wizard", "spells")]
for reserved, extra, name, taken in (({"metamagic"}, None, "metamagic", "reserved"),
                                     (set(), {("srd52", "en", "class-options"): spells_key,
                                              ("srd52", "ru", "class-options"): spells_key}, "spells", "built")):
    got_lists, got = build_option_lists(data(extra), reserved)
    eq(f"collision with a {taken} resource name: refused in both languages",
       got, [f"srd52/{lang}/class-options: feature key «{name}» is already a resource name" for lang in ("en", "ru")])
    eq(f"collision with a {taken} resource name: the resource is not replaced",
       name in got_lists.get("srd52", set()), False)

uneven = data()
uneven[("srd52", "ru", "class-options")] = uneven[("srd52", "ru", "class-options")][:3]
eq("a list missing in ru is reported", build_option_lists(uneven, set())[1],
   ["srd52/ru: list «cunning-strike» has no records in this language"])
eq("no class-options: no lists", build_option_lists({("srd51", "en", "spells"): []}, set()), ({}, []))

for key in ("feats", "metamagic"):
    clash = data({("srd52", "en", "class-options"): [option("x", "wizard", key)],
                  ("srd52", "ru", "class-options"): [option("x", "wizard", key)]})
    try:
        served_option_lists(clash)
        exited = None
    except SystemExit as stop:
        exited = stop.code
    eq(f"build: a list named «{key}» fails the build" if key == "feats" else "build: a clean list set does not exit",
       exited, 1 if key == "feats" else None)


def build(tmp, *flags):
    out = Path(tmp) / (flags[0].lstrip("-") if flags else "api")
    run = subprocess.run([sys.executable, str(SCRIPTS / "generate_api.py"), "--src-root", str(ROOT / "src/dnd"),
                          "--output-dir", str(out), *flags], capture_output=True, text=True)
    if run.returncode:
        print(f"❌ option lists: generate_api {' '.join(flags)} failed\n{run.stderr[-2000:]}")
        sys.exit(1)
    return out / "dnd"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


with tempfile.TemporaryDirectory() as tmp:
    api = build(tmp)
    served = sorted((d.parent.parent.name, d.parent.name) for d in api.glob("*/*/class-options"))
    eq("live: class-options is served in en and ru of srd52", served, [("srd52", "en"), ("srd52", "ru")])
    for ver, lang in served:
        where = f"live {ver}/{lang}"
        base = api / ver / lang
        options = read(base / "class-options/all.json")
        keys = sorted({o["feature"]["key"] for o in options})
        homes: dict[str, list[str]] = {}
        for d in sorted(p for p in base.iterdir() if (p / "all.json").is_file() and p.name != "class-options"):
            for record in read(d / "all.json"):
                if "feature" in record and "selection" in record:
                    homes.setdefault(record["slug"], []).append(d.name)
        eq(f"{where}: every class-options record is in exactly one list, its feature key",
           {o["slug"]: homes.get(o["slug"]) for o in options}, {o["slug"]: [o["feature"]["key"]] for o in options})
        eq(f"{where}: every list record is a class-options record", sorted(homes), sorted(o["slug"] for o in options))
        by_slug = {o["slug"]: o for o in options}
        for key in [k for k in keys if (base / k / "all.json").is_file()]:
            records = read(base / key / "all.json")
            eq(f"{where}/{key}: records equal their class-options records", records, [by_slug[r["slug"]] for r in records])
            eq(f"{where}/{key}: meta.json counts the list", read(base / key / "meta.json")["total"], len(records))
            if "Class Option" not in (base / key / "index.html").read_text(encoding="utf-8"):
                failures.append(f"{where}/{key}: index.html does not publish the class option schema")
    eq("live: srd52 serves the lists of today's SRD", sorted(p.name for p in (api / "srd52/en").iterdir() if (p / "all.json").is_file()
                                                             and read(p / "all.json") and "selection" in read(p / "all.json")[0]),
       ["blessed-strikes", "brutal-strike", "class-options", "cunning-strike", "defensive-tactics", "divine-order",
        "eldritch-invocations", "elemental-fury", "fighting-style", "hunter-s-prey", "metamagic", "open-hand-technique",
        "primal-order"])

    site = build(tmp, "--no-validate", "--site-data")
    eq("site data: no list resources", sorted(p.name for p in (site / "srd52/en").iterdir() if p.name == "metamagic"), [])

if failures:
    print(f"❌ option lists: {len(failures)} failure(s)")
    for f in failures:
        print(f"  {f}")
    sys.exit(1)
print("✅ option lists: unit cases, live srd52 en/ru round trip, site data")
