"""Configuration for D&D SRD API generation."""

SYSTEM = "dnd"
SYSTEM_NAME = "Dungeons & Dragons"
VERSION_NAMES = {"srd52": "SRD 5.2.1", "srd51": "SRD 5.1"}
# Компендиум версии вычитан (#473): "stable" ставит владелец PR в Rules; версия без записи ещё меняется.
COMPENDIUM = {}

SOURCES = [
    # SRD 5.2 RU
    {"ver": "srd52", "lang": "ru", "type": "spell",      "file": "srd-5.2/ru/07_Spells.md",       "h": 3},
    {"ver": "srd52", "lang": "ru", "type": "monster",     "file": "srd-5.2/ru/12_MonstersA-Z.md",  "h": 3},
    {"ver": "srd52", "lang": "ru", "type": "magic_item",  "file": "srd-5.2/ru/10_MagicItems.md",   "h": 4, "after": "## Магические предметы от А до Я"},
    {"ver": "srd52", "lang": "ru", "type": "monster",     "file": "srd-5.2/ru/13_Animals.md",      "h": 3, "out": "animals"},
    {"ver": "srd52", "lang": "ru", "type": "weapon",      "file": "srd-5.2/ru/06_Equipment.md",    "h": 0},
    {"ver": "srd52", "lang": "ru", "type": "armor",       "file": "srd-5.2/ru/06_Equipment.md",    "h": 0},
    {"ver": "srd52", "lang": "ru", "type": "equipment",   "file": "srd-5.2/ru/06_Equipment.md",    "h": 4, "after": "## Инструменты"},
    {"ver": "srd52", "lang": "ru", "type": "condition",   "file": "srd-5.2/ru/08_RulesGlossary.md","h": 4},
    {"ver": "srd52", "lang": "ru", "type": "feat",        "file": "srd-5.2/ru/05_Feats.md",        "h": 4, "after": "## Описания черт"},
    {"ver": "srd52", "lang": "ru", "type": "glossary_defs","file": "srd-5.2/ru/06_Equipment.md",   "section": "Свойства",         "out": "weapon-properties"},
    {"ver": "srd52", "lang": "ru", "type": "glossary_defs","file": "srd-5.2/ru/06_Equipment.md",   "section": "Свойства мастерства", "out": "masteries"},
    {"ver": "srd52", "lang": "ru", "type": "tagged_defs",  "file": "srd-5.2/ru/08_RulesGlossary.md","tags": ["Действие"],           "out": "actions"},
    {"ver": "srd52", "lang": "ru", "type": "untagged_defs","file": "srd-5.2/ru/08_RulesGlossary.md","out": "rules-terms"},
    {"ver": "srd52", "lang": "ru", "type": "tagged_defs",  "file": "srd-5.2/ru/08_RulesGlossary.md","tags": ["Опасность", "Отношение"], "out": "rules-terms"},
    {"ver": "srd52", "lang": "ru", "type": "tagged_defs",  "file": "srd-5.2/ru/08_RulesGlossary.md","tags": ["Область воздействия"], "out": "areas-of-effect"},
    {"ver": "srd52", "lang": "ru", "type": "origin",       "file": "srd-5.2/ru/04_CharacterOrigins.md", "section": "Описания видов",       "out": "species"},
    {"ver": "srd52", "lang": "ru", "type": "origin",       "file": "srd-5.2/ru/04_CharacterOrigins.md", "section": "Описания предысторий", "out": "backgrounds"},
    # SRD 5.2 EN
    {"ver": "srd52", "lang": "en", "type": "spell",      "file": "srd-5.2/en/07_Spells.md",       "h": 3},
    {"ver": "srd52", "lang": "en", "type": "monster",     "file": "srd-5.2/en/12_MonstersA-Z.md",  "h": 3},
    {"ver": "srd52", "lang": "en", "type": "magic_item",  "file": "srd-5.2/en/10_MagicItems.md",   "h": 4, "after": "## Magic Items A\u2013Z"},
    {"ver": "srd52", "lang": "en", "type": "monster",     "file": "srd-5.2/en/13_Animals.md",      "h": 3, "out": "animals"},
    {"ver": "srd52", "lang": "en", "type": "weapon",      "file": "srd-5.2/en/06_Equipment.md",    "h": 0},
    {"ver": "srd52", "lang": "en", "type": "armor",       "file": "srd-5.2/en/06_Equipment.md",    "h": 0},
    {"ver": "srd52", "lang": "en", "type": "equipment",   "file": "srd-5.2/en/06_Equipment.md",    "h": 4, "after": "## Tools"},
    {"ver": "srd52", "lang": "en", "type": "condition",   "file": "srd-5.2/en/08_RulesGlossary.md","h": 4},
    {"ver": "srd52", "lang": "en", "type": "feat",        "file": "srd-5.2/en/05_Feats.md",        "h": 4, "after": "## Feat Descriptions"},
    {"ver": "srd52", "lang": "en", "type": "glossary_defs","file": "srd-5.2/en/06_Equipment.md",   "section": "Properties",          "out": "weapon-properties"},
    {"ver": "srd52", "lang": "en", "type": "glossary_defs","file": "srd-5.2/en/06_Equipment.md",   "section": "Mastery Properties",  "out": "masteries"},
    {"ver": "srd52", "lang": "en", "type": "tagged_defs",  "file": "srd-5.2/en/08_RulesGlossary.md","tags": ["Action"],             "out": "actions"},
    {"ver": "srd52", "lang": "en", "type": "untagged_defs","file": "srd-5.2/en/08_RulesGlossary.md","out": "rules-terms"},
    {"ver": "srd52", "lang": "en", "type": "tagged_defs",  "file": "srd-5.2/en/08_RulesGlossary.md","tags": ["Hazard", "Attitude"], "out": "rules-terms"},
    {"ver": "srd52", "lang": "en", "type": "tagged_defs",  "file": "srd-5.2/en/08_RulesGlossary.md","tags": ["Area of Effect"], "out": "areas-of-effect"},
    {"ver": "srd52", "lang": "en", "type": "origin",       "file": "srd-5.2/en/04_CharacterOrigins.md", "section": "Species Descriptions",    "out": "species"},
    {"ver": "srd52", "lang": "en", "type": "origin",       "file": "srd-5.2/en/04_CharacterOrigins.md", "section": "Background Descriptions", "out": "backgrounds"},
    # SRD 5.1 RU
    {"ver": "srd51", "lang": "ru", "type": "spell",      "file": "srd-5.1/ru/10_Spells.md",       "h": 3},
    {"ver": "srd51", "lang": "ru", "type": "monster",     "file": "srd-5.1/ru/15_MonstersA-Z.md",  "h": 3,
     "proficiency": "srd-5.1/ru/14_Monsters.md"},
    {"ver": "srd51", "lang": "ru", "type": "magic_item",  "file": "srd-5.1/ru/13_MagicItems.md",   "h": 4},
    {"ver": "srd51", "lang": "ru", "type": "weapon",      "file": "srd-5.1/ru/09_Equipment.md",    "h": 0},
    {"ver": "srd51", "lang": "ru", "type": "armor",       "file": "srd-5.1/ru/09_Equipment.md",    "h": 0},
    {"ver": "srd51", "lang": "ru", "type": "equipment",  "file": "srd-5.1/ru/09_Equipment.md",    "h": 0},
    {"ver": "srd51", "lang": "ru", "type": "condition",   "file": "srd-5.1/ru/11_Conditions.md",   "h": 4},
    {"ver": "srd51", "lang": "ru", "type": "feat",        "file": "srd-5.1/ru/08_Feats.md",        "h": 4},
    {"ver": "srd51", "lang": "ru", "type": "race",        "file": "srd-5.1/ru/04_Races.md",        "h": 2},
    {"ver": "srd51", "lang": "ru", "type": "background51", "file": "srd-5.1/ru/05_CharacterDetails.md", "section": "Предыстории"},
    {"ver": "srd51", "lang": "ru", "type": "glossary_defs","file": "srd-5.1/ru/09_Equipment.md",   "section": "Свойства оружия", "out": "weapon-properties", "inline": True},
    {"ver": "srd51", "lang": "ru", "type": "glossary_defs","file": "srd-5.1/ru/10_Spells.md",      "section": "Области воздействия", "out": "areas-of-effect"},
    {"ver": "srd51", "lang": "ru", "type": "glossary_defs","file": "srd-5.1/ru/03_Combat.md",      "section": "Действия в бою", "out": "actions", "level": 3},
    {"ver": "srd51", "lang": "ru", "type": "section_tables","file": "srd-5.1/ru/16_Glossary/00_Glossary.md", "out": "rules-terms"},
    # SRD 5.1 EN
    {"ver": "srd51", "lang": "en", "type": "spell",      "file": "srd-5.1/en/10_Spells.md",       "h": 3},
    {"ver": "srd51", "lang": "en", "type": "monster",     "file": "srd-5.1/en/15_MonstersA-Z.md",  "h": 3,
     "proficiency": "srd-5.1/en/14_Monsters.md"},
    {"ver": "srd51", "lang": "en", "type": "magic_item",  "file": "srd-5.1/en/13_MagicItems.md",   "h": 4},
    {"ver": "srd51", "lang": "en", "type": "weapon",      "file": "srd-5.1/en/09_Equipment.md",    "h": 0},
    {"ver": "srd51", "lang": "en", "type": "armor",       "file": "srd-5.1/en/09_Equipment.md",    "h": 0},
    {"ver": "srd51", "lang": "en", "type": "equipment",  "file": "srd-5.1/en/09_Equipment.md",    "h": 0},
    {"ver": "srd51", "lang": "en", "type": "condition",   "file": "srd-5.1/en/11_Conditions.md",   "h": 4},
    {"ver": "srd51", "lang": "en", "type": "feat",        "file": "srd-5.1/en/08_Feats.md",        "h": 4},
    {"ver": "srd51", "lang": "en", "type": "race",        "file": "srd-5.1/en/04_Races.md",        "h": 2},
    {"ver": "srd51", "lang": "en", "type": "background51", "file": "srd-5.1/en/05_CharacterDetails.md", "section": "Backgrounds"},
    {"ver": "srd51", "lang": "en", "type": "glossary_defs","file": "srd-5.1/en/09_Equipment.md",   "section": "Weapon Properties", "out": "weapon-properties", "inline": True},
    {"ver": "srd51", "lang": "en", "type": "glossary_defs","file": "srd-5.1/en/10_Spells.md",      "section": "Areas of Effect", "out": "areas-of-effect"},
    {"ver": "srd51", "lang": "en", "type": "glossary_defs","file": "srd-5.1/en/03_Combat.md",      "section": "Actions in Combat", "out": "actions", "level": 3},
    {"ver": "srd51", "lang": "en", "type": "section_tables","file": "srd-5.1/en/16_Glossary/00_Glossary.md", "out": "rules-terms"},
]

# Классы и подклассы SRD 5.2 (#365): глава на файл, из главы — класс и его подклассы;
# варианты классовых умений (#374) — из тех же глав.
_CLASS_FILES = ["01_Barbarian", "02_Bard", "03_Cleric", "04_Druid", "05_Fighter", "06_Monk",
                "07_Paladin", "08_Ranger", "09_Rogue", "10_Sorcerer", "11_Warlock", "12_Wizard"]
SOURCES += [
    {"ver": "srd52", "lang": lang, "type": kind, "file": f"srd-5.2/{lang}/03_Classes/{name}.md"}
    for lang in ("ru", "en") for kind in ("class", "subclass", "class_option") for name in _CLASS_FILES
]

# Глава с правилами мультикласса: доли заклинателей (#477) и описатель системы (#481).
MULTICLASS_RULES = {"srd52": "srd-5.2/en/02_CharacterCreation.md",
                    "srd51": "srd-5.1/en/07_Multiclassing.md"}
# Доли заклинателей (#477) — только там, где глава даёт их списком «Spell Slots» (у SRD 5.1 доли — в прозе, пункт #461 отдельный).
CASTER_SHARE_RULES = {"srd52": MULTICLASS_RULES["srd52"]}
# Таблица «Standard Array by Class» (#603) — в той же главе; у SRD 5.1 её нет.
STANDARD_ARRAY_RULES = {"srd52": "srd-5.2/en/02_CharacterCreation.md"}

# Языки и подписи членов списков выбора (#482) — из таблиц глав; заголовки таблиц EN и RU парны по строкам.
_LIST_TABLES = {
    "en": {"01_PlayingTheGame": {"Ability Descriptions": "abilities", "Skills": "skills", "Creature Size and Space": "sizes"},
           "08_RulesGlossary": {"Damage Types": "damage-types"}},
    "ru": {"01_PlayingTheGame": {"Описания характеристик": "abilities", "Навыки": "skills",
                                 "Размер существа и пространство": "sizes"},
           "08_RulesGlossary": {"Типы урона": "damage-types"}},
}
_LANGUAGE_TABLES = {"en": {"Standard Languages": "standard", "Rare Languages": "rare"},
                    "ru": {"Стандартные языки": "standard", "Редкие языки": "rare"}}
SOURCES += [
    {"ver": "srd52", "lang": lang, "type": "list_terms", "file": f"srd-5.2/{lang}/{name}.md", "tables": tables}
    for lang, files in _LIST_TABLES.items() for name, tables in files.items()
] + [
    {"ver": "srd52", "lang": lang, "type": "languages", "file": f"srd-5.2/{lang}/02_CharacterCreation.md", "tables": tables}
    for lang, tables in _LANGUAGE_TABLES.items()
]

# Heading patterns that are NOT entity entries (section headers, rules text, etc.)
# Used to filter out non-entity headings from spell/monster/magic_item files.
SKIP_HEADINGS_SPELL = {
    # EN SRD 5.2
    "Preparing Spells", "Always-Prepared Spells", "Spell Level",
    "School of Magic", "Class Spell Lists", "Casting Time", "Range",
    "Components", "Duration", "Effects", "Gaining Spells",
    # EN SRD 5.1
    "Spell Level", "Known and Prepared Spells", "Spell Slots",
    "Casting Time", "Spell Range", "Components", "Duration",
    "Targets", "Areas of Effect", "Spell Saving Throws",
    "Spell Attack Rolls", "Combining Magical Effects",
    # RU SRD 5.2
    "Подготовка заклинаний", "Всегда подготовленные заклинания",
    "Уровень заклинания", "Школа магии", "Списки заклинаний классов",
    "Время накладывания", "Дистанция", "Компоненты", "Длительность",
    "Эффекты", "Получение заклинаний",
    # RU SRD 5.1
    "Уровень заклинания", "Известные и подготовленные заклинания",
    "Ячейки заклинаний", "Время накладывания", "Дистанция заклинания",
    "Компоненты", "Длительность", "Цели", "Области воздействия",
    "Спасброски от заклинаний", "Броски атаки заклинаниями",
    "Комбинирование магических эффектов",
}

SKIP_HEADINGS_MONSTER = {
    "Customizing NPCs", "Настройка НИП",
}

# Equipment: non-item #### headings (weapon/armor properties, rules, etc.)
SKIP_HEADINGS_EQUIPMENT = {
    # EN — weapon properties
    "Ammunition", "Finesse", "Heavy", "Light", "Loading", "Range", "Reach",
    "Thrown", "Two-Handed", "Versatile",
    # EN — mastery properties
    "Cleave", "Graze", "Nick", "Push", "Sap", "Slow", "Topple", "Vex",
    # EN — armor rules
    "Light, Medium, or Heavy Armor", "Shield",
    # EN — vehicle/mount rules
    "Speed", "Crew", "Passengers", "Damage Threshold", "Ship Repair",
    # EN — magic item rules
    "Attune during a Short Rest", "No More Than Three Items",
    "Ending Attunement", "Multiple Items of the Same Kind", "Paired Items",
    # RU — weapon properties
    "Боеприпас", "Фехтовальное", "Тяжёлое", "Лёгкое", "Перезарядка",
    "Дистанция", "Досягаемость", "Метательное", "Двуручное", "Универсальное",
    # RU — mastery properties
    "Рассечение", "Скольжение", "Порез", "Толчок", "Оглушение",
    "Замедление", "Опрокидывание", "Досаждение",
    # RU — armor rules
    "Лёгкие, Средние или Тяжёлые доспехи", "Щит",
    # RU — vehicle/mount rules
    "Скорость", "Экипаж", "Пассажиры", "Порог урона", "Ремонт корабля",
    # RU — magic item rules
    "Настройка во время короткого отдыха", "Не более трёх предметов",
    "Окончание настройки", "Несколько предметов одного вида", "Парные предметы",
}

# Feat: non-feat #### headings inside feat files
SKIP_HEADINGS_FEAT = {
    # EN — parts of feat description
    "Parts of a Feat",
    # RU
    "Составляющие черты",
}

# Resource type to output directory name mapping
RESOURCE_DIR = {
    "spell": "spells",
    "monster": "monsters",
    "magic_item": "magic-items",
    "weapon": "weapons",
    "armor": "armor",
    "equipment": "equipment",
    "condition": "conditions",
    "feat": "feats",
    "race": "races",
}

# Ездовые животные, транспорт, еда и услуги (#547) — таблицы цен главы «Equipment». Заголовки EN и RU парны,
# строки таблиц идут в одном порядке: RU получает слаг по позиции. Шестой элемент — имя с заголовком таблицы:
# пара хвостов заголовка EN и RU, которые уходят в цену, или None.
_SHIP_COLUMNS = ["name", "speed", "crew", "passengers", "cargo_tons", "ac", "hp", "damage_threshold", "cost"]
_PRICE_TABLES = {
    "mounts": [("mount", "", ["name", "carrying_capacity", "cost"], "Mounts and Other Animals", "Ездовые и другие животные")],
    "vehicles": [
        ("tack-and-drawn", "", ["name", "weight", "cost"], "Tack, Harness, and Drawn Vehicles", "Упряжь и гужевой транспорт"),
        ("ship", "", _SHIP_COLUMNS, "Airborne and Waterborne Vehicles", "Воздушные и водные транспортные средства"),
    ],
    "services": [
        ("food-and-drink", "", ["name", "cost"], "Food, Drink", "Еда, питьё"),
        ("lodging", "inn stay", ["name", "cost"], "Inn Stay per Day", "Проживание в таверне в день", ("per Day", "в день")),
        ("hireling", "", ["name", "cost"], "Hirelings", "Наёмники"),
        ("spellcasting", "spellcasting level", ["name", "availability", "cost"], "Spellcasting Services", "Услуги заклинателей", None),
    ],
}
SOURCES += [
    {"ver": "srd52", "lang": lang, "type": "price_tables", "file": f"srd-5.2/{lang}/06_Equipment.md", "out": resource,
     "tables": [{"title": en if lang == "en" else ru, "category": category, "prefix": prefix, "columns": columns,
                 **({"titled": True, "unit": titled[0][lang == "ru"] if titled[0] else None} if titled else {})}
                for category, prefix, columns, en, ru, *titled in tables]}
    for lang in ("ru", "en") for resource, tables in _PRICE_TABLES.items()
]

# Те же ресурсы в SRD 5.1 (#577): подпись строки-категории таблицы → категория её строк (None — категория таблицы).
_PRICE_TABLES_51 = {
    "mounts": [("mount", ["name", "cost", "speed", "carrying_capacity"], "Mounts and Other Animals", "Ездовые и другие животные", None)],
    "vehicles": [
        ("tack-and-drawn", ["name", "cost", "weight"], "Tack, Harness, and Drawn Vehicles", "Упряжь, сбруя и гужевой транспорт",
         ({"Saddle": None}, {"Седло": None})),
        ("ship", ["name", "cost", "speed"], "Waterborne Vehicles", "Водный транспорт", None),
    ],
    "services": [
        ("food-and-drink", ["name", "cost"], "Food, Drink, and Lodging", "Еда, напитки и ночлег",
         ({"Ale": None, "Inn stay (per day)": "lodging", "Meals (per day)": None, "Wine": None},
          {"Эль": None, "Ночлег (за день)": "lodging", "Питание (за день)": None, "Вино": None})),
        ("hireling", ["name", "cost"], "Services", "Услуги",
         ({"Coach cab": None, "Hireling": None}, {"Экипаж": None, "Наёмник": None})),
    ],
}
SOURCES += [
    {"ver": "srd51", "lang": lang, "type": "price_tables", "file": f"srd-5.1/{lang}/09_Equipment.md", "out": resource,
     "tables": [{"title": en if lang == "en" else ru, "category": category, "columns": columns,
                 **({"groups": groups[lang == "ru"]} if groups else {})}
                for category, columns, en, ru, groups in tables]}
    for lang in ("ru", "en") for resource, tables in _PRICE_TABLES_51.items()
]

# Записи главы «Gameplay Toolbox» (#560): ресурс → (уровень заголовка записи, раздел EN, раздел RU); пары — `align_toolbox`.
_TOOLBOX = {
    "environmental-effects": (3, "Environmental Effects", "Эффекты окружающей среды"),
    "contagions": (4, "Example Contagions", "Примеры заражений"),
    "poisons": (4, "Sample Poisons", "Примеры ядов"),
    "traps": (4, "Example Traps", "Примеры ловушек"),
}
TOOLBOX_RESOURCES = tuple(_TOOLBOX)
# Те же ресурсы из главы «Gamemastering Toolbox» SRD 5.1 (#582): болезни 5.1 — пара заражений 5.2.
_TOOLBOX_51 = {
    "contagions": (4, "Sample Diseases", "Примеры болезней"),
    "poisons": (4, "Sample Poisons", "Примеры ядов"),
    "traps": (4, "Sample Traps", "Примеры ловушек"),
}
_POISON_TABLE_51 = {"en": "List of Poisons", "ru": "Список ядов"}
SOURCES += [
    {"ver": "srd51", "lang": lang, "type": "toolbox", "file": f"srd-5.1/{lang}/12_GamemasteringToolbox.md", "out": resource,
     "level": level, "section": en if lang == "en" else ru, "edition51": True,
     **({"price_table": _POISON_TABLE_51[lang]} if resource == "poisons" else {})}
    for lang in ("ru", "en") for resource, (level, en, ru) in _TOOLBOX_51.items()
]
SOURCES += [
    {"ver": "srd52", "lang": lang, "type": "toolbox", "file": f"srd-5.2/{lang}/09_GameplayToolbox.md", "out": resource,
     "level": level, "section": en if lang == "en" else ru}
    for lang in ("ru", "en") for resource, (level, en, ru) in _TOOLBOX.items()
]
