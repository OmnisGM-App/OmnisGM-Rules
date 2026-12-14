#!/usr/bin/env python3
"""Предыстории SRD 5.2 структурой в JSON API (#413): характеристики, черта с вариантом, навыки и
инструмент кодами и слагами; RU берёт их из EN; слаги сверяются с feats, equipment и classes.

Запуск: python3 .github/scripts/test_background_parser.py
"""
import copy
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parents[1]
sys.path.insert(0, str(SCRIPTS))
from generate_api import build_backgrounds  # noqa: E402
from parsers import parse_origins  # noqa: E402

failures = []


def eq(name, got, want):
    if got != want:
        failures.append(f"{name}: получили {got!r}, ждали {want!r}")


SECTION = {"en": "Background Descriptions", "ru": "Описания предысторий"}


def backgrounds(lang):
    text = (ROOT / "src/dnd/srd-5.2" / lang / "04_CharacterOrigins.md").read_text(encoding="utf-8")
    return parse_origins(text, SECTION[lang], lang)


def slugs(*names):
    return [{"slug": n} for n in names]


pristine = {("srd52", lang, "backgrounds"): backgrounds(lang) for lang in ("en", "ru")}
pristine[("srd52", "en", "feats")] = slugs("magic-initiate", "alert", "savage-attacker")
pristine[("srd52", "en", "equipment")] = slugs("calligrapher-s-supplies", "thieves-tools")
pristine[("srd52", "en", "equipment-groups")] = slugs("gaming-set")
pristine[("srd52", "en", "classes")] = slugs("cleric", "wizard")
live = copy.deepcopy(pristine)
eq("живой корпус: ошибок нет", build_backgrounds(live), [])

# Предыстория → (характеристики, черта, вариант, навыки, инструмент, выбор инструмента).
BACKGROUNDS = {
    "acolyte": (["int", "wis", "cha"], "magic-initiate", "cleric", ["insight", "religion"], "calligrapher-s-supplies", None),
    "criminal": (["dex", "con", "int"], "alert", None, ["sleight-of-hand", "stealth"], "thieves-tools", None),
    "sage": (["con", "int", "wis"], "magic-initiate", "wizard", ["arcana", "history"], "calligrapher-s-supplies", None),
    "soldier": (["str", "dex", "con"], "savage-attacker", None, ["athletics", "intimidation"], None, "gaming-set"),
}
for lang in ("en", "ru"):
    eq(f"{lang}: коды и слаги четырёх предысторий",
       {b["slug"]: (b["ability_scores"]["abilities"], b["feat"]["slug"], b["feat"]["variant"], b["skills"]["slugs"],
                    b["tool"]["slug"], b["tool"]["choose_from"]) for b in live[("srd52", lang, "backgrounds")]},
       BACKGROUNDS)
en = {b["slug"]: b for b in live[("srd52", "en", "backgrounds")]}
ru = {b["slug"]: b for b in live[("srd52", "ru", "backgrounds")]}
eq("EN: text-поля без отсылок «see …» и без разметки; equipment_md — markdown как в источнике",
   (en["acolyte"]["feat"]["text"], en["soldier"]["tool"]["text"], en["sage"]["skills"]["text"],
    en["criminal"]["equipment_md"][:16]),
   ("Magic Initiate (Cleric)", "Choose one kind of Gaming Set", "Arcana and History", "*Choose A or B:*"))
eq("служебная форма в API не уходит", [k for b in en.values() for k in b if k.startswith("_")], [])
eq("RU: текст свой", (ru["acolyte"]["feat"]["text"], ru["soldier"]["tool"]["text"], ru["sage"]["ability_scores"]["text"]),
   ("Посвящённый в магию (Жрец)", "Выберите один игровой набор", "Телосложение, Интеллект, Мудрость"))
eq("описание предыстории не тронуто", [b["description_md"] for b in live[("srd52", "en", "backgrounds")]],
   [b["description_md"] for b in pristine[("srd52", "en", "backgrounds")]])


# --- Отказы ---------------------------------------------------------------------------
def broken(lang, slug, old, new, drop=None, reslug=None):
    data = copy.deepcopy(pristine)
    if drop:
        data[("srd52", drop[2] if len(drop) > 2 else "en", drop[0])] = [
            e for e in data[("srd52", drop[2] if len(drop) > 2 else "en", drop[0])] if e["slug"] != drop[1]]
    target = next(b for b in data[("srd52", lang, "backgrounds")] if b["slug"] == slug)
    if reslug:
        target["slug"] = reslug
    if old not in target["description_md"]:
        return [f"нет фрагмента {old!r}"]
    target["description_md"] = target["description_md"].replace(old, new)
    return build_backgrounds(data)


eq("предыстория без строки черты роняет сборку",
   [e[:44] for e in broken("en", "criminal", "**Feat:**", "Feat:")], ["srd52: Criminal: background facts ['Ability "])
eq("пустой факт не берёт значением следующую строку",
   [e[-17:] for e in broken("en", "criminal", "**Feat:** Alert (see \"Feats\")", "**Feat:**")], ["each with a value"])
eq("повтор метки факта роняет сборку",
   [e[:36] for e in broken("en", "criminal", "**Feat:**", "**Feat:** Alert\n\n**Feat:**")],
   ["srd52: Criminal: background facts ['"])
eq("две характеристики вместо трёх роняют сборку",
   broken("en", "soldier", "Strength, Dexterity, Constitution", "Strength, Dexterity"),
   ["srd52: Soldier: three ability scores expected in 'Strength, Dexterity'"])
eq("третий навык роняет сборку", broken("en", "sage", "Arcana and History", "Arcana, History and Stealth"),
   ["srd52: Sage: two known skills expected in 'Arcana, History and Stealth'"])
eq("незнакомая характеристика роняет сборку",
   broken("en", "sage", "Constitution, Intelligence, Wisdom", "Constitution, Intellect, Wisdom"),
   ["srd52: Sage: three ability scores expected in 'Constitution, Intellect, Wisdom'"])
eq("незнакомый навык роняет сборку", broken("en", "sage", "Arcana and History", "Arcana and Lore"),
   ["srd52: Sage: two known skills expected in 'Arcana and Lore'"])
eq("черта, которой нет в feats, роняет сборку", broken("en", "criminal", "", "", drop=("feats", "alert")),
   ["srd52/en/criminal: feat «alert» не найден в feats"])
eq("вариант черты, которого нет в classes, роняет сборку", broken("en", "sage", "", "", drop=("classes", "wizard")),
   ["srd52/en/sage: feat variant «wizard» не найден в classes"])
eq("инструмент, которого нет в equipment, роняет сборку",
   broken("en", "criminal", "", "", drop=("equipment", "thieves-tools")),
   ["srd52/en/criminal: tool «thieves-tools» не найден в equipment"])
eq("группа выбора инструмента, которой нет в equipment-groups, роняет сборку",
   broken("en", "soldier", "", "", drop=("equipment-groups", "gaming-set")),
   ["srd52/en/soldier: tool choice «gaming-set» не найден в equipment-groups"])
RU_SHAPE = "(характеристики, навыки, вариант черты, выбор инструмента)"
eq("RU: вариант черты пропал — расхождение с EN",
   [e[-len(RU_SHAPE):] for e in broken("ru", "acolyte", "Посвящённый в магию (Жрец)", "Посвящённый в магию")], [RU_SHAPE])
eq("RU: три навыка — расхождение с EN",
   [e[:43] for e in broken("ru", "sage", "Магия и История", "Магия, История и Скрытность")],
   ["srd52/ru/sage: форма RU (3, 3, True, False)"])
eq("RU: конкретный инструмент вместо выбора — расхождение с EN",
   [e[:47] for e in broken("ru", "soldier", "*Выберите один игровой набор*", "Игральные кости")],
   ["srd52/ru/soldier: форма RU (3, 2, False, False)"])
eq("RU: две характеристики — расхождение с EN",
   [e[:45] for e in broken("ru", "criminal", "Ловкость, Телосложение, Интеллект", "Ловкость, Интеллект")],
   ["srd52/ru/criminal: форма RU (2, 2, False, Fal"])
eq("RU-предыстория, которой нет в EN, — ошибка",
   broken("ru", "sage", "", "", reslug="hermit"), ["srd52/ru/hermit: предыстории нет в EN"])
eq("RU без одной предыстории — ошибка числа",
   broken("en", "sage", "", "", drop=("backgrounds", "soldier", "ru")), ["srd52: backgrounds EN 4, RU 3"])
eq("RU-предыстория без строки навыков роняет сборку",
   [e[:35] for e in broken("ru", "acolyte", "**Владение навыками:**", "Владение навыками:")],
   ["srd52: Послушник: background facts "])

# SRD 5.1 (#582): модель происхождения 2014, одна предыстория в документе.
import jsonschema  # noqa: E402

from config import SOURCES  # noqa: E402
from generate_api import pair_backgrounds_51  # noqa: E402
from parsers import parse_backgrounds_51  # noqa: E402
from schemas import RESOURCE_SCHEMAS  # noqa: E402


def backgrounds_51(lang, swap=None):
    source = next(s for s in SOURCES if s["ver"] == "srd51" and s["lang"] == lang and s.get("type") == "background51")
    text = (ROOT / "src/dnd" / source["file"]).read_text(encoding="utf-8")
    if swap:
        assert text.count(swap[0]) == 1, swap[0]
        text = text.replace(*swap)
    return parse_backgrounds_51(text, source["section"], lang)


def raises_51(lang, old, new):
    try:
        backgrounds_51(lang, (old, new))
    except ValueError as err:
        return str(err)[:40]
    return None


en51, ru51 = backgrounds_51("en"), backgrounds_51("ru")
eq("5.1: спаривание RU с EN без ошибок", pair_backgrounds_51(en51, ru51), [])
eq("5.1: одна предыстория в каждом языке", [[b["slug"] for b in en51], [b["slug"] for b in ru51]], [["acolyte"], ["acolyte"]])
acolyte, acolyte_ru = (en51 + [{}])[0], (ru51 + [{}])[0]
eq("5.1 Acolyte: навыки, языки и умение",
   (acolyte.get("skills"), acolyte.get("languages"), acolyte.get("feature", {}).get("name")),
   ({"text": "Insight, Religion", "slugs": ["insight", "religion"]}, {"text": "Two of your choice", "choose": 2}, "Shelter of the Faithful"))
eq("5.1 RU: имя, EN-имя, слаги навыков и число языков из EN",
   (acolyte_ru.get("name"), acolyte_ru.get("name_en"), acolyte_ru.get("skills", {}).get("slugs"), acolyte_ru.get("languages"),
    acolyte_ru.get("feature", {}).get("name")),
   ("Послушник", "Acolyte", ["insight", "religion"], {"text": "Два на ваш выбор", "choose": 2}, "Приют верующих"))
eq("5.1: текст умения кончается перед следующим заголовком",
   (acolyte.get("feature", {}).get("description_md", "").startswith("As an acolyte, you command"),
    "Suggested Characteristics" in acolyte.get("feature", {}).get("description_md", ""),
    acolyte.get("equipment_md", "").startswith("A holy symbol"), "Feature: Shelter" in acolyte.get("description_md", "")),
   (True, False, True, True))
validator = jsonschema.Draft7Validator(RESOURCE_SCHEMAS["backgrounds"])
eq("5.1: записи обоих языков отвечают схеме", [validator.is_valid(b) for b in en51 + ru51], [True, True])
eq("схема: поле 5.2 у предыстории 5.1 не проходит", validator.is_valid({**acolyte, "tool": {"text": "x", "slug": None, "choose_from": None}}), False)
eq("схема: предыстория 5.1 без умения не проходит", validator.is_valid({k: v for k, v in acolyte.items() if k != "feature"}), False)
done = copy.deepcopy(pristine)
build_backgrounds(done)
coins_only = [{"key": "A", "letter": "A", "items": [], "coins": {"gp": 50}}]
eq("схема: предыстории 5.2 проходят как раньше",
   [validator.is_valid({**b, "choices": [], "kits": coins_only}) for b in done[("srd52", "en", "backgrounds")]], [True] * 4)
eq("5.1: третий навык роняет разбор", raises_51("en", "Insight, Religion", "Insight, Religion, Stealth"), "Acolyte: two known skills expected in 'I")
eq("5.1: неизвестный навык роняет разбор", raises_51("en", "Insight, Religion", "Insight, Lore"), "Acolyte: two known skills expected in 'I")
eq("5.1: языки не «N на выбор» роняют разбор", raises_51("en", "Two of your choice", "Elvish"), "Acolyte: languages 'Elvish' are not «N o")
eq("5.1: названные языки вместо выбора роняют разбор", raises_51("en", "Two of your choice", "Two: Elvish and Dwarvish"), "Acolyte: languages 'Two: Elvish and Dwar")
eq("5.1: предыстория без умения роняет разбор", raises_51("en", "#### Feature: Shelter", "#### Shelter"), "Acolyte: 0 «Feature:» headings, one expe")
eq("5.1: пропавшая строка языков роняет разбор", raises_51("ru", "**Языки:**", "Языки:"), "Послушник: background facts ['Владение н")
eq("5.1: раздел не найден", raises_51("en", "## Backgrounds", "## Origins"), "section «Backgrounds» not found")
eq("5.1: RU без предыстории — ошибка числа", pair_backgrounds_51(backgrounds_51("en"), []), ["srd51: backgrounds EN 1, RU 0"])
wide = backgrounds_51("ru", ("Проницательность, Религия", "Проницательность, Религия, Скрытность"))
eq("5.1: три навыка в RU — расхождение с EN", [e[:17] for e in pair_backgrounds_51(backgrounds_51("en"), wide)], ["srd51/ru/acolyte:"])
both = {("srd51", "en", "backgrounds"): backgrounds_51("en"), ("srd51", "ru", "backgrounds"): backgrounds_51("ru")}
eq("5.1: сборка предысторий идёт своей веткой", (build_backgrounds(both), both[("srd51", "ru", "backgrounds")][0]["slug"]), ([], "acolyte"))

if failures:
    print(f"❌ backgrounds ({len(failures)}):")
    for f in failures:
        print(f"  — {f}")
    sys.exit(1)
print("✅ backgrounds: коды и слаги 4 предысторий, RU из EN, сверка с feats/equipment/classes, отказы; предыстория SRD 5.1")
