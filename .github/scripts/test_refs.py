#!/usr/bin/env python3
"""`{resource, slug}` references (refs.py, Table#2568 S6): each resolves to a served record and repeats its old field."""
import json
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parents[1]
sys.path.insert(0, str(SCRIPTS))
import jsonschema  # noqa: E402
from refs import attach_refs  # noqa: E402
from schemas import BACKGROUND_SCHEMA, CLASS_OPTION_SCHEMA, CLASS_SCHEMA, SUBCLASS_SCHEMA  # noqa: E402

failures = []
REF_KEY = re.compile(r"(^ref|_refs?)\Z")


def eq(name, got, want):
    if got != want:
        failures.append(f"{name}: got {got!r}, want {want!r}")


def option(slug, key, subclass=None, needs=()):
    return {"slug": slug, "class": "warlock", "subclass": subclass, "feature": {"key": key},
            "prerequisites": {"options": list(needs)} if needs else None}


def tools(slug):
    return {"text": "t", "slug": slug}


def unit_data():
    return {
        ("srd52", "en", "classes"): [{"slug": "rogue", "proficiencies": {"tools": tools("thieves-tools")},
                                      "multiclass": {"tools": None},
                                      "always_prepared": [{"spells": ["hunter-s-mark", "fly"]}],
                                      "features": [{"languages": ["thieves-cant"]}, {"languages": []}]}],
        ("srd52", "en", "subclasses"): [{"slug": "thief", "class": "rogue", "always_prepared": [],
                                         "features": [{"languages": []}]}],
        ("srd52", "en", "backgrounds"): [{"slug": "soldier", "feat": {"slug": "savage-attacker"},
                                          "tool": {"slug": None}}],
        ("srd51", "en", "backgrounds"): [{"slug": "acolyte", "skills": {"slugs": ["insight"]}}],
        ("srd52", "en", "class-options"): [option("pact-of-the-blade", "eldritch-invocations"),
                                           option("thirsting-blade", "eldritch-invocations", needs=["pact-of-the-blade"]),
                                           option("trip", "cunning-strike", "thief")],
    }


data = unit_data()
eq("unit: no errors", attach_refs(data), [])
cls = data[("srd52", "en", "classes")][0]
eq("unit: class tool", cls["proficiencies"]["tools"]["ref"], {"resource": "equipment", "slug": "thieves-tools"})
eq("unit: class without multiclass tools stays null", cls["multiclass"]["tools"], None)
eq("unit: class spells in order", cls["always_prepared"][0]["spell_refs"],
   [{"resource": "spells", "slug": "hunter-s-mark"}, {"resource": "spells", "slug": "fly"}])
eq("unit: feature languages", [f["language_refs"] for f in cls["features"]],
   [[{"resource": "languages", "slug": "thieves-cant"}], []])
eq("unit: subclass class", data[("srd52", "en", "subclasses")][0]["class_ref"], {"resource": "classes", "slug": "rogue"})
eq("unit: subclass features", data[("srd52", "en", "subclasses")][0]["features"][0].get("language_refs"), [])
bg = data[("srd52", "en", "backgrounds")][0]
eq("unit: background feat and a tool without slug",
   (bg["feat"].get("ref"), bg["tool"].get("ref", "absent")), ({"resource": "feats", "slug": "savage-attacker"}, None))
eq("unit: srd51 background untouched", data[("srd51", "en", "backgrounds")][0], unit_data()[("srd51", "en", "backgrounds")][0])
blade, thirst, trip = data[("srd52", "en", "class-options")]
eq("unit: option class and no subclass", (blade["class_ref"], blade["subclass_ref"]),
   ({"resource": "classes", "slug": "warlock"}, None))
eq("unit: option subclass", trip["subclass_ref"], {"resource": "subclasses", "slug": "thief"})
eq("unit: prerequisite option in the list of its feature key", thirst["prerequisites"]["option_refs"],
   [{"resource": "eldritch-invocations", "slug": "pact-of-the-blade"}])
eq("unit: option without prerequisites", blade["prerequisites"], None)

orphan = unit_data()
orphan[("srd52", "ru", "class-options")] = [option("thirsting-blade", "eldritch-invocations", needs=["gone"])]
eq("unit: a prerequisite that is not an option is an error", attach_refs(orphan),
   ["srd52/ru/class-options/thirsting-blade: prerequisite option «gone» is not an option"])

for name, schema, record in (
        ("subclass class_ref", SUBCLASS_SCHEMA["properties"]["class_ref"], {"resource": "subclasses", "slug": "rogue"}),
        ("option subclass_ref", CLASS_OPTION_SCHEMA["properties"]["subclass_ref"], {"resource": "subclasses", "slug": ""}),
        ("background feat ref", BACKGROUND_SCHEMA["oneOf"][0]["properties"]["feat"]["properties"]["ref"],
         {"resource": "feats", "slug": "alert", "name": "Alert"}),
        ("class spell_refs", CLASS_SCHEMA["properties"]["always_prepared"]["items"]["properties"]["spell_refs"],
         [{"resource": "spell", "slug": "fly"}])):
    if jsonschema.Draft7Validator(schema).is_valid(record):
        failures.append(f"schema: {name} accepts {record!r}")


def build():
    out = Path(tempfile.mkdtemp())
    run = subprocess.run([sys.executable, str(SCRIPTS / "generate_api.py"), "--src-root", str(ROOT / "src/dnd"),
                          "--output-dir", str(out)], capture_output=True, text=True)
    if run.returncode:
        print(f"❌ refs: generate_api failed\n{run.stderr[-2000:]}")
        sys.exit(1)
    return out / "dnd"


def refs_of(value, path=""):
    if isinstance(value, dict):
        for key, item in value.items():
            if REF_KEY.search(key):
                for ref in (item if isinstance(item, list) else [item]):
                    if ref is not None:
                        yield f"{path}.{key}", ref
            else:
                yield from refs_of(item, f"{path}.{key}")
    elif isinstance(value, list):
        for i, item in enumerate(value):
            yield from refs_of(item, f"{path}[{i}]")


def pair(where, old, refs, resource):
    eq(f"{where}: references repeat the old field", [r["slug"] if isinstance(r, dict) else r for r in refs],
       [slug or None for slug in old])
    eq(f"{where}: references name {resource}", {r["resource"] for r in refs if isinstance(r, dict)},
       {resource} if any(old) else set())


api = build()
kinds = Counter()
for lang_dir in sorted(api.glob("*/*")):
    if not lang_dir.is_dir() or lang_dir.name not in ("en", "ru"):
        continue
    where = f"live {lang_dir.parent.name}/{lang_dir.name}"
    served = {d.name: {r["slug"] for r in json.loads((d / "all.json").read_text(encoding="utf-8"))}
              for d in lang_dir.iterdir() if (d / "all.json").is_file()}
    records = {name: json.loads((lang_dir / name / "all.json").read_text(encoding="utf-8")) for name in served}
    for name, items in records.items():
        for record in items:
            for path, ref in refs_of(record):
                kinds[name] += 1
                if ref["slug"] not in served.get(ref["resource"], ()):
                    failures.append(f"{where}/{name}/{record['slug']}{path}: {ref} is not a served record")
    for c in records.get("classes", []):
        for key in ("proficiencies", "multiclass"):
            if c[key]["tools"]:
                pair(f"{where}/classes/{c['slug']}.{key}.tools", [c[key]["tools"]["slug"]],
                     [c[key]["tools"].get("ref", "absent")], "equipment")
    for record in records.get("classes", []) + records.get("subclasses", []):
        for row in record["always_prepared"]:
            pair(f"{where}/{record['slug']}.always_prepared", row["spells"], row.get("spell_refs", []), "spells")
        for f in record["features"]:
            pair(f"{where}/{record['slug']}/{f['name']}.languages", f["languages"], f.get("language_refs", []), "languages")
    for s in records.get("subclasses", []):
        pair(f"{where}/subclasses/{s['slug']}.class", [s["class"]], [s.get("class_ref")], "classes")
    for b in [b for b in records.get("backgrounds", []) if "feat" in b]:
        pair(f"{where}/backgrounds/{b['slug']}.feat", [b["feat"]["slug"]], [b["feat"].get("ref")], "feats")
        pair(f"{where}/backgrounds/{b['slug']}.tool", [b["tool"]["slug"]], [b["tool"].get("ref", "absent")], "equipment")
    lists = {o["feature"]["key"] for o in records.get("class-options", [])}
    for name in ["class-options", *sorted(lists)]:
        for o in records.get(name, []):
            at = f"{where}/{name}/{o['slug']}"
            pair(f"{at}.class", [o["class"]], [o.get("class_ref")], "classes")
            pair(f"{at}.subclass", [o["subclass"]], [o.get("subclass_ref", "absent")], "subclasses")
            if o["prerequisites"]:
                refs = o["prerequisites"].get("option_refs", [])
                eq(f"{at}.prerequisites: references repeat the old field", [r["slug"] for r in refs],
                   o["prerequisites"]["options"])
                eq(f"{at}.prerequisites: each names the list that holds the option",
                   [r["slug"] in served.get(r["resource"], ()) and r["resource"] in lists for r in refs], [True] * len(refs))

for name in ("classes", "subclasses", "backgrounds", "class-options", "eldritch-invocations"):
    if not kinds[name]:
        failures.append(f"live: no reference in {name}")

if failures:
    print(f"❌ refs: {len(failures)} failure(s)")
    for f in failures[:60]:
        print(f"  {f}")
    sys.exit(1)
print("✅ refs: unit cases, schema, live references resolve and repeat their old fields (srd51, srd52, en, ru)")
