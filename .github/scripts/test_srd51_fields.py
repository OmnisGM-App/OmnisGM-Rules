#!/usr/bin/env python3
"""Гейт полей SRD 5.1, которые редакция печатает иначе, чем 5.2 (#577).

Спасброски монстра 5.1 стоят строкой «Saving Throws», бонус мастерства — в таблице главы о монстрах;
в API они лежат там же, где у 5.2. Слаги классов заклинания редакции без ресурса классов берутся из EN-подписей.
Редкости предмета с «rarity varies» — из его описания. Свойства оружия — в записи 5.2, с названным боеприпасом. Запуск: python3 .github/scripts/test_srd51_fields.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import SKIP_HEADINGS_MONSTER, SOURCES  # noqa: E402
from parsers import parse_magic_items, parse_monsters, parse_proficiency_by_cr, parse_weapons  # noqa: E402
from parsers.magic_item import varied_rarities  # noqa: E402
from parsers.spell import _parse_range, parse_area_51, parse_spells  # noqa: E402
from config import SKIP_HEADINGS_SPELL  # noqa: E402
from parsers.glossary_defs import parse_defs  # noqa: E402
from generate_api import AMMUNITION_51, name_ammunition, slug_spell_refs  # noqa: E402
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
VARIED = {
    "belt-of-giant-strength": ["rare", "very rare", "legendary"],
    "figurine-of-wondrous-power": ["uncommon", "rare", "very rare"],
    "ioun-stone": ["rare", "very rare", "legendary"],
    "potion-of-giant-strength": ["uncommon", "rare", "very rare", "legendary"],
    "potion-of-healing": ["common", "uncommon", "rare", "very rare"],
    "spell-scroll": ["common", "uncommon", "rare", "very rare", "legendary"],
}
for lang in ("en", "ru"):
    source = next(s for s in SOURCES if s["ver"] == "srd51" and s["lang"] == lang and s["type"] == "magic_item")
    items = parse_magic_items((ROOT / source["file"]).read_text(encoding="utf-8"), source["h"], lang, source.get("after"))
    check(all(i["rarities"] for i in items), f"{lang}: предметы без редкости: {[i['name'] for i in items if not i['rarities']]}")
    varied = {i["name_en"] or i["name"]: i["rarities"] for i in items if i["rarity"] is None}
    by_slug = {name.lower().replace(" ", "-"): r for name, r in varied.items()}
    for slug, rarities in VARIED.items():
        check(by_slug.get(slug) == rarities, f"{lang}: {slug} — редкости {by_slug.get(slug)}, ожидались {rarities}")
stops(lambda: varied_rarities("A potion with no table.", "en", "Potion"), "предмет с «rarity varies» без названной редкости")
check(varied_rarities("| Type | Rarity |\n|---|---|\n| Hill | Rare |\n\nText (Legendary).\n\n| Rarity | Type |\n|---|---|\n| Common | x |", "en", "x")
      == ["common", "rare", "legendary"], "редкости из двух таблиц и пометки в скобках не собрались по порядку")
PROPERTIES_EN = {"Ammunition", "Finesse", "Heavy", "Light", "Loading", "Reach", "Special", "Thrown", "Two-Handed", "Versatile"}
weapons = {lang: parse_weapons((ROOT / "srd-5.1" / lang / "09_Equipment.md").read_text(encoding="utf-8"), lang) for lang in ("en", "ru")}
heads = {p.split(" (")[0] for w in weapons["en"] for p in w["properties"]}
check(heads == PROPERTIES_EN, f"свойства оружия 5.1: {sorted(heads)}")
ru_cells = {c.strip() for line in (ROOT / "srd-5.1" / "ru" / "09_Equipment.md").read_text(encoding="utf-8").split("\n")
            if line.startswith("|") for c in line.strip("|").split("|")}
check(all(", ".join(w["properties"]) in ru_cells for w in weapons["ru"] if w["properties"]), "RU-свойства оружия 5.1 отличаются от ячейки таблицы")
by_name = {w["name"]: w for w in weapons["en"]}
check(by_name["Longbow"]["properties"] == ["Ammunition (Range 150/600)", "Heavy", "Two-Handed"], f"Longbow: {by_name['Longbow']['properties']}")
check((by_name["Longbow"]["range_normal"], by_name["Longbow"]["range_long"]) == (150, 600), "Longbow: дистанция не прочитана")
check(by_name["Dart"]["properties"] == ["Finesse", "Thrown (Range 20/60)"], f"Dart: {by_name['Dart']['properties']}")

ammo = {("srd51", lang, "weapons"): [{"slug": slug, "properties": ["Loading", f"{label} (Range 80/320)"]} for slug in AMMUNITION_51]
        for lang, label in (("en", "Ammunition"), ("ru", "Боеприпас"))}
ammo[("srd52", "en", "weapons")] = [{"slug": "musket", "properties": ["Ammunition (Range 40/120; Bullet)"]}]
check(name_ammunition(ammo) == [], "боеприпас объявленного оружия не назван")
named = {lang: {w["slug"]: w["properties"][1] for w in ammo[("srd51", lang, "weapons")]} for lang in ("en", "ru")}
check(named["en"]["longbow"] == "Ammunition (Range 80/320; Arrow)" and named["ru"]["sling"] == "Боеприпас (Range 80/320; снаряд)",
      f"боеприпас в свойстве: {named['en']['longbow']}, {named['ru']['sling']}")
check(ammo[("srd51", "en", "weapons")][0]["properties"][0] == "Loading", "свойство без боеприпаса изменено")
check(ammo[("srd52", "en", "weapons")][0]["properties"] == ["Ammunition (Range 40/120; Bullet)"], "свойство с названным боеприпасом изменено")
check(len(name_ammunition({("srd51", "en", "weapons"): [{"slug": "hand-cannon", "properties": ["Ammunition (Range 30/90)"]}]})) == 1,
      "оружие с боеприпасом вне AMMUNITION_51 не остановило сборку")
shooters = {w["name"].lower().replace(", ", "-").replace(" ", "-") for w in weapons["en"]
            if any(p.startswith("Ammunition") for p in w["properties"])}
check(shooters == set(AMMUNITION_51), f"оружие 5.1 с боеприпасом {sorted(shooters)} против объявленного {sorted(AMMUNITION_51)}")
for ru, en in (("1 миля", "1 mile"), ("500 миль", "500 miles"), ("Видимость", "Sight")):
    got, want = _parse_range(ru, "ru"), _parse_range(en, "en")
    check((got["type"], got["distance_ft"]) == (want["type"], want["distance_ft"]) and want["type"] != "special",
          f"дистанция «{ru}»: {got['type']}, {got['distance_ft']} против {want['type']}, {want['distance_ft']} у «{en}»")

defs = {lang: parse_defs((ROOT / "srd-5.1" / lang / "09_Equipment.md").read_text(encoding="utf-8"), section, inline=True)
        for lang, section in (("en", "Weapon Properties"), ("ru", "Свойства оружия"))}
check([d["slug"] for d in defs["en"]] == ["ammunition", "finesse", "heavy", "light", "loading", "range", "reach", "special",
                                          "thrown", "two-handed", "versatile"], f"определения свойств 5.1: {[d['slug'] for d in defs['en']]}")
check(len(defs["ru"]) == len(defs["en"]) and all(d["description_md"] for lang in defs for d in defs[lang]),
      "определения свойств 5.1: RU и EN разной длины или пустое описание")
for lang in defs:
    known = {d["name"].lower() for d in defs[lang]}
    loose = {p.split(" (")[0].lower() for w in weapons[lang] for p in w["properties"]} - known
    check(not loose, f"свойства оружия 5.1 без определения ({lang}): {sorted(loose)}")
check("\n\n" in defs["en"][0]["description_md"] and "Improvised" not in defs["en"][-1]["description_md"].split("\n")[0]
      and "####" not in defs["en"][-1]["description_md"], "границы определения: второй абзац потерян или захвачен следующий раздел")
check(parse_defs("### Other\n\n**_A._** text", "Other", inline=True)[0] == {"slug": "a", "name": "A", "name_en": None, "description_md": "text"},
      "определение абзацем не разобрано")
for broken in ("### Weapon Properties\n\nText only.", "### Other\n\n**_A._** text"):
    try:
        parse_defs(broken, "Weapon Properties", inline=True)
        check(False, "раздел без определений или без заголовка не остановил сборку")
    except ValueError:
        pass
check(parse_defs("### Other", "Properties") == [], "раздел формы 5.2 без заголовка перестал быть пустым списком")
check([d["name"] for d in parse_defs("### Properties\n\n#### A\n\n**_B._** text", "Properties")] == ["A"], "форма 5.2 читает определения абзацем")

AREAS = {
    "fireball": ("sphere", 20, True), "cone-of-cold": ("cone", 60, False), "lightning-bolt": ("line", 100, False),
    "web": ("cube", 20, False), "sleet-storm": ("cylinder", 40, True), "flame-strike": ("cylinder", 10, True),
    "spike-growth": ("sphere", 20, True), "antimagic-field": ("sphere", 10, True), "hypnotic-pattern": ("cube", 30, False),
    "teleport": None, "disintegrate": None, "antipathy-sympathy": None, "conjure-elemental": None, "fabricate": None,
    "light": None, "earthquake": None, "alarm": None, "magic-missile": None,
}
areas = {}
for ver, chapter, h in (("5.1", "10_Spells.md", 3), ("5.2", "07_Spells.md", 3)):
    text = (ROOT / f"srd-{ver}" / "en" / chapter).read_text(encoding="utf-8")
    extra = {"area": parse_area_51} if ver == "5.1" else {}
    areas[ver] = {s["slug"]: s["area"] and (s["area"]["shape"], s["area"]["size_ft"], s["area"]["radius"])
                  for s in parse_spells(text, h, "en", None, SKIP_HEADINGS_SPELL, **extra)}
for slug, want in AREAS.items():
    check(areas["5.1"].get(slug, "нет заклинания") == want, f"область {slug}: {areas['5.1'].get(slug, 'нет заклинания')}, ожидалась {want}")
check(sum(1 for a in areas["5.1"].values() if a) == 46, f"заклинаний 5.1 с областью: {sum(1 for a in areas['5.1'].values() if a)}")
apart = {slug for slug, a in areas["5.1"].items() if a and areas["5.2"].get(slug) and areas["5.2"][slug] != a}
check(apart == {"antimagic-field", "sleet-storm"}, f"область 5.1 расходится с парой 5.2: {sorted(apart)}")
shapes = {lang: parse_defs((ROOT / "srd-5.1" / lang / "10_Spells.md").read_text(encoding="utf-8"), section)
          for lang, section in (("en", "Areas of Effect"), ("ru", "Области воздействия"))}
check([d["slug"] for d in shapes["en"]] == ["cone", "cube", "cylinder", "line", "sphere"] and len(shapes["ru"]) == 5,
      f"формы области 5.1: {[d['slug'] for d in shapes['en']]}, RU {len(shapes['ru'])}")
loose = {a[0] for a in areas["5.1"].values() if a} - {d["slug"] for d in shapes["en"]}
check(not loose, f"форма области без определения в 5.1: {sorted(loose)}")
check(parse_area_51("A 10-foot-radius, 40-foot-high cylinder.") == {"shape": "cylinder", "size_ft": 10, "radius": True},
      "цилиндр с высотой после радиуса не прочитан")
check(parse_area_51("Any 5-foot cube of webs burns. Later a 30-foot cone.")["shape"] == "cone", "размер части эффекта принят за область")
check(parse_area_51("First a 15-foot cone, then a 20-foot radius sphere.")["shape"] == "cone", "область взята не из первого упоминания")
check(parse_area_51("") is None and parse_area_51(None) is None, "пустое описание дало область")

# Компоненты (Rules#628): EN 5.2 и 5.1 местами пишут метку «**Component:**» в единственном числе.
for ver, chapter in (("5.1", "10_Spells.md"), ("5.2", "07_Spells.md")):
    for lang in ("en", "ru"):
        text = (ROOT / f"srd-{ver}" / lang / chapter).read_text(encoding="utf-8")
        bare = [s["slug"] for s in parse_spells(text, 3, lang, None, SKIP_HEADINGS_SPELL)
                if not any(s["components"][k] for k in ("verbal", "somatic", "material"))]
        check(not bare, f"{ver} {lang}: заклинания без компонентов: {bare}")
bark = {s["slug"]: s for s in parse_spells((ROOT / "srd-5.2" / "en" / "07_Spells.md").read_text(encoding="utf-8"),
                                           3, "en", None, SKIP_HEADINGS_SPELL)}["barkskin"]["components"]
check((bark["verbal"], bark["somatic"], bark["material"], bark["material_desc"]) == (True, True, True, "a handful of bark"),
      f"компоненты Barkskin: {bark}")

# Действия боя 5.1 (#582): заголовки ### раздела «## Actions in Combat»; RU идёт в том же порядке.
from config import SOURCES  # noqa: E402

ACTIONS_51 = "attack cast-a-spell dash disengage dodge help hide ready search use-an-object".split()
action_sources = {s["lang"]: s for s in SOURCES if s["ver"] == "srd51" and s.get("out") == "actions"}
check(sorted(action_sources) == ["en", "ru"], f"источники действий 5.1: {sorted(action_sources)}")
actions = {lang: parse_defs((ROOT / s["file"]).read_text(encoding="utf-8"), s["section"], level=s["level"])
           for lang, s in action_sources.items()}
check([d["slug"] for d in actions.get("en", [])] == ACTIONS_51, f"действия 5.1: {[d['slug'] for d in actions.get('en', [])]}")
check([d["name"] for d in actions.get("ru", [])][:3] == ["Атака", "Сотворение заклинания", "Рывок"] and len(actions.get("ru", [])) == 10,
      f"действия 5.1 RU: {[d['name'] for d in actions.get('ru', [])]}")
check(all(d["description_md"] for rows in actions.values() for d in rows), "действие 5.1 без текста")
last = (actions.get("en") or [{}])[-1].get("description_md", "")
check(last.startswith("You normally interact with an object") and "Making an Attack" not in last and "#" not in last,
      f"последнее действие 5.1 не кончается на границе раздела: {last[-80:]!r}")
LEVELS = "## Top\n\nintro\n\n### A\n\none\n\n#### Inner\n\ndeep\n\n### B\n\ntwo\n\n## Next\n\n### C\n\nthree"
check([(d["name"], d["description_md"]) for d in parse_defs(LEVELS, "Top", level=3)] == [("A", "one\n\n#### Inner\n\ndeep"), ("B", "two")],
      f"уровень 3: {parse_defs(LEVELS, 'Top', level=3)}")
check(parse_defs(LEVELS, "Top") == [], "уровень по умолчанию нашёл раздел «## Top»")

if failures:
    print("\n".join(f"✗ {f}" for f in failures))
    sys.exit(1)
print("✓ srd51 fields: монстры, заклинания, магические предметы, оружие, определения свойств, действия боя")
