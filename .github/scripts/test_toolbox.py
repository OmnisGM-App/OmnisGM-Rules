#!/usr/bin/env python3
"""Гейт записей главы «Gameplay Toolbox» SRD 5.2 (#560): `poisons`, `contagions`, `traps`, `environmental-effects`.

Числа записей сверяются со своим сканом файла SRD, а не с парсером; RU-запись получает слаг по позиции,
поэтому пара обязана стоять на той же строке файла. Запуск: python3 .github/scripts/test_toolbox.py
"""
import copy
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jsonschema  # noqa: E402

from config import SOURCES, TOOLBOX_RESOURCES  # noqa: E402
from generate_api import align_toolbox  # noqa: E402
from parsers import parse_tagged_defs, parse_toolbox, parse_untagged_defs  # noqa: E402
from schemas import RESOURCE_SCHEMAS  # noqa: E402

ROOT = Path(__file__).resolve().parents[2] / "src" / "dnd"
failures = []


def check(ok: bool, message: str) -> None:
    if not ok:
        failures.append(message)


# Свой скан файла: заголовок раздела целиком, уровень записей. Числа — из ишьи #560.
SCAN = {
    "poisons": ("### Sample Poisons", "### Примеры ядов", 4, 14),
    "contagions": ("#### Example Contagions", "#### Примеры заражений", 4, 3),
    "traps": ("### Example Traps", "### Примеры ловушек", 4, 8),
    "environmental-effects": ("## Environmental Effects", "## Эффекты окружающей среды", 3, 9),
}
HEADING = re.compile(r"^(#+) ")


def scanned(lines: list[str], title: str, level: int) -> list[int]:
    """Номера строк (с 1) заголовков записей раздела: до первого заголовка мельче уровня записей."""
    start = lines.index(title)
    out = []
    for i in range(start + 1, len(lines)):
        m = HEADING.match(lines[i])
        if not m:
            continue
        if len(m.group(1)) < level:
            break
        if len(m.group(1)) == level:
            out.append(i + 1)
    return out


def parsed(lang: str, ver: str = "srd52") -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for s in SOURCES:
        if s.get("type") == "toolbox" and s["lang"] == lang and s["ver"] == ver:
            text = (ROOT / s["file"]).read_text(encoding="utf-8")
            out[s["out"]] = parse_toolbox(text, lang, s["out"], s["section"], s["level"], s.get("price_table"), s.get("edition51", False))
    return out


en, ru = parsed("en"), parsed("ru")
data = {("srd52", "en", r): rows for r, rows in en.items()} | {("srd52", "ru", r): rows for r, rows in ru.items()}
align_errors = align_toolbox(data, TOOLBOX_RESOURCES)
check(align_errors == [], f"EN/RU pairs: {align_errors}")
check(sorted(en) == sorted(SCAN) == sorted(TOOLBOX_RESOURCES), f"resources: {sorted(en)}")

files = {lang: (ROOT / f"srd-5.2/{lang}/09_GameplayToolbox.md").read_text(encoding="utf-8").split("\n") for lang in ("en", "ru")}
for resource, (title_en, title_ru, level, expected) in SCAN.items():
    for lang, title, rows in (("en", title_en, en.get(resource, [])), ("ru", title_ru, ru.get(resource, []))):
        lines = files[lang]
        heads = scanned(lines, title, level)
        check(len(heads) == expected, f"{resource} {lang}: {len(heads)} headings in the file, the issue says {expected}")
        check([r["source_line"] for r in rows] == heads,
              f"{resource} {lang}: entries at lines {[r['source_line'] for r in rows]}, headings at {heads}")
        for r in rows:
            line = lines[r["source_line"] - 1]
            check(line.startswith("#" * level + " " + r["name"]), f"{resource} {lang}: line {r['source_line']} is not «{r['name']}»: {line}")
            check(not re.search(r"^\*[^*].*\*$", r["description_md"], re.M) or resource == "environmental-effects",
                  f"{resource} {lang}: «{r['name']}»: the italic kind line stays in description_md")
            check(jsonschema.Draft7Validator(RESOURCE_SCHEMAS[resource]).is_valid(r), f"{resource} {lang}: «{r['name']}» does not match the schema")

for resource, rows in en.items():
    slugs = [r["slug"] for r in rows]
    check(len(set(slugs)) == len(slugs) and all(slugs), f"{resource}: slugs are not unique: {slugs}")
    for e, r in zip(rows, ru.get(resource, [])):
        check((r["slug"], r["name_en"]) == (e["slug"], e["name"]), f"{resource}: RU «{r['name']}» did not take the EN slug of «{e['name']}»")

by = {r["slug"]: r for rows in en.values() for r in rows}
ru_by = {r["slug"]: r for rows in ru.values() for r in rows}

blood = by.get("assassin-s-blood", {})
check((blood.get("name"), blood.get("cost"), blood.get("poison_type")) == ("Assassin's Blood", "150 GP", "ingested"), f"assassin's blood: {blood}")
check(ru_by.get("assassin-s-blood", {}).get("cost") == "150 зм", f"RU assassin's blood cost: {ru_by.get('assassin-s-blood')}")
check(ru_by.get("midnight-tears", {}).get("cost") == "1 500 зм", "RU midnight tears: the cost as printed")
check({r["poison_type"] for r in en.get("poisons", [])} == {"contact", "ingested", "inhaled", "injury"}, "poisons: all four types")
for e, r in zip(en.get("poisons", []), ru.get("poisons", [])):
    check(e["poison_type"] == r["poison_type"], f"poisons: «{r['name']}» {r['poison_type']}, «{e['name']}» {e['poison_type']}")
    check(re.sub(r"\D", "", e["cost"]) == re.sub(r"\D", "", r["cost"]), f"poisons: cost of «{r['name']}» {r['cost']} vs {e['cost']}")

check([r["slug"] for r in en.get("contagions", [])] == ["cackle-fever", "sewer-plague", "sight-rot"], f"contagions: {[r['slug'] for r in en.get('contagions', [])]}")

check(by.get("rolling-stone", {}).get("tiers") == [{"severity": "deadly", "levels": "11–16"}, {"severity": "nuisance", "levels": "17–20"}],
      f"rolling stone: two tiers: {by.get('rolling-stone', {}).get('tiers')}")
check(by.get("falling-net", {}).get("tiers") == [{"severity": "nuisance", "levels": "1–4"}], f"falling net: {by.get('falling-net', {}).get('tiers')}")
check(by.get("collapsing-roof", {}).get("trigger") == "A creature crosses a trip wire", f"collapsing roof trigger: {by.get('collapsing-roof', {}).get('trigger')}")
check(ru_by.get("collapsing-roof", {}).get("duration") == "Мгновенная", f"RU collapsing roof duration: {ru_by.get('collapsing-roof', {}).get('duration')}")
for lang, rows in (("en", en.get("traps", [])), ("ru", ru.get("traps", []))):
    for r in rows:
        check(bool(r["trigger"]) and bool(r["duration"]), f"traps {lang}: «{r['name']}» without trigger or duration")
        check(not re.search(r"\*\*(Trigger|Duration|Триггер|Длительность):\*\*", r["description_md"]),
              f"traps {lang}: «{r['name']}»: a bold label stays in description_md")
        end = next((i for i in range(r["source_line"], len(files[lang])) if HEADING.match(files[lang][i])), len(files[lang]))
        table = [x for x in files[lang][r["source_line"]:end] if x.startswith("|")]
        check([x for x in r["description_md"].split("\n") if x.startswith("|")] == table,
              f"traps {lang}: «{r['name']}»: the table rows of the file and of description_md differ")
check(sum("|" in r["description_md"] for r in en.get("traps", [])) == 5, "traps: five carry an «At Higher Levels» table")
for e, r in zip(en.get("traps", []), ru.get("traps", [])):
    check(e["tiers"] == r["tiers"], f"traps: tiers of «{r['name']}» {r['tiers']} vs {e['tiers']}")

ENV = "deep-water extreme-cold extreme-heat frigid-water heavy-precipitation high-altitude slippery-ice strong-wind thin-ice".split()
check([r["slug"] for r in en.get("environmental-effects", [])] == ENV, f"environmental effects: {[r['slug'] for r in en.get('environmental-effects', [])]}")

all_slugs = {r["slug"] for rows in en.values() for r in rows}
for slug in ("bestow-curse", "fear-effects", "prolonged-effects", "example-contagions", "rest-and-recuperation", "purchasing-poison", "parts-of-a-trap"):
    check(slug not in all_slugs, f"{slug} must not be an entry")

glossary = [s for s in SOURCES if s.get("out") == "rules-terms" and s["ver"] == "srd52" and s["lang"] == "en"]
terms = set()
for s in glossary:
    text = (ROOT / s["file"]).read_text(encoding="utf-8")
    rows = parse_tagged_defs(text, s["tags"]) if s["type"] == "tagged_defs" else parse_untagged_defs(text)
    terms |= {r["slug"] for r in rows}
check(terms and not (terms & all_slugs), f"rules-terms and toolbox share slugs: {sorted(terms & all_slugs)}")

shifted = copy.deepcopy(data)
shifted[("srd52", "ru", "poisons")][3]["source_line"] += 1
check(any("poisons" in m and "line" in m for m in align_toolbox(shifted, TOOLBOX_RESOURCES)), "a RU entry on another line must be an error")
short = copy.deepcopy(data)
short[("srd52", "ru", "traps")] = short[("srd52", "ru", "traps")][:-1]
check(any("traps" in m for m in align_toolbox(short, TOOLBOX_RESOURCES)), "a missing RU entry must be an error")

extra = copy.deepcopy(by.get("thin-ice", {}))
extra["extra"] = 1
check(not jsonschema.Draft7Validator(RESOURCE_SCHEMAS["environmental-effects"]).is_valid(extra), "schema: an extra field must not validate")

SAMPLE = "## Poison\n\n### Sample Poisons\n\nIntro.\n\n#### Odd Drop (10 GP)\n\nNo kind line.\n\n## Traps\n"
try:
    parse_toolbox(SAMPLE, "en", "poisons", "Sample Poisons", 4)
    check(False, "a poison without its italic kind line must raise")
except ValueError:
    pass

try:
    parse_toolbox("### Sample Poisons\n\n##### Note\n\n#### Drop (1 GP)\n\n*Contact Poison*\n\nText.\n", "en", "poisons", "Sample Poisons", 4)
    check(False, "a deeper heading before the first entry must raise")
except ValueError:
    pass

# SRD 5.1 (#582): числа — из ишьи; яды считаются по строкам таблицы цен, ловушки и болезни — по заголовкам.
SCAN_51 = {"contagions": ("### Sample Diseases", "### Примеры болезней", 3), "traps": ("### Sample Traps", "### Примеры ловушек", 8)}
en51, ru51 = parsed("en", "srd51"), parsed("ru", "srd51")
data51 = {("srd51", "en", r): rows for r, rows in en51.items()} | {("srd51", "ru", r): rows for r, rows in ru51.items()}
check(align_toolbox(data51, TOOLBOX_RESOURCES) == [], f"5.1 EN/RU pairs: {align_toolbox(data51, TOOLBOX_RESOURCES)}")
check(sorted(en51) == sorted(ru51) == ["contagions", "poisons", "traps"], f"5.1 resources: {sorted(en51)}, {sorted(ru51)}")
files51 = {lang: (ROOT / f"srd-5.1/{lang}/12_GamemasteringToolbox.md").read_text(encoding="utf-8").split("\n") for lang in ("en", "ru")}
for resource, (title_en, title_ru, expected) in SCAN_51.items():
    for lang, title, rows in (("en", title_en, en51.get(resource, [])), ("ru", title_ru, ru51.get(resource, []))):
        heads = scanned(files51[lang], title, 4)
        check(len(heads) == expected and [r["source_line"] for r in rows] == heads,
              f"5.1 {resource} {lang}: entries at {[r['source_line'] for r in rows]}, headings at {heads}, the issue says {expected}")
for lang, rows51 in (("en", en51), ("ru", ru51)):
    for resource, rows in rows51.items():
        for r in rows:
            check(jsonschema.Draft7Validator(RESOURCE_SCHEMAS[resource]).is_valid(r), f"5.1 {resource} {lang}: «{r['name']}» does not match the schema")
            check(not re.search(r"^\*[^*].*\*$", r["description_md"], re.M), f"5.1 {resource} {lang}: «{r['name']}»: the kind line stays in description_md")
    bold = [i + 1 for i, line in enumerate(files51[lang]) if re.match(r"^\*\*_.+ \(.+\)\._\*\*", line)]
    check(len(bold) == 14 and [r["source_line"] for r in rows51.get("poisons", [])] == bold, f"5.1 poisons {lang}: {len(bold)} paragraphs in the file")
by51 = {r["slug"]: r for rows in en51.values() for r in rows}
ru_by51 = {r["slug"]: r for rows in ru51.values() for r in rows}
blood51 = by51.get("assassin-s-blood", {})
check((blood51.get("cost"), blood51.get("poison_type")) == ("150 gp", "ingested"), f"5.1 assassin's blood: {blood51}")
check((ru_by51.get("wyvern-poison", {}).get("cost"), ru_by51.get("wyvern-poison", {}).get("poison_type")) == ("1 200 зм", "injury")
      or ru_by51.get("wyvern-poison", {}).get("cost", "").replace("\u202f", " ").replace(",", " ") == "1 200 зм", f"5.1 RU wyvern poison: {ru_by51.get('wyvern-poison')}")
for e, r in zip(en51.get("poisons", []), ru51.get("poisons", [])):
    check(e["poison_type"] == r["poison_type"] and re.sub(r"\D", "", e["cost"]) == re.sub(r"\D", "", r["cost"]),
          f"5.1 poisons: «{r['name']}» {r['poison_type']} {r['cost']} vs «{e['name']}» {e['poison_type']} {e['cost']}")
check([r["trap_type"] for r in en51.get("traps", [])] == [r["trap_type"] for r in ru51.get("traps", [])]
      and [r["slug"] for r in en51.get("traps", []) if r["trap_type"] == "magic"] == ["fire-breathing-statue", "sphere-of-annihilation"],
      f"5.1 traps: {[(r['slug'], r['trap_type']) for r in en51.get('traps', [])]}")
check("Simple Pit" in by51.get("pits", {}).get("description_md", "") and "Spiked Pit" in by51.get("pits", {}).get("description_md", ""),
      "5.1 pits: the four pits stay inside one entry")
check(not jsonschema.Draft7Validator(RESOURCE_SCHEMAS["traps"]).is_valid({**by51.get("pits", {}), "trigger": "x"}),
      "schema: a 5.1 trap with a 5.2 field must not validate")
check(not jsonschema.Draft7Validator(RESOURCE_SCHEMAS["traps"]).is_valid({k: v for k, v in by.get("falling-net", {}).items() if k != "tiers"}),
      "schema: a 5.2 trap without tiers must not validate")
P51 = "### Sample Poisons\n\n**_Drop (Contact)._** Text.\n\nMore.\n\n## Next\n\nTable: List\n\n| Item | Type | Price |\n|---|---|---|\n| Drop | {kind} | 1 gp |\n{more}"
good = parse_toolbox(P51.format(kind="Contact", more=""), "en", "poisons", "Sample Poisons", 4, "List", True)
check([(r["slug"], r["cost"], r["poison_type"], r["description_md"]) for r in good] == [("drop", "1 gp", "contact", "Text.\n\nMore.")], f"5.1 poison sample: {good}")
for label, sample in (("a poison whose table row names another type", P51.format(kind="Injury", more="")),
                      ("a table row without a paragraph", P51.format(kind="Contact", more="| Other | Contact | 2 gp |\n")),
                      ("an unknown poison type", P51.format(kind="Odd", more="").replace("(Contact)", "(Odd)"))):
    try:
        parse_toolbox(sample, "en", "poisons", "Sample Poisons", 4, "List", True)
        check(False, f"5.1: {label} must raise")
    except ValueError:
        pass
try:
    parse_toolbox("### Sample Traps\n\n#### Net\n\n*Odd trap*\n\nText.\n", "en", "traps", "Sample Traps", 4, None, True)
    check(False, "5.1: an unknown trap kind must raise")
except ValueError:
    pass

if failures:
    print("\n".join(failures))
    sys.exit(1)
print("toolbox: poisons, contagions, traps and environmental effects parse, RU entries match EN; SRD 5.1 poisons, diseases and traps too")
