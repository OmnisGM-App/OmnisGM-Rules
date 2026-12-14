#!/usr/bin/env python3
"""Starting-equipment kits (kits.py) against the Table parser: fixtures/srd-5.2-kits.json is its output on our API.
Regenerate: generate_api.py --src-root src/dnd --output-dir <api>, then in a Table checkout run a script that calls
compendiumRecords('classes'|'backgrounds', lang, <all.json reader>, 'srd52') from <table>/scripts/compendium/map.mts.
"""
import json
import re
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import jsonschema  # noqa: E402
from kits import KitError, attach_kits, parse_kits, records_kits  # noqa: E402
from schemas import BACKGROUND_SCHEMA, CLASS_SCHEMA  # noqa: E402

FIXTURE = json.loads((SCRIPTS / "fixtures/srd-5.2-kits.json").read_text(encoding="utf-8"))
failures = []


def eq(name, got, want):
    if got != want:
        failures.append(f"{name}: got {got!r}, want {want!r}")


def raises(name, pattern, fn):
    try:
        fn()
    except KitError as err:
        if not re.search(pattern, str(err)):
            failures.append(f"{name}: message «{err}» does not match «{pattern}»")
        return
    failures.append(f"{name}: no KitError")


def catalog(lang):
    return {r: FIXTURE[lang]["records"][r] for r in ("weapons", "armor", "equipment")}


EN = catalog("en")
KIT_SCHEMA = CLASS_SCHEMA["properties"]["kits"]

for lang in ("en", "ru"):
    for resource, count in (("classes", 12), ("backgrounds", 4)):
        records = FIXTURE[lang]["records"][resource]
        eq(f"{lang} {resource}: records", len(records), count)
        try:
            got = records_kits(resource, records, FIXTURE["en"]["records"][resource], EN, catalog(lang))
        except KitError as err:
            failures.append(f"{lang} {resource}: the port refuses a line the Table parser reads: {err}")
            continue
        for slug, kits in got.items():
            eq(f"{lang} {resource}/{slug}: kits as Table parses them", kits, FIXTURE[lang]["kits"][f"{resource}/{slug}"])
            if not jsonschema.Draft7Validator(KIT_SCHEMA).is_valid(kits):
                failures.append(f"{lang} {resource}/{slug}: kits fail the schema")


def line(text):
    return parse_kits("test", text, text, EN, EN)


raises("unknown entry form", r"^test \(A\): entry «Grimoire» is neither a record, a group nor a known named entry$",
       lambda: line("Choose A or B: (A) Spellbook, Grimoire, and 1 GP; or (B) 2 GP"))
raises("not a choose line", r"^test: «Greataxe and 15 GP» is not a «Choose A or B: …» line$",
       lambda: line("Greataxe and 15 GP"))
raises("ammunition not in whole bundles", r"30 of arrows is not whole bundles of 20",
       lambda: line("Choose A or B: (A) 30 Arrows, and 1 GP; or (B) 2 GP"))
raises("background without an Equipment paragraph", r"^backgrounds/x: no «Equipment:» paragraph$",
       lambda: records_kits("backgrounds", [{"slug": "x", "description_md": "**Feat:** Alert"}],
                            [{"slug": "x", "description_md": "**Feat:** Alert"}], EN, EN))
raises("record missing in en", r"^classes/x: missing in en$",
       lambda: records_kits("classes", [{"slug": "x", "starting_equipment": ""}], [], EN, EN))

SITE_ONLY_SYMBOL = {"slug": "holy-symbol", "name": "Holy Symbol", "group": None, "_site_only": True}
cleric = next(r for r in FIXTURE["en"]["records"]["classes"] if r["slug"] == "cleric")
background = next(r for r in FIXTURE["en"]["records"]["backgrounds"] if r["slug"] == "acolyte")
all_data = {
    ("srd52", "en", "classes"): [dict(cleric)],
    ("srd52", "en", "backgrounds"): [dict(background)],
    ("srd52", "en", "weapons"): EN["weapons"],
    ("srd52", "en", "armor"): EN["armor"],
    ("srd52", "en", "equipment"): EN["equipment"] + [SITE_ONLY_SYMBOL],
    ("srd51", "en", "classes"): [{"slug": "cleric", "starting_equipment": "You start with a mace"}],
}
eq("attach_kits: no errors", attach_kits(all_data), [])
eq("attach_kits: a site-only record does not shadow the group choice",
   all_data[("srd52", "en", "classes")][0]["kits"], FIXTURE["en"]["kits"]["classes/cleric"])
eq("attach_kits: srd51 left alone", "kits" in all_data[("srd51", "en", "classes")][0], False)
all_data[("srd52", "en", "classes")][0]["starting_equipment"] = "Mace and 5 GP"
eq("attach_kits: an error names version and language",
   attach_kits(all_data), ["srd52/en: classes/cleric: «Mace and 5 GP» is not a «Choose A or B: …» line"])

background_schema = jsonschema.Draft7Validator(BACKGROUND_SCHEMA)
bg = {"slug": "x", "name": "X", "name_en": "X", "description_md": "d", "equipment_md": "e", "choices": [],
      "ability_scores": {"text": "t", "abilities": ["str", "dex", "con"]}, "feat": {"text": "t", "slug": "s", "variant": None},
      "skills": {"text": "t", "slugs": ["a", "b"]}, "tool": {"text": "t", "slug": None, "choose_from": None},
      "kits": FIXTURE["en"]["kits"]["backgrounds/acolyte"]}
eq("schema: a 5.2 background with kits / without kits",
   [background_schema.is_valid(bg), background_schema.is_valid({k: v for k, v in bg.items() if k != "kits"})], [True, False])

if failures:
    print(f"❌ kits ({len(failures)}):")
    for f in failures:
        print(f"  — {f}")
    sys.exit(1)
print("✅ kits: 16 records × 2 languages match the Table parser, refusals, attach_kits, schema")
