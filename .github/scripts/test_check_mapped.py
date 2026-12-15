#!/usr/bin/env python3
"""check_mapped.py on a throwaway API dir and mapper tree with invented records.

Run: python3 .github/scripts/test_check_mapped.py
"""
import io
import json
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import check_mapped  # noqa: E402
import mapped  # noqa: E402

failures = []


def eq(name, got, want):
    if got != want:
        failures.append(f"{name}: got {got!r}, want {want!r}")


SWORD = {"slug": "sword", "name": "Sword", "cost": 15.0}
AXE = {"slug": "axe", "name": "Axe"}
SWORD_RU = {"slug": "sword", "name": "Меч", "cost": 15.0}
AXE_RU = {"slug": "axe", "name": "Топор"}
ARROWS = {"slug": "arrows", "name": "Arrows", "group": "ammunition"}
PACK = {"slug": "pack", "name": "Pack"}
PACK_RU = {"slug": "pack", "name": "Рюкзак"}
API = {
    ("srd52", "en", "weapons"): [SWORD, AXE],
    ("srd52", "ru", "weapons"): [SWORD_RU, AXE_RU],
    ("srd52", "en", "equipment"): [ARROWS, PACK],
    ("srd52", "ru", "equipment"): [PACK_RU],
}


def api_dir(tmp: Path, records=API, skip=()) -> Path:
    root = tmp / "api"
    for ver, resources in mapped.mapped_groups().items():
        for api_resource in set(resources.values()):
            for lang in ("en", "ru"):
                if (ver, lang, api_resource) in skip:
                    continue
                path = root / "dnd" / ver / lang / api_resource / "all.json"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(records.get((ver, lang, api_resource), []), ensure_ascii=False), encoding="utf-8")
    return root


def pair(en, ru):
    return {"en": mapped.served_hash(en), "ru": mapped.served_hash(ru) if ru else None}


def file_of(en, ru, deps=None):
    part = {"category": "weapon", "subcategory": None, "data": {}}
    return {"format": 1, "basedOn": pair(en, ru), "deps": deps or {}, "mapper": {"version": 1}, "en": part, "ru": part}


def tree(tmp: Path, files: dict) -> Path:
    root = tmp / "mapped"
    for rel, data in files.items():
        path = root / "dnd" / "srd-5.2" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return root


def run(files, records=API, skip=()):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        out = io.StringIO()
        with redirect_stdout(out):
            code = check_mapped.main(["--api", str(api_dir(tmp, records, skip)), "--root", str(tree(tmp, files))])
        return code, out.getvalue().splitlines()


def findings(lines):
    return [line for line in lines if line.startswith("• ")]


SWORD_FILE = file_of(SWORD, SWORD_RU)
code, lines = run({"weapons/sword.json": SWORD_FILE, "ammunition/arrows.json": file_of(ARROWS, None, {"equipment/pack": pair(PACK, PACK_RU)}),
                   "equipment/pack.json": file_of(PACK, PACK_RU)})
eq("fresh files: no finding", findings(lines), [])
eq("fresh files: exit 0", code, 0)
eq("fresh files: the summary counts records, files and stale files per resource",
   [line for line in lines if line.startswith("srd52/") and "0 records" not in line],
   ["srd52/ammunition: 1 records, 1 files, 0 without a file, 0 orphan, 0 stale",
    "srd52/equipment: 1 records, 1 files, 0 without a file, 0 orphan, 0 stale",
    "srd52/weapons: 2 records, 1 files, 1 without a file, 0 orphan, 0 stale"])
eq("fresh files: the last line", lines[-1], "mapped (report only): 0 finding(s)")

served = {**API, ("srd52", "en", "weapons"): [{**SWORD, "mapped": {"x": 1}, "mechanics": {"y": 2}}, AXE]}
eq("a record that carries mapped and mechanics is still fresh", findings(run({"weapons/sword.json": SWORD_FILE}, served)[1]), [])

edited = {**API, ("srd52", "en", "weapons"): [{**SWORD, "cost": 16}, AXE]}
code, lines = run({"weapons/sword.json": SWORD_FILE}, edited)
eq("EN stale: reported", findings(lines),
   [f"• srd52/weapons/sword: basedOn: EN record changed ({SWORD_FILE['basedOn']['en']} → {mapped.served_hash({**SWORD, 'cost': 16})})"])
eq("EN stale: a report, exit 0", code, 0)
eq("EN stale: counted in the summary", "srd52/weapons: 2 records, 1 files, 1 without a file, 0 orphan, 1 stale" in lines, True)

ru_edit = {**API, ("srd52", "ru", "weapons"): [{**SWORD_RU, "name": "Длинный меч"}, AXE_RU]}
eq("RU stale: reported", findings(run({"weapons/sword.json": SWORD_FILE}, ru_edit)[1]),
   [f"• srd52/weapons/sword: basedOn: RU record changed ({SWORD_FILE['basedOn']['ru']} → {mapped.served_hash({**SWORD_RU, 'name': 'Длинный меч'})})"])
eq("RU appeared: reported", findings(run({"weapons/sword.json": file_of(SWORD, None)})[1]),
   [f"• srd52/weapons/sword: basedOn: RU record appeared ({mapped.served_hash(SWORD_RU)})"])
eq("RU gone: reported", findings(run({"weapons/sword.json": SWORD_FILE}, {**API, ("srd52", "ru", "weapons"): [AXE_RU]})[1]),
   ["• srd52/weapons/sword: basedOn: RU record gone"])

with_dep = file_of(SWORD, SWORD_RU, {"equipment/pack": pair(PACK, PACK_RU), "weapons/axe": pair(AXE, AXE_RU)})
dep_ru = {**API, ("srd52", "ru", "equipment"): [{**PACK_RU, "name": "Ранец"}]}
eq("dep stale by a RU-only edit: reported", findings(run({"weapons/sword.json": with_dep}, dep_ru)[1]),
   [f"• srd52/weapons/sword: deps equipment/pack: RU record changed ({mapped.served_hash(PACK_RU)} → {mapped.served_hash({**PACK_RU, 'name': 'Ранец'})})"])
dep_en = {**API, ("srd52", "en", "weapons"): [SWORD, {**AXE, "name": "Hand Axe"}]}
eq("dep stale by an EN edit: reported", findings(run({"weapons/sword.json": with_dep}, dep_en)[1]),
   [f"• srd52/weapons/sword: deps weapons/axe: EN record changed ({mapped.served_hash(AXE)} → {mapped.served_hash({**AXE, 'name': 'Hand Axe'})})"])
eq("dep without an EN record: reported",
   findings(run({"weapons/sword.json": file_of(SWORD, SWORD_RU, {"species-lineages/elf": pair(AXE, None)})})[1]),
   ["• srd52/weapons/sword: deps species-lineages/elf: no EN record"])
two_why = {**dep_ru, ("srd52", "en", "weapons"): [{**SWORD, "cost": 16}, AXE]}
eq("summary: a file with two findings counts once",
   "srd52/weapons: 2 records, 1 files, 1 without a file, 0 orphan, 1 stale" in run({"weapons/sword.json": with_dep}, two_why)[1], True)
for bad, why in (({k: v for k, v in SWORD_FILE.items() if k != "basedOn"}, "without basedOn"),
                 ({**SWORD_FILE, "deps": {"equipment/pack": "x"}}, "with a dep that is not an object")):
    try:
        code, lines = run({"weapons/sword.json": bad})
        got = (code, [line.split(":")[0] for line in lines if line.startswith("❌")])
    except Exception as err:  # noqa: BLE001 — a crash is the failure this case pins
        got = type(err).__name__
    eq(f"broken tree: a file {why} is a mapper tree error, exit 1", got, (1, ["❌ mapper tree"]))

code, lines = run({"weapons/bow.json": SWORD_FILE, "equipment/arrows.json": file_of(ARROWS, None), "ammunition/pack.json": file_of(PACK, PACK_RU)})
eq("orphans: a file without a record, an equipment file on an ammunition bundle, an ammunition file on other equipment",
   findings(lines), ["• srd52/ammunition/pack: a file without a record", "• srd52/equipment/arrows: a file without a record",
                     "• srd52/weapons/bow: a file without a record"])
eq("orphans: a report, exit 0", code, 0)
eq("ammunition: stale against its equipment record",
   findings(run({"ammunition/arrows.json": file_of(PACK, None)})[1]),
   [f"• srd52/ammunition/arrows: basedOn: EN record changed ({mapped.served_hash(PACK)} → {mapped.served_hash(ARROWS)})"])

code, lines = run({"weapons/sword.json": SWORD_FILE}, skip={("srd52", "ru", "weapons")})
eq("an API dir without a resource the tree needs: exit 1", code, 1)
eq("an API dir without a resource the tree needs: named", lines, ["❌ dnd/srd52/ru/weapons/all.json: not in the API dir (run generate_api.py into it first)"])
code, lines = run({"monsters/a.json": SWORD_FILE})
eq("a broken tree: exit 1", (code, lines[0].startswith("❌ mapper tree:")), (1, True))
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    api = api_dir(tmp)
    (api / "dnd" / "srd52" / "en" / "weapons" / "all.json").write_text("[", encoding="utf-8")
    out = io.StringIO()
    with redirect_stdout(out):
        code = check_mapped.main(["--api", str(api), "--root", str(tree(tmp, {"weapons/sword.json": SWORD_FILE}))])
    eq("a broken API file: named by its path, not as a mapper tree fault, exit 1",
       (code, out.getvalue().startswith(f"❌ {api}/dnd/srd52/en/weapons/all.json: not JSON")), (1, True))
code, lines = run({"weapons/sword.json": file_of(SWORD, SWORD_RU)}, {**API, ("srd52", "en", "weapons"): [{**SWORD, "n": 2**60}, AXE]})
eq("a record the hash cannot read: a finding, not a crash",
   (code, [line.endswith("beyond the integers a JS number holds exactly") for line in findings(lines)]), (0, [True]))

if failures:
    print(f"❌ check_mapped ({len(failures)}):")
    for f in failures:
        print(f"  — {f}")
    sys.exit(1)
print("✅ check_mapped: fresh, EN/RU stale, RU appeared and gone, deps, orphans, exit codes")
