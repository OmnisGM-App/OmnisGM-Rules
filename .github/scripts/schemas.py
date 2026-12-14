"""JSON Schema definitions for D&D SRD API entities.

Schemas follow JSON Schema Draft 7 (subset supported by the ``jsonschema`` library).
Each schema describes a single entity object produced by the corresponding parser.
"""

import choices as _choices
from parsers.equipment import TOOL_TYPES

# -- Shared sub-schemas -------------------------------------------------------

_SECTION_ENTRY = {
    "type": "object",
    "properties": {
        "name": {"type": "string"},
        "text_md": {"type": "string"},
    },
    "required": ["name", "text_md"],
    "additionalProperties": False,
}

_ABILITY = {
    "type": "object",
    "properties": {
        "score": {"type": "integer"},
        "mod": {"type": "integer"},
        "save": {"type": "integer"},
    },
    "required": ["score", "mod", "save"],
    "additionalProperties": False,
}

# -- Spell schema --------------------------------------------------------------

SPELL_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "Spell",
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "name": {"type": "string"},
        "name_en": {"type": ["string", "null"]},
        "level": {"type": "integer", "minimum": 0, "maximum": 9},
        "school": {
            "type": "string",
            "enum": [
                "Abjuration", "Conjuration", "Divination", "Enchantment",
                "Evocation", "Illusion", "Necromancy", "Transmutation",
                # RU SRD 5.1 genitive forms (not mapped by parser)
                "Ограждения", "Вызова", "Прорицания", "Очарования",
                "Воплощения", "Иллюзии", "Некромантии", "Преобразования",
            ],
        },
        "classes": {
            "type": "array",
            "items": {"type": "string"},
        },
        "subclasses": {
            "type": "array",
            "items": {"type": "string"},
        },
        # Слаги `classes` и `school` (#482); у редакции без ресурса классов — по EN-подписям заклинания (#577).
        "class_slugs": {"type": "array", "items": {"type": "string"}},
        "school_slug": {"type": "string", "enum": list(_choices.SCHOOLS)},
        "casting_time": {
            "type": "object",
            "properties": {
                "value": {"type": "string"},
                "type": {
                    "type": "string",
                    "enum": ["action", "bonus_action", "reaction", "minute", "hour", "special"],
                },
                "ritual": {"type": "boolean"},
                "condition": {"type": ["string", "null"]},
            },
            "required": ["value", "type", "ritual", "condition"],
            "additionalProperties": False,
        },
        "range": {
            "type": "object",
            "properties": {
                "value": {"type": "string"},
                "type": {
                    "type": "string",
                    "enum": ["self", "touch", "sight", "unlimited", "distance", "special"],
                },
                "distance_ft": {"type": ["integer", "null"]},
                "shape": {
                    "anyOf": [
                        {
                            "type": "object",
                            "properties": {
                                "type": {
                                    "type": "string",
                                    "enum": ["cone", "line", "cube", "sphere", "hemisphere"],
                                },
                                "size_ft": {"type": "integer"},
                            },
                            "required": ["type", "size_ft"],
                            "additionalProperties": False,
                        },
                        {"type": "null"},
                    ],
                },
            },
            "required": ["value", "type", "distance_ft", "shape"],
            "additionalProperties": False,
        },
        "components": {
            "type": "object",
            "properties": {
                "verbal": {"type": "boolean"},
                "somatic": {"type": "boolean"},
                "material": {"type": "boolean"},
                "material_desc": {"type": ["string", "null"]},
                "material_cost_gp": {"type": ["number", "null"]},
                "material_consumed": {"type": "boolean"},
            },
            "required": ["verbal", "somatic", "material", "material_desc",
                         "material_cost_gp", "material_consumed"],
            "additionalProperties": False,
        },
        "duration": {
            "type": "object",
            "properties": {
                "value": {"type": "string"},
                "type": {
                    "type": "string",
                    "enum": ["instantaneous", "timed", "until_dispelled", "special"],
                },
                "concentration": {"type": "boolean"},
            },
            "required": ["value", "type", "concentration"],
            "additionalProperties": False,
        },
        # Область эффекта (форма из EN-описания; null — у заклинания нет измеренной AoE).
        "area": {
            "type": ["object", "null"],
            "properties": {
                "shape": {
                    "type": "string",
                    "enum": ["cone", "cube", "cylinder", "emanation", "line", "sphere"],
                },
                "size_ft": {"type": "integer"},
                "radius": {"type": "boolean"},
            },
            "required": ["shape", "size_ft", "radius"],
            "additionalProperties": False,
        },
        "description_md": {"type": ["string", "null"]},
        "higher_levels_md": {"type": ["string", "null"]},
        "cantrip_upgrade_md": {"type": ["string", "null"]},
        "has_stat_block": {"type": "boolean"},
        # Иконка (#202) — абсолютный URL; только у сущностей с файлом.
        "image": {"type": "string", "format": "uri"},
    },
    "required": [
        "slug", "name", "name_en", "level", "school", "classes",
        "casting_time", "range", "components", "duration", "area",
        "description_md", "higher_levels_md", "cantrip_upgrade_md", "has_stat_block",
    ],
    "additionalProperties": False,
}

# -- Monster / Animal schema ---------------------------------------------------

MONSTER_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "Monster",
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "name": {"type": "string"},
        "name_en": {"type": ["string", "null"]},
        "size": {"type": "string"},
        "type": {"type": "string"},
        "subtype": {"type": ["string", "null"]},
        "alignment": {"type": ["string", "null"]},
        "ac": {
            "type": "object",
            "properties": {
                "value": {"type": "integer"},
                "source": {"type": ["string", "null"]},
            },
            "required": ["value", "source"],
            "additionalProperties": False,
        },
        "hp": {
            "type": "object",
            "properties": {
                "average": {"type": "integer"},
                "formula": {"type": "string"},
            },
            "required": ["average", "formula"],
            "additionalProperties": False,
        },
        "speed": {
            "type": "object",
            "properties": {
                "walk": {"type": ["integer", "null"]},
                "swim": {"type": ["integer", "null"]},
                "fly": {"type": ["integer", "null"]},
                "burrow": {"type": ["integer", "null"]},
                "climb": {"type": ["integer", "null"]},
                "hover": {"type": "boolean"},
                "raw": {"type": "string"},
            },
            "required": ["walk", "swim", "fly", "burrow", "climb", "hover", "raw"],
            "additionalProperties": False,
        },
        "initiative": {
            "anyOf": [
                {
                    "type": "object",
                    "properties": {
                        "mod": {"type": "integer"},
                        "score": {"type": "integer"},
                    },
                    "required": ["mod", "score"],
                    "additionalProperties": False,
                },
                {"type": "null"},
            ],
        },
        "abilities": {
            "type": "object",
            "properties": {
                "str": _ABILITY, "dex": _ABILITY, "con": _ABILITY,
                "int": _ABILITY, "wis": _ABILITY, "cha": _ABILITY,
            },
            "additionalProperties": False,
        },
        "saving_throws": {"type": "array", "items": {"type": "string"}},
        "skills": {"type": "array", "items": {"type": "string"}},
        "damage_resistances": {"type": "array", "items": {"type": "string"}},
        "damage_immunities": {"type": "array", "items": {"type": "string"}},
        "damage_vulnerabilities": {"type": "array", "items": {"type": "string"}},
        "condition_immunities": {"type": "array", "items": {"type": "string"}},
        "senses": {
            "type": "object",
            "properties": {
                "darkvision_ft": {"type": ["integer", "null"]},
                "blindsight_ft": {"type": ["integer", "null"]},
                "tremorsense_ft": {"type": ["integer", "null"]},
                "truesight_ft": {"type": ["integer", "null"]},
                "passive_perception": {"type": ["integer", "null"]},
                "raw": {"type": "string"},
            },
            "required": ["darkvision_ft", "blindsight_ft", "tremorsense_ft",
                         "truesight_ft", "passive_perception", "raw"],
            "additionalProperties": False,
        },
        "languages": {"type": ["string", "null"]},
        "cr": {
            "type": "object",
            "properties": {
                "value": {"type": "string"},
                "xp": {"type": "integer"},
                "proficiency_bonus": {"type": ["integer", "null"]},
            },
            "required": ["value", "xp", "proficiency_bonus"],
            "additionalProperties": False,
        },
        "traits_md": {"type": "array", "items": _SECTION_ENTRY},
        "actions_md": {"type": "array", "items": _SECTION_ENTRY},
        "legendary_actions_md": {"type": "array", "items": _SECTION_ENTRY},
        "reactions_md": {"type": "array", "items": _SECTION_ENTRY},
        "bonus_actions_md": {"type": "array", "items": _SECTION_ENTRY},
        "lair_actions_md": {"type": ["string", "null"]},
        "spells": {"type": "array", "items": {"type": "string"}},
        "group": {"type": "string"},
        # Портрет существа (#201) — абсолютный URL. Поля НЕТ у сущностей без
        # картинки: генератор ставит его, только если файл реально лежит в репо.
        "image": {"type": "string", "format": "uri"},
    },
    "required": [
        "slug", "name", "name_en", "size", "type", "subtype", "alignment",
        "ac", "hp", "speed", "initiative", "abilities",
        "saving_throws", "skills", "damage_resistances", "damage_immunities",
        "condition_immunities", "senses", "languages", "cr",
        "traits_md", "actions_md", "legendary_actions_md",
        "reactions_md", "bonus_actions_md", "lair_actions_md",
        "spells", "group",
    ],
    "additionalProperties": False,
}

# -- Magic Item schema ---------------------------------------------------------

_RARITY_ENUM = ["common", "uncommon", "rare", "very rare", "legendary", "artifact"]

MAGIC_ITEM_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "Magic Item",
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "name": {"type": "string"},
        "name_en": {"type": ["string", "null"]},
        "type": {"type": "string"},
        "subtype": {"type": ["string", "null"]},
        "rarity": {
            "anyOf": [
                {"type": "string", "enum": _RARITY_ENUM},
                {"type": "null"},
            ],
        },
        # Все редкости из строки типа: одна — та же, что в `rarity`; несколько — у предметов «+1, +2
        # или +3» и у предметов, чья редкость варьируется по таблице или пометкам; пусто — варьируется без
        # перечня. `rarity` в двух последних случаях null.
        "rarities": {
            "type": "array",
            "items": {"type": "string", "enum": _RARITY_ENUM},
        },
        "attunement": {
            "type": "object",
            "properties": {
                "required": {"type": "boolean"},
                "condition": {"type": ["string", "null"]},
            },
            "required": ["required", "condition"],
            "additionalProperties": False,
        },
        "description_md": {"type": "string"},
        "spells": {"type": "array", "items": {"type": "string"}},
        # Разновидность семейства (#412): group — слаг семейства («Potion of Healing (greater)» →
        # potions-of-healing), он же сегмент адреса страницы; само семейство в API не публикуется. Иначе null.
        "group": {"type": ["string", "null"]},
        # Бонус разновидности семейства «+1, +2 или +3» (Table#962): число из имени, у остальных null.
        "bonus": {"enum": [1, 2, 3, None]},
        # Иконка (#202) — абсолютный URL; только у сущностей с файлом.
        "image": {"type": "string", "format": "uri"},
    },
    "required": [
        "slug", "name", "name_en", "type", "subtype", "rarity", "rarities",
        "attunement", "description_md", "spells", "group", "bonus",
    ],
    "additionalProperties": False,
}

# -- Weapon schema -------------------------------------------------------------

WEAPON_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "Weapon",
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "name": {"type": "string"},
        "name_en": {"type": ["string", "null"]},
        "category": {"type": "string", "enum": ["simple", "martial"]},
        "type": {"type": "string", "enum": ["melee", "ranged"]},
        "damage_dice": {"type": "string"},
        "damage_type": {"type": ["string", "null"]},
        "properties": {"type": "array", "items": {"type": "string"}},
        "mastery": {"type": ["string", "null"]},
        "range_normal": {"type": ["integer", "null"]},
        "range_long": {"type": ["integer", "null"]},
        "weight": {"type": ["string", "null"]},
        "cost": {"type": "string"},
        # Картинка (#202) — абсолютный URL; только у сущностей с файлом.
        "image": {"type": "string", "format": "uri"},
    },
    "required": [
        "slug", "name", "name_en", "category", "type",
        "damage_dice", "damage_type", "properties", "mastery",
        "range_normal", "range_long", "weight", "cost",
    ],
    "additionalProperties": False,
}

# -- Armor schema --------------------------------------------------------------

ARMOR_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "Armor",
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "name": {"type": "string"},
        "name_en": {"type": ["string", "null"]},
        "category": {
            "type": "string",
            "enum": ["light", "medium", "heavy", "shield"],
        },
        "ac_base": {"type": "integer"},
        "ac_dex_bonus": {"type": "boolean"},
        "ac_max_dex": {"type": ["integer", "null"]},
        "strength_req": {"type": ["integer", "null"]},
        "stealth_disadvantage": {"type": "boolean"},
        "weight": {"type": ["string", "null"]},
        "cost": {"type": "string"},
        # Картинка (#202) — абсолютный URL; только у сущностей с файлом.
        "image": {"type": "string", "format": "uri"},
    },
    "required": [
        "slug", "name", "name_en", "category",
        "ac_base", "ac_dex_bonus", "ac_max_dex",
        "strength_req", "stealth_disadvantage", "weight", "cost",
    ],
    "additionalProperties": False,
}

# -- Equipment schema ----------------------------------------------------------

EQUIPMENT_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "Equipment",
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "name": {"type": "string"},
        "name_en": {"type": ["string", "null"]},
        "section": {"type": "string", "enum": ["tools", "adventuring_gear"]},
        "cost": {"type": ["string", "null"]},
        "weight": {"type": ["string", "null"]},
        "ability": {"type": ["string", "null"]},
        "utilize": {"type": ["string", "null"]},
        "craft": {"type": "array", "items": {"type": "string"}},
        "variants": {"type": ["string", "null"]},
        "description_md": {"type": "string"},
        # Разновидность составной записи (#412): group — слаг группы («лютня» → musical-instrument), он же
        # сегмент адреса страницы; сама группа в API не публикуется. quantity и storage — у пачки
        # боеприпасов (20 стрел, колчан). Иначе null. variants после нарезки всегда null: поле оставлено
        # до правки импортёра Table, который его читает.
        "group": {"type": ["string", "null"]},
        # Тип инструмента (#475) — раздел главы «Tools»: artisan-tools у инструментов ремесленника, иначе null.
        "tool_type": {"enum": [*TOOL_TYPES, None]},
        "quantity": {"type": ["integer", "null"], "minimum": 1},
        "storage": {"type": ["string", "null"]},
        # Картинка (#202) — абсолютный URL; только у сущностей с файлом.
        "image": {"type": "string", "format": "uri"},
    },
    "required": [
        "slug", "name", "name_en", "section", "cost", "weight",
        "ability", "utilize", "craft", "variants", "description_md", "group", "tool_type", "quantity", "storage",
    ],
    "additionalProperties": False,
}

# Семейство магических предметов (#412): запись правил, под которой несколько предметов («Зелья
# лечения», «Камень Иоун», «Оружие, +1, +2 или +3»). В публичный API не пишется (`SITE_ONLY`): держит
# страницу семейства; предметы лежат в `magic-items` и ссылаются на него полем `group`.
MAGIC_ITEM_GROUP_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "MagicItemGroup",
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "name": {"type": "string"},
        "name_en": {"type": ["string", "null"]},
        "type": {"type": "string"},
        "subtype": {"type": ["string", "null"]},
        "rarities": {"type": "array", "items": {"type": "string", "enum": _RARITY_ENUM}},
        "attunement": {
            "type": "object",
            "properties": {"required": {"type": "boolean"}, "condition": {"type": ["string", "null"]}},
            "required": ["required", "condition"],
            "additionalProperties": False,
        },
        "description_md": {"type": "string", "minLength": 1},
        "items": {"type": "array", "items": {"type": "string"}, "minItems": 1},
    },
    "required": ["slug", "name", "name_en", "type", "subtype", "rarities", "attunement", "description_md", "items"],
    "additionalProperties": False,
}

# Группа снаряжения (#412): запись-таблица правил («Музыкальный инструмент», «Боеприпасы») — не предмет.
# Сами предметы лежат в `equipment` и ссылаются на группу полем `group`; items — их слаги по порядку текста.
# В публичный API группа не пишется (`SITE_ONLY` в generate_api): схема держит данные страниц сайта.
EQUIPMENT_GROUP_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "EquipmentGroup",
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "name": {"type": "string"},
        "name_en": {"type": ["string", "null"]},
        "section": {"type": "string", "enum": ["tools", "adventuring_gear"]},
        "description_md": {"type": "string", "minLength": 1},
        "items": {"type": "array", "items": {"type": "string"}, "minItems": 1},
    },
    "required": ["slug", "name", "name_en", "section", "description_md", "items"],
    "additionalProperties": False,
}

# -- Condition schema ----------------------------------------------------------

CONDITION_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "Condition",
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "name": {"type": "string"},
        "name_en": {"type": ["string", "null"]},
        "description_md": {"type": "string"},
        "image": {"type": "string", "format": "uri"},
    },
    "required": ["slug", "name", "name_en", "description_md"],
    "additionalProperties": False,
}

# -- Объявление выбора (#413) ---------------------------------------------------
# Что игрок выбирает при сборке персонажа: вид выбора, сколько, откуда варианты, когда можно заменить.
# count — число или «уровень класса → всего на этом уровне». from — закрытый список (values null —
# целиком), записи ресурса по фильтру или то, что у персонажа уже есть. or — второй источник на тот же
# выбор. levels — уровни класса, на которых умение с этим выбором даётся снова. level — уровень, с
# которого появляется этот выбор, когда он позже уровня умения. suggest — черта или заклинание, которые текст советует взять (слаг ресурса выбора).
# replace — самый ранний момент замены: short-rest значит «на коротком или долгом отдыхе».
# Ключи фильтра и поля записей, которые они читают, — словарь `FILTERS` в choices.py. Значение "@id" —
# ответ на выбор с этим id в той же записи; level: "slots" — круги, на которые у персонажа есть ячейки,
# "cantrip-or-slots" — они же и заговоры. Условие, которого нет в данных, остаётся в тексте хозяина.
_FILTER = {"type": "object", "additionalProperties": False, "properties": {
    key: {"type": ["string", "integer", "boolean", "array"], "items": {"type": "string"}}
    for key in sorted({key for keys in _choices.FILTERS.values() for key in keys})}}
_CHOICE_SOURCE = {"oneOf": [
    {"type": "object",
     "properties": {"list": {"type": "string", "enum": list(_choices.LISTS)},
                    "values": {"type": ["array", "null"], "items": {"type": "string"}, "minItems": 1}},
     "required": ["list", "values"], "additionalProperties": False},
    {"type": "object",
     "properties": {"resource": {"type": "string", "enum": list(_choices.RESOURCES)}, "filter": _FILTER},
     "required": ["resource", "filter"], "additionalProperties": False},
    {"type": "object",
     "properties": {"character": {"type": "string", "enum": list(_choices.CHARACTER)}, "filter": _FILTER},
     "required": ["character", "filter"], "additionalProperties": False},
]}
_LEVEL = {"type": "integer", "minimum": 1, "maximum": 20}
_CHOICES = {"type": "array", "items": {
    "type": "object",
    "properties": {
        "id": {"type": "string", "minLength": 1},
        "kind": {"type": "string", "enum": list(_choices.KINDS)},
        "count": {"oneOf": [
            {"type": "integer", "minimum": 1},
            {"type": "array", "minItems": 1, "items": {
                "type": "object",
                "properties": {"level": _LEVEL, "count": {"type": "integer", "minimum": 1}},
                "required": ["level", "count"], "additionalProperties": False}},
        ]},
        "from": _CHOICE_SOURCE,
        "or": _CHOICE_SOURCE,
        "replace": {"type": "string", "enum": list(_choices.REPLACE)},
        # Сколько видов оружия меняется за раз (#491), как `spellcasting.change_count`; у других видов поле запрещено (else ниже).
        "replace_count": {"type": "string", "enum": ["one", "any"]},
        "levels": {"type": "array", "items": _LEVEL, "minItems": 2},
        "level": _LEVEL,
        "suggest": {"type": "object", "properties": {"slug": {"type": "string"}}, "required": ["slug"],
                    "additionalProperties": False},
        # Прибавки характеристик: допустимые распределения и потолок значения.
        "increase": {"type": "array", "minItems": 1, "items": {
            "type": "array", "minItems": 1, "items": {"type": "integer", "minimum": 1}}},
        "max": {"type": "integer"},
    },
    "required": ["id", "kind", "count", "from", "replace"],
    "if": {"properties": {"kind": {"const": "weapon-mastery"}}},
    "then": {"required": ["replace_count"]},
    "else": {"not": {"required": ["replace_count"]}},
    "additionalProperties": False,
}}

# -- Feat schema ---------------------------------------------------------------

_ABILITY_CODE = {"type": "string", "enum": ["str", "dex", "con", "int", "wis", "cha"]}

FEAT_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "Feat",
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "name": {"type": "string"},
        "name_en": {"type": ["string", "null"]},
        "category": {"type": ["string", "null"]},
        "prerequisite": {"type": ["string", "null"]},
        "prerequisites": {"anyOf": [{"type": "null"}, {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "level": {"type": ["integer", "null"], "minimum": 1, "maximum": 20},
                "abilities": {"anyOf": [{"type": "null"}, {
                    "type": "object",
                    "properties": {
                        "values": {"type": "array", "minItems": 1, "items": _ABILITY_CODE},
                        "min": {"type": "integer", "minimum": 1, "maximum": 30},
                    },
                    "required": ["values", "min"],
                    "additionalProperties": False,
                }]},
                "feature": {"type": ["string", "null"]},
            },
            "required": ["text", "level", "abilities", "feature"],
            "additionalProperties": False,
        }]},
        "repeatable": {"type": "boolean"},
        "benefits": {"type": "array", "items": _SECTION_ENTRY},
        "description_md": {"type": "string"},
        # Только у черт 5.2: черты 5.1 делят схему и выборов не несут.
        "choices": _CHOICES,
        "image": {"type": "string", "format": "uri"},
    },
    "required": [
        "slug", "name", "name_en", "category", "prerequisite", "prerequisites",
        "repeatable", "benefits", "description_md",
    ],
    "additionalProperties": False,
}

# -- Class / subclass schemas (#365) -------------------------------------------

_ABILITY_CODE = {"type": "string", "enum": ["str", "dex", "con", "int", "wis", "cha"]}

# Механика умения класса и подкласса — машиночитаемые поля рядом с `choices`; коды из EN, у RU те же.
# Поля обязательны: [] или null, когда механики нет. Неизвестный key, group, слаг
# языка или id выбора роняют сборку (`_check_mechanics` в choices.py, перечисления — здесь).
# - ability_increases (#479): каждой из abilities — amount, но не выше max.
# - attacks (#503, и у варианта умения): атаки за действие Attack. Записи одного key не складываются:
#   действует наибольший count среди записей, применимых к используемому оружию (weapon null — любое,
#   "pact" — оружие договора).
# - armor_class (#503): базовый КД base + модификаторы abilities; формулы одной group взаимоисключающие;
#   shield / armor — действует ли со щитом / в доспехе.
# - languages (#502): языки без выбора — слаги списка `languages` в choice-lists.
# - damage_bonuses (#501, #508; и у варианта умения): +модификатор ability к урону того, к чему applies_to.
#   rolls: one — к одному броску, once — один раз к урону, each — к каждому броску. Необязательные условия:
#   damage_type.choice — тип урона равен ответу на этот выбор; spells — фильтр заклинаний (class, school,
#   level 0 — заговоры, choice — выбранное заклинание); when — бонус действует, когда выбор when.choice ответили when.value.
# Перечисления key / group — ATTACK_KEYS / ARMOR_CLASS_GROUPS в parsers/classes.py, равенство держит test_class_parser.py.
_ABILITY_INCREASES = {"type": "array", "items": {
    "type": "object",
    "properties": {
        "abilities": {"type": "array", "items": _ABILITY_CODE, "minItems": 1, "uniqueItems": True},
        "amount": {"type": "integer", "minimum": 1},
        "max": {"type": "integer", "minimum": 1},
    },
    "required": ["abilities", "amount", "max"],
    "additionalProperties": False,
}}

_FEATURE_ATTACKS = {"anyOf": [{"type": "null"}, {
    "type": "object",
    "properties": {
        "key": {"type": "string", "enum": ["extra-attack"]},
        "count": {"type": "integer", "minimum": 2},
        "weapon": {"enum": [None, "pact"]},
    },
    "required": ["key", "count", "weapon"],
    "additionalProperties": False,
}]}

_FEATURE_ARMOR_CLASS = {"anyOf": [{"type": "null"}, {
    "type": "object",
    "properties": {
        "group": {"type": "string", "enum": ["base-formula"]},
        "base": {"type": "integer", "minimum": 0},
        "abilities": {"type": "array", "items": _ABILITY_CODE, "minItems": 1, "uniqueItems": True},
        "shield": {"type": "boolean"},
        "armor": {"type": "boolean"},
    },
    "required": ["group", "base", "abilities", "shield", "armor"],
    "additionalProperties": False,
}]}

_FEATURE_LANGUAGES = {"type": "array", "items": {"type": "string", "minLength": 1}, "uniqueItems": True}


def _ref(resource: dict) -> dict:
    """`{resource, slug}` of a served record (refs.py, Table#2568); optional, next to the field it repeats."""
    return {"type": "object", "properties": {"resource": resource, "slug": {"type": "string", "minLength": 1}},
            "required": ["resource", "slug"], "additionalProperties": False}


def _refs(resource: str) -> dict:
    return {"type": "array", "items": _ref({"const": resource})}

_DAMAGE_BONUSES = {"type": "array", "items": {
    "type": "object",
    "properties": {
        "ability": _ABILITY_CODE,
        "applies_to": {"type": "string", "enum": ["spell"]},
        "rolls": {"type": "string", "enum": list(_choices.DAMAGE_ROLLS)},
        "damage_type": {"type": "object", "properties": {"choice": {"type": "string", "minLength": 1}},
                        "required": ["choice"], "additionalProperties": False},
        "spells": {"type": "object", "minProperties": 1, "additionalProperties": False, "properties": {
            "class": {"type": "string", "minLength": 1}, "school": {"type": "string", "enum": list(_choices.SCHOOLS)},
            "level": {"type": "integer", "minimum": 0, "maximum": 9}, "choice": {"type": "string", "minLength": 1}}},
        "when": {"type": "object", "properties": {"choice": {"type": "string", "minLength": 1},
                                                  "value": {"type": "string", "minLength": 1}},
                 "required": ["choice", "value"], "additionalProperties": False},
    },
    "required": ["ability", "applies_to", "rolls"],
    "additionalProperties": False,
}}

_CLASS_FEATURE = {
    "type": "object",
    "properties": {
        "level": {"type": "integer", "minimum": 1, "maximum": 20},
        "name": {"type": "string"},
        "description_md": {"type": "string"},
        "ability_increases": _ABILITY_INCREASES,
        "attacks": _FEATURE_ATTACKS,
        "armor_class": _FEATURE_ARMOR_CLASS,
        "languages": _FEATURE_LANGUAGES,
        "language_refs": _refs("languages"),
        "damage_bonuses": _DAMAGE_BONUSES,
        "choices": _CHOICES,
    },
    "required": ["level", "name", "description_md", "ability_increases", "attacks", "armor_class", "languages",
                 "damage_bonuses", "choices"],
    "additionalProperties": False,
}

# Умение подкласса: `always_prepared` — оно владеет таблицей подкласса (`ALWAYS_PREPARED_OWNERS` в choices.py).
_SUBCLASS_FEATURE = {
    **_CLASS_FEATURE,
    "properties": {**_CLASS_FEATURE["properties"], "always_prepared": {"type": "boolean"}},
    "required": [*_CLASS_FEATURE["required"], "always_prepared"],
}

# Владения класса: одна форма у `proficiencies` и `multiclass`.
_PROF_ARMOR = {
    "type": "object",
    "properties": {
        "text": {"type": "string"},
        "categories": {"type": "array", "items": {
            "type": "string", "enum": ["light", "medium", "heavy", "shield"]}},
        "other": {"type": "string"},
    },
    "required": ["text", "categories", "other"],
    "additionalProperties": False,
}
# categories — категории целиком; other — часть text, не покрытая категориями («воинское со свойством
# Лёгкое»), на языке записи; "" когда категории покрывают весь text.
_PROF_WEAPONS = {
    "type": "object",
    "properties": {
        "text": {"type": "string"},
        "categories": {"type": "array", "items": {"type": "string", "enum": ["simple", "martial"]}},
        "other": {"type": "string"},
    },
    "required": ["text", "categories", "other"],
    "additionalProperties": False,
}
# slug — названный инструмент из `equipment`; null — инструмент на выбор, его объявление в `choices` владельца.
_PROF_TOOLS = {
    "type": ["object", "null"],
    "properties": {"text": {"type": "string"}, "slug": {"type": ["string", "null"]},
                   "ref": {"anyOf": [_ref({"const": "equipment"}), {"type": "null"}]}},
    "required": ["text", "slug"],
    "additionalProperties": False,
}
# options — слаги навыков; null — любой навык на выбор.
_PROF_SKILLS = {
    "type": "object",
    "properties": {
        "text": {"type": "string"},
        "choose": {"type": "integer", "minimum": 1},
        "options": {"type": ["array", "null"], "items": {"type": "string"}},
    },
    "required": ["text", "choose", "options"],
    "additionalProperties": False,
}

# Заклинания, подготовленные всегда: у подкласса — строки таблиц, у класса — умения с именем
# заклинания (#366). spells — слаги из spells/all.json; choice — таблица-альтернатива
# (Круг Земли: земля), null у подкласса с одной таблицей и у класса.
_ALWAYS_PREPARED = {"type": "array", "items": {
    "type": "object",
    "properties": {
        "level": {"type": "integer", "minimum": 1, "maximum": 20},
        "spells": {"type": "array", "items": {"type": "string"}, "minItems": 1},
        "spell_refs": _refs("spells"),
        "choice": {
            "type": ["object", "null"],
            "properties": {"key": {"type": "string"}, "name": {"type": "string"}},
            "required": ["key", "name"],
            "additionalProperties": False,
        },
    },
    "required": ["level", "spells", "choice"],
    "additionalProperties": False,
}}

# Строка класса (Table#1523): `feature` — имя умения-владельца на языке записи; `uses` — бесплатные
# сотворения, `column` — ключ колонки прогрессии, когда число растёт с уровнем.
_CLASS_ALWAYS_PREPARED = {"type": "array", "items": {
    **_ALWAYS_PREPARED["items"],
    "properties": {
        **_ALWAYS_PREPARED["items"]["properties"],
        "feature": {"type": "string"},
        "uses": {"type": ["object", "null"], "properties": {
            "count": {"type": "integer", "minimum": 1},
            "column": {"type": ["string", "null"]},
            "recharge": {"enum": ["long-rest"]},
        }, "required": ["count", "column", "recharge"], "additionalProperties": False},
    },
    "required": [*_ALWAYS_PREPARED["items"]["required"], "feature", "uses"],
}}

_SPELLCASTING = {
    "type": ["object", "null"],
    "properties": {
        "feature": {"type": "string"},
        "level": {"type": "integer", "minimum": 1, "maximum": 20},
        "ability": _ABILITY_CODE,
        "change_on": {"type": "string", "enum": ["long_rest", "level_up"]},
        "change_count": {"type": "string", "enum": ["one", "any"]},
        "prepare_from": {"type": "string", "enum": ["class_list", "spellbook"]},
        "slots": {"type": "string", "enum": ["standard", "pact"]},
        # Отдельная замена на коротком отдыхе (#491, Memorize Spell): умение, его уровень, сколько и с какого круга.
        "short_rest_swap": {
            "type": ["object", "null"],
            "properties": {
                "feature": {"type": "string"},
                "level": {"type": "integer", "minimum": 1, "maximum": 20},
                "count": {"type": "string", "enum": ["one", "any"]},
                "min_spell_level": {"type": "integer", "minimum": 1, "maximum": 9},
            },
            "required": ["feature", "level", "count", "min_spell_level"],
            "additionalProperties": False,
        },
    },
    "required": ["feature", "level", "ability", "change_on", "change_count",
                 "prepare_from", "slots", "caster", "short_rest_swap"],
    "additionalProperties": False,
}

# Starting-equipment kits (`kits.py`, Table#2568): option key from the EN line, letter of the record's own line, names in its language.
_KIT_RESOURCE = {"type": "string", "enum": ["weapons", "armor", "equipment", "ammunition"]}
_KIT_COUNT = {"type": "integer", "minimum": 1}
_KITS = {"type": "array", "minItems": 1, "items": {
    "type": "object",
    "properties": {
        "key": {"type": "string", "minLength": 1, "maxLength": 1},
        "letter": {"type": "string", "minLength": 1, "maxLength": 1},
        "items": {"type": "array", "items": {"oneOf": [
            {"type": "object", "additionalProperties": False,
             "properties": {"kind": {"const": "item"}, "resource": _KIT_RESOURCE, "slug": {"type": "string", "minLength": 1},
                            "name": {"type": "string", "minLength": 1}, "count": _KIT_COUNT,
                            "detail": {"type": "string", "minLength": 1}},
             "required": ["kind", "resource", "slug", "name", "count"]},
            {"type": "object", "additionalProperties": False,
             "properties": {"kind": {"const": "choice"}, "name": {"type": "string", "minLength": 1}, "count": _KIT_COUNT,
                            "options": {"type": "array", "minItems": 1, "items": {
                                "type": "object", "additionalProperties": False,
                                "properties": {"resource": _KIT_RESOURCE, "slug": {"type": "string", "minLength": 1},
                                               "name": {"type": "string", "minLength": 1}},
                                "required": ["resource", "slug", "name"]}},
                            "tool": {"const": True}},
             "required": ["kind", "name", "count", "options"]},
            {"type": "object", "additionalProperties": False,
             "properties": {"kind": {"const": "named"}, "name": {"type": "string", "minLength": 1}, "count": _KIT_COUNT},
             "required": ["kind", "name", "count"]},
        ]}},
        "coins": {"type": "object", "additionalProperties": False,
                  "properties": {c: _KIT_COUNT for c in ("gp", "sp", "cp", "ep", "pp")}},
    },
    "required": ["key", "letter", "items", "coins"],
    "additionalProperties": False,
}}

CLASS_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "Class",
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "name": {"type": "string"},
        "name_en": {"type": ["string", "null"]},
        # Строка таблицы «Standard Array by Class» (#603): куда класс советует положить значения набора.
        "standard_array": {
            "type": "object",
            "properties": {code: {"type": "integer", "minimum": 1} for code in _ABILITY_CODE["enum"]},
            "required": _ABILITY_CODE["enum"],
            "additionalProperties": False,
        },
        "hit_die": {"type": "integer", "enum": [6, 8, 10, 12]},
        "primary_ability": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "abilities": {"type": "array", "items": _ABILITY_CODE, "minItems": 1},
                # any — хватает одной из abilities («Strength or Dexterity»), all — требуется весь набор.
                "require": {"type": "string", "enum": ["any", "all"]},
            },
            "required": ["text", "abilities", "require"],
            "additionalProperties": False,
        },
        "saving_throws": {"type": "array", "items": _ABILITY_CODE, "minItems": 2, "maxItems": 2},
        "proficiencies": {
            "type": "object",
            "properties": {"armor": _PROF_ARMOR, "weapons": _PROF_WEAPONS, "tools": _PROF_TOOLS,
                           "skills": _PROF_SKILLS},
            "required": ["armor", "weapons", "tools", "skills"],
            "additionalProperties": False,
        },
        # Владения второго класса (#414): форма как у proficiencies, но text — фрагмент строки
        # мультикласса («training with Light armor»), а не значение из таблицы черт; пустое владение —
        # text "" и categories []; skills.options — навыки класса при выборе «из списка класса», null — любой.
        "multiclass": {
            "type": "object",
            "properties": {"armor": _PROF_ARMOR, "weapons": _PROF_WEAPONS, "tools": _PROF_TOOLS,
                           "skills": {**_PROF_SKILLS, "type": ["object", "null"]}, "choices": _CHOICES},
            "required": ["armor", "weapons", "tools", "skills", "choices"],
            "additionalProperties": False,
        },
        "starting_equipment": {"type": "string"},
        "kits": _KITS,
        # values — по ключу колонки из columns; spell_slots — 9 кругов (0 — нет ячеек), null у
        # классов без колонок кругов (у колдуна ячейки — колонки spell-slots / slot-level).
        "progression": {
            "type": "object",
            "properties": {
                "columns": {"type": "array", "items": {
                    "type": "object",
                    "properties": {"key": {"type": "string"}, "name": {"type": "string"}},
                    "required": ["key", "name"],
                    "additionalProperties": False,
                }},
                "rows": {"type": "array", "minItems": 20, "maxItems": 20, "items": {
                    "type": "object",
                    "properties": {
                        "level": {"type": "integer", "minimum": 1, "maximum": 20},
                        "proficiency_bonus": {"type": "integer", "minimum": 2, "maximum": 6},
                        "features": {"type": "array", "items": {"type": "string"}},
                        "values": {"type": "object", "additionalProperties": {"type": "string"}},
                        "spell_slots": {"type": ["array", "null"], "items": {"type": "integer"},
                                        "minItems": 9, "maxItems": 9},
                    },
                    "required": ["level", "proficiency_bonus", "features", "values", "spell_slots"],
                    "additionalProperties": False,
                }},
            },
            "required": ["columns", "rows"],
            "additionalProperties": False,
        },
        "features": {"type": "array", "items": _CLASS_FEATURE},
        "always_prepared": _CLASS_ALWAYS_PREPARED,
        # Выборы самого класса, не умения: инструменты из таблицы черт (бард, монах).
        "choices": _CHOICES,
        # caster — доля в уровне заклинателя мультикласса (#477); pact — вне суммы, ровно при slots: pact.
        "spellcasting": {
            **_SPELLCASTING,
            "properties": {**_SPELLCASTING["properties"],
                           "caster": {"type": "string", "enum": ["full", "half", "pact"]}},
            "if": {"properties": {"slots": {"const": "pact"}}},
            "then": {"properties": {"caster": {"const": "pact"}}},
            "else": {"properties": {"caster": {"enum": ["full", "half"]}}},
        },
    },
    "required": [
        "slug", "name", "name_en", "hit_die", "primary_ability", "saving_throws",
        "proficiencies", "multiclass", "starting_equipment", "progression", "features", "always_prepared",
        "choices", "spellcasting", "standard_array",
    ],
    "additionalProperties": False,
}

SUBCLASS_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "Subclass",
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "name": {"type": "string"},
        "name_en": {"type": ["string", "null"]},
        "class": {"type": "string"},
        "class_ref": _ref({"const": "classes"}),
        "description_md": {"type": "string"},
        "features": {"type": "array", "items": _SUBCLASS_FEATURE},
        "always_prepared": _ALWAYS_PREPARED,
        # Свой Spellcasting подкласса — доля third (#477).
        "spellcasting": {
            **_SPELLCASTING,
            "properties": {**_SPELLCASTING["properties"],
                           "slots": {"const": "standard"}, "caster": {"const": "third"}},
        },
    },
    "required": ["slug", "name", "name_en", "class", "description_md", "features",
                 "always_prepared", "spellcasting"],
    "additionalProperties": False,
}

# Вариант классового умения (#374). unit и cantrip — закрытые перечисления: новая форма
# стоимости или предусловия обязана прийти правкой парсера и схемы, а не строкой мимо них
# (те же списки — COST_UNITS / CANTRIP_PREREQS в parsers/classes.py, равенство держит тест).
_FEATURE_REF = {
    "type": "object",
    "properties": {
        "key": {"type": "string"},
        "name": {"type": "string"},
        "level": {"type": "integer", "minimum": 1, "maximum": 20},
    },
    "required": ["key", "name", "level"],
    "additionalProperties": False,
}

CLASS_OPTION_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "Class Option",
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "name": {"type": "string"},
        "name_en": {"type": ["string", "null"]},
        "class": {"type": "string"},
        "class_ref": _ref({"const": "classes"}),
        "subclass": {"type": ["string", "null"]},
        "subclass_ref": {"anyOf": [_ref({"const": "subclasses"}), {"type": "null"}]},
        "feature": _FEATURE_REF,
        "granted_by": {"anyOf": [_FEATURE_REF, {"type": "null"}]},
        "selection": {"type": "string", "enum": ["learned", "on_use"]},
        "prerequisites": {"anyOf": [{"type": "null"}, {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "level": {"type": ["integer", "null"], "minimum": 1, "maximum": 20},
                "options": {"type": "array", "items": {"type": "string"}},
                "option_refs": {"type": "array", "items": _ref({"type": "string", "minLength": 1, "not": {"const": "class-options"}})},
                "cantrip": {"enum": [None, "damage", "damage-attack-roll"]},
            },
            "required": ["text", "level", "options", "cantrip"],
            "additionalProperties": False,
        }]},
        "cost": {"anyOf": [{"type": "null"}, {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "amount": {"type": "integer", "minimum": 1},
                "unit": {"type": "string", "enum": ["sorcery-point", "sneak-attack-die"]},
            },
            "required": ["text", "amount", "unit"],
            "additionalProperties": False,
        }]},
        "repeatable": {"type": "boolean"},
        "description_md": {"type": "string", "minLength": 1},
        "attacks": _FEATURE_ATTACKS,
        "damage_bonuses": _DAMAGE_BONUSES,
        "choices": _CHOICES,
        "image": {"type": "string", "format": "uri"},
    },
    "required": ["slug", "name", "name_en", "class", "subclass", "feature", "granted_by",
                 "selection", "prerequisites", "cost", "repeatable", "description_md", "attacks", "damage_bonuses",
                 "choices"],
    "additionalProperties": False,
}

# -- Daggerheart schemas -------------------------------------------------------
# Имена ресурсов DH (ancestries/communities/domain-cards/adversaries/environments)
# не пересекаются с D&D → схемы применяются только к Daggerheart. rules-terms НЕ
# схемируем (коллизия имени с D&D untagged-defs; у прозаических ресурсов схем нет —
# как у D&D actions/rules-terms/weapon-properties).

# Плоская именованная секция с прозаическим телом (ancestries, communities).
DH_SECTION_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "Daggerheart Section",
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "name": {"type": "string"},
        "name_en": {"type": ["string", "null"]},
        "description_md": {"type": "string"},
    },
    "required": ["slug", "name", "name_en", "description_md"],
    "additionalProperties": False,
}

# Доменная карта. level/recall_cost — обязательные integer (НЕ null): ловит дрейф
# парсинга мета-строки «**_Level N_** _…._ **_Recall Cost_** _M._» (нит ревью #147).
DH_DOMAIN_CARD_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "Daggerheart Domain Card",
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "name": {"type": "string"},
        "name_en": {"type": ["string", "null"]},
        "domain": {"type": "string"},
        "domain_en": {"type": "string"},
        "domain_slug": {"type": "string"},
        "level": {"type": "integer", "minimum": 1, "maximum": 10},
        "recall_cost": {"type": "integer", "minimum": 0},
        "card_type": {"type": ["string", "null"]},
        "description_md": {"type": "string"},
        # Картинка (#202) — абсолютный URL; только у сущностей с файлом.
        "image": {"type": "string", "format": "uri"},
    },
    "required": [
        "slug", "name", "name_en", "domain", "domain_en", "domain_slug",
        "level", "recall_cost", "card_type", "description_md",
    ],
    "additionalProperties": False,
}

# Стат-блок по тиру (adversaries, environments).
DH_STATBLOCK_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "Daggerheart Stat Block",
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "name": {"type": "string"},
        "name_en": {"type": ["string", "null"]},
        "tier": {"type": "integer", "minimum": 1, "maximum": 4},
        # Тип противника (Solo/Bruiser/Minion/…) — локализованное слово; только у adversaries.
        "type": {"type": ["string", "null"]},
        "description_md": {"type": "string"},
        # Портрет противника (#201) — абсолютный URL; только у сущностей с файлом.
        "image": {"type": "string", "format": "uri"},
    },
    "required": ["slug", "name", "name_en", "tier", "description_md"],
    "additionalProperties": False,
}

# -- Basic Roleplaying (BRP) schemas ------------------------------------------
# Имена ресурсов (skills/professions/spot-rules) не пересекаются с D&D/DH.

BRP_SKILL_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "BRP Skill",
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "name": {"type": "string"},
        "name_en": {"type": ["string", "null"]},
        "base_chance": {"type": "string"},
        "category": {"type": "string"},
        "category_en": {"type": "string"},
        "category_slug": {"type": "string"},
        "description_md": {"type": "string"},
    },
    "required": [
        "slug", "name", "name_en", "base_chance", "category",
        "category_en", "category_slug", "description_md",
    ],
    "additionalProperties": False,
}

# Плоская именованная секция BRP с прозаическим телом (professions, spot-rules).
BRP_SECTION_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "BRP Section",
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "name": {"type": "string"},
        "name_en": {"type": ["string", "null"]},
        "description_md": {"type": "string"},
    },
    "required": ["slug", "name", "name_en", "description_md"],
    "additionalProperties": False,
}

# -- Mapping resource name → schema (used by generate_api.py) -----------------

# Вид SRD 5.2 (#413). size.options — коды размеров; два кода — выбор при выборе вида. traits —
# особенности по порядку текста; lineages: true — варианты особенности лежат в `species-lineages`.
# Расы 5.1 живут под ресурсом `races` и этой схемой не проверяются.
SPECIES_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "Species",
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "name": {"type": "string"},
        "name_en": {"type": ["string", "null"]},
        "description_md": {"type": "string"},
        "creature_type": {"type": "string", "minLength": 1},
        "size": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "options": {"type": "array", "items": {"type": "string", "enum": ["medium", "small"]},
                            "minItems": 1},
            },
            "required": ["text", "options"],
            "additionalProperties": False,
        },
        "speed": {"type": "integer", "minimum": 5},
        # Постоянные чувства вида (#551): особенность-чувство с дальностью в футах; чувство на время сюда не входит.
        "senses": {"type": "array", "items": {
            "type": "object",
            "properties": {"kind": {"type": "string", "enum": ["darkvision", "blindsight", "tremorsense", "truesight"]},
                           "range": {"type": "integer", "minimum": 5}},
            "required": ["kind", "range"],
            "additionalProperties": False,
        }},
        # Выбор самого вида: размер, когда их два.
        "choices": _CHOICES,
        "traits": {"type": "array", "minItems": 1, "items": {
            "type": "object",
            "properties": {
                "name": {"type": "string", "minLength": 1},
                "description_md": {"type": "string", "minLength": 1},
                "lineages": {"type": "boolean"},
                # Уровень персонажа, с которого особенность действует (#476); null — с 1-го.
                "level": {"type": ["integer", "null"], "minimum": 2, "maximum": 20},
                "choices": _CHOICES,
            },
            "required": ["name", "description_md", "lineages", "level", "choices"],
            "additionalProperties": False,
        }},
        "image": {"type": "string", "format": "uri"},
    },
    "required": ["slug", "name", "name_en", "description_md", "creature_type", "size", "speed", "senses", "traits",
                 "choices"],
    "additionalProperties": False,
}

# Предыстория SRD 5.2 (#413). feat.variant — вариант черты слагом класса («Magic Initiate (Cleric)»);
# tool.slug — предмет из `equipment`, у выбора — null и tool.choose_from со слагом записи, чьи
# разновидности выбираются. equipment_md — markdown строки «Choose A or B», остальные text — без разметки.
# Правило распределения прибавок характеристик — выбором `ability-scores` в choices.
_SLUG_OR_NULL = {"type": ["string", "null"]}
BACKGROUND_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "Background",
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "name": {"type": "string"},
        "name_en": {"type": ["string", "null"]},
        "description_md": {"type": "string"},
        "ability_scores": {
            "type": "object",
            "properties": {"text": {"type": "string"},
                           "abilities": {"type": "array", "items": _ABILITY_CODE, "minItems": 3, "maxItems": 3}},
            "required": ["text", "abilities"],
            "additionalProperties": False,
        },
        "feat": {
            "type": "object",
            "properties": {"text": {"type": "string"}, "slug": {"type": "string"}, "variant": _SLUG_OR_NULL,
                           "ref": _ref({"const": "feats"}),
                           "variant_ref": {"anyOf": [_ref({"const": "classes"}), {"type": "null"}]}},
            "required": ["text", "slug", "variant"],
            "additionalProperties": False,
        },
        "skills": {
            "type": "object",
            "properties": {"text": {"type": "string"},
                           "slugs": {"type": "array", "items": {"type": "string"}, "minItems": 2, "maxItems": 2}},
            "required": ["text", "slugs"],
            "additionalProperties": False,
        },
        "tool": {
            "type": "object",
            "properties": {"text": {"type": "string"}, "slug": _SLUG_OR_NULL, "choose_from": _SLUG_OR_NULL,
                           "ref": {"anyOf": [_ref({"const": "equipment"}), {"type": "null"}]}},
            "required": ["text", "slug", "choose_from"],
            "additionalProperties": False,
        },
        "equipment_md": {"type": "string", "minLength": 1},
        "kits": _KITS,
        "choices": _CHOICES,
        "image": {"type": "string", "format": "uri"},
    },
    "required": ["slug", "name", "name_en", "description_md", "ability_scores", "feat", "skills", "tool",
                 "equipment_md", "kits", "choices"],
    "additionalProperties": False,
}

# Предыстория SRD 5.1 (#582), модель происхождения 2014: навыки, языки на выбор, снаряжение и умение;
# прибавок характеристик, черты и инструмента у неё нет.
BACKGROUND_SCHEMA_51 = {
    "title": "Background (SRD 5.1)",
    "type": "object",
    "properties": {
        "slug": {"type": "string", "minLength": 1},
        "name": {"type": "string", "minLength": 1},
        "name_en": {"type": ["string", "null"]},
        "description_md": {"type": "string", "minLength": 1},
        "skills": BACKGROUND_SCHEMA["properties"]["skills"],
        "languages": {
            "type": "object",
            "properties": {"text": {"type": "string", "minLength": 1}, "choose": {"type": "integer", "minimum": 1}},
            "required": ["text", "choose"],
            "additionalProperties": False,
        },
        "equipment_md": {"type": "string", "minLength": 1},
        "feature": {
            "type": "object",
            "properties": {"name": {"type": "string", "minLength": 1}, "description_md": {"type": "string", "minLength": 1}},
            "required": ["name", "description_md"],
            "additionalProperties": False,
        },
        "image": {"type": "string"},
    },
    "required": ["slug", "name", "name_en", "description_md", "skills", "languages", "equipment_md", "feature"],
    "additionalProperties": False,
}
BACKGROUND_SCHEMA = {"$schema": BACKGROUND_SCHEMA["$schema"], "title": "Background", "oneOf": [
    {k: v for k, v in BACKGROUND_SCHEMA.items() if k != "$schema"}, BACKGROUND_SCHEMA_51]}
# Наследие вида (#413): вариант особенности вида, который игрок выбирает (дракон-предок, родословная
# эльфа или гнома, наследие великанов, наследие исчадий). species — слаг вида; trait — имя особенности
# вида, чьи это варианты; details — колонки строки таблицы наследий, пусто у наследия-абзаца.
_USES = {"anyOf": [{"type": "null"}, {
    "type": "object",
    "properties": {
        "count": {"anyOf": [{"type": "integer", "minimum": 1}, {"enum": ["proficiency-bonus"]}]},
        "recharge": {"enum": ["long-rest"]},
    },
    "required": ["count", "recharge"],
    "additionalProperties": False,
}]}
_DAMAGE_TYPE = {"type": "string", "enum": list(_choices.DAMAGE_TYPES)}
# Механика наследия (#476): заклинания слагами с уровнем персонажа и бесплатными сотворениями (у заговора
# null); damage_type — тип урона, к которому привязано наследие или который оно наносит (не сопротивление:
# сопротивления — в resistances); speed_min — скорость не ниже, не прибавка.
_LINEAGE_GRANTS = {
    "type": "object",
    "properties": {
        "spells": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "slug": {"type": "string"},
                "level": {"type": "integer", "minimum": 1, "maximum": 20},
                "uses": _USES,
                # id выбора этого же наследия, который заменяет заклинание (#490); сверяет attach_choices.
                "choice": {"type": "string"},
            },
            "required": ["slug", "level", "uses"],
            "additionalProperties": False,
        }},
        "damage_type": {"anyOf": [{"type": "null"}, _DAMAGE_TYPE]},
        "resistances": {"type": "array", "items": _DAMAGE_TYPE},
        "darkvision": {"type": ["integer", "null"], "minimum": 5},
        "speed_min": {"type": ["integer", "null"], "minimum": 5},
        "uses": _USES,
    },
    "required": ["spells", "damage_type", "resistances", "darkvision", "speed_min", "uses"],
    "additionalProperties": False,
}

SPECIES_LINEAGE_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "SpeciesLineage",
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "name": {"type": "string"},
        "name_en": {"type": ["string", "null"]},
        "species": {"type": "string"},
        "trait": {"type": "string"},
        "description_md": {"type": "string", "minLength": 1},
        "choices": _CHOICES,
        "details": {"type": "array", "items": {
            "type": "object",
            "properties": {"label": {"type": "string"}, "text": {"type": "string"}},
            "required": ["label", "text"],
            "additionalProperties": False,
        }},
        "grants": _LINEAGE_GRANTS,
    },
    "required": ["slug", "name", "name_en", "species", "trait", "description_md", "details", "grants", "choices"],
    "additionalProperties": False,
}

# Описатель версии системы: /api/{system}/{ver}/system.json (#473, #481).
SYSTEM_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "System",
    "type": "object",
    "properties": {
        "system": {"type": "string"},
        "version": {"type": "string"},
        "name": {"type": "string"},
        # Нет поля — компендиум ещё меняется.
        "compendium": {"type": "string", "enum": ["stable"]},
        "multiclass": {
            "type": ["object", "null"],
            "properties": {
                "prerequisite_score": {"type": "integer", "minimum": 1},
                "caster_level_rounding": {"type": "string", "enum": ["up", "down"]},
                "spell_slots": {"type": "array", "minItems": 20, "maxItems": 20, "items": {
                    "type": "object",
                    "properties": {
                        "level": {"type": "integer", "minimum": 1, "maximum": 20},
                        "spell_slots": {"type": "array", "items": {"type": "integer", "minimum": 0},
                                        "minItems": 9, "maxItems": 9},
                    },
                    "required": ["level", "spell_slots"],
                    "additionalProperties": False,
                }},
            },
            "required": ["prerequisite_score", "caster_level_rounding", "spell_slots"],
            "additionalProperties": False,
        },
    },
    "required": ["system", "version", "name", "multiclass"],
    "additionalProperties": False,
}

# Языки SRD 5.2 (#482): таблицы стандартных и редких языков главы «Создание персонажа».
LANGUAGE_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "Language",
    "type": "object",
    "properties": {
        "slug": {"type": "string"},
        "name": {"type": "string"},
        "name_en": {"type": ["string", "null"]},
        "category": {"type": "string", "enum": ["standard", "rare"]},
    },
    "required": ["slug", "name", "name_en", "category"],
    "additionalProperties": False,
}

# Список выбора (#482): slug — ключ `from.list` объявлений, members — его члены на языке издания.
# Член: tool — слаг `equipment`, language — `languages`, class — `classes`; остальные типы — ключи без ресурса.
CHOICE_LIST_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "title": "ChoiceList",
    "type": "object",
    "properties": {
        "slug": {"type": "string", "enum": list(_choices.LISTS)},
        "members": {"type": "array", "minItems": 1, "items": {
            "type": "object",
            "properties": {
                "type": {"type": "string", "enum": ["skill", "ability", "damage-type", "size", "tool", "language",
                                                    "class", "land"]},
                "slug": {"type": "string"},
                "name": {"type": "string"},
            },
            "required": ["type", "slug", "name"],
            "additionalProperties": False,
        }},
    },
    "required": ["slug", "members"],
    "additionalProperties": False,
}

_PRICE_STRING = {"type": ["string", "null"]}


def _price_table_schema(title: str, categories: list[str], fields: list[str]) -> dict:
    """Строка таблицы цен главы «Equipment» (#547): значения — как напечатаны, прочерк — null; у услуг с заголовком в имени (`titled` в `config.py`) имя и цена собраны."""
    return {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": title,
        "type": "object",
        "properties": {
            "slug": {"type": "string"},
            "name": {"type": "string", "minLength": 1},
            "name_en": {"type": ["string", "null"]},
            "category": {"type": "string", "enum": categories},
            **{field: _PRICE_STRING for field in fields},
        },
        "required": ["slug", "name", "name_en", "category", "cost"],
        "additionalProperties": False,
    }


MOUNT_SCHEMA = _price_table_schema("Mount", ["mount"], ["speed", "carrying_capacity", "cost"])
VEHICLE_SCHEMA = _price_table_schema("Vehicle", ["tack-and-drawn", "ship"], [
    "weight", "speed", "crew", "passengers", "cargo_tons", "ac", "hp", "damage_threshold", "cost"])
SERVICE_SCHEMA = _price_table_schema("Service", ["food-and-drink", "lodging", "hireling", "spellcasting"], ["availability", "cost"])

def _toolbox_schema(title: str, fields: dict) -> dict:
    """Запись главы «Gameplay Toolbox» SRD 5.2 (#560): `source_line` — строка заголовка записи в файле главы."""
    return {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": title,
        "type": "object",
        "properties": {
            "slug": {"type": "string", "minLength": 1},
            "name": {"type": "string", "minLength": 1},
            "name_en": {"type": ["string", "null"]},
            "source_line": {"type": "integer", "minimum": 1},
            **fields,
            "description_md": {"type": "string", "minLength": 1},
        },
        "required": ["slug", "name", "name_en", "source_line", *fields, "description_md"],
        "additionalProperties": False,
    }


_TEXT = {"type": "string", "minLength": 1}
POISON_SCHEMA = _toolbox_schema("Poison", {
    "cost": _TEXT,
    "poison_type": {"type": "string", "enum": ["contact", "ingested", "inhaled", "injury"]},
})
CONTAGION_SCHEMA = _toolbox_schema("Magical Contagion", {})
TRAP_SCHEMA = _toolbox_schema("Trap", {
    "tiers": {
        "type": "array", "minItems": 1,
        "items": {
            "type": "object",
            "properties": {"severity": {"type": "string", "enum": ["nuisance", "deadly"]},
                           "levels": {"type": "string", "pattern": "^[0-9]+–[0-9]+$"}},
            "required": ["severity", "levels"],
            "additionalProperties": False,
        },
    },
    "trigger": _TEXT,
    "duration": _TEXT,
})
# Ловушка SRD 5.1 (#582): ступеней, триггера и длительности редакция не печатает, вид — «Mechanical trap» / «Magic trap».
TRAP_SCHEMA_51 = _toolbox_schema("Trap (SRD 5.1)", {"trap_type": {"type": "string", "enum": ["mechanical", "magic"]}})
TRAP_SCHEMA = {"$schema": TRAP_SCHEMA["$schema"], "title": "Trap", "oneOf": [
    {k: v for k, v in TRAP_SCHEMA.items() if k != "$schema"}, {k: v for k, v in TRAP_SCHEMA_51.items() if k != "$schema"}]}
ENVIRONMENTAL_EFFECT_SCHEMA = _toolbox_schema("Environmental Effect", {})

RESOURCE_SCHEMAS = {
    "spells": SPELL_SCHEMA,
    "monsters": MONSTER_SCHEMA,
    "magic-items": MAGIC_ITEM_SCHEMA,
    "magic-item-groups": MAGIC_ITEM_GROUP_SCHEMA,
    "animals": MONSTER_SCHEMA,
    "weapons": WEAPON_SCHEMA,
    "armor": ARMOR_SCHEMA,
    "equipment": EQUIPMENT_SCHEMA,
    "equipment-groups": EQUIPMENT_GROUP_SCHEMA,
    "conditions": CONDITION_SCHEMA,
    "feats": FEAT_SCHEMA,
    "classes": CLASS_SCHEMA,
    "subclasses": SUBCLASS_SCHEMA,
    "class-options": CLASS_OPTION_SCHEMA,
    "species": SPECIES_SCHEMA,
    "backgrounds": BACKGROUND_SCHEMA,
    "species-lineages": SPECIES_LINEAGE_SCHEMA,
    "languages": LANGUAGE_SCHEMA,
    "choice-lists": CHOICE_LIST_SCHEMA,
    "mounts": MOUNT_SCHEMA,
    "vehicles": VEHICLE_SCHEMA,
    "services": SERVICE_SCHEMA,
    "poisons": POISON_SCHEMA,
    "contagions": CONTAGION_SCHEMA,
    "traps": TRAP_SCHEMA,
    "environmental-effects": ENVIRONMENTAL_EFFECT_SCHEMA,
    # Daggerheart (имена не пересекаются с D&D).
    "ancestries": DH_SECTION_SCHEMA,
    "communities": DH_SECTION_SCHEMA,
    "domain-cards": DH_DOMAIN_CARD_SCHEMA,
    "adversaries": DH_STATBLOCK_SCHEMA,
    "environments": DH_STATBLOCK_SCHEMA,
    # BRP (имена не пересекаются с D&D/DH).
    "skills": BRP_SKILL_SCHEMA,
    "professions": BRP_SECTION_SCHEMA,
    "spot-rules": BRP_SECTION_SCHEMA,
}

# A mechanics file under mechanics/ (Table#2042), served inline in its record (INLINE_MECHANICS_SCHEMA). The inner shape of `sheet` and the
# kinds of `gaps` are the importer's contract and stay open here; the group of a resource and the calendar date are checked in code (`mechanics.file_errors`).
_EMPTY = {"type": "object", "maxProperties": 0}
MECHANICS_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["slug", "format", "basedOn", "contract", "by", "reviewed", "status", "sheet", "run"],
    "properties": {
        "slug": {"type": "string", "minLength": 1},
        "format": {"const": 1},
        "basedOn": {"type": "string", "pattern": "^[0-9a-f]{16}$", "minLength": 16, "maxLength": 16},
        "contract": {
            "type": "object", "additionalProperties": False, "required": ["group", "version", "pack"],
            "properties": {
                "group": {"enum": ["spell", "item", "feature", "condition"]},
                "version": {"type": "integer", "minimum": 1},
                "pack": {"type": "integer", "minimum": 1},
            },
        },
        "by": {"enum": ["codex", "human"]},
        "reviewed": {"type": "boolean"},
        "status": {"enum": ["done", "blocked"]},
        "sheet": {
            "type": "object", "additionalProperties": False, "required": ["en", "ru"],
            "properties": {"en": {"type": "object"}, "ru": {"type": "object"}},
        },
        "answer": {"type": "object"},
        "quotes": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["value", "quote"],
            "properties": {"value": {"type": "string"}, "quote": {"type": "string"}},
        }},
        "gaps": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["quote", "reason", "kind"],
            "properties": {"quote": {"type": "string"}, "reason": {"type": "string"}, "kind": {"type": "string", "minLength": 1}},
        }},
        "blocked": {"type": "array", "minItems": 1, "items": {"type": "string", "pattern": "\\S"}},
        "run": {
            "type": "object", "additionalProperties": False, "required": ["mode", "at"],
            "properties": {
                "mode": {"enum": ["seed", "codex", "human"]},
                "at": {"type": "string", "pattern": "^[0-9]{4}-[0-9]{2}-[0-9]{2}$"},
                "model": {"type": "string", "minLength": 1},
                "effort": {"type": "string", "minLength": 1},
            },
        },
    },
    "allOf": [
        {"if": {"properties": {"status": {"const": "blocked"}}},
         "then": {"required": ["blocked"], "properties": {"sheet": {"properties": {"en": _EMPTY, "ru": _EMPTY}}}},
         "else": {"not": {"required": ["blocked"]}}},
        {"if": {"properties": {"by": {"const": "human"}}}, "then": {"properties": {"reviewed": {"const": True}}}},
        {"if": {"properties": {"run": {"properties": {"mode": {"const": "codex"}}}}},
         "then": {"properties": {"run": {"required": ["model"]}}}},
    ],
}


# The `mechanics` key of a record of a Codex resource (Table#2568): `mechanics.inline` of its file, one language.
INLINE_MECHANICS_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["status", "basedOn", "contract", "by", "reviewed", "sheet"],
    "properties": {
        **{key: MECHANICS_SCHEMA["properties"][key] for key in ("status", "basedOn", "contract", "by", "reviewed", "gaps", "blocked")},
        "sheet": {"type": "object"},
    },
}


def _with_key(schema: dict, key: str, value: dict) -> dict:
    if "oneOf" in schema:
        return {**schema, "oneOf": [_with_key(branch, key, value) for branch in schema["oneOf"]]}
    return {**schema, "properties": {**schema["properties"], key: value}}


def with_mechanics(schema: dict) -> dict:
    """`schema` of a record (or each branch of its `oneOf`) that also allows its `mechanics` key."""
    return _with_key(schema, "mechanics", INLINE_MECHANICS_SCHEMA)


# Mapper file under mapped/<game>/<srd dir>/<resource>/<slug>.json (Table#2568). A string of `data` may stand as a text
# reference `{"$text": <JSON pointer into the record>}`; where it lands is the importer's check.
_HASH = {"type": "string", "pattern": "^[0-9a-f]{16}$", "minLength": 16, "maxLength": 16}
_HASH_PAIR = {
    "type": "object", "additionalProperties": False, "required": ["en", "ru"],
    "properties": {"en": _HASH, "ru": {"anyOf": [_HASH, {"type": "null"}]}},
}
_MAPPED_DATA = {
    "$id": "urn:omnisgm:mapped-data",
    "type": "object",
    "not": {"required": ["$text"]},
    "additionalProperties": {"$ref": "#/$defs/value"},
    "$defs": {"value": {"anyOf": [
        {"type": ["string", "number", "boolean", "null"]},
        {"type": "array", "items": {"$ref": "#/$defs/value"}},
        {"type": "object", "additionalProperties": False, "required": ["$text"],
         "properties": {"$text": {"type": "string", "pattern": "^(/([^~/]|~[01])*)+$"}}},
        {"type": "object", "not": {"required": ["$text"]}, "additionalProperties": {"$ref": "#/$defs/value"}},
    ]}},
}
_MAPPED_PART = {
    "category": {"type": "string", "minLength": 1},
    "subcategory": {"anyOf": [{"type": "string", "minLength": 1}, {"type": "null"}]},
    "data": _MAPPED_DATA,
    "mechanics": {"const": True},
}
_MAPPED_ENVELOPE = {
    "basedOn": _HASH_PAIR,
    "deps": {"type": "object", "propertyNames": {"pattern": "^[a-z0-9-]+/[a-z0-9-]+$", "not": {"pattern": "\\s"}}, "additionalProperties": _HASH_PAIR},
    "mapper": {"type": "object", "additionalProperties": False, "required": ["version"],
               "properties": {"version": {"type": "integer", "minimum": 1}}},
}
_MAPPED_LANG = {"type": "object", "additionalProperties": False, "required": ["category", "subcategory", "data"],
                "properties": _MAPPED_PART}
MAPPED_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["slug", "format", "basedOn", "deps", "mapper", "en", "ru"],
    "properties": {
        "slug": {"type": "string", "minLength": 1},
        "format": {"const": 1},
        **_MAPPED_ENVELOPE,
        "en": _MAPPED_LANG,
        "ru": _MAPPED_LANG,
    },
}

# The `mapped` key of a record: `mapped.inline` of its file, one language.
INLINE_MAPPED_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["basedOn", "deps", "mapper", "category", "subcategory", "data"],
    "properties": {**_MAPPED_ENVELOPE, **_MAPPED_PART},
}


def with_mapped(schema: dict) -> dict:
    """`schema` of a record (or each branch of its `oneOf`) that also allows its `mapped` key."""
    return _with_key(schema, "mapped", INLINE_MAPPED_SCHEMA)
