#!/usr/bin/env python3
"""Mechanics files (Table#2042): the rules-text hash, the envelope schema, the tree reader and the API resource.

The fixtures under fixtures/mechanics and mechanics_groups.json are the bytes of Table's tests/fixtures/mechanics-files.

Run: python3 .github/scripts/test_mechanics.py
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import jsonschema

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parents[1]
FIXTURES = SCRIPTS / "fixtures" / "mechanics"
sys.path.insert(0, str(SCRIPTS))
import config  # noqa: E402
import mechanics  # noqa: E402
from schemas import INLINE_MECHANICS_SCHEMA, MECHANICS_SCHEMA, RESOURCE_SCHEMAS  # noqa: E402

failures = []


def eq(name, got, want):
    if got != want:
        failures.append(f"{name}: got {got!r}, want {want!r}")


def read(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def schema_errors(data):
    return [e.message for e in jsonschema.Draft202012Validator(MECHANICS_SCHEMA).iter_errors(data)]


CASES = read("cases.json")
GROUPS = mechanics.codex_groups()

# --- hash ---
vectors = read("rules-text-hash.json")
eq("hash vectors: count", len(vectors), 7)
for v in vectors:
    eq(f"hash vector «{v['why']}»", mechanics.hash_rules_text(v["record"]), v["hash"])
for bad, why in (({"slug": "f", "name": "X", "range": 1.5}, "a float"), ({"slug": "k", "benefits": [{"é": 1}]}, "a non-ASCII key")):
    try:
        mechanics.hash_rules_text(bad)
        failures.append(f"hash refuses {why}: no error")
    except ValueError:
        pass
eq("hash: a key outside the pattern does not count",
   mechanics.hash_rules_text({"slug": "a", "name": "A", "level": 3}), mechanics.hash_rules_text({"slug": "b", "name": "A"}))
eq("hash: a float and a non-ASCII key outside the rules text do not count",
   mechanics.hash_rules_text({"slug": "w", "name": "A", "weight": 0.5, "é": 1}), mechanics.hash_rules_text({"slug": "w2", "name": "A"}))
eq("schema: basedOn with a trailing newline", schema_errors({**read("valid/srd52-spells-ember-burst.json"), "slug": "x", "basedOn": "0123456789abcdef\n"}) != [], True)
FW = read("valid/srd52-spells-flare-ward.json")
eq("schema: a gap with an extra key", schema_errors({**FW, "slug": "x", "gaps": [{**FW["gaps"][0], "note": "x"}]}) != [], True)
eq("schema: a gap reason that is not a string", schema_errors({**FW, "slug": "x", "gaps": [{**FW["gaps"][0], "reason": 1}]}) != [], True)
eq("schema: a gap quote that is not a string", schema_errors({**FW, "slug": "x", "gaps": [{**FW["gaps"][0], "quote": 1}]}) != [], True)
eq("schema: an empty gap kind", schema_errors({**FW, "slug": "x", "gaps": [{**FW["gaps"][0], "kind": ""}]}) != [], True)
eq("schema: gaps that are not a list", schema_errors({**FW, "slug": "x", "gaps": {}}) != [], True)
eq("file_errors: a run that is not an object", mechanics.file_errors({**read("valid/srd52-spells-ember-burst.json"), "run": "x"}, "srd52", "spells"), ["run.at: YYYY-MM-DD"])
eq("file_errors: a contract that is not an object", mechanics.file_errors({**read("valid/srd52-spells-ember-burst.json"), "contract": "x"}, "srd52", "spells"), ["contract.group «None» is not «spell»"])
eq("file_errors: the basic ISO date form", mechanics.file_errors({**read("valid/srd52-spells-ember-burst.json"), "run": {"mode": "seed", "at": "20261212"}}, "srd52", "spells"), ["run.at: YYYY-MM-DD"])
ember = read("valid/srd52-spells-ember-burst.json")
for key in ("status", "basedOn", "contract", "by", "reviewed", "sheet"):
    eq(f"file_errors: a file without {key}", f"no {key}" in mechanics.file_errors({k: v for k, v in ember.items() if k != key}, "srd52", "spells"), True)
eq("file_errors: a sheet without ru", mechanics.file_errors({**ember, "sheet": {"en": {}}}, "srd52", "spells"), ["sheet: no ru"])
served_key = mechanics.inline(ember, "en")
inline_errors = lambda data: [e.message for e in jsonschema.Draft202012Validator(INLINE_MECHANICS_SCHEMA).iter_errors(data)]
eq("inline schema: the served key of a file passes", inline_errors(served_key), [])
eq("inline schema: a served key with the answer fails", bool(inline_errors({**served_key, "answer": {}})), True)
eq("inline schema: a served key without sheet fails", bool(inline_errors({k: v for k, v in served_key.items() if k != "sheet"})), True)
eq("inline schema: a sheet that is not an object fails", bool(inline_errors({**served_key, "sheet": []})), True)
eq("hash: a top-level null is dropped",
   mechanics.hash_rules_text({"name": "A", "range": None}), mechanics.hash_rules_text({"name": "A"}))

# --- schema on the shared envelope fixtures ---
for case in CASES["valid"]:
    data = {**read(case["file"]), "slug": "x"}
    eq(f"valid fixture {case['file']}: schema", schema_errors(data), [])
    eq(f"valid fixture {case['file']}: group", mechanics.file_errors(data, case["source"], case["resource"]), [])
for case in CASES["invalid"]:
    data = {**read(case["file"]), "slug": "x"}
    caught = schema_errors(data) or mechanics.file_errors(data, case["source"], case["resource"])
    if case.get("tableOnly"):
        eq(f"invalid fixture {case['file']}: left to the importer", caught, [])
    elif not caught:
        failures.append(f"invalid fixture {case['file']}: passes, want «{case['expect']}»")
    if case["expect"].startswith("missing «"):
        key = case["expect"].removeprefix("missing «").removesuffix("»")
        eq(f"invalid fixture {case['file']}: the required rule fires", f"'{key}' is a required property" in schema_errors(data), True)
eq("schema stays out of RESOURCE_SCHEMAS", "mechanics" in RESOURCE_SCHEMAS, False)

# --- groups and version directories ---
eq("groups: the shared fixture", GROUPS, {
    "srd52": {"spells": "spell", "magic-items": "item", "feats": "feature", "species": "feature",
              "backgrounds": "feature", "conditions": "condition"},
    "srd51": {"spells": "spell", "magic-items": "item"}})
eq("version dirs from cfg.SOURCES", mechanics.version_dirs(config.SOURCES), {"srd-5.2": "srd52", "srd-5.1": "srd51"})


def tree(base: Path, files: dict[str, object]) -> Path:
    for rel, data in files.items():
        path = base / "dnd" / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return base


VALID = {}
for case in CASES["valid"]:
    slug = Path(case["file"]).stem.removeprefix(f"{case['source']}-{case['resource']}-")
    ver_dir = {"srd52": "srd-5.2", "srd51": "srd-5.1"}[case["source"]]
    VALID[f"{ver_dir}/{case['resource']}/{slug}.json"] = read(case["file"])

VALID["srd-5.2/spells/acid-mist.json"] = VALID["srd-5.2/spells/ember-burst.json"]
VALID["srd-5.2/spells/shield.json"] = VALID["srd-5.2/spells/ember-burst.json"]
VALID["srd-5.2/spells/shield-of-faith.json"] = VALID["srd-5.2/spells/ember-burst.json"]
VALID["srd-5.2/spells/fireball.json"] = VALID["srd-5.2/spells/flare-ward.json"]
VALID["srd-5.2/conditions/blinded.json"] = VALID["srd-5.2/conditions/dazzled.json"]
VALID["srd-5.2/feats/alert.json"] = VALID["srd-5.2/feats/quick-wits.json"]
VALID["srd-5.2/backgrounds/acolyte.json"] = VALID["srd-5.2/feats/quick-wits.json"]
SERVED = ["acid-mist", "ember-burst", "fireball", "flare-ward", "shield", "shield-of-faith"]

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    eq("load_tree: an absent tree gives every Codex resource empty",
       mechanics.load_tree(tmp / "none", "dnd", config.SOURCES),
       {(ver, res): [] for ver, resources in GROUPS.items() for res in resources})
    loaded = mechanics.load_tree(tree(tmp / "ok", VALID), "dnd", config.SOURCES)
    eq("load_tree: slug from the file name", [i["slug"] for i in loaded[("srd52", "spells")]], SERVED)
    eq("load_tree: other resources stay empty", loaded[("srd52", "species")], [])
    first = next(iter(VALID.values()))
    for name, files, want in (
        ("unknown version dir", {"srd-6.0/spells/a.json": first}, "not a version directory"),
        ("resource without mechanics", {"srd-5.2/weapons/a.json": first}, "has no mechanics for «weapons»"),
        ("srd51 resource without mechanics", {"srd-5.1/conditions/a.json": first}, "has no mechanics for «conditions»"),
        ("non-json entry", {"srd-5.2/spells/a.txt": "x"}, "not a .json file"),
        ("file with slug", {"srd-5.2/spells/a.json": {**first, "slug": "a"}}, "without «slug»"),
        ("file name outside a-z0-9-", {"srd-5.2/spells/Fire.json": first}, "a file name is a-z, 0-9 and -"),
        ("directory named x.json", {"srd-5.2/spells/x.json/y.txt": "x"}, "x.json: not a .json file"),
        ("plain file as a resource", {"srd-5.2/spells": "x"}, "has no mechanics for «spells»"),
        ("plain file as a version", {"srd-5.2": "x"}, "not a version directory"),
        ("malformed json", {"srd-5.2/spells/bad.json": "{,"}, "bad.json: Expecting"),
    ):
        try:
            mechanics.load_tree(tree(tmp / name.replace(" ", "-"), files), "dnd", config.SOURCES)
            failures.append(f"load_tree refuses {name}: no error")
        except ValueError as exc:
            if want not in str(exc):
                failures.append(f"load_tree refuses {name}: «{exc}» lacks «{want}»")

    # --- the generator, in parallel runs on the real SRD sources ---
    bad_schema = {"srd-5.2/spells/broken.json": {**first, "format": 2}}
    wrong_group = {"srd-5.2/feats/odd.json": read("valid/srd52-spells-ember-burst.json")}
    (tmp / "gen-dh" / "daggerheart" / "srd-1.0" / "cards").mkdir(parents=True)
    runs = {
        "tree": (["--mechanics-root", str(tree(tmp / "gen-ok", VALID))], "src/dnd"),
        "site": (["--mechanics-root", str(tmp / "gen-ok"), "--site-data"], "src/dnd"),
        "schema": (["--mechanics-root", str(tree(tmp / "gen-schema", bad_schema))], "src/dnd"),
        "group": (["--mechanics-root", str(tree(tmp / "gen-group", wrong_group))], "src/dnd"),
        "layout": (["--mechanics-root", str(tree(tmp / "gen-layout", {"srd-6.0/spells/a.json": first}))], "src/dnd"),
        "dh": (["--game", "daggerheart", "--mechanics-root", str(tmp / "gen-dh")], "src/daggerheart"),
    }
    procs = {key: subprocess.Popen([sys.executable, str(SCRIPTS / "generate_api.py"), "--src-root", str(ROOT / src),
                                    "--output-dir", str(tmp / f"out-{key}"), *flags],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
             for key, (flags, src) in runs.items()}
    errs = {key: p.communicate()[1] for key, p in procs.items()}
    done = {key: (p.returncode, errs[key]) for key, p in procs.items()}

    out = tmp / "out-tree" / "dnd"
    eq("generator: the tree run passes", done["tree"][0], 0)
    if done["tree"][0] == 0:
        written = sorted(str(p.relative_to(out)) for p in out.glob("*/mechanics/*/all.json"))
        eq("generator: every Codex resource is written",
           written, sorted(f"{v}/mechanics/{r}/all.json" for v, rs in GROUPS.items() for r in rs))
        spells = json.loads((out / "srd52/mechanics/spells/all.json").read_text(encoding="utf-8"))
        eq("generator: files are served sorted, each with its slug", spells,
           [{**VALID[f"srd-5.2/spells/{slug}.json"], "slug": slug} for slug in SERVED])
        eq("generator: an empty resource is []", json.loads((out / "srd52/mechanics/species/all.json").read_text()), [])
        eq("generator: meta.json", json.loads((out / "srd51/mechanics/magic-items/meta.json").read_text()),
           {"resource": "magic-items", "total": 1, "slugs": ["plain-ring"]})
        def record(lang, resource, slug):
            path = out / "srd52" / lang / resource / "all.json"
            return next(r for r in json.loads(path.read_text(encoding="utf-8")) if r["slug"] == slug)

        def inline(file, lang, *extra):
            return {**{k: file[k] for k in ("status", "basedOn", "contract", "by", "reviewed", *extra)}, "sheet": file["sheet"][lang]}

        dazzled = VALID["srd-5.2/conditions/dazzled.json"]
        eq("inline: a record carries its file's sheet in its own language, en",
           record("en", "conditions", "blinded").get("mechanics"), inline(dazzled, "en"))
        eq("inline: a record carries its file's sheet in its own language, ru",
           record("ru", "conditions", "blinded").get("mechanics"), inline(dazzled, "ru"))
        eq("inline: the gaps of a file come along",
           record("en", "spells", "fireball").get("mechanics"), inline(VALID["srd-5.2/spells/flare-ward.json"], "en", "gaps"))
        eq("inline: a blocked file serves its status and reasons",
           record("en", "feats", "alert").get("mechanics"), inline(VALID["srd-5.2/feats/quick-wits.json"], "en", "blocked"))
        eq("inline: a background, a feature group served beside other shapes, carries its key",
           record("en", "backgrounds", "acolyte").get("mechanics"), inline(VALID["srd-5.2/feats/quick-wits.json"], "en", "blocked"))
        eq("inline: a record without a file has no mechanics key", "mechanics" in record("en", "spells", "light"), False)
        eq("inline: a record of a resource without Codex files has none", "mechanics" in record("en", "weapons", "longsword"), False)
        eq("inline: the schema a Codex resource page publishes allows mechanics",
           '&quot;mechanics&quot;' in (out / "srd52/en/spells/index.html").read_text(encoding="utf-8"), True)
        eq("inline: the schema of a resource without Codex files does not",
           '&quot;mechanics&quot;' in (out / "srd52/en/weapons/index.html").read_text(encoding="utf-8"), False)
        index = (out / "srd52/index.html").read_text(encoding="utf-8")
        eq("generator: the version index links languages and mechanics",
           [h for h in ("en/", "ru/", "mechanics/") if f'href="{h}"' in index], ["en/", "ru/", "mechanics/"])
        eq("generator: mechanics index lists its resources",
           'href="conditions/"' in (out / "srd52/mechanics/index.html").read_text(encoding="utf-8"), True)
        eq("generator: a resource index exists", (out / "srd52/mechanics/feats/index.html").is_file(), True)
    eq("generator --site-data: passes", done["site"][0], 0)
    eq("generator --site-data: no mechanics", list((tmp / "out-site").glob("dnd/*/mechanics")), [])
    eq("generator --site-data: no record carries mechanics",
       [p.name for p in (tmp / "out-site").rglob("*.json") if '"mechanics"' in p.read_text(encoding="utf-8")], [])
    eq("generator: a schema error fails the run", done["schema"][0], 1)
    eq("generator: the schema error names the file", "'broken'" in done["schema"][1], True)
    eq("generator: a wrong group fails the run", done["group"][0], 1)
    eq("generator: the group error says why", "contract.group «spell» is not «feature»" in done["group"][1], True)
    eq("generator: a bad layout fails the run", done["layout"][0], 1)
    eq("generator: the layout error says why", "not a version directory" in done["layout"][1], True)
    eq("generator --game daggerheart: passes", done["dh"][0], 0)
    eq("generator --game daggerheart: ignores the tree", list((tmp / "out-dh").glob("*/*/mechanics")), [])

if failures:
    print(f"❌ mechanics ({len(failures)}):")
    for f in failures:
        print(f"  — {f}")
    sys.exit(1)
print("✅ mechanics: hash vectors, envelope schema, tree reader, API resource")
