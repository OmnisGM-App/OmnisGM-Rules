#!/usr/bin/env python3
"""Starting-equipment kits (kits.py) against the Table parser: fixtures/srd-5.2-kits.json is its output on our API.
Regenerate: generate_api.py --src-root src/dnd --output-dir <api>, then in a Table checkout run a script that calls
compendiumRecords('classes'|'backgrounds', lang, <all.json reader>, 'srd52') from <table>/scripts/compendium/map.mts.
"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parents[1]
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
RU = catalog("ru")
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

EN_LINE = "Choose A or B: (A) Spear, 2 Daggers, Book (prayers), and 15 GP; or (B) 75 GP"
RU_LINE = "Выберите А или Б: (А) Копьё, 2 кинжала, книга (молитвы) и 15 зм; или (Б) 75 зм"


def ru(t_line, en_line=EN_LINE, en=EN, t=RU):
    return parse_kits("test", en_line, t_line, en, t)


eq("a mirrored RU line parses", [len(kit["items"]) for kit in ru(RU_LINE)], [3, 0])
raises("RU: an extra option", r"^test: 3 translated options against 2$",
       lambda: ru("Выберите А, Б или В: (А) Копьё, 2 кинжала, книга (молитвы) и 15 зм; (Б) 75 зм; или (В) 1 зм"))
raises("RU: an option one entry short", r"^test \(A\): 2 translated entries against 3$",
       lambda: ru("Выберите А или Б: (А) Копьё, 2 кинжала и 15 зм; или (Б) 75 зм"))
raises("RU: other coins", r"^test \(A\): translated coins «16 зм» differ from «15 GP»$",
       lambda: ru("Выберите А или Б: (А) Копьё, 2 кинжала, книга (молитвы) и 16 зм; или (Б) 75 зм"))
raises("RU: another number in an entry", r"^test \(A\): translated entry «3 кинжала» has other numbers than «2 Daggers»$",
       lambda: ru("Выберите А или Б: (А) Копьё, 3 кинжала, книга (молитвы) и 15 зм; или (Б) 75 зм"))
raises("RU: a detail without brackets", r"^test \(A\): translated entry «книга» lost its detail in brackets$",
       lambda: ru("Выберите А или Б: (А) Копьё, 2 кинжала, книга и 15 зм; или (Б) 75 зм"))
raises("RU: a slug missing in the RU catalog", r"^test \(A\): record weapons/dagger is missing in the translated list$",
       lambda: ru(RU_LINE, t={**RU, "weapons": [w for w in RU["weapons"] if w["slug"] != "dagger"]}))
raises("RU: coins not the last entry", r"^test: coins «15 зм» are not the last entry of option А$",
       lambda: ru("Выберите А или Б: (А) Копьё, 15 зм, 2 кинжала; или (Б) 50 зм",
                  "Choose A or B: (A) Spear, 2 Daggers, 15 GP; or (B) 50 GP"))
raises("letters of the options against the header", r"^test: options «A,C» do not match the header «A or B»$",
       lambda: line("Choose A or B: (A) Spear, and 1 GP; or (C) 2 GP"))
twice = {**EN, "armor": EN["armor"] + [{"slug": "spear-guard", "name": "Spear"}]}
raises("two catalog records with one name", r"^test: «Spear» names 2 records$",
       lambda: ru(EN_LINE, EN_LINE, twice, twice))
raises("every refused record is reported", r"^classes/x: missing in en\nclasses/y: missing in en$",
       lambda: records_kits("classes", [{"slug": "x"}, {"slug": "y"}], [], EN, EN))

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

whole = {("srd52", lang, r): [dict(e) for e in FIXTURE[lang]["records"][r]]
         for lang in ("en", "ru") for r in ("classes", "backgrounds", "weapons", "armor", "equipment")}
eq("attach_kits over both languages: no errors", attach_kits(whole), [])
for (ver, lang, resource), records in whole.items():
    for record in records if resource in ("classes", "backgrounds") else []:
        eq(f"attach_kits {lang} {resource}/{record['slug']}: kits as Table parses them",
           record.get("kits"), FIXTURE[lang]["kits"][f"{resource}/{record['slug']}"])
broken = {**whole, ("srd52", "ru", "classes"): [{**c, "starting_equipment": "x"} for c in whole[("srd52", "ru", "classes")][:2]]}
eq("attach_kits: every broken record is listed", len(attach_kits(broken)), 2)

with tempfile.TemporaryDirectory() as out:
    run = subprocess.run([sys.executable, str(SCRIPTS / "generate_api.py"), "--src-root", str(ROOT / "src/dnd"),
                          "--output-dir", out, "--no-validate"], capture_output=True, text=True)
    if run.returncode:
        print(f"❌ kits: generate_api failed\n{run.stderr[-2000:]}")
        sys.exit(1)
    for lang in ("en", "ru"):
        for resource, records in FIXTURE[lang]["records"].items():
            live = json.loads((Path(out) / "dnd/srd52" / lang / resource / "all.json").read_text(encoding="utf-8"))
            eq(f"fixture {lang} {resource} is what the API builds from src/dnd (regenerate it, see the docstring)",
               [{k: e[k] for k in records[0] if k in e} for e in live], records)

kit_ok = jsonschema.Draft7Validator(KIT_SCHEMA).is_valid
spear = {"kind": "item", "resource": "weapons", "slug": "spear", "name": "Spear", "count": 1}
symbol = {"kind": "choice", "name": "Holy Symbol", "count": 1, "options": [{"resource": "equipment", "slug": "amulet", "name": "Amulet"}]}


def kit(item, coins=None):
    return [{"key": "A", "letter": "A", "items": [item], "coins": coins or {"gp": 1}}]


eq("schema: valid kit / count 0 / extra item key / tool false / unknown coin",
   [kit_ok(kit(spear)), kit_ok(kit({**spear, "count": 0})), kit_ok(kit({**spear, "note": "x"})),
    kit_ok(kit({**symbol, "tool": False})), kit_ok(kit(spear, {"zp": 1}))], [True, False, False, False, False])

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
