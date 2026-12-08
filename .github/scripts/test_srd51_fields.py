#!/usr/bin/env python3
"""Гейт полей SRD 5.1, которые редакция печатает иначе, чем 5.2 (#577).

Спасброски монстра 5.1 стоят строкой «Saving Throws», бонус мастерства — в таблице главы о монстрах;
в API они лежат там же, где у 5.2. Слаги классов заклинания редакции без ресурса классов берутся из EN-подписей. Запуск: python3 .github/scripts/test_srd51_fields.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import SKIP_HEADINGS_MONSTER, SOURCES  # noqa: E402
from parsers import parse_monsters, parse_proficiency_by_cr  # noqa: E402
from generate_api import slug_spell_refs  # noqa: E402
from parsers.monster import _apply_saving_throws  # noqa: E402

ROOT = Path(__file__).resolve().parents[2] / "src" / "dnd"
failures = []


def check(ok: bool, message: str) -> None:
    if not ok:
        failures.append(message)


def stops(run, what: str) -> None:
    try:
        run()
    except ValueError:
        return
    failures.append(f"{what}: разбор не остановился")


def monsters(lang: str, table: dict[str, int] | None = None) -> list[dict]:
    source = next(s for s in SOURCES if s["ver"] == "srd51" and s["lang"] == lang and s["type"] == "monster")
    table = table or parse_proficiency_by_cr((ROOT / source["proficiency"]).read_text(encoding="utf-8"))
    return parse_monsters((ROOT / source["file"]).read_text(encoding="utf-8"), source["h"], lang,
                          source.get("after"), SKIP_HEADINGS_MONSTER, table)


per_lang = {}
for lang in ("en", "ru"):
    parsed = monsters(lang)
    with_saves = [m for m in parsed if m["saving_throws"]]
    check(len(with_saves) == 92, f"{lang}: монстров со строкой спасбросков {len(with_saves)}, в главе их 92")
    for m in parsed:
        bonus = m["cr"]["proficiency_bonus"]
        check(isinstance(bonus, int), f"{lang}: {m['slug']} без бонуса мастерства")
        named = len(m["saving_throws"])
        raised = [a for a in m["abilities"].values() if a["save"] != a["mod"]]
        check(len(raised) == named, f"{lang}: {m['slug']} — спасбросков в строке {named}, в характеристиках {len(raised)}")
        check(all(a["save"] - a["mod"] in (bonus, 2 * bonus) for a in raised),
              f"{lang}: {m['slug']} — спасбросок не равен модификатору с бонусом мастерства")
    per_lang[lang] = {m["slug"]: (m["cr"]["proficiency_bonus"], {k: a["save"] for k, a in m["abilities"].items()}) for m in parsed}
check(per_lang["en"] == per_lang["ru"], "спасброски и бонус мастерства EN и RU расходятся")

dragon = per_lang["en"].get("adult-red-dragon")
check(dragon == (6, {"str": 8, "dex": 6, "con": 13, "int": 3, "wis": 7, "cha": 11}), f"adult-red-dragon: {dragon}")
check(per_lang["en"].get("goblin", (None,))[0] == 2, "goblin: бонус мастерства не 2")
check(per_lang["en"].get("tarrasque", (None,))[0] == 9, "tarrasque: бонус мастерства не 9")

abilities = {"wis": {"score": 8, "mod": -1, "save": -1}}
_apply_saving_throws(abilities, ["Wis −1"])
check(abilities["wis"]["save"] == -1, "спасбросок с типографским минусом прочитан не как отрицательный")
_apply_saving_throws(abilities, ["Мдр +3"])
check(abilities["wis"]["save"] == 3, "русское сокращение характеристики не прочитано")
stops(lambda: _apply_saving_throws({"wis": {"score": 8, "mod": -1, "save": -1}}, ["Luck +3"]), "неизвестная характеристика в спасбросках")
stops(lambda: parse_proficiency_by_cr("# Monsters\n\nno table here\n"), "глава без таблицы бонуса мастерства")
stops(lambda: monsters("en", {"1": 2}), "показатель опасности вне таблицы")



def spell_data(ru_classes: list[str], en_classes: list[str]) -> dict:
    return {
        ("srd52", "en", "classes"): [{"slug": "bard", "name": "Bard"}, {"slug": "wizard", "name": "Wizard"}],
        ("srd51", "en", "spells"): [{"slug": "light", "school": "Evocation", "classes": en_classes}],
        ("srd51", "ru", "spells"): [{"slug": "light", "school": "Воплощения", "classes": ru_classes}],
    }


data = spell_data(["Бард", "Волшебник"], ["Bard", "Wizard"])
check(slug_spell_refs(data) == [], "заклинание редакции без ресурса классов: слаги не собрались")
for lang in ("en", "ru"):
    spell = data[("srd51", lang, "spells")][0]
    check((spell["class_slugs"], spell["school_slug"]) == (["bard", "wizard"], "evocation"),
          f"{lang}: слаги заклинания {spell['class_slugs']}, {spell['school_slug']}")
check(len(slug_spell_refs(spell_data(["Бард"], ["Artificer"]))) == 2, "класс, которого нет ни в одной редакции, не остановил сборку")
check(len(slug_spell_refs(spell_data(["Бард", "Волшебник"], ["Bard"]))) == 1, "RU-заклинание с другим числом классов, чем у EN, не остановило сборку")

if failures:
    print("\n".join(f"✗ {f}" for f in failures))
    sys.exit(1)
print("✓ srd51 fields: монстры и заклинания")
