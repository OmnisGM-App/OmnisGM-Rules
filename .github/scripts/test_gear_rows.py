#!/usr/bin/env python3
"""Строки таблиц «Adventuring Gear» и «Tools» SRD 5.1 в JSON API (#577): строка без своего абзаца — запись
`equipment`, разновидность несёт `group`, RU получает слаг от EN по месту в таблице.

Запуск: python3 .github/scripts/test_gear_rows.py
"""
import re
import sys
from collections import Counter
from pathlib import Path

import jsonschema

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parents[1]
sys.path.insert(0, str(SCRIPTS))
from generate_api import pair_gear_rows  # noqa: E402
from parsers import parse_equipment  # noqa: E402
from schemas import RESOURCE_SCHEMAS  # noqa: E402

failures = []


def eq(name, got, want):
    if got != want:
        failures.append(f"{name}: получили {got!r}, ждали {want!r}")


TEXT = {lang: (ROOT / f"src/dnd/srd-5.1/{lang}/09_Equipment.md").read_text(encoding="utf-8") for lang in ("en", "ru")}


def build(en=None, ru=None):
    data = {("srd51", lang, "equipment"): parse_equipment(body or TEXT[lang], 0, lang) for lang, body in (("en", en), ("ru", ru))}
    return data, pair_gear_rows(data)


live, errors = build()
EN, RU = ({i["slug"]: i for i in live[("srd51", lang, "equipment")]} for lang in ("en", "ru"))
eq("живой корпус: ошибок нет", errors, [])
eq("записей", (len(live[("srd51", "en", "equipment")]), len(EN), len(RU)), (147, 147, 147))
eq("RU: те же слаги", sorted(RU), sorted(EN))
eq("разновидности по группам", dict(Counter(i["group"] for i in EN.values() if i["group"])),
   {"ammunition": 4, "arcane-focus": 5, "druidic-focus": 4, "holy-symbol": 3, "artisan-s-tools": 17, "gaming-set": 2,
    "musical-instrument": 10})
eq("RU: группы от EN", {s: i["group"] for s, i in RU.items()}, {s: i["group"] for s, i in EN.items()})
for lang, items in (("en", EN), ("ru", RU)):
    for item in items.values():
        problems = [e.message for e in jsonschema.Draft202012Validator(RESOURCE_SCHEMAS["equipment"]).iter_errors(item)]
        eq(f"{lang}/{item['slug']}: схема", problems, [])

pick = lambda item, *keys: tuple(item[k] for k in keys)  # noqa: E731
eq("пачка: число из скобок", pick(EN["arrows"], "name", "cost", "weight", "quantity", "group"), ("Arrows", "1 gp", "1 lb.", 20, "ammunition"))
eq("RU пачка", pick(RU["arrows"], "name", "name_en", "cost", "quantity", "group"), ("Стрелы", "Arrows", "1 зм", 20, "ammunition"))
eq("скобка не число остаётся в имени", pick(EN["chalk"], "name", "cost", "weight", "quantity"), ("Chalk (1 piece)", "1 cp", None, None))
eq("строка с запятой", pick(EN["rope-silk"], "name", "cost"), ("Rope, Silk (50 feet)", "10 gp"))
eq("абзац берёт первую строку своего имени", pick(EN["rope"], "cost", "weight"), ("1 gp", "10 lb."))
eq("предмет с абзацем не удвоен строкой", [s for s in EN if s.startswith("acid")], ["acid"])
eq("строка владения без цены не предмет", [s for s in EN if s.startswith("vehicles")], [])
eq("разновидность несёт текст категории", (EN["lute"]["description_md"], RU["lute"]["description_md"]),
   (EN["musical-instrument"]["description_md"], RU["musical-instrument"]["description_md"]))
eq("текст категории не пуст", (bool(EN["lute"]["description_md"]), bool(RU["alchemist-s-supplies"]["description_md"])), (True, True))
eq("категория без абзаца: текста нет", (EN["arrows"]["description_md"], "ammunition" in EN), ("", False))
eq("служебного ключа в записи нет", [s for s, i in {**EN, **RU}.items() if "_row" in i or "_table_key" in i], [])

# Отказы: RU-таблица, которая не стоит напротив EN, не получает чужих слагов молча.
_, errors = build(ru=re.sub(r"(\| Колокольчик +\| )1 зм", r"\g<1>2 зм", TEXT["ru"].replace("| Счёты ", "| Счёты (2) ", 1), count=1))
eq("другая цена или число: строки названы", errors,
   ["srd51/ru/equipment: «Счёты» не сходится с EN «Abacus» по цене, весу или числу",
    "srd51/ru/equipment: «Колокольчик» не сходится с EN «Bell» по цене, весу или числу"])
row = next(line for line in TEXT["ru"].split("\n") if line.startswith("| Рюкзак "))
_, errors = build(ru=TEXT["ru"].replace(row + "\n", "", 1))
eq("пропавшая строка", [e[:50] for e in errors], ["srd51/equipment: строки таблиц EN и RU не парны: ["])
_, errors = build(ru=TEXT["ru"].replace(row + "\n", "", 1).replace("| Кислота (флакон) ", "| Купорос (флакон) ", 1))
eq("то же число строк на других местах", [e[:50] for e in errors],
   ["srd51/equipment: строки таблиц EN и RU не парны: ["])
_, errors = build(en=TEXT["en"].replace("| Backpack  ", "| Abacus    ", 1))
eq("два предмета с одним слагом", sorted(set(errors)), ["srd51/equipment: слаг встречается дважды: ['abacus']"])

if failures:
    print(f"❌ gear-rows ({len(failures)}):")
    for f in failures:
        print(f"  — {f}")
    sys.exit(1)
print("✅ gear-rows: строки таблиц снаряжения 5.1 — записи, разновидности с группой, RU по месту в таблице, отказы")
