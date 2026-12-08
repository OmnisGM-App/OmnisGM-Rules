#!/usr/bin/env python3
"""`magic-items.spells` в JSON API (#577): список одинаков в EN и RU и не теряет заклинаний.

Запуск: python3 .github/scripts/test_item_spells.py
"""
import copy
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parents[1]
sys.path.insert(0, str(SCRIPTS))
import config  # noqa: E402
from generate_api import build_magic_item_groups, pair_item_spells, resolve_cross_refs  # noqa: E402
from parsers import parse_magic_items, parse_spells  # noqa: E402

failures = []


def eq(name, got, want):
    if got != want:
        failures.append(f"{name}: получили {got!r}, ждали {want!r}")


def parsed(ver, lang, kind):
    src = next(s for s in config.SOURCES if s["ver"] == ver and s["lang"] == lang and s["type"] == kind)
    body = (ROOT / "src/dnd" / src["file"]).read_text(encoding="utf-8")
    if kind == "spell":
        return parse_spells(body, src["h"], lang)
    return parse_magic_items(body, src["h"], lang, src.get("after"), families=ver == "srd52")


def corpus(ver):
    data = {(ver, lang, res): parsed(ver, lang, kind)
            for lang in ("en", "ru") for res, kind in (("spells", "spell"), ("magic-items", "magic_item"))}
    resolve_cross_refs(data)
    eq(f"{ver}: семейства собраны", build_magic_item_groups(data), [])
    return data


def refs(data, ver, lang):
    return {i["slug"]: i["spells"] for i in data[(ver, lang, "magic-items")]}


# Живой корпус: (редакция, ссылок на заклинания у предметов, предметов со ссылками). Число падает, когда
# курсив или оборот «cast» перестал читаться, растёт — когда в текст пришло новое заклинание.
for ver, total, carriers in (("srd51", 188, 77), ("srd52", 118, 72)):
    data = corpus(ver)
    eq(f"{ver}: ошибок нет", pair_item_spells(data), [])
    en, ru = refs(data, ver, "en"), refs(data, ver, "ru")
    eq(f"{ver}: RU равен EN", {s: v for s, v in ru.items() if en.get(s) != v}, {})
    eq(f"{ver}: ссылок", (sum(map(len, en.values())), sum(1 for v in en.values() if v)), (total, carriers))

LIVE = corpus("srd51")
eq("5.1 Wand of Wonder: курсива в таблице нет", refs(LIVE, "srd51", "en")["wand-of-wonder"], [])
pair_item_spells(LIVE)
eq("5.1 Wand of Wonder: таблица читается по обороту cast", refs(LIVE, "srd51", "ru")["wand-of-wonder"],
   ["slow", "faerie-fire", "gust-of-wind", "detect-thoughts", "stinking-cloud", "lightning-bolt", "enlarge-reduce", "darkness",
    "fireball", "invisibility"])
eq("5.1 Efreeti Bottle: «cast the wish spell»", refs(LIVE, "srd51", "en")["efreeti-bottle"], ["wish"])
eq("5.1 Robe of Stars: RU в падеже получает список EN", refs(LIVE, "srd51", "ru")["robe-of-stars"], ["magic-missile"])


def synthetic(en_text, ru_text, spells=("Light", "Lightning", "Lightning Bolt", "Fireball"), italic=()):
    item = {"slug": "rod", "description_md": "", "spells": []}
    data = {("v", "en", "spells"): [{"slug": s.lower().replace(" ", "-"), "name": s} for s in spells],
            ("v", "en", "magic-items"): [{**copy.deepcopy(item), "description_md": en_text, "spells": list(italic)}],
            ("v", "ru", "magic-items"): [{**copy.deepcopy(item), "description_md": ru_text, "spells": ["stale"]}]}
    errors = pair_item_spells(data)
    return data[("v", "en", "magic-items")][0]["spells"], data[("v", "ru", "magic-items")][0]["spells"], errors


eq("cast + имя", synthetic("You cast fireball.", "Вы накладываете огненный шар."), (["fireball"], ["fireball"], []))
eq("длинное имя раньше короткого", synthetic("It casts Lightning Bolt.", "х")[0], ["lightning-bolt"])
eq("имя без cast не ссылка", synthetic("The rod sheds light, a fireball of colour.", "х")[0], [])
eq("слово, кончающееся на cast, не оборот", synthetic("A forecast fireball.", "х")[0], [])
eq("начало другого слова не имя", synthetic("You cast lightly.", "х")[0], [])
eq("ссылка из курсива не удваивается",
   synthetic("You cast *fireball* and then cast fireball.", "Вы накладываете *огненный шар*.", italic=["fireball"]),
   (["fireball"], ["fireball"], []))
en, ru, errors = synthetic("Cast *light*.", "Наложите свет.")
eq("разный курсив: ошибка называет предмет", errors, ["v/magic-items/rod: italic runs EN 1, RU 0"])
data = corpus("srd52")
for item in data[("srd52", "ru", "magic-items")]:
    if item["slug"] == "armor-1":
        item["description_md"] += " *курсив*"
eq("разновидность семейства сверяется по курсиву", pair_item_spells(data), ["srd52/magic-items/armor-1: italic runs EN 0, RU 1"])
eq("редакция без заклинаний: ошибок нет", synthetic("You cast fireball.", "х", spells=()), ([], [], []))

if failures:
    print(f"❌ item-spells ({len(failures)}):")
    for f in failures:
        print(f"  — {f}")
    sys.exit(1)
print("✅ item-spells: списки заклинаний предметов равны в EN и RU, оборот cast, отказ на разном курсиве")
