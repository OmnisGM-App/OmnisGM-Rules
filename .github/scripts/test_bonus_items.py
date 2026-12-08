#!/usr/bin/env python3
"""Предметы «+1, +2, or +3» SRD 5.1 в JSON API (#577): в API идут три разновидности с `bonus` и `group`,
запись-семейство остаётся только сборке сайта (#586).

Запуск: python3 .github/scripts/test_bonus_items.py
"""
import sys
from pathlib import Path

import jsonschema

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parents[1]
sys.path.insert(0, str(SCRIPTS))
import config  # noqa: E402
from generate_api import drop_api_only, pair_bonus_items  # noqa: E402
from parsers import parse_magic_items  # noqa: E402
from schemas import MAGIC_ITEM_SCHEMA  # noqa: E402

failures = []
FAMILIES = ["ammunition-1-2-or-3", "wand-of-the-war-mage-1-2-or-3", "armor-1-2-or-3", "weapon-1-2-or-3", "shield-1-2-or-3"]


def eq(name, got, want):
    if got != want:
        failures.append(f"{name}: получили {got!r}, ждали {want!r}")


def source(lang):
    return next(s for s in config.SOURCES if s["ver"] == "srd51" and s["lang"] == lang and s["type"] == "magic_item")


TEXT = {lang: (ROOT / "src/dnd" / source(lang)["file"]).read_text(encoding="utf-8") for lang in ("en", "ru")}


def build(site, en=None, ru=None):
    data = {("srd51", lang, "magic-items"): parse_magic_items(body or TEXT[lang], source(lang)["h"], lang, source(lang).get("after"),
                                                              bonus_families=True) for lang, body in (("en", en), ("ru", ru))}
    errors = pair_bonus_items(data)
    drop_api_only(data, site)
    return data, errors


api, errors = build(False)
EN, RU = ({i["slug"]: i for i in api[("srd51", lang, "magic-items")]} for lang in ("en", "ru"))
eq("живой корпус: ошибок нет", errors, [])
eq("API: записей", (len(api[("srd51", "en", "magic-items")]), len(EN), len(RU)), (249, 249, 249))
eq("API: семейств нет", [s for s in FAMILIES if s in EN or s in RU], [])
varieties = [i for i in EN.values() if i["group"]]
eq("API: разновидности по семействам", [(i["slug"], i["group"], i["bonus"]) for i in varieties],
   [(f"{family[:-len('-1-2-or-3')]}-{n}", family, n) for family in FAMILIES for n in (1, 2, 3)])
eq("редкость по бонусу из строки типа", {i["slug"]: i["rarity"] for i in varieties if i["slug"].startswith(("armor", "weapon"))},
   {"armor-1": "rare", "armor-2": "very rare", "armor-3": "legendary", "weapon-1": "uncommon", "weapon-2": "rare", "weapon-3": "very rare"})
eq("одна редкость в списке", [i["slug"] for i in varieties if i["rarities"] != [i["rarity"]]], [])
eq("имя и хвост текста", (EN["armor-2"]["name"], EN["armor-2"]["description_md"].endswith("\n\n**Bonus:** +2")), ("Armor +2", True))
eq("настройка от семейства", EN["wand-of-the-war-mage-3"]["attunement"], {"required": True, "condition": "By a Spellcaster"})
eq("RU: имя, name_en, бонус, редкость, группа",
   tuple(RU["armor-2"][k] for k in ("name", "name_en", "bonus", "rarity", "group")), ("Доспех +2", "Armor +2", 2, "very rare", "armor-1-2-or-3"))
eq("RU: те же слаги", sorted(RU), sorted(EN))
eq("RU: хвост текста", RU["shield-1"]["description_md"].endswith("\n\n**Бонус:** +1"), True)
eq("прочие записи без группы и бонуса", {(i["group"], i["bonus"]) for i in EN.values() if i not in varieties}, {(None, None)})
for lang, items in (("en", EN), ("ru", RU)):
    for item in items.values():
        problems = [e.message for e in jsonschema.Draft202012Validator(MAGIC_ITEM_SCHEMA).iter_errors(item)]
        eq(f"{lang}/{item['slug']}: схема", problems, [])

site, _ = build(True)
for lang in ("en", "ru"):
    paged = {i["slug"]: i for i in site[("srd51", lang, "magic-items")]}
    eq(f"сайт {lang}: семейства на месте, разновидностей нет",
       (len(paged), [s for s in FAMILIES if s not in paged], [s for s, i in paged.items() if i["group"] or i["bonus"] or [k for k in i if k.startswith("_")]]),
       (239, [], []))
eq("сайт: у семейства три редкости", {i["slug"]: i["rarities"] for i in site[("srd51", "en", "magic-items")] if i["slug"] == "armor-1-2-or-3"},
   {"armor-1-2-or-3": ["rare", "very rare", "legendary"]})

plain = parse_magic_items(TEXT["en"], source("en")["h"], "en", source("en").get("after"))
eq("без флага 5.1 не режется", (len(plain), {i["group"] for i in plain}, [k for i in plain for k in i if k.startswith("_")]), (239, {None}, []))

# Отказы: RU-строка типа с другой редкостью или без одного бонуса не получает чужой слаг молча.
ru_line = "*Доспех (лёгкий, средний или тяжёлый), редкий (+1), очень редкий (+2) или легендарный (+3)*"
_, errors = build(False, ru=TEXT["ru"].replace(ru_line, ru_line.replace("очень редкий (+2)", "необычный (+2)"), 1))
eq("другая редкость", errors, ["srd51/ru/magic-items: «Доспех +2» (armor-1-2-or-3, +2, uncommon) не сходится с EN «Armor +2» (armor-1-2-or-3, +2, very rare)"])
try:
    build(False, ru=TEXT["ru"].replace(ru_line, ru_line.replace(", очень редкий (+2)", ""), 1))
    eq("строка типа без бонуса +2 обязана ронять разбор", "прошла", "ValueError")
except ValueError as error:
    eq("строка типа без бонуса: текст отказа", "no rarity for +2" in str(error), True)
data = {("srd51", lang, "magic-items"): parse_magic_items(TEXT[lang], source(lang)["h"], lang, source(lang).get("after"), bonus_families=True)
        for lang in ("en", "ru")}
ru_items = data[("srd51", "ru", "magic-items")]
ru_items.remove(next(i for i in ru_items if i.get("_api_only") and i["name"] == "Щит +3"))
eq("разновидность пропала", pair_bonus_items(data), ["srd51/magic-items: разновидностей с бонусом EN 15, RU 14"])

if failures:
    print(f"❌ bonus-items ({len(failures)}):")
    for f in failures:
        print(f"  — {f}")
    sys.exit(1)
print("✅ bonus-items: пять семейств «+1, +2, +3» 5.1 — разновидности в API, семейства на сайте, RU по EN, отказы")
