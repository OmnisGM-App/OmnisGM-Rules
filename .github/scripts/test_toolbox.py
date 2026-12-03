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


def parsed(lang: str) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for s in SOURCES:
        if s.get("type") == "toolbox" and s["lang"] == lang:
            text = (ROOT / s["file"]).read_text(encoding="utf-8")
            out[s["out"]] = parse_toolbox(text, lang, s["out"], s["section"], s["level"])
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

if failures:
    print("\n".join(failures))
    sys.exit(1)
print("toolbox: poisons, contagions, traps and environmental effects parse, RU entries match EN")
