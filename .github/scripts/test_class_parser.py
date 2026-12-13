#!/usr/bin/env python3
"""Ресурсы classes / subclasses / class-options JSON API (#365, #374): разбор главы класса,
выравнивание RU по EN, резолв таблиц «всегда подготовленных» заклинаний и предусловий-воззваний
в слаги.

Запуск: python3 .github/scripts/test_class_parser.py
"""
import copy
import re
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parents[1]
sys.path.insert(0, str(SCRIPTS))
import config  # noqa: E402
import jsonschema  # noqa: E402
from generate_api import (align_class_options, align_classes, attach_caster_shares, attach_standard_arrays,  # noqa: E402
                          disambiguate_option_slugs, inject_spell_subclasses, resolve_always_prepared,
                          slug_collisions)
from parsers import (parse_caster_shares, parse_class, parse_class_options, parse_spells,  # noqa: E402
                     parse_standard_arrays, parse_subclasses)
from parsers.classes import _weapons, ARMOR_CLASS_GROUPS, ATTACK_KEYS, CANTRIP_PREREQS, COST_UNITS  # noqa: E402
from schemas import _PROF_ARMOR, _PROF_WEAPONS, CLASS_OPTION_SCHEMA, CLASS_SCHEMA, SUBCLASS_SCHEMA  # noqa: E402

failures = []


def eq(name, got, want):
    if got != want:
        failures.append(f"{name}: получили {got!r}, ждали {want!r}")


def read(lang, name):
    return (ROOT / "src/dnd/srd-5.2" / lang / "03_Classes" / name).read_text(encoding="utf-8")


# --- Класс: чародей EN ---------------------------------------------------------------
sorc = parse_class(read("en", "10_Sorcerer.md"), "en")[0]
eq("слаг класса", sorc["slug"], "sorcerer")
eq("кость хитов", sorc["hit_die"], 6)
eq("спасброски", sorc["saving_throws"], ["con", "cha"])
eq("навыки: сколько", sorc["proficiencies"]["skills"]["choose"], 2)
eq("навыки: слаги", sorc["proficiencies"]["skills"]["options"],
   ["arcana", "deception", "insight", "intimidation", "persuasion", "religion"])
eq("доспехи «None» — без категорий", sorc["proficiencies"]["armor"]["categories"], [])
eq("колонки прогрессии", [c["key"] for c in sorc["progression"]["columns"]],
   ["sorcery-points", "cantrips", "prepared-spells"])
eq("строк прогрессии", len(sorc["progression"]["rows"]), 20)
row3 = sorc["progression"]["rows"][2]
eq("прогрессия ур. 3", (row3["level"], row3["proficiency_bonus"], row3["features"],
                        row3["values"], row3["spell_slots"]),
   (3, 2, ["Sorcerer Subclass"], {"sorcery-points": "3", "cantrips": "4", "prepared-spells": "6"},
    [4, 2, 0, 0, 0, 0, 0, 0, 0]))
eq("умения: уровни и имена до 3-го",
   [(f["level"], f["name"]) for f in sorc["features"] if f["level"] <= 3],
   [(1, "Spellcasting"), (1, "Innate Sorcery"), (2, "Font of Magic"), (2, "Metamagic"),
    (3, "Sorcerer Subclass")])
eq("тело умения не захватывает Metamagic Options",
   "Careful Spell" in sorc["features"][-1]["description_md"], False)
eq("заклинательство", sorc["spellcasting"],
   {"feature": "Spellcasting", "level": 1, "ability": "cha", "change_on": "level_up",
    "change_count": "one", "prepare_from": "class_list", "slots": "standard", "short_rest_swap": None})

monk = parse_class(read("en", "06_Monk.md"), "en")[0]
eq("монах: частичное воинское оружие не даёт категорию martial",
   monk["proficiencies"]["weapons"]["categories"], ["simple"])
fighter = parse_class(read("en", "05_Fighter.md"), "en")[0]
eq("воин без заклинательства", fighter["spellcasting"], None)
eq("воин: «Strength or Dexterity» — любая из двух", fighter["primary_ability"]["require"], "any")
eq("монах: «Dexterity and Wisdom» — обе", monk["primary_ability"]["require"], "all")
eq("воин: доспехи", fighter["proficiencies"]["armor"]["categories"],
   ["light", "medium", "heavy", "shield"])
eq("воин: оружие", fighter["proficiencies"]["weapons"]["categories"], ["simple", "martial"])
casting = lambda f: {k: v for k, v in parse_class(read("en", f), "en")[0]["spellcasting"].items()
                     if k in ("change_on", "change_count", "prepare_from", "ability")}
eq("друид: подготовка", casting("04_Druid.md"),
   {"change_on": "long_rest", "change_count": "any", "prepare_from": "class_list", "ability": "wis"})
eq("паладин: подготовка", casting("07_Paladin.md"),
   {"change_on": "long_rest", "change_count": "one", "prepare_from": "class_list", "ability": "cha"})
warlock = parse_class(read("en", "11_Warlock.md"), "en")[0]
eq("колдун: ячейки договора", (warlock["spellcasting"]["slots"],
                                warlock["progression"]["rows"][0]["spell_slots"]), ("pact", None))
eq("волшебник готовит из книги",
   parse_class(read("en", "12_Wizard.md"), "en")[0]["spellcasting"]["prepare_from"], "spellbook")
eq("бард: любые навыки — options null",
   parse_class(read("en", "02_Bard.md"), "en")[0]["proficiencies"]["skills"]["options"], None)

# --- Подкласс: драконье чародейство EN --------------------------------------------------
drac = parse_subclasses(read("en", "10_Sorcerer.md"), "en")
eq("подклассов у чародея", [s["slug"] for s in drac], ["draconic-sorcery"])
eq("класс подкласса", drac[0]["class"], "sorcerer")
eq("умения подкласса", [(f["level"], f["name"]) for f in drac[0]["features"]],
   [(3, "Draconic Resilience"), (3, "Draconic Spells"), (6, "Elemental Affinity"),
    (14, "Dragon Wings"), (18, "Dragon Companion")])
eq("таблица Draconic Spells (имена до резолва)", drac[0]["always_prepared"][0],
   {"level": 3, "spells": ["Alter Self", "Chromatic Orb", "Command", "Dragon's Breath"],
    "choice": None})
land = parse_subclasses(read("en", "04_Druid.md"), "en")[0]
eq("Круг Земли: строки четырёх таблиц-альтернатив с choice",
   sorted({r["choice"]["key"] for r in land["always_prepared"]}),
   ["arid-land", "polar-land", "temperate-land", "tropical-land"])

# --- Живой корпус: выравнивание RU и резолв в слаги -----------------------------------
live = {}
for src in config.SOURCES:
    if src["ver"] != "srd52" or src["type"] not in ("class", "subclass", "spell"):
        continue
    text = (ROOT / "src/dnd" / src["file"]).read_text(encoding="utf-8")
    if src["type"] == "spell":
        key, ents = "spells", parse_spells(text, src["h"], src["lang"], src.get("after"),
                                           config.SKIP_HEADINGS_SPELL)
    elif src["type"] == "class":
        key, ents = "classes", parse_class(text, src["lang"])
    else:
        key, ents = "subclasses", parse_subclasses(text, src["lang"])
    live.setdefault(("srd52", src["lang"], key), []).extend(ents)
pristine = copy.deepcopy(live)

eq("живой корпус: ошибок выравнивания и резолва нет",
   align_classes(live) + resolve_always_prepared(live), [])
for lang in ("en", "ru"):
    subs = {s["slug"]: s for s in live[("srd52", lang, "subclasses")]}
    eq(f"{lang}: draconic-sorcery ур. 3",
       subs["draconic-sorcery"]["always_prepared"][0]["spells"],
       ["alter-self", "chromatic-orb", "command", "dragon-s-breath"])
# Заклинания, всегда подготовленные на уровне класса (#366): умения с именем заклинания.
CLASS_ALWAYS = {
    "bard": [(20, ["power-word-heal", "power-word-kill"])],
    "druid": [(1, ["speak-with-animals"])],
    "paladin": [(2, ["divine-smite"]), (5, ["find-steed"])],
    "ranger": [(1, ["hunter-s-mark"])],
    "warlock": [(9, ["contact-other-plane"])],
}
for lang in ("en", "ru"):
    eq(f"{lang}: always_prepared классов — слаги по уровням, без выбора",
       {c["slug"]: [(r["level"], r["spells"]) for r in c["always_prepared"]]
        for c in live[("srd52", lang, "classes")] if c["always_prepared"]}, CLASS_ALWAYS)
    eq(f"{lang}: choice у класса — null",
       [r["choice"] for c in live[("srd52", lang, "classes")] for r in c["always_prepared"]
        if r["choice"] is not None], [])


ONCE = {"count": 1, "column": None, "recharge": "long-rest"}
CLASS_ALWAYS_OWNERS = {
    "en": {"bard": [("Words of Creation", None)], "druid": [("Druidic", None)],
           "paladin": [("Paladin's Smite", ONCE), ("Faithful Steed", ONCE)],
           "ranger": [("Favored Enemy", {"count": 2, "column": "favored-enemy", "recharge": "long-rest"})],
           "warlock": [("Contact Patron", ONCE)]},
}
eq("en: умение-владелец и бесплатные сотворения строк always_prepared",
   {c["slug"]: [(r["feature"], r["uses"]) for r in c["always_prepared"]]
    for c in live[("srd52", "en", "classes")] if c["always_prepared"]}, CLASS_ALWAYS_OWNERS["en"])
en_names = {c["slug"]: [f["name"] for f in c["features"]] for c in live[("srd52", "en", "classes")]}
for lang in ("en", "ru"):
    eq(f"{lang}: владелец строки — умение класса того же уровня на языке записи",
       [(c["slug"], r["level"]) for c in live[("srd52", lang, "classes")] for r in c["always_prepared"]
        if not any(f["name"] == r["feature"] and f["level"] == r["level"] for f in c["features"])], [])
eq("ru: бесплатные сотворения — копия EN",
   {c["slug"]: [r["uses"] for r in c["always_prepared"]] for c in live[("srd52", "ru", "classes")] if c["always_prepared"]},
   {slug: [u for _, u in rows] for slug, rows in CLASS_ALWAYS_OWNERS["en"].items()})


def class_error(lang, name, old, new):
    text = read(lang, name)
    if old not in text:
        return f"нет фрагмента {old!r}"
    try:
        parse_class(text.replace(old, new), lang)
    except ValueError as err:
        return str(err)
    return None


eq("имя заклинания в незнакомой форме роняет сборку",
   class_error("en", "08_Ranger.md", "You always have the *Hunter's Mark* spell prepared.",
               "You always have *Hunter's Mark* prepared."),
   "Ranger: «Favored Enemy» names an always prepared spell in an unknown form")
eq("RU: имя заклинания в незнакомой форме роняет сборку",
   class_error("ru", "08_Ranger.md", "У вас всегда подготовлено заклинание *Метка охотника*.",
               "У вас всегда есть подготовленное заклинание *Метка охотника*."),
   "Следопыт: «Избранный враг» names an always prepared spell in an unknown form")
UNKNOWN = "Ranger: «Favored Enemy» names an always prepared spell in an unknown form"
MARK = "You always have the *Hunter's Mark* spell prepared."
eq("вторая фраза в том же умении не теряется",
   next(c for c in parse_class(read("en", "08_Ranger.md").replace(
       MARK, MARK + " You also always have the *Alarm* spell prepared."), "en"))["always_prepared"],
   [{"level": 1, "spells": ["Hunter's Mark", "Alarm"], "choice": None, "feature": "Favored Enemy",
     "uses": {"count": 2, "column": "favored-enemy", "recharge": "long-rest"}}])
eq("незнакомая форма рядом со знакомой роняет сборку",
   class_error("en", "08_Ranger.md", MARK, MARK + " You also always have *Alarm* prepared."), UNKNOWN)
eq("обратный порядок слов роняет сборку",
   class_error("en", "08_Ranger.md", MARK, "The *Hunter's Mark* spell is always prepared for you."), UNKNOWN)
eq("форма с заглавной буквы роняет сборку",
   class_error("en", "08_Ranger.md", MARK, "Always have *Hunter's Mark* prepared."), UNKNOWN)
eq("RU: обратный порядок слов роняет сборку",
   class_error("ru", "08_Ranger.md", "У вас всегда подготовлено заклинание *Метка охотника*.",
               "Заклинание *Метка охотника* у вас всегда подготовлено."),
   "Следопыт: «Избранный враг» names an always prepared spell in an unknown form")
FREE_SMITE = "you can cast it without expending a spell slot, but you must finish a Long Rest before you can cast it in this way again"
eq("бесплатное сотворение без числа и без повтора после отдыха роняет сборку",
   class_error("en", "07_Paladin.md", FREE_SMITE, "you can cast it without expending a spell slot"),
   "Paladin: «Paladin's Smite» casts an always prepared spell for free in an unknown form")
eq("бесплатное сотворение без числа роняет сборку, даже с долгим отдыхом",
   class_error("en", "07_Paladin.md", FREE_SMITE, "you can cast it without expending a spell slot. Its magic fades after a Long Rest"),
   "Paladin: «Paladin's Smite» casts an always prepared spell for free in an unknown form")
eq("бесплатное сотворение с числом, но без долгого отдыха роняет сборку",
   class_error("en", "08_Ranger.md", ", and you regain all expended uses of this ability when you finish a Long Rest", ""),
   "Ranger: «Favored Enemy» casts an always prepared spell for free in an unknown form")
eq("бесплатное сотворение «three times» роняет сборку, а не читается как «once»",
   class_error("en", "07_Paladin.md", FREE_SMITE,
               "you can cast it three times without expending a spell slot, once on each turn, and you regain all expended uses when you finish a Long Rest"),
   "Paladin: «Paladin's Smite» casts an always prepared spell for free in an unknown form")
eq("«once» внутри слова не считается числом",
   class_error("en", "07_Paladin.md", FREE_SMITE,
               "you can cast it without expending a spell slot (it needs no Concentration), and you regain the use when you finish a Long Rest"),
   "Paladin: «Paladin's Smite» casts an always prepared spell for free in an unknown form")
eq("долгий отдых из другого абзаца умения не засчитывается",
   class_error("en", "08_Ranger.md", ", and you regain all expended uses of this ability when you finish a Long Rest",
               ". The hunt is long.\n\nYou cannot use it again until a Long Rest"),
   "Ranger: «Favored Enemy» casts an always prepared spell for free in an unknown form")
eq("бесплатное сотворение с коротким отдыхом роняет сборку",
   class_error("en", "07_Paladin.md", FREE_SMITE, FREE_SMITE.replace("a Long Rest", "a Short or Long Rest")),
   "Paladin: «Paladin's Smite» casts an always prepared spell for free in an unknown form")
eq("колонка числа сотворений, которой нет в прогрессии, роняет сборку",
   class_error("en", "08_Ranger.md", "as shown in the Favored Enemy column", "as shown in the Hunted Foe column"),
   "Ranger: «Favored Enemy»: no progression column 'Hunted Foe'")
eq("выбор игрока («those spells») — не строка always_prepared",
   [c for c in live[("srd52", "en", "classes")] if c["slug"] == "wizard"][0]["always_prepared"], [])

bad = copy.deepcopy(pristine)
align_classes(bad)
next(c for c in bad[("srd52", "en", "classes")] if c["slug"] == "ranger")["always_prepared"][0]["spells"][0] = "Hunters Mark"
eq("неизвестное заклинание класса — ошибка сборки с именем",
   any("en/ranger" in e and "«Hunters Mark»" in e for e in resolve_always_prepared(bad)), True)
bad = copy.deepcopy(pristine)
align_classes(bad)
next(c for c in bad[("srd52", "ru", "classes")] if c["name"] == "Паладин")["always_prepared"][1]["spells"][0] = "Божественная кара"
eq("RU-класс с другим заклинанием — ошибка расхождения с EN",
   any("ru/paladin" in e and "≠ EN" in e for e in resolve_always_prepared(bad)), True)
# `spells.subclasses` выводится из `always_prepared` (#367): имя подкласса из ресурса, выбор в скобках.
tagged = copy.deepcopy(live)
inject_spell_subclasses(tagged)
for lang, fireball, aid in (
        ("en", ["Circle of the Land (Arid Land)", "Fiend Patron"], ["Life Domain", "Oath of Devotion"]),
        ("ru", ["Круг Земли (Засушливая земля)", "Покровитель: Исчадие"], ["Домен жизни", "Клятва преданности"])):
    spells = {s["slug"]: s for s in tagged[("srd52", lang, "spells")]}
    eq(f"{lang}: подклассы огненного шара — с типом земли", spells["fireball"]["subclasses"], fireball)
    eq(f"{lang}: подклассы Aid", spells["aid"]["subclasses"], aid)
    eq(f"{lang}: заклинание вне таблиц подклассов — без поля", "subclasses" in spells["acid-arrow"], False)
    granted = {slug for sub in tagged[("srd52", lang, "subclasses")]
               for row in sub["always_prepared"] for slug in row["spells"]}
    eq(f"{lang}: поле стоит ровно у заклинаний из always_prepared",
       {slug for slug, sp in spells.items() if "subclasses" in sp}, granted)
ru_cls = {c["slug"]: c for c in live[("srd52", "ru", "classes")]}
eq("RU чародей: коды из EN, текст свой", (ru_cls["sorcerer"]["name_en"],
                                          ru_cls["sorcerer"]["saving_throws"],
                                          ru_cls["sorcerer"]["spellcasting"]["feature"]),
   ("Sorcerer", ["con", "cha"], "Сотворение заклинаний"))
eq("RU чародей: навыки из EN", ru_cls["sorcerer"]["proficiencies"]["skills"]["options"],
   ["arcana", "deception", "insight", "intimidation", "persuasion", "religion"])
eq("RU воин: require копируется из EN", ru_cls["fighter"]["primary_ability"]["require"], "any")
eq("RU чародей: values ур. 3 по ключам EN-колонок", ru_cls["sorcerer"]["progression"]["rows"][2]["values"],
   {"sorcery-points": "3", "cantrips": "4", "prepared-spells": "6"})

# --- Отказы ---------------------------------------------------------------------------
bad = copy.deepcopy(pristine)
align_classes(bad)
next(s for s in bad[("srd52", "en", "subclasses")]
     if s["slug"] == "draconic-sorcery")["always_prepared"][0]["spells"][0] = "Alter Selff"
errs = resolve_always_prepared(bad)
eq("неизвестное заклинание — ошибка сборки с именем",
   any("«Alter Selff»" in e for e in errs), True)

bad = copy.deepcopy(pristine)
align_classes(bad)
ru_drac = next(s for s in bad[("srd52", "ru", "subclasses")] if s["slug"] == "draconic-sorcery")
ru_drac["always_prepared"][0]["spells"][2] = "Страх"
errs = resolve_always_prepared(bad)
eq("RU-таблица с другим заклинанием — ошибка расхождения с EN",
   any("ru/draconic-sorcery" in e and "≠ EN" in e for e in errs), True)

bad = copy.deepcopy(pristine)
bad[("srd52", "ru", "classes")][0]["features"].pop()
eq("RU-класс с потерянным умением — ошибка структуры",
   any("структура RU" in e for e in align_classes(bad)), True)


def ru_class_mutant(slug, mutate):
    data = copy.deepcopy(pristine)
    en_slugs = [c["slug"] for c in data[("srd52", "en", "classes")]]
    mutate(data[("srd52", "ru", "classes")][en_slugs.index(slug)])
    return any("структура RU" in e for e in align_classes(data))


def drop_column(c):
    c["progression"]["columns"].pop()
    for row in c["progression"]["rows"]:
        row["values"].pop()


eq("RU-класс без колонки прогрессии — ошибка структуры", ru_class_mutant("sorcerer", drop_column), True)
eq("RU-класс без строки always_prepared — ошибка структуры",
   ru_class_mutant("druid", lambda c: c["always_prepared"].clear()), True)
eq("RU-класс без инструментов — ошибка структуры",
   ru_class_mutant("druid", lambda c: c["proficiencies"].update(tools=None)), True)
eq("RU-класс с другой костью хитов — ошибка структуры",
   ru_class_mutant("barbarian", lambda c: c.update(hit_die=10)), True)
eq("RU-класс с другим числом навыков — ошибка структуры",
   ru_class_mutant("rogue", lambda c: c["proficiencies"]["skills"].update(choose=3)), True)
eq("RU-класс с другой ячейкой кругов — ошибка структуры",
   ru_class_mutant("wizard", lambda c: c["progression"]["rows"][4]["spell_slots"].__setitem__(2, 3)), True)
eq("RU-класс с другим бонусом мастерства — ошибка структуры",
   ru_class_mutant("bard", lambda c: c["progression"]["rows"][4].update(proficiency_bonus=2)), True)
eq("RU-класс со сдвинутым уровнем строки — ошибка структуры",
   ru_class_mutant("bard", lambda c: c["progression"]["rows"][4].update(level=6)), True)
eq("RU-класс с лишним умением в строке — ошибка структуры",
   ru_class_mutant("bard", lambda c: c["progression"]["rows"][4]["features"].append("x")), True)
eq("RU-класс с другим числом в колонке — ошибка структуры",
   ru_class_mutant("warlock", lambda c: c["progression"]["rows"][0]["values"].__setitem__(0, "9")), True)
eq("RU-колонка кости «к6» ≡ EN «D6»",
   ru_class_mutant("bard", lambda c: c["progression"]["rows"][0]["values"].__setitem__(0, "к6")), False)

bad = copy.deepcopy(pristine)
bad[("srd52", "ru", "subclasses")][0]["features"].pop()
eq("RU-подкласс с потерянным умением — ошибка структуры",
   any("subclasses: структура RU" in e for e in align_classes(bad)), True)
bad = copy.deepcopy(pristine)
bad[("srd52", "ru", "subclasses")].pop()
eq("RU без одного подкласса — ошибка числа записей",
   any("subclasses: EN" in e and ", RU " in e for e in align_classes(bad)), True)
ru_sorc_text = read("ru", "10_Sorcerer.md").replace("| 4 | 2 | — |", "| 4 | 2 | ? |", 1)
try:
    parse_class(ru_sorc_text, "ru")
    eq("нецифровая ячейка кругов — ValueError", "разобрано", "ValueError")
except ValueError as exc:
    eq("нецифровая ячейка кругов — ValueError с уровнем", "Чародей: progression level 3: spell slot cell '?'" in str(exc), True)

# --- Варианты классовых умений (#374) -------------------------------------------------
CLASS_FILES = sorted(p.name for p in (ROOT / "src/dnd/srd-5.2/en/03_Classes").glob("[01][0-9]_*.md")
                     if not p.name.startswith("00_"))
# Сверка с исходником: число вариантов на главу, посчитанное руками по markdown.
EXPECTED_OPTIONS = {"01_Barbarian.md": 4, "02_Bard.md": 0, "03_Cleric.md": 4, "04_Druid.md": 4,
                    "05_Fighter.md": 0, "06_Monk.md": 3, "07_Paladin.md": 1, "08_Ranger.md": 5,
                    "09_Rogue.md": 7, "10_Sorcerer.md": 10, "11_Warlock.md": 28, "12_Wizard.md": 0}
for lang in ("en", "ru"):
    eq(f"{lang}: вариантов по главам",
       {f: len(parse_class_options(read(lang, f), lang)) for f in CLASS_FILES}, EXPECTED_OPTIONS)


def section_headings(lang, name, title):
    """Независимый счёт: #### внутри раздела «### title» до следующего ###."""
    inside, n = False, 0
    for line in read(lang, name).split("\n"):
        if line.startswith("### "):
            inside = line[4:].strip() == title
        elif inside and line.startswith("#### "):
            n += 1
    return n


eq("воззвания = #### раздела EN", section_headings("en", "11_Warlock.md", "Eldritch Invocation Options"), 28)
eq("воззвания = #### раздела RU", section_headings("ru", "11_Warlock.md", "Опции таинственных воззваний"), 28)
eq("метамагия = #### раздела EN", section_headings("en", "10_Sorcerer.md", "Metamagic Options"), 10)
eq("метамагия = #### раздела RU", section_headings("ru", "10_Sorcerer.md", "Опции Метамагии"), 10)

inv = {o["slug"]: o for o in parse_class_options(read("en", "11_Warlock.md"), "en")}
eq("воззвание: родитель", inv["agonizing-blast"]["feature"],
   {"key": "eldritch-invocations", "name": "Eldritch Invocations", "level": 1})
eq("воззвание: предусловие уровень + заговор", inv["agonizing-blast"]["prerequisites"],
   {"text": "Level 2+ Warlock, a Warlock Cantrip That Deals Damage", "level": 2, "options": [],
    "cantrip": "damage"})
eq("воззвание: заговор с броском атаки", inv["repelling-blast"]["prerequisites"]["cantrip"],
   "damage-attack-roll")
eq("воззвание: предусловие-воззвание (имя до резолва)",
   inv["devouring-blade"]["prerequisites"]["options"], ["Thirsting Blade"])
eq("воззвание без предусловия", inv["armor-of-shadows"]["prerequisites"], None)
eq("повторяемые воззвания", sorted(s for s, o in inv.items() if o["repeatable"]),
   ["agonizing-blast", "eldritch-spear", "lessons-of-the-first-ones", "repelling-blast"])
eq("строка предусловия не дублируется в описании",
   any("Prerequisite" in o["description_md"] for o in inv.values()), False)
eq("абзац Repeatable остаётся в описании",
   "**Repeatable.**" in inv["agonizing-blast"]["description_md"], True)
eq("воззвания учатся (learned), без стоимости",
   {(o["selection"], o["cost"] is None) for o in inv.values()}, {("learned", True)})

meta = {o["slug"]: o for o in parse_class_options(read("en", "10_Sorcerer.md"), "en")}
eq("метамагия: родитель ур. 2", meta["careful-spell"]["feature"],
   {"key": "metamagic", "name": "Metamagic", "level": 2})
eq("метамагия: стоимость 2 очка", meta["heightened-spell"]["cost"],
   {"text": "2 Sorcery Points", "amount": 2, "unit": "sorcery-point"})
eq("метамагия: стоимость по вариантам",
   sorted((s, o["cost"]["amount"]) for s, o in meta.items() if o["cost"]["amount"] != 1),
   [("heightened-spell", 2), ("quickened-spell", 2)])
eq("строка стоимости не дублируется в описании",
   any("Cost:" in o["description_md"] for o in meta.values()), False)

rogue = {o["slug"]: o for o in parse_class_options(read("en", "09_Rogue.md"), "en")}
eq("Cunning Strike: стоимость в костях Скрытой атаки", rogue["knock-out"]["cost"],
   {"text": "6d6", "amount": 6, "unit": "sneak-attack-die"})
eq("Cunning Strike: имя без «(Cost: …)»", rogue["poison"]["name"], "Poison")
eq("абзац-продолжение остаётся у варианта", "Poisoner's Kit" in rogue["poison"]["description_md"], True)
eq("Devious Strikes пополняет Cunning Strike", (rogue["daze"]["feature"]["key"], rogue["daze"]["granted_by"]),
   ("cunning-strike", {"key": "devious-strikes", "name": "Devious Strikes", "level": 14}))
eq("Supreme Sneak: курсивный вариант подкласса Thief",
   (rogue["stealth-attack"]["subclass"], rogue["stealth-attack"]["feature"]["key"],
    rogue["stealth-attack"]["granted_by"]["key"], rogue["stealth-attack"]["cost"]["amount"]),
   ("thief", "cunning-strike", "supreme-sneak", 1))
eq("Cunning Strike выбирается при применении", {o["selection"] for o in rogue.values()}, {"on_use"})

barb = {o["slug"]: o for o in parse_class_options(read("en", "01_Barbarian.md"), "en")}
eq("Brutal Strike: «of your choice» вне фразы-маркера — всё равно on_use",
   {o["selection"] for o in barb.values()}, {"on_use"})
eq("Improved Brutal Strike пополняет Brutal Strike",
   (barb["sundering-blow"]["feature"]["key"], barb["sundering-blow"]["granted_by"]["key"]),
   ("brutal-strike", "improved-brutal-strike"))
cleric = parse_class_options(read("en", "03_Cleric.md"), "en")
eq("жрец: варианты и родители", [(o["slug"], o["feature"]["key"], o["selection"]) for o in cleric],
   [("protector", "divine-order", "learned"), ("thaumaturge", "divine-order", "learned"),
    ("divine-strike", "blessed-strikes", "learned"), ("potent-spellcasting", "blessed-strikes", "learned")])
hunter = parse_class_options(read("en", "08_Ranger.md"), "en")
eq("следопыт: варианты подкласса Hunter и Druidic Warrior класса",
   {(o["subclass"], o["feature"]["key"]) for o in hunter},
   {(None, "fighting-style"), ("hunter", "hunter-s-prey"), ("hunter", "defensive-tactics")})
paladin = parse_class_options(read("en", "07_Paladin.md"), "en")
eq("паладин: Blessed Warrior — альтернатива черте Fighting Style",
   [(o["slug"], o["feature"], o["selection"], o["cost"], o["prerequisites"]) for o in paladin],
   [("blessed-warrior", {"key": "fighting-style", "name": "Fighting Style", "level": 2},
     "learned", None, None)])
eq("Druidic Warrior: learned", [o["selection"] for o in hunter if o["slug"] == "druidic-warrior"],
   ["learned"])
monk = parse_class_options(read("en", "06_Monk.md"), "en")
eq("монах: Open Hand Technique при применении", [(o["slug"], o["subclass"], o["selection"]) for o in monk],
   [(s, "warrior-of-the-open-hand", "on_use") for s in ("addle", "push", "topple")])
eq("Fast Hands («one of the following.») — не список вариантов",
   any(o["feature"]["key"] == "fast-hands" for o in rogue.values()), False)

rogue_two_bases = read("en", "09_Rogue.md").replace(
    "#### Level 14: Devious Strikes",
    "#### Level 13: Shadow Tricks\n\nYou gain one of the following options of your choice.\n\n"
    "**Gloom.** You see in the dark.\n\n#### Level 14: Devious Strikes", 1)
daze = next(o for o in parse_class_options(rogue_two_bases, "en") if o["slug"] == "daze")
eq("расширение ищет базу по имени, а не последнюю в главе",
   (daze["feature"]["key"], daze["selection"]), ("cunning-strike", "on_use"))

for bad_text, label in (
        (read("en", "10_Sorcerer.md").replace("*Cost: 2 Sorcery Points*", "*Cost: 2 Focus Points*", 1),
         "unknown option cost '2 Focus Points'"),
        (read("en", "11_Warlock.md").replace("Level 15+ Warlock*", "Level 15+ Warlock, Elf*", 1),
         "unknown prerequisite 'Elf'"),
        (read("en", "11_Warlock.md").replace('"Eldritch Invocation Options"', '"Invocation List"', 1),
         "no feature refers to section 'Eldritch Invocation Options'"),
        (read("en", "09_Rogue.md").replace("now among your Cunning Strike options",
                                           "now among your Trickery options", 1),
         "'Devious Strikes' extends no earlier option list")):
    try:
        parse_class_options(bad_text, "en")
        eq(f"{label} — ValueError", "разобрано", "ValueError")
    except ValueError as exc:
        eq(f"{label} — ValueError", label in str(exc), True)

eq("перечисления схемы = перечисления парсера",
   (CLASS_OPTION_SCHEMA["properties"]["cost"]["anyOf"][1]["properties"]["unit"]["enum"],
    CLASS_OPTION_SCHEMA["properties"]["prerequisites"]["anyOf"][1]["properties"]["cantrip"]["enum"]),
   (list(COST_UNITS), [None, *CANTRIP_PREREQS]))

opts = {}
for src in config.SOURCES:
    if src["ver"] == "srd52" and src["type"] == "class_option":
        text = (ROOT / "src/dnd" / src["file"]).read_text(encoding="utf-8")
        opts.setdefault(("srd52", src["lang"], "class-options"), []).extend(
            parse_class_options(text, src["lang"]))
opts_pristine = copy.deepcopy(opts)
eq("живой корпус: 66 вариантов в EN и RU",
   [len(opts[("srd52", lang, "class-options")]) for lang in ("en", "ru")], [66, 66])
disambiguate_option_slugs(opts)
eq("живой корпус: выравнивание вариантов без ошибок", align_class_options(opts), [])
eq("живой корпус: слаги вариантов уникальны", slug_collisions(opts, "dnd"), [])
for lang in ("en", "ru"):
    by = {o["slug"]: o for o in opts[("srd52", lang, "class-options")]}
    eq(f"{lang}: одноимённые варианты — с префиксом класса, прочие — нет",
       sorted(s for s in by if "potent-spellcasting" in s) + [s for s in ("primal-strike",) if s in by],
       ["cleric-potent-spellcasting", "druid-potent-spellcasting", "primal-strike"])
    eq(f"{lang}: предусловие-воззвание резолвится в слаг",
       by["devouring-blade"]["prerequisites"]["options"], ["thirsting-blade"])
ru_opt = {o["slug"]: o for o in opts[("srd52", "ru", "class-options")]}
eq("RU воззвание: коды из EN, текст свой",
   (ru_opt["agonizing-blast"]["name"], ru_opt["agonizing-blast"]["name_en"],
    ru_opt["agonizing-blast"]["feature"], ru_opt["agonizing-blast"]["prerequisites"]),
   ("Мучительный заряд", "Agonizing Blast",
    {"key": "eldritch-invocations", "name": "Таинственные воззвания", "level": 1},
    {"text": "Колдун 2-го уровня или выше, заговор колдуна, наносящий урон", "level": 2,
     "options": [], "cantrip": "damage"}))
eq("RU Eldritch Spear: RU-текст с дистанцией, код — из EN",
   (ru_opt["eldritch-spear"]["prerequisites"]["text"].endswith("с дистанцией 10+ футов"),
    ru_opt["eldritch-spear"]["prerequisites"]["cantrip"]), (True, "damage"))
eq("RU Devious Strikes: granted_by со своим именем и ключом EN", ru_opt["daze"]["granted_by"],
   {"key": "devious-strikes", "name": "Коварные удары", "level": 14})
eq("RU: класс и подкласс из EN",
   [(ru_opt[s]["class"], ru_opt[s]["subclass"]) for s in ("stealth-attack", "colossus-slayer", "addle", "poison")],
   [("rogue", "thief"), ("ranger", "hunter"), ("monk", "warrior-of-the-open-hand"), ("rogue", None)])
eq("RU Blessed Warrior: своё имя и родитель, ключ из EN",
   (ru_opt["blessed-warrior"]["name"], ru_opt["blessed-warrior"]["feature"]),
   ("Благословенный воин", {"key": "fighting-style", "name": "Боевой стиль", "level": 2}))
eq("RU стоимость метамагии своя, единица общая", ru_opt["heightened-spell"]["cost"],
   {"text": "2 очка чародейства", "amount": 2, "unit": "sorcery-point"})


def options_errors(mutate):
    data = copy.deepcopy(opts_pristine)
    mutate(data)
    disambiguate_option_slugs(data)
    return align_class_options(data)


def ru_option_mutant(name, mutate):
    def go(d):
        mutate(next(o for o in d[("srd52", "ru", "class-options")] if o["name"] == name))
    return any("class-options: структура RU" in e for e in options_errors(go))


# По мутации на каждую компоненту формы (_option_shape): уровень родителя и источника,
# selection, стоимость, repeatable, наличие предусловия.
for label, name, mutate in (
        ("уровень родителя", "Яд", lambda o: o["feature"].update(level=6)),
        ("уровень granted_by", "Нокаут", lambda o: o["granted_by"].update(level=13)),
        ("selection", "Яд", lambda o: o.update(selection="learned")),
        ("стоимость", "Усложнённое заклинание", lambda o: o["cost"].update(amount=9)),
        ("единица стоимости", "Яд", lambda o: o["cost"].update(unit="sorcery-point")),
        ("repeatable", "Мучительный заряд", lambda o: o.update(repeatable=False)),
        ("пропало предусловие", "Мучительный заряд", lambda o: o.update(prerequisites=None))):
    eq(f"RU-вариант: другой {label} — ошибка структуры", ru_option_mutant(name, mutate), True)
eq("RU без одного варианта — ошибка числа записей",
   any("class-options: EN 66, RU 65" in e for e in options_errors(
       lambda d: d[("srd52", "ru", "class-options")].pop())), True)
eq("неизвестное воззвание в предусловии — ошибка сборки с именем",
   any("«Thirsting Bladee»" in e for e in options_errors(
       lambda d: next(o for o in d[("srd52", "en", "class-options")] if o["slug"] == "devouring-blade")
       ["prerequisites"]["options"].__setitem__(0, "Thirsting Bladee"))), True)
dup = copy.deepcopy(opts)
dup[("srd52", "en", "class-options")][1]["slug"] = dup[("srd52", "en", "class-options")][0]["slug"]
eq("дубль слага внутри ресурса — ошибка сборки",
   any("class-options: слаг" in e for e in slug_collisions(dup, "dnd")), True)

# --- Владения второго класса (#414) ---------------------------------------------------
RANGER_SKILLS = ["animal-handling", "athletics", "insight", "investigation", "nature", "perception",
                 "stealth", "survival"]
ROGUE_SKILLS = ["acrobatics", "athletics", "deception", "insight", "intimidation", "investigation",
                "perception", "persuasion", "sleight-of-hand", "stealth"]
# класс: (оружие, доспехи, навык: None — нет / "any" / список класса, инструмент)
MULTICLASS = {
    "barbarian": (["martial"], ["shield"], None, False),
    "bard": ([], ["light"], "any", True),
    "cleric": ([], ["light", "medium", "shield"], None, False),
    "druid": ([], ["light", "shield"], None, False),
    "fighter": (["martial"], ["light", "medium", "shield"], None, False),
    "monk": ([], [], None, False),
    "paladin": (["martial"], ["light", "medium", "shield"], None, False),
    "ranger": (["martial"], ["light", "medium", "shield"], RANGER_SKILLS, False),
    "rogue": ([], ["light"], ROGUE_SKILLS, True),
    "sorcerer": ([], [], None, False),
    "warlock": ([], ["light"], None, False),
    "wizard": ([], [], None, False),
}


def multiclass_row(c):
    m = c["multiclass"]
    skills = None if m["skills"] is None else (m["skills"]["options"] or "any")
    return (m["weapons"]["categories"], m["armor"]["categories"], skills, m["tools"] is not None)


for lang in ("en", "ru"):
    got = {c["slug"]: multiclass_row(c) for c in live[("srd52", lang, "classes")]}
    eq(f"{lang}: владения второго класса у 12 классов", got, MULTICLASS)
    for c in live[("srd52", lang, "classes")]:
        m = c["multiclass"]
        if lang == "ru":  # текст свой, категории из EN
            eq(f"ru/{c['slug']}: пустое владение — пустой текст",
               [bool(m[k]["text"]) for k in ("weapons", "armor")],
               [bool(m[k]["categories"]) for k in ("weapons", "armor")])
        if m["skills"]:
            eq(f"{lang}/{c['slug']}: один навык", m["skills"]["choose"], 1)
eq("EN плут: инструмент текстом и слагом", {c["slug"]: c for c in live[("srd52", "en", "classes")]}
   ["rogue"]["multiclass"]["tools"], {"text": "proficiency with Thieves' Tools", "slug": "thieves-tools"})
eq("слаги инструментов классов: названный — слагом, на выбор — null; RU из EN",
   {lang: {c["slug"]: [c[k]["tools"]["slug"] if c[k]["tools"] else "-" for k in ("proficiencies", "multiclass")]
           for c in live[("srd52", lang, "classes")] if c["proficiencies"]["tools"] or c["multiclass"]["tools"]}
    for lang in ("en", "ru")},
   {lang: {"bard": [None, None], "druid": ["herbalism-kit", "-"], "monk": [None, "-"],
           "rogue": ["thieves-tools", "thieves-tools"]} for lang in ("en", "ru")})
eq("RU жрец: «а также щитами» — один фрагмент доспехов", ru_cls["cleric"]["multiclass"]["armor"]["text"],
   "владение Лёгкими и Средними доспехами, а также щитами")
eq("RU следопыт: текст свой, навыки из EN", (ru_cls["ranger"]["multiclass"]["skills"]["text"],
                                           ru_cls["ranger"]["multiclass"]["skills"]["options"]),
   ("владение одним навыком на ваш выбор из списка навыков следопыта", RANGER_SKILLS))


def multiclass_error(lang, name, old, new):
    text = read(lang, name)
    if old not in text:
        return f"нет фрагмента {old!r}"
    try:
        parse_class(text.replace(old, new), lang)
    except ValueError as err:
        return str(err)
    return None


eq("незнакомый фрагмент строки мультикласса роняет сборку",
   multiclass_error("en", "05_Fighter.md", "proficiency with Martial weapons, and training",
                    "proficiency with Martial weapons, proficiency with Firearms, and training"),
   "Fighter: unknown multiclass trait 'proficiency with Firearms'")
eq("RU: незнакомый фрагмент роняет сборку",
   multiclass_error("ru", "01_Barbarian.md", "владение воинским оружием и владение щитами",
                    "владение воинским оружием, владение огнестрельным оружием и владение щитами"),
   "Варвар: unknown multiclass trait 'владение огнестрельным оружием'")
eq("повтор вида владения роняет сборку со своей причиной",
   multiclass_error("en", "01_Barbarian.md", "proficiency with Martial weapons",
                    "proficiency with Martial weapons, proficiency with Martial weapons"),
   "Barbarian: second multiclass weapons trait 'proficiency with Martial weapons'")
eq("строка мультикласса без кости хитов роняет сборку",
   multiclass_error("en", "05_Fighter.md", "Hit Point Die, proficiency with Martial weapons",
                    "proficiency with Martial weapons")[:46],
   "Fighter: multiclass line without the hit die: ")
eq("строка без двоеточия с владением роняет сборку",
   multiclass_error("en", "06_Monk.md", "Gain the Hit Point Die trait from",
                    "Gain the Hit Point Die trait and proficiency with Firearms from")[:31],
   "Monk: unknown multiclass line: ")
eq("RU: строка без двоеточия с владением роняет сборку",
   multiclass_error("ru", "12_Wizard.md", "Получите Кость Хитов из таблицы",
                    "Получите Кость Хитов и владение щитами из таблицы")[:36],
   "Волшебник: unknown multiclass line: ")
eq("доспехи без известной категории роняют сборку",
   multiclass_error("en", "11_Warlock.md", "training with Light armor.", "training with Spiked armor."),
   "Warlock: unknown armor proficiency fragment 'spiked' in 'training with Spiked armor'")
eq("доспехи без категории роняют сборку своей причиной",
   multiclass_error("en", "11_Warlock.md", "training with Light armor.", "training with armor."),
   "Warlock: no armor category in 'training with armor'")
# --- Категории и other владений доспехами и оружием (#531) -----------------------------
# класс: (other у proficiencies.weapons EN, у RU); во всех остальных 3 объектах other == "".
PARTIAL_WEAPONS = {
    "monk": ("Martial weapons that have the Light property", "воинское оружие со свойством Лёгкое"),
    "rogue": ("Martial weapons that have the Finesse or Light property",
              "воинское оружие со свойством Фехтовальное или Лёгкое"),
}
# класс: (категории доспехов, категории оружия) в proficiencies
STARTING = {
    "barbarian": (["light", "medium", "shield"], ["simple", "martial"]),
    "bard": (["light"], ["simple"]),
    "cleric": (["light", "medium", "shield"], ["simple"]),
    "druid": (["light", "shield"], ["simple"]),
    "fighter": (["light", "medium", "heavy", "shield"], ["simple", "martial"]),
    "monk": ([], ["simple"]),
    "paladin": (["light", "medium", "heavy", "shield"], ["simple", "martial"]),
    "ranger": (["light", "medium", "shield"], ["simple", "martial"]),
    "rogue": (["light"], ["simple"]),
    "sorcerer": ([], ["simple"]),
    "warlock": (["light"], ["simple"]),
    "wizard": ([], ["simple"]),
}
by_lang = {lang: {c["slug"]: c for c in live[("srd52", lang, "classes")]} for lang in ("en", "ru")}
eq("12 классов в обоих языках", (sorted(by_lang["en"]), sorted(by_lang["ru"])), (sorted(STARTING),) * 2)
for slug in STARTING:
    for i, lang in enumerate(("en", "ru")):
        c = by_lang[lang][slug]
        for owner in ("proficiencies", "multiclass"):
            for kind in ("armor", "weapons"):
                obj = c[owner][kind]
                tag = f"{lang}/{slug}/{owner}.{kind}"
                eq(f"{tag}: категории как у EN", obj["categories"], by_lang["en"][slug][owner][kind]["categories"])
                want = PARTIAL_WEAPONS[slug][i] if slug in PARTIAL_WEAPONS and (owner, kind) == ("proficiencies", "weapons") else ""
                eq(f"{tag}: other", obj["other"], want)
                eq(f"{tag}: other — часть text", obj["other"] in obj["text"], True)
                if lang == "ru":
                    eq(f"{tag}: other без латиницы", re.search("[A-Za-z]", obj["other"]), None)
        eq(f"{lang}/{slug}: категории владений класса",
           (c["proficiencies"]["armor"]["categories"], c["proficiencies"]["weapons"]["categories"]), STARTING[slug])
eq("other у RU-монаха — из RU-записи, не из EN",
   by_lang["ru"]["monk"]["proficiencies"]["weapons"]["other"] != by_lang["en"]["monk"]["proficiencies"]["weapons"]["other"], True)
eq("RU жрец: «Лёгкие и Средние доспехи, щиты» покрыто целиком",
   by_lang["ru"]["cleric"]["proficiencies"]["armor"]["other"], "")
# text не тронут: старые клиенты Table читают его.
eq("text: монах EN", by_lang["en"]["monk"]["proficiencies"]["weapons"]["text"],
   "Simple weapons and Martial weapons that have the Light property")
eq("text: монах RU", by_lang["ru"]["monk"]["proficiencies"]["weapons"]["text"],
   "Простое оружие и воинское оружие со свойством Лёгкое")
for lang in ("en", "ru"):
    for c in live[("srd52", lang, "classes")]:
        for owner in ("proficiencies", "multiclass"):
            jsonschema.validate(c[owner]["armor"], _PROF_ARMOR)
            jsonschema.validate(c[owner]["weapons"], _PROF_WEAPONS)


def proficiency_split_errors(mutate):
    data = copy.deepcopy(pristine)
    en_slugs = [c["slug"] for c in data[("srd52", "en", "classes")]]
    mutate(data[("srd52", "ru", "classes")][en_slugs.index("monk")])
    return [e for e in align_classes(data) if "RU «Монах»" in e]


eq("RU-класс с другими категориями оружия — ошибка сборки с именем класса",
   [e.split(" RU ")[0] for e in proficiency_split_errors(
       lambda c: c["proficiencies"]["weapons"].update(categories=["simple", "martial"]))],
   ["srd52/classes: proficiencies.weapons"])
eq("RU-класс с другими категориями доспехов в multiclass — ошибка сборки",
   len(proficiency_split_errors(lambda c: c["multiclass"]["armor"].update(categories=["shield"]))), 1)
eq("RU-класс с другими категориями multiclass.weapons — ошибка сборки",
   len(proficiency_split_errors(lambda c: c["multiclass"]["weapons"].update(categories=["martial"]))), 1)
eq("RU-класс с другими категориями proficiencies.armor — ошибка сборки",
   len(proficiency_split_errors(lambda c: c["proficiencies"]["armor"].update(categories=["light"]))), 1)
eq("RU-класс без other при непустом EN other — ошибка сборки",
   len(proficiency_split_errors(lambda c: c["proficiencies"]["weapons"].update(other=""))), 1)
eq("RU-класс с other при пустом EN other — ошибка сборки",
   len(proficiency_split_errors(lambda c: c["multiclass"]["weapons"].update(other="воинское оружие со свойством Лёгкое"))), 1)
bad = copy.deepcopy(pristine)
bad[("srd52", "en", "classes")].pop()
eq("класс без EN-пары — ошибка числа записей", any("classes: EN" in e for e in align_classes(bad)), True)

eq("категории оружия идут в порядке simple, martial при любом порядке в тексте",
   (_weapons("Martial weapons and Simple weapons", "en", "X")["categories"],
    _weapons("воинское оружие и простое оружие", "ru", "X")["categories"]),
   (["simple", "martial"], ["simple", "martial"]))
eq("EN: незнакомый фрагмент оружия роняет сборку",
   multiclass_error("en", "06_Monk.md", "Simple weapons and Martial weapons that have the Light property",
                    "Simple weapons and Firearms"),
   "Monk: unknown weapon proficiency fragment 'Firearms' in 'Simple weapons and Firearms'")
eq("RU: незнакомый фрагмент оружия роняет сборку",
   multiclass_error("ru", "06_Monk.md", "Простое оружие и воинское оружие со свойством Лёгкое",
                    "Простое оружие и огнестрельное оружие"),
   "Монах: unknown weapon proficiency fragment 'огнестрельное оружие' in 'Простое оружие и огнестрельное оружие'")
eq("два частичных фрагмента оружия роняют сборку",
   multiclass_error("en", "06_Monk.md", "Martial weapons that have the Light property",
                    "Martial weapons that have the Light property and Martial weapons that have the Reach property"),
   "Monk: second partial weapon fragment 'Martial weapons that have the Reach property' in "
   "'Simple weapons and Martial weapons that have the Light property and Martial weapons that have the Reach property'")
eq("EN: незнакомое слово в доспехах роняет сборку",
   multiclass_error("en", "05_Fighter.md", "Light, Medium, and Heavy armor and Shields",
                    "Light, Medium, and Heavy armor and Shields except Plate"),
   "Fighter: unknown armor proficiency fragment 'except plate' in 'Light, Medium, and Heavy armor and Shields except Plate'")
eq("RU: незнакомое слово в доспехах роняет сборку",
   multiclass_error("ru", "05_Fighter.md", "Лёгкие, Средние и Тяжёлые доспехи, щиты",
                    "Лёгкие, Средние и Тяжёлые доспехи, щиты, кроме латных"),
   "Воин: unknown armor proficiency fragment 'кроме латных' in 'Лёгкие, Средние и Тяжёлые доспехи, щиты, кроме латных'")

eq("класс без раздела мультикласса роняет сборку",
   multiclass_error("en", "12_Wizard.md", "#### As a Multiclass Character", "#### As a Second Class"),
   "Wizard: no «As a Multiclass Character» line")
eq("RU-класс с лишним владением мультикласса — ошибка структуры",
   ru_class_mutant("monk", lambda c: c["multiclass"]["armor"].update(text="владение щитами")), True)
eq("RU-класс без навыка мультикласса — ошибка структуры",
   ru_class_mutant("ranger", lambda c: c["multiclass"].update(skills=None)), True)
eq("RU-класс без инструмента мультикласса — ошибка структуры",
   ru_class_mutant("bard", lambda c: c["multiclass"].update(tools=None)), True)
eq("RU-класс без оружия мультикласса — ошибка структуры",
   ru_class_mutant("fighter", lambda c: c["multiclass"]["weapons"].update(text="")), True)
eq("RU-класс с любым навыком вместо навыка из списка — ошибка структуры",
   ru_class_mutant("ranger", lambda c: c["multiclass"]["skills"].update(
       text="владение одним навыком по вашему выбору")), True)

# --- Доля заклинателя в ячейках мультикласса (#477) ----------------------------------
CREATION = (ROOT / "src/dnd" / config.MULTICLASS_RULES["srd52"]).read_text(encoding="utf-8")
SHARES = parse_caster_shares(CREATION)
eq("доли из правила Spell Slots мультикласса", SHARES,
   {"Bard": "full", "Cleric": "full", "Druid": "full", "Sorcerer": "full", "Wizard": "full",
    "Paladin": "half", "Ranger": "half"})


def share_error(old, new):
    if old not in CREATION:
        return f"нет фрагмента {old!r}"
    try:
        parse_caster_shares(CREATION.replace(old, new))
    except Exception as err:
        return str(err)
    return None


eq("правило без строки половинных заклинателей роняет сборку",
   share_error("- Half your levels (round up) in the", "- Half your levels, rounded up, in the"),
   "multiclass Spell Slots: 0 «half» lines")


# Языки и бонусы урона пишет attach_choices (choices.py) — после разбора.
NO_MECHANICS = {"languages": [], "damage_bonuses": []}


ARRAYS = parse_standard_arrays(CREATION)


def with_casters(data):
    errors = attach_caster_shares(data, {"srd52": SHARES}) + attach_standard_arrays(data, {"srd52": ARRAYS})
    return errors + align_classes(data)


cast = copy.deepcopy(pristine)
eq("живой корпус: доли без ошибок", with_casters(cast), [])
CASTERS = {"bard": "full", "cleric": "full", "druid": "full", "paladin": "half", "ranger": "half",
           "sorcerer": "full", "warlock": "pact", "wizard": "full"}
for lang in ("en", "ru"):
    eq(f"{lang}: caster у заклинающих классов", {c["slug"]: c["spellcasting"].get("caster")
                                                 for c in cast[("srd52", lang, "classes")] if c["spellcasting"]},
       CASTERS)
    eq(f"{lang}: живые классы проходят схему",
       [c["slug"] for c in cast[("srd52", lang, "classes")] if not jsonschema.Draft7Validator(CLASS_SCHEMA).is_valid(
           {**c, "choices": [], "multiclass": {**c["multiclass"], "choices": []},
            "features": [{**f, "choices": [], **NO_MECHANICS} for f in c["features"]]})], [])
    eq(f"{lang}: в SRD 5.2.1 нет подкласса-заклинателя",
       [s["slug"] for s in cast[("srd52", lang, "subclasses")] if s["spellcasting"] is not None], [])


def caster_errors(mutate, shares=SHARES):
    data = copy.deepcopy(pristine)
    mutate({c["slug"]: c for c in data[("srd52", "en", "classes")]})
    return attach_caster_shares(data, {"srd52": shares})


eq("заклинающий класс вне правила Spell Slots — ошибка",
   caster_errors(lambda c: None, {k: v for k, v in SHARES.items() if k != "Ranger"}),
   ["srd52: «Ranger» casts but the multiclass Spell Slots rule omits it"])
eq("класс без заклинательства в правиле — ошибка",
   caster_errors(lambda c: None, {**SHARES, "Fighter": "full"}),
   ["srd52: «Fighter» counts toward multiclass slots but has no Spellcasting"])
eq("колдун в правиле Spell Slots — ошибка",
   caster_errors(lambda c: None, {**SHARES, "Warlock": "full"}),
   ["srd52: «Warlock» has Pact Magic slots and a «full» share"])
eq("неизвестное имя класса в правиле — ошибка",
   caster_errors(lambda c: None, {**SHARES, "Artificer": "half"}),
   ["srd52: multiclass Spell Slots names unknown class «Artificer»"])
eq("ячейки договора у класса из правила — ошибка",
   caster_errors(lambda c: c["wizard"]["spellcasting"].update(slots="pact")),
   ["srd52: «Wizard» has Pact Magic slots and a «full» share"])

wizard = next(c for c in cast[("srd52", "en", "classes")] if c["slug"] == "wizard")
warlock_c = next(c for c in cast[("srd52", "en", "classes")] if c["slug"] == "warlock")
casting_ok = lambda sc: jsonschema.Draft7Validator(CLASS_SCHEMA["properties"]["spellcasting"]).is_valid(sc)
eq("схема: pact без slots: pact отклонён", casting_ok({**wizard["spellcasting"], "caster": "pact"}), False)
eq("схема: slots: pact с долей full отклонён", casting_ok({**warlock_c["spellcasting"], "caster": "full"}), False)
eq("схема: без caster отклонён",
   casting_ok({k: v for k, v in wizard["spellcasting"].items() if k != "caster"}), False)
eq("схема: third у класса отклонён", casting_ok({**wizard["spellcasting"], "caster": "third"}), False)
eq("схема: живые доли приняты", (casting_ok(wizard["spellcasting"]), casting_ok(warlock_c["spellcasting"])),
   (True, True))

# Подкласс со своим Spellcasting: в SRD 5.2.1 такого нет, поэтому глава с подставленным умением.
CASTING_FEATURE = (
    "#### Level 3: Spellcasting\n\nYou learn to cast spells.\n\n"
    "**Spellcasting Ability.** Intelligence is your spellcasting ability for these spells.\n\n"
    "**Changing Your Prepared Spells.** Whenever you gain a Fighter level, you can replace one spell.\n\n")
fighter_text = read("en", "05_Fighter.md")
champ_at = fighter_text.index("#### Level 3:", fighter_text.index("Fighter Subclass: Champion"))
champ = parse_subclasses(fighter_text[:champ_at] + CASTING_FEATURE + fighter_text[champ_at:], "en")[0]
eq("подкласс со Spellcasting — доля third", champ["spellcasting"],
   {"feature": "Spellcasting", "level": 3, "ability": "int", "change_on": "level_up", "change_count": "one",
    "prepare_from": "class_list", "slots": "standard", "short_rest_swap": None, "caster": "third"})
sub_ok = lambda sc: jsonschema.Draft7Validator(SUBCLASS_SCHEMA["properties"]["spellcasting"]).is_valid(sc)
eq("схема подкласса: third принят, full отклонён",
   (sub_ok(champ["spellcasting"]), sub_ok({**champ["spellcasting"], "caster": "full"})), (True, False))
sub_data = copy.deepcopy(pristine)
en_subs = sub_data[("srd52", "en", "subclasses")]
champ_i = next(i for i, s in enumerate(en_subs) if s["slug"] == "champion")
en_subs[champ_i]["spellcasting"] = {**champ["spellcasting"], "feature": en_subs[champ_i]["features"][0]["name"]}
eq("RU-подкласс: выравнивание без ошибок", align_classes(sub_data), [])
ru_champ = sub_data[("srd52", "ru", "subclasses")][champ_i]
eq("RU-подкласс: caster из EN, имя умения своё",
   ru_champ["spellcasting"] and (ru_champ["spellcasting"]["caster"], ru_champ["spellcasting"]["feature"]),
   ("third", ru_champ["features"][0]["name"]))

# --- Memorize Spell: замена подготовленного заклинания на коротком отдыхе (#491) -------------
MEMORIZE = {"feature": "Memorize Spell", "level": 5, "count": "one", "min_spell_level": 1}
eq("волшебник: short_rest_swap из Memorize Spell",
   parse_class(read("en", "12_Wizard.md"), "en")[0]["spellcasting"]["short_rest_swap"], MEMORIZE)
for lang in ("en", "ru"):
    eq(f"{lang}: short_rest_swap только у волшебника",
       {c["slug"]: c["spellcasting"]["short_rest_swap"]["level"] for c in cast[("srd52", lang, "classes")]
        if c["spellcasting"] and c["spellcasting"]["short_rest_swap"]}, {"wizard": 5})
ru_wiz = next(c for c in cast[("srd52", "ru", "classes")] if c["slug"] == "wizard")["spellcasting"]["short_rest_swap"]
eq("RU: short_rest_swap — имя умения своё, числа из EN",
   ru_wiz, {**MEMORIZE, "feature": "Запоминание заклинания"})
MEMO = "Whenever you finish a Short Rest, you can study your spellbook and replace one of the level 1+ Wizard spells"
eq("замена на коротком отдыхе в незнакомой форме роняет сборку",
   class_error("en", "12_Wizard.md", MEMO,
               "After a Short Rest, you can study your spellbook and replace one of the level 1+ Wizard spells"),
   "«Memorize Spell»: a short-rest swap of prepared spells in an unknown form")
eq("схема: spellcasting без short_rest_swap отклонён",
   casting_ok({k: v for k, v in wizard["spellcasting"].items() if k != "short_rest_swap"}), False)
eq("схема: short_rest_swap без круга отклонён",
   casting_ok({**wizard["spellcasting"], "short_rest_swap": {k: v for k, v in MEMORIZE.items() if k != "min_spell_level"}}),
   False)

# --- Прибавки характеристик без выбора (#479) -----------------------------------------
FIXED = {("barbarian", "Primal Champion"): [{"abilities": ["str", "con"], "amount": 4, "max": 25}],
         ("monk", "Body and Mind"): [{"abilities": ["dex", "wis"], "amount": 4, "max": 25}]}
for lang in ("en", "ru"):
    eq(f"{lang}: прибавки без выбора — ровно два умения, на позициях EN",
       sorted((c["slug"], i, f["ability_increases"]) for c in cast[("srd52", lang, "classes")]
              for i, f in enumerate(c["features"]) if f["ability_increases"]),
       sorted((c["slug"], i, FIXED[(c["slug"], f["name"])]) for c in cast[("srd52", "en", "classes")]
              for i, f in enumerate(c["features"]) if (c["slug"], f["name"]) in FIXED))
    eq(f"{lang}: прибавки подклассов пусты",
       [f["name"] for s in cast[("srd52", lang, "subclasses")] for f in s["features"] if f["ability_increases"]], [])
en_feat = {(c["slug"], f["name"]): f for c in cast[("srd52", "en", "classes")] for f in c["features"]}
eq("EN: прибавка — у умения с именем из правил",
   {k: en_feat[k]["ability_increases"] for k in FIXED}, FIXED)
eq("description_md сохраняет фразу прибавки",
   "increase by 4, to a maximum of 25" in en_feat[("barbarian", "Primal Champion")]["description_md"], True)
eq("RU-умение до выравнивания — без кодов",
   {f["ability_increases"] is None for c in pristine[("srd52", "ru", "classes")] for f in c["features"]}, {True})
PRIMAL = "Your Strength and Constitution scores increase by 4, to a maximum of 25."
eq("прибавка без потолка роняет сборку",
   class_error("en", "01_Barbarian.md", PRIMAL, "Your Strength and Constitution scores increase by 4."),
   "«Primal Champion»: an ability score increase in an unknown form")
eq("прибавка неизвестной характеристике роняет сборку",
   class_error("en", "01_Barbarian.md", PRIMAL, "Your Strength and Luck scores increase by 4, to a maximum of 25."),
   "«Primal Champion»: unknown ability in 'Your Strength and Luck scores increase by 4, to a maximum of 25.'")
eq("три характеристики через запятую",
   next(f for f in parse_class(read("en", "01_Barbarian.md").replace(
       PRIMAL, "Your Strength, Dexterity, and Constitution scores increase by 2, to a maximum of 22."), "en")[0]["features"]
        if f["name"] == "Primal Champion")["ability_increases"],
   [{"abilities": ["str", "dex", "con"], "amount": 2, "max": 22}])

# --- Атаки за действие Attack и базовый КД с общим ключом (#503) -----------------------------
EXTRA = {"key": "extra-attack", "count": 2, "weapon": None}
ATTACKS = {("barbarian", "Extra Attack"): EXTRA, ("fighter", "Extra Attack"): EXTRA,
           ("fighter", "Two Extra Attacks"): {**EXTRA, "count": 3},
           ("fighter", "Three Extra Attacks"): {**EXTRA, "count": 4},
           ("monk", "Extra Attack"): EXTRA, ("paladin", "Extra Attack"): EXTRA, ("ranger", "Extra Attack"): EXTRA}
UNARMORED = {"group": "base-formula", "base": 10, "shield": True, "armor": False}
ARMOR_CLASS = {("barbarian", "Unarmored Defense"): {**UNARMORED, "abilities": ["dex", "con"]},
               ("monk", "Unarmored Defense"): {**UNARMORED, "abilities": ["dex", "wis"], "shield": False},
               ("draconic-sorcery", "Draconic Resilience"): {**UNARMORED, "abilities": ["dex", "cha"]}}
OPTION_ATTACKS = {"thirsting-blade": {**EXTRA, "weapon": "pact"}, "devouring-blade": {**EXTRA, "count": 3, "weapon": "pact"}}


def en_named(pins):
    """{позиция умения: значение} для EN — ключи pins по имени EN, чтобы RU сверялся с теми же позициями."""
    out = {}
    for res in ("classes", "subclasses"):
        for e in cast[("srd52", "en", res)]:
            for i, f in enumerate(e["features"]):
                if (e["slug"], f["name"]) in pins:
                    out[(e["slug"], i)] = pins[(e["slug"], f["name"])]
    return out


for lang in ("en", "ru"):
    for field, pins in (("attacks", ATTACKS), ("armor_class", ARMOR_CLASS)):
        eq(f"{lang}: {field} — ровно у умений SRD, на позициях EN",
           {(e["slug"], i): f[field] for res in ("classes", "subclasses") for e in cast[("srd52", lang, res)]
            for i, f in enumerate(e["features"]) if f.get(field) is not None}, en_named(pins))
    eq(f"{lang}: attacks вариантов — Thirsting Blade и Devouring Blade, оружие договора",
       {o["slug"]: o.get("attacks") for o in opts[("srd52", lang, "class-options")] if o.get("attacks")}, OPTION_ATTACKS)
    eq(f"{lang}: живые подклассы проходят схему",
       [s["slug"] for s in cast[("srd52", lang, "subclasses")] if not jsonschema.Draft7Validator(SUBCLASS_SCHEMA).is_valid(
           {**s, "features": [{**f, "choices": [], "always_prepared": False, **NO_MECHANICS} for f in s["features"]]})], [])
    eq(f"{lang}: живые варианты проходят схему",
       [o["slug"] for o in opts[("srd52", lang, "class-options")]
        if not jsonschema.Draft7Validator(CLASS_OPTION_SCHEMA).is_valid({**o, "choices": [], "damage_bonuses": []})], [])
eq("RU-умение и RU-вариант до выравнивания — без attacks и armor_class",
   {k for res in ("classes", "subclasses") for e in pristine[("srd52", "ru", res)] for f in e["features"]
    for k in ("attacks", "armor_class") if k in f}
   | {"attacks" for o in opts_pristine[("srd52", "ru", "class-options")] if "attacks" in o}, set())

feature_schema = SUBCLASS_SCHEMA["properties"]["features"]["items"]["properties"]
eq("перечисления схемы = ATTACK_KEYS / ARMOR_CLASS_GROUPS парсера",
   (feature_schema["attacks"]["anyOf"][1]["properties"]["key"].get("enum"),
    CLASS_SCHEMA["properties"]["features"]["items"]["properties"]["attacks"]["anyOf"][1]["properties"]["key"].get("enum"),
    CLASS_OPTION_SCHEMA["properties"]["attacks"]["anyOf"][1]["properties"]["key"].get("enum"),
    feature_schema["armor_class"]["anyOf"][1]["properties"]["group"].get("enum")),
   (list(ATTACK_KEYS), list(ATTACK_KEYS), list(ATTACK_KEYS), list(ARMOR_CLASS_GROUPS)))
monk_ud = next(f for c in cast[("srd52", "en", "classes")] if c["slug"] == "monk" for f in c["features"]
               if f["name"] == "Unarmored Defense")
eq("схема: неизвестные key и group, значения вне границ отклонены",
   [jsonschema.Draft7Validator(CLASS_SCHEMA["properties"]["features"]["items"]).is_valid({**monk_ud, "choices": [], **NO_MECHANICS, **patch})
    for patch in ({}, {"attacks": {**EXTRA, "key": "flurry"}}, {"armor_class": {**ARMOR_CLASS[("monk", "Unarmored Defense")],
                                                                             "group": "natural-armor"}},
                  {"attacks": {k: v for k, v in EXTRA.items() if k != "weapon"}},
                  {"attacks": {**EXTRA, "count": 1}},
                  {"armor_class": {**ARMOR_CLASS[("monk", "Unarmored Defense")], "abilities": []}},
                  {"armor_class": {**ARMOR_CLASS[("monk", "Unarmored Defense")], "abilities": ["dex", "dex"]}},
                  {"armor_class": {**ARMOR_CLASS[("monk", "Unarmored Defense")], "base": -1}})],
   [True, False, False, False, False, False, False, False])
eq("схема: умение без attacks или armor_class, вариант без attacks отклонены",
   [jsonschema.Draft7Validator(CLASS_SCHEMA["properties"]["features"]["items"]).is_valid(
       {k: v for k, v in {**monk_ud, "choices": [], **NO_MECHANICS}.items() if k != drop}) for drop in ("attacks", "armor_class")]
   + [jsonschema.Draft7Validator(CLASS_OPTION_SCHEMA).is_valid(
       {k: v for k, v in {**opts[("srd52", "en", "class-options")][0], "choices": []}.items() if k != "attacks"})],
   [False, False, False])

def build_error(parse, lang, name, old, new):
    text = read(lang, name)
    if old not in text:
        return f"нет фрагмента {old!r}"
    try:
        parse(text.replace(old, new), lang)
    except Exception as err:
        return str(err)
    return None


EXTRA_LINE = "You can attack twice instead of once whenever you take the Attack action on your turn."
eq("атаки в незнакомой форме роняют сборку",
   build_error(parse_class, "en", "01_Barbarian.md", EXTRA_LINE,
               "You can attack twice instead of once when you take the Magic action."),
   "«Extra Attack»: attacks per Attack action in an unknown form")
eq("два правила атак в одном умении роняют сборку",
   build_error(parse_class, "en", "01_Barbarian.md", EXTRA_LINE, EXTRA_LINE + " " + EXTRA_LINE.replace("twice", "three times")),
   "«Extra Attack»: attacks per Attack action in an unknown form")
BARB_UD = "your base Armor Class equals 10 plus your Dexterity and Constitution modifiers."
eq("базовый КД в незнакомой форме роняет сборку",
   build_error(parse_class, "en", "01_Barbarian.md", "While you aren't wearing any armor, " + BARB_UD,
               "While you are unarmored, " + BARB_UD),
   "«Unarmored Defense»: a base Armor Class in an unknown form")
eq("две формулы КД в одном умении роняют сборку",
   build_error(parse_class, "en", "01_Barbarian.md", "While you aren't wearing any armor, " + BARB_UD,
               ("While you aren't wearing any armor, " + BARB_UD + " ") * 2),
   "«Unarmored Defense»: a base Armor Class in an unknown form")
eq("базовый КД с неизвестной характеристикой роняет сборку",
   build_error(parse_class, "en", "01_Barbarian.md", BARB_UD, BARB_UD.replace("Constitution", "Luck")),
   "«Unarmored Defense»: unknown ability in \"While you aren't wearing any armor, your base Armor Class equals 10 "
   "plus your Dexterity and Luck modifiers. You can use a Shield and still gain this benefit.\"")
eq("базовый КД: одна характеристика и иное основание",
   next(f for f in parse_class(read("en", "01_Barbarian.md").replace(BARB_UD, "your base Armor Class equals 13 plus your "
                                                                              "Dexterity modifier."), "en")[0]["features"]
        if f["name"] == "Unarmored Defense")["armor_class"],
   {**UNARMORED, "base": 13, "abilities": ["dex"]})


eq("Devouring Blade над вариантом без Extra Attack роняет сборку",
   build_error(parse_class_options, "en", "11_Warlock.md", "your Thirsting Blade invocation confers",
               "your Misty Escape invocation confers"),
   "«Devouring Blade»: raises the Extra Attack of «Misty Escape», which grants none")
eq("вариант с базовым КД роняет сборку",
   build_error(parse_class_options, "en", "11_Warlock.md", "You can see normally in Dim Light",
               "While you aren't wearing armor, your base Armor Class equals 13 plus your Dexterity modifier. "
               "You can see normally in Dim Light"),
   "Warlock: option «Devil's Sight» sets a base Armor Class; class options carry no armor_class")

# --- Стандартный набор по классам (#603) ----------------------------------------------
eq("таблица: двенадцать классов", sorted(ARRAYS),
   ["Barbarian", "Bard", "Cleric", "Druid", "Fighter", "Monk", "Paladin", "Ranger", "Rogue", "Sorcerer", "Warlock", "Wizard"])
eq("таблица: строка варвара по кодам характеристик", ARRAYS["Barbarian"],
   {"str": 15, "dex": 13, "con": 14, "int": 10, "wis": 12, "cha": 8})
eq("таблица: строка волшебника", ARRAYS["Wizard"], {"str": 8, "dex": 12, "con": 13, "int": 15, "wis": 14, "cha": 10})
for lang in ("en", "ru"):
    eq(f"{lang}: standard_array у каждого класса — строка таблицы по EN-имени",
       {c["slug"]: c["standard_array"] for c in cast[("srd52", lang, "classes")]},
       {c["slug"]: ARRAYS[c["name"]] for c in cast[("srd52", "en", "classes")]})
eq("ru: чародей получил строку таблицы",
   next(c for c in cast[("srd52", "ru", "classes")] if c["slug"] == "sorcerer")["standard_array"],
   {"str": 10, "dex": 13, "con": 14, "int": 8, "wis": 12, "cha": 15})
eq("класс без standard_array не проходит схему",
   [e.message for e in jsonschema.Draft7Validator(CLASS_SCHEMA).iter_errors(
       {k: v for k, v in cast[("srd52", "en", "classes")][0].items() if k != "standard_array"})
    if "standard_array" in e.message], ["'standard_array' is a required property"])
eq("standard_array без одной характеристики не проходит схему",
   jsonschema.Draft7Validator(CLASS_SCHEMA["properties"]["standard_array"]).is_valid(
       {k: v for k, v in ARRAYS["Bard"].items() if k != "cha"}), False)
for bad in (0, "15", 15.5):
    eq(f"standard_array со значением {bad!r} не проходит схему",
       jsonschema.Draft7Validator(CLASS_SCHEMA["properties"]["standard_array"]).is_valid({**ARRAYS["Bard"], "cha": bad}), False)
eq("standard_array с лишним ключом не проходит схему",
   jsonschema.Draft7Validator(CLASS_SCHEMA["properties"]["standard_array"]).is_valid({**ARRAYS["Bard"], "luck": 10}), False)


def array_error(old, new):
    if old not in CREATION:
        return f"нет фрагмента {old!r}"
    try:
        parse_standard_arrays(CREATION.replace(old, new))
    except Exception as err:
        return str(err)
    return None


eq("глава без таблицы роняет сборку",
   array_error("Table: Standard Array by Class", "Table: Standard Array"), "Standard Array by Class: 0 tables")
eq("две таблицы роняют сборку",
   array_error("Table: Standard Array by Class", "Table: Standard Array by Class\n\nTable: Standard Array by Class"),
   "Standard Array by Class: 2 tables")
eq("другой порядок колонок роняет сборку",
   array_error("| Class     | Str. | Dex. |", "| Class     | Dex. | Str. |"),
   "Standard Array by Class: header [['Class', 'Dex.', 'Str.', 'Con.', 'Int.', 'Wis.', 'Cha.']]")
eq("строка с пропущенным значением роняет сборку",
   array_error("| Bard      | 8    | 14   | 12   | 13   | 10   | 15   |", "| Bard      | 8    | 14   | 12   | 13   | 10   |"),
   "Standard Array by Class: «Bard» is not six scores")
eq("строка с нечислом роняет сборку",
   array_error("| Bard      | 8    | 14   | 12   | 13   | 10   | 15   |", "| Bard      | 8    | 14   | 12   | 13   | 10   | —    |"),
   "Standard Array by Class: «Bard» is not six scores")
eq("строка с седьмым значением роняет сборку",
   array_error("| Bard      | 8    | 14   | 12   | 13   | 10   | 15   |", "| Bard      | 8    | 14   | 12   | 13   | 10   | 15   | 9    |"),
   "Standard Array by Class: «Bard» is not six scores")
eq("вторая строка того же класса роняет сборку",
   array_error("| Bard      | 8    | 14   | 12   | 13   | 10   | 15   |",
               "| Bard      | 8    | 14   | 12   | 13   | 10   | 15   |\n| Bard      | 15   | 14   | 12   | 13   | 10   | 8    |"),
   "Standard Array by Class: «Bard» has two rows")
eq("другие значения в первой строке: ошибка называет её, а не остальные",
   array_error("| Barbarian | 15   | 13   | 14   | 10   | 12   | 8    |", "| Barbarian | 16   | 13   | 14   | 10   | 12   | 8    |"),
   "Standard Array by Class: rows with other scores ['Barbarian']")
eq("таблица без строк роняет сборку",
   array_error(CREATION[CREATION.index("| Barbarian | 15"):CREATION.index("#### Adjust Ability Scores")], "\n"),
   "Standard Array by Class: no rows")
eq("строка с другими значениями роняет сборку",
   array_error("| Bard      | 8    | 14   | 12   | 13   | 10   | 15   |", "| Bard      | 8    | 14   | 12   | 13   | 10   | 16   |"),
   "Standard Array by Class: rows with other scores ['Bard']")
eq("таблица кончается на первой строке не из неё: следующая таблица главы в неё не попадает",
   sorted(parse_standard_arrays(CREATION.replace("#### Adjust Ability Scores", "| Extra | 1 | 2 | 3 | 4 | 5 | 6 |"))), sorted(ARRAYS))


def array_errors(arrays):
    return attach_standard_arrays(copy.deepcopy(pristine), {"srd52": arrays})


eq("класс без строки таблицы — ошибка",
   array_errors({k: v for k, v in ARRAYS.items() if k != "Monk"}), ["srd52: «Monk» has no row in Standard Array by Class"])
eq("строка неизвестного класса — ошибка",
   array_errors({**ARRAYS, "Artificer": ARRAYS["Wizard"]}), ["srd52: Standard Array by Class names unknown class «Artificer»"])

if failures:
    print(f"❌ classes/subclasses/class-options ({len(failures)}):")
    for f in failures:
        print(f"  — {f}")
    sys.exit(1)
print("✅ classes/subclasses/class-options: разбор, выравнивание RU, резолв always_prepared и предусловий")
