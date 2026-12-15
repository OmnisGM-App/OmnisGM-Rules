#!/usr/bin/env python3
"""Mapper files (Table#2568): the record hash against Table's vectors, the file schema, the tree reader and the
`mapped` key of the generated API.

fixtures/mapped/record-hash.json: whole served records and the hash Table's `hashRecord` (scripts/compendium/map.mts) gives them.

Run: python3 .github/scripts/test_mapped.py
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import jsonschema

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parents[1]
sys.path.insert(0, str(SCRIPTS))
import check_mapped  # noqa: E402
import config  # noqa: E402
import mapped  # noqa: E402
import mechanics  # noqa: E402
from schemas import INLINE_MAPPED_SCHEMA, MAPPED_SCHEMA, RESOURCE_SCHEMAS, with_mapped  # noqa: E402

failures = []


def eq(name, got, want):
    if got != want:
        failures.append(f"{name}: got {got!r}, want {want!r}")


def errors(schema, data):
    return [e.message for e in jsonschema.Draft202012Validator(schema).iter_errors(data)]


H1, H2 = "0123456789abcdef", "fedcba9876543210"


def part(category="weapon", **extra):
    return {"category": category, "subcategory": "Martial Melee", "data": {"damage": "1d8", "weight": 1.5}, **extra}


def mapper_file(**extra):
    return {"format": 1, "basedOn": {"en": H1, "ru": H2}, "deps": {}, "mapper": {"version": 1},
            "en": part(mechanics=True), "ru": part("оружие", mechanics=True), **extra}


def served_key(file, lang):
    return {"basedOn": file["basedOn"], "deps": file["deps"], "mapper": file["mapper"], **file[lang]}


# --- hash ---
vectors = json.loads((SCRIPTS / "fixtures" / "mapped" / "record-hash.json").read_text(encoding="utf-8"))
eq("record hash vectors: count", len(vectors), 32)
for v in vectors:
    eq(f"record hash vector «{v['why']}»", mechanics.hash_record(v["record"]), v["hash"])
kinds = {v["why"].split(",")[0].split(" ")[2] for v in vectors if v["why"].startswith("srd5")}
eq("record hash vectors: every resource with mapper files and every joined one",
   ({r for rs in mapped.mapped_groups().values() for r in rs if r != "ammunition"} | {"species-lineages", "choice-lists"}) - kinds, set())
for value, js in ((25.0, "25"), (0.01, "0.01"), (1e21, "1e+21"), (1e20, "100000000000000000000"), (1.5e-7, "1.5e-7"),
                  (1e-6, "0.000001"), (-0.0, "0"), (-2.5, "-2.5"), (123e-20, "1.23e-18"), (2**53 - 1, "9007199254740991")):
    eq(f"JS number spelling of {value!r}", mechanics._stable_json(value, "x"), js)
eq("keys in UTF-16 code-unit order: an astral key before U+FFFF",
   mechanics._stable_json({"￿": 1, "😀": 2, "a": 3}, "x"), '{"a":3,"😀":2,"￿":1}')
for bad, why in ((2**53, "an integer beyond 2^53 - 1"), (float("nan"), "NaN")):
    try:
        mechanics.hash_record({"n": bad})
        failures.append(f"hash_record refuses {why}: no error")
    except ValueError:
        pass
eq("served_hash: the served keys do not count",
   mapped.served_hash({"slug": "a", "name": "A", "mechanics": {"x": 1}, "mapped": {"y": 2}}),
   mechanics.hash_record({"slug": "a", "name": "A"}))
eq("served_hash: another key counts",
   mapped.served_hash({"slug": "a", "name": "A", "image": "x"}) != mechanics.hash_record({"slug": "a", "name": "A"}), True)

# --- schema ---
ok = {**mapper_file(), "slug": "x"}
eq("schema: a file passes", errors(MAPPED_SCHEMA, ok), [])
eq("schema: RU absent as null, deps, null subcategory, a text reference in a list",
   errors(MAPPED_SCHEMA, {**ok, "basedOn": {"en": H1, "ru": None}, "deps": {"species-lineages/elf-drow": {"en": H1, "ru": None}},
                          "en": {"category": "species", "subcategory": None,
                                 "data": {"traits": [{"name": "Fey", "description": {"$text": "/traits/0/description_md"}}]}}}), [])
eq("schema: an unknown top-level key", bool(errors(MAPPED_SCHEMA, {**ok, "description": "x"})), True)
eq("schema: an unknown key in a language part", bool(errors(MAPPED_SCHEMA, {**ok, "en": {**part(), "description": "x"}})), True)
eq("schema: a language part without data", bool(errors(MAPPED_SCHEMA, {**ok, "ru": {"category": "weapon", "subcategory": None}})), True)
eq("schema: mechanics false", bool(errors(MAPPED_SCHEMA, {**ok, "en": part(mechanics=False)})), True)
eq("schema: no ru part", bool(errors(MAPPED_SCHEMA, {k: v for k, v in ok.items() if k != "ru"})), True)
eq("schema: basedOn.ru missing", bool(errors(MAPPED_SCHEMA, {**ok, "basedOn": {"en": H1}})), True)
eq("schema: a short hash", bool(errors(MAPPED_SCHEMA, {**ok, "basedOn": {"en": H1[:15], "ru": None}})), True)
eq("schema: a hash with a trailing newline", bool(errors(MAPPED_SCHEMA, {**ok, "basedOn": {"en": H1 + "\n", "ru": None}})), True)
eq("schema: a dep key with a trailing newline",
   bool(errors(MAPPED_SCHEMA, {**ok, "deps": {"equipment/pack\n": {"en": H1, "ru": None}}})), True)
for bad, why in (({"$text": 3}, "a bad $text"), ({"$text": "/a", "other": 1}, "$text with a second key")):
    eq(f"schema: data itself as {why}", bool(errors(MAPPED_SCHEMA, {**ok, "en": {**part(), "data": bad}})), True)
eq("schema: a dep key without a slug", bool(errors(MAPPED_SCHEMA, {**ok, "deps": {"equipment": {"en": H1, "ru": None}}})), True)
eq("schema: mapper version 0", bool(errors(MAPPED_SCHEMA, {**ok, "mapper": {"version": 0}})), True)
eq("schema: format 2", bool(errors(MAPPED_SCHEMA, {**ok, "format": 2})), True)
for bad, why in (({"$text": "traits/0"}, "without a leading slash"), ({"$text": ""}, "empty"), ({"$text": 3}, "not a string"),
                 ({"$text": "/a", "or": "b"}, "with a second key"), ({"$text": "/a~2b"}, "with a bad escape")):
    eq(f"schema: a $text {why}", bool(errors(MAPPED_SCHEMA, {**ok, "en": {**part(), "data": {"x": [{"y": bad}]}}})), True)
served = mapped.inline(mapper_file(deps={"equipment/arrows": {"en": H1, "ru": H2}}), "ru")
eq("inline: envelope and the RU part", served,
   {"basedOn": {"en": H1, "ru": H2}, "deps": {"equipment/arrows": {"en": H1, "ru": H2}}, "mapper": {"version": 1}, **part("оружие", mechanics=True)})
eq("inline schema: the served key passes", errors(INLINE_MAPPED_SCHEMA, served), [])
eq("inline schema: a served key with format fails", bool(errors(INLINE_MAPPED_SCHEMA, {**served, "format": 1})), True)


def mapped_errors(value):
    validator = jsonschema.Draft202012Validator(with_mapped(RESOURCE_SCHEMAS["weapons"]))
    return [list(e.absolute_path) for e in validator.iter_errors({"mapped": value}) if list(e.absolute_path)[:1] == ["mapped"]]


eq("record schema: the served key passes", mapped_errors(served), [])
eq("record schema: a bad $text in the served key fails", mapped_errors({**served, "data": {"a": {"$text": "a"}}}), [["mapped", "data", "a"]])
eq("file_errors: a file without mapper and with a list as ru",
   mapped.file_errors({k: v for k, v in {**mapper_file(), "ru": []}.items() if k != "mapper"}), ["no mapper", "ru: not an object"])

# --- groups and the record each file lands on ---
groups = mapped.mapped_groups()
eq("groups: srd51 is what Table imports from it", sorted(groups["srd51"]),
   ["ammunition", "armor", "conditions", "equipment", "magic-items", "spells", "weapon-properties", "weapons"])
eq("groups: srd52 is the 21 resources of the plan, classes and their options included (Table#2607)", groups["srd52"],
   {**{r: r for r in ("actions", "areas-of-effect", "armor", "backgrounds", "class-options", "classes", "conditions", "equipment",
                      "feats", "magic-items", "masteries", "mounts", "rules-terms", "services", "species", "spells",
                      "subclasses", "vehicles", "weapon-properties", "weapons")}, "ammunition": "equipment"})
eq("groups: ammunition lands on equipment", (groups["srd52"]["ammunition"], groups["srd51"]["ammunition"]), ("equipment", "equipment"))
eq("file_resource: an ammunition bundle", mapped.file_resource(groups["srd52"], "equipment", {"group": "ammunition"}), "ammunition")
eq("file_resource: other equipment", mapped.file_resource(groups["srd52"], "equipment", {"group": "arcane-focus"}), "equipment")
eq("file_resource: a weapon whose group names a derived resource", mapped.file_resource(groups["srd52"], "weapons", {"group": "ammunition"}), "weapons")
eq("file_resource: a resource without mapper files", mapped.file_resource(groups["srd52"], "monsters", {}), None)


def tree(base: Path, files: dict[str, object]) -> Path:
    for rel, data in files.items():
        path = base / "dnd" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return base


FILES = {
    "srd-5.2/weapons/longsword.json": mapper_file(),
    "srd-5.2/spells/identify.json": mapper_file(en=part("spell"), ru=part("заклинание")),
    "srd-5.2/ammunition/arrows.json": mapper_file(en=part("item", mechanics=True), ru=part("предмет", mechanics=True),
                                                 deps={"equipment/backpack": {"en": H1, "ru": None}}),
    "srd-5.2/equipment/arrows.json": mapper_file(en=part("wrong-resource"), ru=part("wrong-resource")),
    "srd-5.2/equipment/backpack.json": mapper_file(en=part("item"), ru=part("предмет")),
}

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    eq("load_tree: an absent tree gives every resource empty", mapped.load_tree(tmp / "none", "dnd", config.SOURCES),
       {(v, r): [] for v, rs in groups.items() for r in rs})
    loaded = mapped.load_tree(tree(tmp / "ok", FILES), "dnd", config.SOURCES)
    eq("load_tree: slug from the file name", [i["slug"] for i in loaded[("srd52", "equipment")]], ["arrows", "backpack"])
    for name, files, want in (
        ("srd51 resource without mapper files", {"srd-5.1/species/a.json": mapper_file()}, "srd51 has no mapper for «species»"),
        ("resource without mapper files", {"srd-5.2/monsters/a.json": mapper_file()}, "has no mapper for «monsters»"),
        ("file with slug", {"srd-5.2/weapons/a.json": {**mapper_file(), "slug": "a"}}, "a mapper file is an object without «slug»"),
        ("NaN in data", {"srd-5.2/weapons/a.json": json.dumps(mapper_file()).replace('"weight": 1.5', '"weight": NaN', 1)},
         "NaN is not a JSON value"),
        ("Infinity in data", {"srd-5.2/weapons/a.json": json.dumps(mapper_file()).replace('"weight": 1.5', '"weight": -Infinity', 1)},
         "-Infinity is not a JSON value"),
    ):
        try:
            mapped.load_tree(tree(tmp / name.replace(" ", "-"), files), "dnd", config.SOURCES)
            failures.append(f"load_tree refuses {name}: no error")
        except ValueError as exc:
            if want not in str(exc):
                failures.append(f"load_tree refuses {name}: «{exc}» lacks «{want}»")

    runs = {
        "base": ["--mapped-root", str(tmp / "none")],
        "tree": ["--mapped-root", str(tmp / "ok")],
        "site": ["--mapped-root", str(tmp / "ok"), "--site-data"],
        "schema": ["--mapped-root", str(tree(tmp / "gen-schema", {"srd-5.2/weapons/club.json": {**mapper_file(), "description": "x"}}))],
        "text": ["--mapped-root", str(tree(tmp / "gen-text", {"srd-5.2/weapons/club.json": mapper_file(en={**part(), "data": {"a": {"$text": "a"}}})}))],
        "noval": ["--no-validate", "--mapped-root", str(tree(tmp / "gen-noval", {"srd-5.2/weapons/club.json": {k: v for k, v in mapper_file().items() if k != "mapper"}}))],
        "layout": ["--mapped-root", str(tree(tmp / "gen-layout", {"srd-5.2/monsters/a.json": mapper_file()}))],
        "option": ["--mapped-root", str(tree(tmp / "gen-option", {"srd-5.2/class-options/careful-spell.json": mapper_file(),
                                                                 "srd-5.2/classes/druid.json": mapper_file(),
                                                                 "srd-5.2/subclasses/draconic-sorcery.json": mapper_file()}))],
    }
    procs = {key: subprocess.Popen([sys.executable, str(SCRIPTS / "generate_api.py"), "--src-root", str(ROOT / "src/dnd"),
                                    "--output-dir", str(tmp / f"out-{key}"), *flags],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
             for key, flags in runs.items()}
    errs = {key: p.communicate()[1] for key, p in procs.items()}
    done = {key: p.returncode for key, p in procs.items()}

    eq("generator: the base run passes", done["base"], 0)
    eq("generator: the tree run passes", (done["tree"], errs["tree"][-300:] if done["tree"] else ""), (0, ""))
    if done["base"] == 0 and done["tree"] == 0:
        base, out = tmp / "out-base", tmp / "out-tree"

        def records(root, ver, lang, resource):
            return {r["slug"]: r for r in json.loads((root / "dnd" / ver / lang / resource / "all.json").read_text(encoding="utf-8"))}

        for lang in ("en", "ru"):
            eq(f"inline: a weapon carries its file's {lang} part",
               records(out, "srd52", lang, "weapons")["longsword"].get("mapped"), served_key(FILES["srd-5.2/weapons/longsword.json"], lang))
            eq(f"inline: a spell with a float cost carries its file's {lang} part",
               records(out, "srd52", lang, "spells")["identify"].get("mapped"), served_key(FILES["srd-5.2/spells/identify.json"], lang))
            eq(f"inline: the ammunition file lands on its equipment record, {lang}",
               records(out, "srd52", lang, "equipment")["arrows"].get("mapped"), served_key(FILES["srd-5.2/ammunition/arrows.json"], lang))
            eq(f"inline: an equipment file lands on its record, {lang}",
               records(out, "srd52", lang, "equipment")["backpack"].get("mapped"), served_key(FILES["srd-5.2/equipment/backpack.json"], lang))
        eq("inline: a record without a file has no mapped key", "mapped" in records(out, "srd52", "en", "weapons")["dagger"], False)
        eq("inline: srd51 records of a version without files have none",
           [s for s, r in records(out, "srd51", "en", "weapons").items() if "mapped" in r], [])
        for resource in ("weapons", "spells", "equipment"):
            stripped = {s: {k: v for k, v in r.items() if k != "mapped"} for s, r in records(out, "srd52", "en", resource).items()}
            eq(f"inline: {resource} records change by the mapped key alone", stripped, records(base, "srd52", "en", resource))
        changed = sorted(str(p.relative_to(base)) for p in base.rglob("*") if p.is_file() and p.read_bytes() != (out / p.relative_to(base)).read_bytes())
        eq("generator: a resource without files is unchanged byte for byte; only the carriers' records and schema pages change",
           changed, sorted(f"dnd/srd52/{lang}/{r}/{f}" for lang in ("en", "ru") for r in ("equipment", "spells", "weapons")
                           for f in ("all.json", "index.html")))
        eq("generator: the carriers' schema page allows mapped",
           "&quot;mapped&quot;" in (out / "dnd/srd52/en/weapons/index.html").read_text(encoding="utf-8"), True)
        eq("generator: the schema page of a resource without files does not",
           "&quot;mapped&quot;" in (out / "dnd/srd52/en/armor/index.html").read_text(encoding="utf-8"), False)

        fresh = {}
        for rel, item in FILES.items():
            resource, slug = rel.split("/")[1], rel.split("/")[2][:-5]
            api_resource = groups["srd52"][resource]
            en, ru = records(base, "srd52", "en", api_resource)[slug], records(base, "srd52", "ru", api_resource)[slug]
            deps = {key: {"en": mapped.served_hash(records(base, "srd52", "en", key.split("/")[0])[key.split("/")[1]]),
                          "ru": mapped.served_hash(records(base, "srd52", "ru", key.split("/")[0])[key.split("/")[1]])}
                    for key in item["deps"]}
            fresh[rel] = {**item, "basedOn": {"en": mapped.served_hash(en), "ru": mapped.served_hash(ru)}, "deps": deps}
        summary, findings, missing = check_mapped.check(tree(tmp / "fresh", fresh), check_mapped.Api(out))
        eq("check over the served API: hashes from the records as written, floats and the served keys included",
           (findings, missing), (["srd52/equipment/arrows: a file without a record"], []))
    eq("generator --site-data: passes", done["site"], 0)
    eq("generator --site-data: no record carries mapped",
       [p.name for p in (tmp / "out-site").rglob("*.json") if '"mapped"' in p.read_text(encoding="utf-8")], [])
    eq("generator: an unknown key fails the run", done["schema"], 1)
    eq("generator: the schema error names the file", "'club'" in errs["schema"], True)
    eq("generator: a bad $text fails the run", (done["text"], "'club'" in errs["text"]), (1, True))
    eq("generator --no-validate: a file without mapper fails the run", (done["noval"], "no mapper" in errs["noval"]), (1, True))
    eq("generator: a bad layout fails the run", (done["layout"], "has no mapper for «monsters»" in errs["layout"]), (1, True))
    eq("generator: class, subclass and class option files pass validation",
       (done["option"], errs["option"][-300:] if done["option"] else ""), (0, ""))
    if done["option"] == 0:
        opt = tmp / "out-option"
        for lang in ("en", "ru"):
            for resource, slug in (("class-options", "careful-spell"), ("classes", "druid"), ("subclasses", "draconic-sorcery")):
                served = {r["slug"]: r for r in json.loads((opt / "dnd" / "srd52" / lang / resource / "all.json").read_text(encoding="utf-8"))}
                eq(f"inline: {slug} in {resource} carries its file's {lang} part",
                   served[slug].get("mapped"), served_key(mapper_file(), lang))
        keys = {lang: sorted({o["feature"]["key"] for o in json.loads((opt / "dnd/srd52" / lang / "class-options/all.json").read_text(encoding="utf-8"))})
                for lang in ("en", "ru")}
        eq("generator: the served class options name feature keys in both languages", all(keys.values()), True)
        eq("generator: class options are served once, in class-options, with no resource per feature key (Table#2568)",
           [f"{lang}/{k}" for lang, ks in keys.items() for k in ks if (opt / "dnd/srd52" / lang / k).exists()], [])

if failures:
    print(f"❌ mapped ({len(failures)}):")
    for f in failures:
        print(f"  — {f}")
    sys.exit(1)
print("✅ mapped: record hash vectors, file schema, tree reader, inline key")
