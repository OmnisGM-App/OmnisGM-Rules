#!/usr/bin/env python3
"""Generate static JSON API from D&D SRD Markdown sources.

Usage:
    python3 .github/scripts/generate_api.py --src-root src/dnd --output-dir site/api
"""

import argparse
import copy
import json
import re
import sys
from pathlib import Path

# Add scripts dir to path so parsers package is importable
sys.path.insert(0, str(Path(__file__).resolve().parent))

# jsonschema is only needed for validation. Keep it optional so build-time data
# generation (Astro prebuild → getStaticPaths) can run with plain python3, without
# installing pip packages in CI.
try:
    import jsonschema
except ImportError:
    jsonschema = None

import importlib

from parsers import (parse_spells, parse_monsters, parse_proficiency_by_cr, parse_magic_items,
                     parse_weapons, parse_armor, parse_equipment,
                     parse_conditions, parse_feats, parse_races, parse_origins, parse_backgrounds_51, structure_backgrounds,
                     structure_species,
                     parse_caster_shares, parse_class, parse_class_options, parse_standard_arrays, parse_subclasses,
                     parse_multiclass_rules,
                     parse_defs, parse_tagged_defs, parse_untagged_defs, parse_section_tables,
                     parse_ancestries, parse_communities, parse_domain_cards,
                     parse_adversaries, parse_environments, parse_dh_glossary,
                     parse_brp_skills, parse_brp_professions, parse_brp_spot_rules,
                     parse_table_terms, parse_languages, parse_price_tables, parse_toolbox)
from parsers.base import slugify
from parsers.spell import parse_area_51
from schemas import MAPPED_SCHEMA, MECHANICS_SCHEMA, RESOURCE_SCHEMAS, SYSTEM_SCHEMA, with_mapped, with_mechanics
import mapped
import mechanics
from choices import SCHOOLS, attach_choices, build_choice_lists
from kits import attach_kits


def load_game_config(game: str):
    """Игро-специфичный конфиг: config.py (dnd) / config_{game}.py (daggerheart, …).

    Держит SOURCES, SKIP_HEADINGS_*, SYSTEM/SYSTEM_NAME/VERSION_NAMES. Разнесено по
    играм, чтобы D&D-пайплайн оставался нетронутым при добавлении новых систем.
    """
    return importlib.import_module("config" if game == "dnd" else f"config_{game}")


_RU_EN_MAP_CACHE: dict[str, dict[str, str]] = {}


def load_ru_to_en_map(src_root: Path) -> dict[str, str]:
    """Build {RU term → EN term} from the authoritative base dictionary.

    Used to backfill name_en (and thus a canonical English slug) for RU entities
    whose headings lack the "(English)" suffix — notably conditions, which read
    "#### Ослеплённый [Состояние]" with no inline English. Columns:
    | Оригинал 5.2 | Оригинал 5.1 | Перевод | ... |  → map[Перевод] = Оригинал 5.2.
    """
    key = str(src_root)
    if key in _RU_EN_MAP_CACHE:
        return _RU_EN_MAP_CACHE[key]

    mapping: dict[str, str] = {}
    dict_path = src_root / "translate" / "01_dictionary_base.md"
    if dict_path.is_file():
        for line in dict_path.read_text(encoding="utf-8").splitlines():
            if not line.startswith("|") or "---" in line:
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) >= 3 and cells[0] not in ("Оригинал 5.2", "Оригинал"):
                en, ru = cells[0], cells[2]
                if en and ru and en != "—" and ru not in mapping:
                    mapping[ru] = en
    _RU_EN_MAP_CACHE[key] = mapping
    return mapping


def backfill_name_en(entities: list[dict], src_root: Path) -> None:
    """For RU entities missing name_en, fill it from the base dictionary and
    re-slug on the canonical English name (so /ru and /en share one slug)."""
    mapping = load_ru_to_en_map(src_root)
    for entity in entities:
        if entity.get("name_en"):
            continue
        en = mapping.get(entity.get("name", ""))
        if en:
            entity["name_en"] = en
            entity["slug"] = slugify(en)


def _num_key(s: str | None) -> str | None:
    """Языко-инвариантный числовой ключ: только цифры («10 GP»/«10 зм» → «10»,
    «1,500 GP»/«1500 зм» → «1500», «4 lb.»/«4 фнт.» → «4»)."""
    if not s:
        return None
    digits = re.sub(r"[^\d]", "", str(s))
    return digits or None


def _dice_key(s: str | None) -> str | None:
    """Языко-инвариантная нотация кубиков: RU пишет «1к4», EN «1d4» (и «д»/заглавные
    варианты). Отпечаток должен совпадать → сводим разделитель к «d». Отображаемое
    значение НЕ трогаем (RU-страницы легитимно используют «к», как в тексте заклинаний)."""
    if not s:
        return None
    # Только разделитель кубиков (между цифрами: «1к4»→«1d4»), не любую букву в строке.
    return re.sub(r"(?<=\d)[кКдДdD](?=\d)", "d", str(s)).lower()


def _weapon_fp(e: dict) -> tuple:
    return (e["category"], e["type"], _dice_key(e["damage_dice"]), e["damage_type"],
            _num_key(e.get("weight")), _num_key(e.get("cost")),
            e.get("range_normal"), e.get("range_long"))


def _armor_fp(e: dict) -> tuple:
    return (e["category"], e["ac_base"], e.get("ac_dex_bonus"), e.get("ac_max_dex"),
            e.get("strength_req"), e.get("stealth_disadvantage"),
            _num_key(e.get("weight")), _num_key(e.get("cost")))


_STAT_TABLE_FP = {"weapons": _weapon_fp, "armor": _armor_fp}

# Механически-идентичные RU-пары (один отпечаток, различимы ТОЛЬКО именем): RU-имя → EN-имя.
# 5.1 Глефа/Алебарда — одинаковые стат-блоки, мастерства нет → fingerprint не разводит.
# Новые коллизии ловит assert уникальности слагов (main) и требует явной записи здесь.
_FP_COLLISION_RU_EN = {"Глефа": "Glaive", "Алебарда": "Halberd"}


# Чем стреляет оружие SRD 5.1: в ячейке таблицы оружия стоит дистанция без боеприпаса, сам он — строка
# таблицы снаряжения (Arrows, Crossbow bolts, Sling bullets, Blowgun needles). Ключ — слаг оружия.
AMMUNITION_51 = {
    "blowgun": ("Needle", "игла"), "crossbow-hand": ("Bolt", "болт"), "crossbow-heavy": ("Bolt", "болт"),
    "crossbow-light": ("Bolt", "болт"), "longbow": ("Arrow", "стрела"), "shortbow": ("Arrow", "стрела"),
    "sling": ("Bullet", "снаряд"),
}


def name_ammunition(all_data: dict) -> list[str]:
    """Свойство «Ammunition (Range 80/320)» без боеприпаса получает его в записи 5.2: «…; Arrow)» (#577)."""
    errors: list[str] = []
    for (ver, lang, resource), weapons in all_data.items():
        if resource != "weapons":
            continue
        for weapon in weapons:
            for i, prop in enumerate(weapon["properties"]):
                if not re.match(r"(Ammunition|Боеприпас) \(", prop) or ";" in prop:
                    continue
                if weapon["slug"] not in AMMUNITION_51:
                    errors.append(f"{ver}/{lang}/weapons/{weapon['slug']}: боеприпас оружия не объявлен в AMMUNITION_51")
                    continue
                weapon["properties"][i] = f"{prop[:-1]}; {AMMUNITION_51[weapon['slug']][lang != 'en']})"
    return errors


def align_stat_table_name_en(all_data: dict) -> None:
    """Проставить RU-оружию/доспехам name_en + канонический (англ.) слаг.

    Их имена — в ячейках таблиц (не в заголовках со скобкой «(English)»), а таблицы
    отсортированы по алфавиту КАЖДОГО языка отдельно → позиционная сверка EN↔RU неверна,
    в словаре имён нет. Зато стат-блок языко-инвариантен: сверяем RU→EN по «отпечатку»
    (категория/урон/вес/цена-число/…). Механически-идентичные пары (Glaive/Halberd — один
    отпечаток) разводим по мастерству: 1-й проход учит карту «RU-мастерство → EN» на
    однозначных строках (Greatsword→Graze, Greataxe→Cleave), 2-й — разрешает коллизии.
    """
    for (ver, lang, resource), ru_entities in all_data.items():
        if lang != "ru" or resource not in _STAT_TABLE_FP:
            continue
        en_entities = all_data.get((ver, "en", resource))
        if not en_entities:
            continue
        fp = _STAT_TABLE_FP[resource]
        en_by_fp: dict[tuple, list[dict]] = {}
        for e in en_entities:
            en_by_fp.setdefault(fp(e), []).append(e)

        mastery_ru_en: dict[str, str] = {}
        pending: list[dict] = []
        for r in ru_entities:
            bucket = en_by_fp.get(fp(r), [])
            if len(bucket) == 1:
                e = bucket[0]
                r["name_en"] = e["name"]
                r["slug"] = e["slug"]
                if resource == "weapons" and r.get("mastery") and e.get("mastery"):
                    mastery_ru_en[r["mastery"]] = e["mastery"]
            else:
                pending.append(r)

        for r in pending:
            bucket = en_by_fp.get(fp(r), [])
            target = None
            # (а) курируемый разрешитель для стат-идентичных пар, различимых только именем.
            want_en = _FP_COLLISION_RU_EN.get(r.get("name"))
            if want_en:
                target = next((e for e in bucket if e["name"] == want_en), None)
            # (б) по мастерству (5.2) — только при реальном маппинге (иначе 5.1 с mastery=None
            # ложно матчит первого кандидата и молча слепляет пару в один слаг).
            if target is None and resource == "weapons":
                want = mastery_ru_en.get(r.get("mastery"))
                if want is not None:
                    target = next((e for e in bucket if e.get("mastery") == want), None)
            if target is None:
                target = bucket[0] if bucket else None
                print(f"  Warning: неоднозначный name_en для RU {resource} "
                      f"{r.get('name')!r} — взят первый кандидат", file=sys.stderr)
            if target:
                r["name_en"] = target["name"]
                r["slug"] = target["slug"]
            else:
                print(f"  Warning: не найден EN-аналог для RU {resource} "
                      f"{r.get('name')!r}", file=sys.stderr)


def align_positional_name_en(all_data: dict, resources: tuple[str, ...]) -> None:
    """RU-определениям (свойства/мастерства оружия) — name_en + канонический слаг по позиции.

    Порядок определений в EN и RU одинаков (построчный паритет главы), поэтому RU[i] ↔ EN[i].
    """
    for (ver, lang, resource), ru_entities in list(all_data.items()):
        if lang != "ru" or resource not in resources:
            continue
        # Записи, у которых name_en уже проставлен (напр. rules-terms 5.1 берёт слаг из
        # EN-колонки RU-таблицы) — не выравниваем позиционно и не считаем расхождением.
        pending = [r for r in ru_entities if not r.get("name_en")]
        if not pending:
            continue
        en_entities = all_data.get((ver, "en", resource))
        if not en_entities:
            continue
        if len(en_entities) != len(ru_entities):
            print(f"  Warning: {resource} EN/RU count mismatch "
                  f"({len(en_entities)}/{len(ru_entities)}) — name_en не выровнен", file=sys.stderr)
            continue
        for r, e in zip(ru_entities, en_entities):
            r["name_en"] = e["name"]
            r["slug"] = e["slug"]


def backfill_spell_area(all_data: dict) -> None:
    """RU-заклинаниям — area по слагу из EN (форма извлекается только из EN-описания)."""
    for (ver, lang, resource), spells in all_data.items():
        if lang != "en" or resource != "spells":
            continue
        en_area = {s["slug"]: s.get("area") for s in spells}
        ru = all_data.get((ver, "ru", "spells"))
        if not ru:
            continue
        for s in ru:
            if s.get("area") is None and en_area.get(s["slug"]):
                s["area"] = en_area[s["slug"]]


def align_toolbox(all_data: dict, resources: tuple[str, ...]) -> list[str]:
    """RU-записям главы «Gameplay Toolbox» (#560) — слаг и name_en EN-записи на той же строке файла.

    Разное число записей или пара на разных строках — ошибка: позиционный слаг иначе достался бы чужой записи.
    """
    errors = []
    for (ver, lang, resource), ru_entities in all_data.items():
        if lang != "ru" or resource not in resources:
            continue
        en_entities = all_data.get((ver, "en", resource), [])
        if len(en_entities) != len(ru_entities):
            errors.append(f"{ver}/{resource}: EN {len(en_entities)} entries, RU {len(ru_entities)}")
            continue
        for r, e in zip(ru_entities, en_entities):
            if r["source_line"] != e["source_line"]:
                errors.append(f"{ver}/{resource}: RU «{r['name']}» at line {r['source_line']}, "
                              f"EN «{e['name']}» at line {e['source_line']}")
                continue
            r["slug"], r["name_en"] = e["slug"], e["name"]
    return errors


def resolve_cross_refs(all_data: dict) -> None:
    """Resolve spell name → slug cross-references for monsters and magic items."""
    spell_lookup: dict[tuple[str, str], dict[str, str]] = {}

    for key, entities in all_data.items():
        ver, lang, resource = key
        if resource != "spells":
            continue
        lookup = {}
        for spell in entities:
            lookup[spell["name"].lower()] = spell["slug"]
            if spell.get("name_en"):
                lookup[spell["name_en"].lower()] = spell["slug"]
        spell_lookup[(ver, lang)] = lookup

    for key, entities in all_data.items():
        ver, lang, resource = key
        if resource not in ("monsters", "animals", "magic-items"):
            continue
        lookup = spell_lookup.get((ver, lang), {})
        if not lookup:
            continue
        for entity in entities:
            if "spells" in entity and entity["spells"]:
                resolved = []
                for spell_name in entity["spells"]:
                    slug = lookup.get(spell_name.lower())
                    if slug:
                        resolved.append(slug)
                entity["spells"] = resolved


_ITALIC_RUN = re.compile(r"(?<!\*)\*([^*]+?)\*(?!\*)")


def pair_item_spells(all_data: dict) -> list[str]:
    """`magic-items.spells` одинаков в обоих языках (#577): EN — курсив и оборот «cast <заклинание редакции>»,
    RU — список EN-записи с тем же слагом. Разное число курсивных фрагментов в текстах пары — ошибка:
    курсив держит и этот список, и подсказки сайта."""
    errors: list[str] = []
    for (ver, lang, resource), items in all_data.items():
        if lang != "en" or resource != "magic-items":
            continue
        names = {}
        for spell in all_data.get((ver, "en", "spells"), []):
            names[spell["name"].lower()] = spell["slug"]
        cast = re.compile(r"\bcasts?\s+(?:the\s+)?(" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True)) + r")\b",
                          re.IGNORECASE) if names else None
        for item in items:
            plain = item["description_md"].replace("*", "")
            for found in (cast.findall(plain) if cast else []):
                slug = names[found.lower()]
                if slug not in item["spells"]:
                    item["spells"].append(slug)
        en = {i["slug"]: i for i in items}
        for item in all_data.get((ver, "ru", "magic-items"), []):
            pair = en.get(item["slug"])
            if not pair:
                continue
            runs = [len(_ITALIC_RUN.findall(i["description_md"])) for i in (pair, item)]
            if runs[0] != runs[1]:
                errors.append(f"{ver}/magic-items/{item['slug']}: italic runs EN {runs[0]}, RU {runs[1]}")
            item["spells"] = list(pair["spells"])
    return errors


def inject_spell_subclasses(all_data: dict) -> None:
    """`spells.subclasses` — подклассы, которые держат заклинание подготовленным (#367).

    Берётся из `subclasses[].always_prepared` того же языка, уже со слагами. Подкласс с таблицами
    на выбор (Круг Земли) пишется с выбором в скобках: «Circle of the Land (Arid Land)».
    """
    for (ver, lang, resource), subclasses in all_data.items():
        if resource != "subclasses":
            continue
        labels: dict[str, set[str]] = {}
        for sub in subclasses:
            for row in sub["always_prepared"]:
                label = f"{sub['name']} ({row['choice']['name']})" if row["choice"] else sub["name"]
                for slug in row["spells"]:
                    labels.setdefault(slug, set()).add(label)
        for spell in all_data.get((ver, lang, "spells"), []):
            if spell["slug"] in labels:
                spell["subclasses"] = sorted(labels[spell["slug"]])


def slug_spell_refs(all_data: dict) -> list[str]:
    """`class_slugs` и `school_slug` рядом с подписями `classes` и `school` (#482, #577).
    Класс находится по имени в `classes` того же языка; школа RU — от EN-заклинания с тем же слагом."""
    errors: list[str] = []
    known = {c["slug"] for (_, _, resource), classes in all_data.items() if resource == "classes" for c in classes}
    for (ver, lang, resource), spells in all_data.items():
        if resource != "spells":
            continue
        en_spells = {s["slug"]: s for s in all_data.get((ver, "en", "spells"), [])}
        by_name = {c["name"]: c["slug"] for c in all_data.get((ver, lang, "classes"), [])}
        for spell in spells:
            en = en_spells.get(spell["slug"], {})
            if by_name:
                slugs = [by_name.get(name) for name in spell["classes"]]
            else:
                # Редакция без ресурса классов (SRD 5.1): слаг — из EN-подписи класса того же заклинания.
                slugs = [slugify(name) for name in en.get("classes", [])]
                if len(slugs) != len(spell["classes"]):
                    slugs.append(None)
            missing = [name for name, slug in zip(spell["classes"], slugs) if slug not in known] or slugs[len(spell["classes"]):]
            school = slugify(en.get("school", ""))
            if missing or school not in SCHOOLS:
                errors.append(f"{ver}/{lang}/spells/{spell['slug']}: класс {missing} или школа {school!r} не найдены")
            spell["class_slugs"] = slugs
            spell["school_slug"] = school
    return errors


# Ресурсы, которые нужны страницам сайта, но не входят в публичный API: пишутся только с `--site-data`.
SITE_ONLY = {"equipment-groups", "magic-item-groups"}


_COINS = {"зм": "gp", "см": "sp", "мм": "cp", "эм": "ep", "пм": "pp"}


def _coin(text: str | None) -> str:
    """Монета цены без языка: «зм» и «GP» — `gp`; текста без монеты — пустая строка."""
    text = (text or "").lower()
    return next((code for word, code in _COINS.items() if word in text), None) or \
        next((code for code in _COINS.values() if code in text), "")


def pair_gear_rows(all_data: dict) -> list[str]:
    """Строки таблиц снаряжения SRD 5.1 (#577): RU-запись получает слаг, `name_en` и `group` от EN-строки на том же
    месте таблицы; цена с монетой, вес и число в пачке обязаны совпасть. Разновидность получает текст своей
    категории. Запись строки помечается `_api_only`: страниц сайта у неё нет (#586), см. `drop_api_only`."""
    errors: list[str] = []

    def facts(item):
        digits = [re.sub(r"[^\d½¼]", "", str(item[k] or "")) for k in ("cost", "weight", "quantity")]
        return (*digits, _coin(item["cost"]))

    for (ver, lang, resource) in [k for k in all_data if k[1] == "en" and k[2] == "equipment"]:
        en_items, ru_items = all_data[(ver, "en", resource)], all_data.get((ver, "ru", resource), [])
        en, ru = ([i for i in items if "_row" in i] for items in (en_items, ru_items))
        if not en and not ru:
            continue
        if [i["_row"] for i in en] != [i["_row"] for i in ru]:
            odd = sorted({i["_row"] for i in en} ^ {i["_row"] for i in ru})
            errors.append(f"{ver}/equipment: строки таблиц EN и RU не парны: {odd[:5]}")
            continue
        for e, r in zip(en, ru):
            if facts(e) != facts(r):
                errors.append(f"{ver}/ru/equipment: «{r['name']}» не сходится с EN «{e['name']}» по цене, весу или числу")
            r["slug"], r["name_en"], r["group"] = e["slug"], e["name"], e["group"]
        for items in (en_items, ru_items):
            by_slug = {i["slug"]: i for i in items}
            if len(by_slug) != len(items):
                seen = [i["slug"] for i in items]
                errors.append(f"{ver}/equipment: слаг встречается дважды: {sorted({x for x in seen if seen.count(x) > 1})}")
            for item in items:
                if item.pop("_row", None):
                    item["_api_only"] = True
                    if item["group"]:
                        item["description_md"] = by_slug.get(item["group"], {}).get("description_md", "")
    return errors


def drop_api_only(all_data: dict, site_data: bool) -> None:
    """Записи только для API (`_api_only`) в сборку сайта не идут: у них нет страниц, ссылок и подсказок.
    Записи только для сайта (`_site_only`) не идут в API: там их заменяют разновидности."""
    for key, entities in all_data.items():
        api = {id(e) for e in entities if e.pop("_api_only", False)}
        site = {id(e) for e in entities if e.pop("_site_only", False)}
        dropped = api if site_data else site
        if dropped:
            all_data[key] = [e for e in entities if id(e) not in dropped]


def pair_bonus_items(all_data: dict) -> list[str]:
    """Разновидности «+1, +2, +3» SRD 5.1 (#577): RU получает слаг и `name_en` от EN по позиции; семейство,
    бонус и редкость пары обязаны совпасть."""
    errors: list[str] = []
    for (ver, lang, resource) in [k for k in all_data if k[1] == "ru" and k[2] == "magic-items"]:
        en, ru = ([i for i in all_data.get((ver, code, resource), []) if i.get("_api_only") and i["bonus"]] for code in ("en", "ru"))
        if len(en) != len(ru):
            errors.append(f"{ver}/magic-items: разновидностей с бонусом EN {len(en)}, RU {len(ru)}")
            continue
        for e, r in zip(en, ru):
            if (r["group"], r["bonus"], r["rarity"]) != (e["group"], e["bonus"], e["rarity"]):
                errors.append(f"{ver}/ru/magic-items: «{r['name']}» ({r['group']}, +{r['bonus']}, {r['rarity']}) не сходится с EN «{e['name']}» ({e['group']}, +{e['bonus']}, {e['rarity']})")
            r["slug"], r["name_en"] = e["slug"], e["name"]
    return errors


def build_magic_item_groups(all_data: dict) -> list[str]:
    """Семейства магических предметов 5.2 (#412): запись-семейство уходит из `magic-items` в
    `magic-item-groups` (только для страниц сайта), в `magic-items` остаются её разновидности с `group`.

    RU-разновидность получает слаг и `name_en` от EN по позиции в семействе; число разновидностей и
    редкость каждой обязаны совпасть.
    """
    errors: list[str] = []
    for (ver, lang, resource) in [k for k in all_data if k[2] == "magic-items"]:
        items = all_data[(ver, lang, resource)]
        groups = [i for i in items if i.pop("_group", False)]
        if not groups:
            continue
        all_data[(ver, lang, "magic-items")] = [i for i in items if i not in groups]
        all_data[(ver, lang, "magic-item-groups")] = [
            {"slug": g["slug"], "name": g["name"], "name_en": g["name_en"], "type": g["type"], "subtype": g["subtype"],
             "rarities": g["rarities"], "attunement": g["attunement"], "description_md": g["description_md"],
             "items": [i["slug"] for i in items if i["group"] == g["slug"]]} for g in groups]
    for (ver, lang, resource) in [k for k in all_data if k[1] == "ru" and k[2] == "magic-item-groups"]:
        en_items = all_data.get((ver, "en", "magic-items"), [])
        ru_items = all_data[(ver, "ru", "magic-items")]
        for group in all_data[(ver, "ru", "magic-item-groups")]:
            en = [i for i in en_items if i["group"] == group["slug"]]
            ru = [i for i in ru_items if i["group"] == group["slug"]]
            if len(en) != len(ru):
                errors.append(f"{ver}/ru/{group['slug']}: разновидностей RU {len(ru)}, EN {len(en)}")
                continue
            for e, r in zip(en, ru):
                if r["rarity"] != e["rarity"]:
                    errors.append(f"{ver}/ru/{group['slug']}: «{r['name']}» ({r['rarity']}) не сходится с EN «{e['name']}» ({e['rarity']})")
                r["slug"], r["name_en"] = e["slug"], e["name"]
            group["items"] = [i["slug"] for i in ru]
    return errors


def build_equipment_groups(all_data: dict) -> list[str]:
    """Составное снаряжение 5.2 (#412): записи-таблицы уходят из `equipment` в `equipment-groups`,
    в `equipment` остаются их разновидности с полем `group`.

    `equipment-groups` — не ресурс API (`SITE_ONLY`): группа остаётся страницей сайта и значением поля
    `group` у своих предметов, а в API и в компендиум Table не идёт.

    RU-разновидность получает слаг и `name_en` от EN по позиции в группе; число разновидностей, пачки
    и число в цене и весе обязаны совпасть — иначе RU-строка стоит не напротив своей EN.
    """
    errors: list[str] = []

    def number(text):
        """Число и монета без языка: «1 зм» и «1 GP» равны, «1 см» и «1 GP» — нет."""
        return re.sub(r"[^\d½¼.,]", "", (text or "").lower()) + _coin(text)

    for (ver, lang, resource) in [k for k in all_data if k[2] == "equipment"]:
        items = all_data[(ver, lang, resource)]
        groups = [i for i in items if i.pop("_group", False)]
        if not groups:
            continue
        all_data[(ver, lang, "equipment")] = [i for i in items if i not in groups]
        all_data[(ver, lang, "equipment-groups")] = [
            {"slug": g["slug"], "name": g["name"], "name_en": g["name_en"], "section": g["section"],
             "description_md": g["description_md"],
             "items": [i["slug"] for i in items if i["group"] == g["slug"]]} for g in groups]
    for (ver, lang, resource) in [k for k in all_data if k[1] == "ru" and k[2] == "equipment-groups"]:
        en_items = all_data.get((ver, "en", "equipment"), [])
        ru_items = all_data[(ver, "ru", "equipment")]
        for group in all_data[(ver, "ru", "equipment-groups")]:
            en = [i for i in en_items if i["group"] == group["slug"]]
            ru = [i for i in ru_items if i["group"] == group["slug"]]
            if len(en) != len(ru):
                errors.append(f"{ver}/ru/{group['slug']}: разновидностей RU {len(ru)}, EN {len(en)}")
                continue
            for e, r in zip(en, ru):
                if (number(r["cost"]), number(r["weight"]), r["quantity"]) != (number(e["cost"]), number(e["weight"]), e["quantity"]):
                    errors.append(f"{ver}/ru/{group['slug']}: «{r['name']}» не сходится с EN «{e['name']}» по цене, весу или числу")
                r["slug"], r["name_en"] = e["slug"], e["name"]
            group["items"] = [i["slug"] for i in ru]
    return errors


def build_species_lineages(all_data: dict) -> list[str]:
    """Виды 5.2 структурой и ресурс `species-lineages` (#413).

    EN разбирается по объявлению наследий, RU — по форме EN: те же абзацы по позиции. RU получает из EN
    слаг наследия и `name_en`; расхождение числа видов, особенностей или размеров — ошибка.
    """
    errors: list[str] = []
    for (ver, lang, resource) in [k for k in all_data if k[1] == "en" and k[2] == "species"]:
        en = all_data[(ver, "en", "species")]
        if not en:
            continue
        try:
            en_lineages, shape = structure_species(en, "en")
            all_data[(ver, "en", "species-lineages")] = en_lineages
            ru = all_data.get((ver, "ru", "species"))
            if ru is None:
                continue
            ru_lineages, _ = structure_species(ru, "ru", shape)
        except ValueError as err:
            errors.append(f"{ver}: {err}")
            continue
        for e, r in zip(en, ru):
            if (r["slug"], r["size"]["options"], r["speed"], len(r["traits"])) != \
                    (e["slug"], e["size"]["options"], e["speed"], len(e["traits"])):
                errors.append(f"{ver}/ru/{r['slug']}: структура RU ≠ EN (вид, размер, скорость, число особенностей)")
                continue
            r["senses"] = [dict(sense) for sense in e["senses"]]
            for te, tr in zip(e["traits"], r["traits"]):
                tr["level"] = te["level"]
                sense = next((s for s in e["senses"] if s["kind"] == te["name"].lower()), None)
                if sense and not re.search(rf"\b{sense['range']} фут", tr["description_md"]):
                    errors.append(f"{ver}/ru/{r['slug']}: в особенности «{tr['name']}» нет дальности {sense['range']} из EN")
                if te["level"] and not re.search(rf"\b{te['level']}-го уровня персонажа", tr["description_md"]):
                    errors.append(f"{ver}/ru/{r['slug']}: в особенности «{tr['name']}» нет уровня {te['level']} из EN")
        for e, r in zip(en_lineages, ru_lineages):
            if r["species"] != e["species"] or len(r["details"]) != len(e["details"]):
                errors.append(f"{ver}/ru: наследие «{r['name']}» не сходится с EN «{e['name']}»")
            r["slug"], r["name_en"] = e["slug"], e["name"]
        all_data[(ver, "ru", "species-lineages")] = ru_lineages
    return errors


def resolve_lineage_grants(all_data: dict) -> list[str]:
    """`grants` наследий (#476): имена заклинаний EN → слаги `spells` той же версии, у заклинания с уровнем —
    бесплатные сотворения из текста; типы урона — из закрытого списка. RU — копия EN по слагу наследия, а
    имена заклинаний RU `spells` и числа обязаны стоять в тексте RU-наследия."""
    from choices import DAMAGE_TYPES  # noqa: PLC0415
    errors: list[str] = []
    for (ver, lang, resource) in [k for k in all_data if k[1] == "en" and k[2] == "species-lineages"]:
        spells = {s["name"]: s for s in all_data.get((ver, "en", "spells"), [])}
        by_slug = {}
        for lineage in all_data[(ver, "en", resource)]:
            grants = lineage["grants"]
            if grants is None:
                errors.append(f"{ver}/en/{lineage['slug']}: у наследия нет grants")
                continue
            free = grants.pop("_spell_uses")
            resolved = []
            for entry in grants["spells"]:
                spell = spells.get(entry["name"])
                if spell is None:
                    errors.append(f"{ver}/en/{lineage['slug']}: заклинание «{entry['name']}» не найдено в spells")
                    continue
                if spell["level"] and free is None:
                    errors.append(f"{ver}/en/{lineage['slug']}: у «{entry['name']}» нет фразы о бесплатных сотворениях")
                resolved.append({"slug": spell["slug"], "level": entry["level"],
                                 "uses": dict(free) if spell["level"] and free else None})
            grants["spells"] = resolved
            for damage in dict.fromkeys([grants["damage_type"], *grants["resistances"]]):
                if damage is not None and damage not in DAMAGE_TYPES:
                    errors.append(f"{ver}/en/{lineage['slug']}: тип урона «{damage}» вне списка")
            by_slug[lineage["slug"]] = lineage
        ru_spells = {s["slug"]: s for s in all_data.get((ver, "ru", "spells"), [])}
        for lineage in all_data.get((ver, "ru", resource), []):
            source = by_slug.get(lineage["slug"])
            if source is None:
                errors.append(f"{ver}/ru/{lineage['slug']}: наследия нет в EN")
                continue
            lineage["grants"] = copy.deepcopy(source["grants"])
            text = lineage["description_md"]
            for entry in lineage["grants"]["spells"]:
                spell = ru_spells.get(entry["slug"])
                if spell is None:
                    errors.append(f"{ver}/ru/{lineage['slug']}: заклинания «{entry['slug']}» нет в RU spells")
                elif f"*{spell['name']}*" not in text:
                    errors.append(f"{ver}/ru/{lineage['slug']}: в тексте нет заклинания «{spell['name']}» ({entry['slug']})")
            for key in ("darkvision", "speed_min"):
                value = lineage["grants"][key]
                if value is not None and not re.search(rf"\b{value} фут", text):
                    errors.append(f"{ver}/ru/{lineage['slug']}: в тексте нет числа {key} = {value} из EN")
    return errors


def pair_backgrounds_51(en: list[dict], ru: list[dict]) -> list[str]:
    """Предыстории SRD 5.1 (#582): RU-запись получает слаг, `name_en`, слаги навыков и число языков из EN по позиции."""
    if len(en) != len(ru):
        return [f"srd51: backgrounds EN {len(en)}, RU {len(ru)}"]
    errors = []
    for source, bg in zip(en, ru):
        if len(bg["skills"]["text"].split(",")) != len(source["skills"]["slugs"]):
            errors.append(f"srd51/ru/{source['slug']}: навыков в RU «{bg['skills']['text']}» не столько, сколько в EN")
        bg.update(slug=source["slug"], name_en=source["name"])
        bg["skills"]["slugs"] = source["skills"]["slugs"]
        bg["languages"]["choose"] = source["languages"]["choose"]
    return errors


def build_backgrounds(all_data: dict) -> list[str]:
    """Предыстории 5.2 структурой (#413): характеристики, черта, навыки и инструмент — кодами и слагами.

    Слаг черты сверяется с `feats`, слаг инструмента — с `equipment`, группа выбора — с `equipment-groups`, вариант черты —
    с `classes`. RU разбирается на те же факты и получает коды и слаги из EN по слагу предыстории.
    """
    errors: list[str] = []
    for (ver, lang, resource) in [k for k in all_data if k[1] == "en" and k[2] == "backgrounds"]:
        en = all_data[(ver, "en", "backgrounds")]
        ru = all_data.get((ver, "ru", "backgrounds"), [])
        if ver == "srd51":
            errors += pair_backgrounds_51(en, ru)
            continue
        try:
            structure_backgrounds(en, "en")
            structure_backgrounds(ru, "ru")
        except ValueError as err:
            errors.append(f"{ver}: {err}")
            continue
        known = {res: {e["slug"] for e in all_data.get((ver, "en", res), [])}
                 for res in ("feats", "equipment", "equipment-groups", "classes")}
        for bg in en:
            for what, slug, res in (("feat", bg["feat"]["slug"], "feats"), ("feat variant", bg["feat"]["variant"], "classes"),
                                    ("tool", bg["tool"]["slug"], "equipment"),
                                    ("tool choice", bg["tool"]["choose_from"], "equipment-groups")):
                if slug is not None and slug not in known[res]:
                    errors.append(f"{ver}/en/{bg['slug']}: {what} «{slug}» не найден в {res}")
        en_by_slug = {bg["slug"]: bg for bg in en}
        for bg in ru:
            source = en_by_slug.get(bg["slug"])
            if not source:
                errors.append(f"{ver}/ru/{bg['slug']}: предыстории нет в EN")
                continue
            if bg["_shape"] != source["_shape"]:
                errors.append(f"{ver}/ru/{bg['slug']}: форма RU {bg['_shape']} ≠ EN {source['_shape']} "
                              "(характеристики, навыки, вариант черты, выбор инструмента)")
            bg["ability_scores"]["abilities"] = source["ability_scores"]["abilities"]
            bg["feat"].update(slug=source["feat"]["slug"], variant=source["feat"]["variant"])
            bg["skills"]["slugs"] = source["skills"]["slugs"]
            bg["tool"].update(slug=source["tool"]["slug"], choose_from=source["tool"]["choose_from"])
        if len(ru) != len(en):
            errors.append(f"{ver}: backgrounds EN {len(en)}, RU {len(ru)}")
        for bg in en + ru:
            del bg["_shape"]
    return errors


def _class_shape(c: dict) -> tuple:
    prog = c["progression"]
    return ([f["level"] for f in c["features"]], len(prog["columns"]),
            [(r["level"], r["proficiency_bonus"], r["spell_slots"], len(r["features"]),
              [re.sub(r"\D", "", v) for v in
               (r["values"].values() if isinstance(r["values"], dict) else r["values"])])
             for r in prog["rows"]],
            [(r["level"], len(r["spells"])) for r in c["always_prepared"]],
            c["hit_die"], c["proficiencies"]["skills"]["choose"],
            c["proficiencies"]["tools"] is None,
            [bool(c["multiclass"][k]["text"]) for k in ("armor", "weapons")],
            c["multiclass"]["tools"] is None,
            c["multiclass"]["skills"] and bool(re.search(r"skill list|из списка", c["multiclass"]["skills"]["text"])))


def _subclass_shape(s: dict) -> tuple:
    return ([f["level"] for f in s["features"]],
            [(r["level"], len(r["spells"])) for r in s["always_prepared"]])


def _proficiency_split_errors(ver: str, ru: dict, en: dict) -> list[str]:
    """Категории доспехов и оружия RU читаются из RU-текста; здесь они обязаны совпасть с EN (#531):
    `categories` и наличие `other` в proficiencies и multiclass. Расхождение называет класс."""
    out = []
    for owner in ("proficiencies", "multiclass"):
        for kind in ("armor", "weapons"):
            r, e = ru[owner][kind], en[owner][kind]
            if r["categories"] != e["categories"] or bool(r["other"]) != bool(e["other"]):
                out.append(f"{ver}/classes: {owner}.{kind} RU «{ru['name']}» "
                           f"{r['categories']} / other {r['other']!r} ≠ EN «{en['name']}» "
                           f"{e['categories']} / other {e['other']!r}")
    return out


def align_classes(all_data: dict) -> list[str]:
    """RU-классам и подклассам — слаг, name_en и языко-инвариантные коды из EN по позиции.

    Главы EN и RU построчно парны, поэтому RU[i] ↔ EN[i]; форма записи (уровни умений,
    строки прогрессии, таблицы заклинаний) обязана совпасть — иначе перевод разошёлся.
    """
    errors = []
    for (ver, lang, resource), ru_entities in all_data.items():
        if lang != "ru" or resource not in ("classes", "subclasses"):
            continue
        en_entities = all_data.get((ver, "en", resource), [])
        if len(en_entities) != len(ru_entities):
            errors.append(f"{ver}/{resource}: EN {len(en_entities)}, RU {len(ru_entities)}")
            continue
        shape = _class_shape if resource == "classes" else _subclass_shape
        for r, e in zip(ru_entities, en_entities):
            if shape(r) != shape(e):
                errors.append(f"{ver}/{resource}: структура RU «{r['name']}» ≠ EN «{e['name']}»")
                continue
            if resource == "classes":
                split = _proficiency_split_errors(ver, r, e)
                if split:
                    errors.extend(split)
                    continue
            r["slug"], r["name_en"] = e["slug"], e["name"]
            for rf, ef in zip(r["features"], e["features"]):
                rf["ability_increases"] = ef["ability_increases"]
                rf["attacks"], rf["armor_class"] = ef["attacks"], ef["armor_class"]
            if resource == "classes":
                for rr, er in zip(r["always_prepared"], e["always_prepared"]):
                    rr["uses"] = er["uses"]
            if e["spellcasting"]:
                idx = next(i for i, f in enumerate(e["features"])
                           if f["name"] == e["spellcasting"]["feature"])
                r["spellcasting"] = {**e["spellcasting"], "feature": r["features"][idx]["name"]}
                swap = e["spellcasting"]["short_rest_swap"]
                if swap:
                    at = next(i for i, f in enumerate(e["features"]) if f["name"] == swap["feature"])
                    r["spellcasting"]["short_rest_swap"] = {**swap, "feature": r["features"][at]["name"]}
            if resource == "subclasses":
                r["class"] = e["class"]
                for rr, er in zip(r["always_prepared"], e["always_prepared"]):
                    if er["choice"]:
                        rr["choice"]["key"] = er["choice"]["key"]
                continue
            if "standard_array" in e:
                r["standard_array"] = e["standard_array"]
            r["primary_ability"]["abilities"] = e["primary_ability"]["abilities"]
            r["primary_ability"]["require"] = e["primary_ability"]["require"]
            r["saving_throws"] = e["saving_throws"]
            r["proficiencies"]["skills"]["options"] = e["proficiencies"]["skills"]["options"]
            for owner in ("proficiencies", "multiclass"):
                if e[owner]["tools"]:
                    r[owner]["tools"]["slug"] = e[owner]["tools"]["slug"]
            if e["multiclass"]["skills"]:
                r["multiclass"]["skills"]["options"] = e["multiclass"]["skills"]["options"]
            keys = [c["key"] for c in e["progression"]["columns"]]
            for rc, key in zip(r["progression"]["columns"], keys):
                rc["key"] = key
            for row in r["progression"]["rows"]:
                row["values"] = dict(zip(keys, row["values"]))
    return errors


def attach_caster_shares(all_data: dict, shares_by_ver: dict[str, dict[str, str]]) -> list[str]:
    """`spellcasting.caster` EN-классам (#477): full / half — из правила Spell Slots мультикласса
    (`parse_caster_shares`), pact — у ячеек Pact Magic. RU получает поле копией в align_classes."""
    errors = []
    for ver, shares in shares_by_ver.items():
        classes = all_data.get((ver, "en", "classes"), [])
        unknown = set(shares) - {c["name"] for c in classes}
        errors += [f"{ver}: multiclass Spell Slots names unknown class «{n}»" for n in sorted(unknown)]
        for c in classes:
            casting, share = c["spellcasting"], shares.get(c["name"])
            if casting is None:
                if share:
                    errors.append(f"{ver}: «{c['name']}» counts toward multiclass slots but has no Spellcasting")
            elif casting["slots"] == "pact":
                if share:
                    errors.append(f"{ver}: «{c['name']}» has Pact Magic slots and a «{share}» share")
                casting["caster"] = "pact"
            elif share:
                casting["caster"] = share
            else:
                errors.append(f"{ver}: «{c['name']}» casts but the multiclass Spell Slots rule omits it")
    return errors


def attach_standard_arrays(all_data: dict, arrays_by_ver: dict[str, dict[str, dict[str, int]]]) -> list[str]:
    """`standard_array` EN-классам (#603): строка таблицы «Standard Array by Class» (`parse_standard_arrays`).
    RU получает поле копией в align_classes."""
    errors = []
    for ver, arrays in arrays_by_ver.items():
        classes = all_data.get((ver, "en", "classes"), [])
        unknown = set(arrays) - {c["name"] for c in classes}
        errors += [f"{ver}: Standard Array by Class names unknown class «{n}»" for n in sorted(unknown)]
        for c in classes:
            if c["name"] in arrays:
                c["standard_array"] = arrays[c["name"]]
            else:
                errors.append(f"{ver}: «{c['name']}» has no row in Standard Array by Class")
    return errors


def resolve_always_prepared(all_data: dict) -> list[str]:
    """Имена заклинаний в `always_prepared` классов и подклассов → слаги из spells/all.json того же языка.

    Нерезолвленное имя — ошибка сборки: потребитель (компендиум Table#766) связывает подкласс
    с заклинанием только по слагу. RU-таблица обязана дать те же слаги, что EN.
    """
    errors = []
    for (ver, lang, resource), entities in all_data.items():
        if resource not in ("classes", "subclasses"):
            continue
        lookup = {}
        for sp in all_data.get((ver, lang, "spells"), []):
            lookup[sp["name"].lower()] = sp["slug"]
        for sub in entities:
            for row in sub["always_prepared"]:
                slugs = []
                for name in row["spells"]:
                    slug = lookup.get(name.lower())
                    if slug is None:
                        errors.append(f"{ver}/{lang}/{sub['slug']}: заклинание «{name}» "
                                      f"(уровень {row['level']}) не найдено в spells")
                    slugs.append(slug)
                row["spells"] = slugs
    for (ver, lang, resource), ru_entities in all_data.items():
        if lang != "ru" or resource not in ("classes", "subclasses"):
            continue
        en_by_slug = {s["slug"]: s for s in all_data.get((ver, "en", resource), [])}
        for r in ru_entities:
            e = en_by_slug.get(r["slug"])
            ru_rows = [x["spells"] for x in r["always_prepared"]]
            en_rows = [x["spells"] for x in e["always_prepared"]] if e else ru_rows
            if ru_rows != en_rows:
                errors.append(f"{ver}/ru/{r['slug']}: слаги always_prepared RU {ru_rows} ≠ EN {en_rows}")
    return errors


def disambiguate_option_slugs(all_data: dict) -> None:
    """Одноимённые варианты разных классов (Potent Spellcasting у жреца и друида) — слаг
    с префиксом класса; остальные слаги не трогаем. RU получает слаг из EN при выравнивании."""
    for (ver, lang, resource), entities in all_data.items():
        if lang != "en" or resource != "class-options":
            continue
        counts: dict[str, int] = {}
        for e in entities:
            counts[e["slug"]] = counts.get(e["slug"], 0) + 1
        for e in entities:
            if counts[e["slug"]] > 1:
                e["slug"] = f"{e['class']}-{e['slug']}"


def _option_shape(o: dict) -> tuple:
    return (o["feature"]["level"], o["granted_by"] and o["granted_by"]["level"], o["selection"],
            o["cost"] and (o["cost"]["amount"], o["cost"]["unit"]), o["repeatable"],
            o["prerequisites"] is None)


def align_class_options(all_data: dict) -> list[str]:
    """Варианты классовых умений (#374): имена воззваний в prerequisites.options → слаги того же
    класса; RU — слаг, name_en и коды из EN по позиции (главы построчно парны, форма обязана совпасть)."""
    errors = []
    for (ver, lang, resource), entities in all_data.items():
        if lang != "en" or resource != "class-options":
            continue
        by_name = {(e["class"], e["name"]): e["slug"] for e in entities}
        for e in entities:
            prereq = e["prerequisites"]
            if not prereq:
                continue
            slugs = []
            for name in prereq["options"]:
                slug = by_name.get((e["class"], name))
                if slug is None:
                    errors.append(f"{ver}/en/{e['slug']}: вариант-предусловие «{name}» не найден")
                slugs.append(slug)
            prereq["options"] = slugs
    for (ver, lang, resource), ru_entities in all_data.items():
        if lang != "ru" or resource != "class-options":
            continue
        en_entities = all_data.get((ver, "en", resource), [])
        if len(en_entities) != len(ru_entities):
            errors.append(f"{ver}/{resource}: EN {len(en_entities)}, RU {len(ru_entities)}")
            continue
        for r, e in zip(ru_entities, en_entities):
            if _option_shape(r) != _option_shape(e):
                errors.append(f"{ver}/{resource}: структура RU «{r['name']}» ≠ EN «{e['name']}»")
                continue
            r["slug"], r["name_en"] = e["slug"], e["name"]
            r["class"], r["subclass"] = e["class"], e["subclass"]
            r["attacks"] = e["attacks"]
            r["feature"]["key"] = e["feature"]["key"]
            if e["granted_by"]:
                r["granted_by"]["key"] = e["granted_by"]["key"]
            if e["prerequisites"]:
                for k in ("level", "options", "cantrip"):
                    r["prerequisites"][k] = copy.copy(e["prerequisites"][k])
    return errors


def align_feat_prerequisites(all_data: dict) -> list[str]:
    """Предусловия черт структурой (#478): у каждой черты со строкой `prerequisite` есть `prerequisites`
    с тем же text; умение EN сверяется с умениями классов; RU — коды из EN по слагу, те же части и числа."""
    errors = []
    for (ver, lang, resource), feats in all_data.items():
        if resource != "feats":
            continue
        mismatched = {f["slug"] for f in feats if (f["prerequisites"] or {}).get("text") != f["prerequisite"]}
        errors += [f"{ver}/{lang}/{slug}: prerequisites не сходится со строкой prerequisite" for slug in sorted(mismatched)]
        if lang == "en":
            features = {slugify(x["name"]) for c in all_data.get((ver, "en", "classes"), []) for x in c["features"]}
            for f in feats:
                key = f["prerequisites"] and f["prerequisites"]["feature"]
                if key and key not in features:
                    errors.append(f"{ver}/en/{f['slug']}: умение-предусловие «{key}» не найдено в classes")
            continue
        en_by_slug = {f["slug"]: f for f in all_data.get((ver, "en", resource), [])}
        for r in feats:
            e = en_by_slug.get(r["slug"])
            if e is None:
                errors.append(f"{ver}/ru/{r['slug']}: черты нет в EN")
                continue
            if (r["prerequisite"] is None) != (e["prerequisite"] is None):
                errors.append(f"{ver}/ru/{r['slug']}: предусловие есть только в одном языке")
                continue
            if not (r["prerequisite"] and r["prerequisites"] and e["prerequisites"]):
                continue
            if (len(r["prerequisite"].split(", ")), re.findall(r"\d+", r["prerequisite"])) != \
                    (len(e["prerequisite"].split(", ")), re.findall(r"\d+", e["prerequisite"])):
                errors.append(f"{ver}/ru/{r['slug']}: предусловие RU «{r['prerequisite']}» ≠ EN «{e['prerequisite']}» "
                              "(число частей или числа)")
                continue
            for k in ("level", "abilities", "feature"):
                r["prerequisites"][k] = copy.deepcopy(e["prerequisites"][k])
    return errors


def slug_collisions(all_data: dict, system: str) -> list[str]:
    """Дубли слага внутри (ver, lang, resource) — каждый молча перезаписал бы чужую сущность."""
    errors = []
    for (ver, lang, resource), entities in all_data.items():
        seen: dict[str, str] = {}
        for e in entities:
            slug = e.get("slug")
            if slug in seen:
                errors.append(f"{system}/{ver}/{lang}/{resource}: слаг '{slug}' — "
                              f"'{seen[slug]}' и '{e.get('name')}'")
            else:
                seen[slug] = e.get("name")
    return errors


def system_descriptor(cfg, ver: str, src_root: Path) -> dict:
    """Описатель версии системы (#473, #481): флаг компендиума из `cfg.COMPENDIUM`, правила мультикласса
    из главы `cfg.MULTICLASS_RULES[ver]`; у версии без главы — multiclass null."""
    status = getattr(cfg, "COMPENDIUM", {}).get(ver)
    path = getattr(cfg, "MULTICLASS_RULES", {}).get(ver)
    return {
        "system": cfg.SYSTEM,
        "version": ver,
        "name": cfg.VERSION_NAMES.get(ver, ver),
        **({"compendium": status} if status else {}),
        "multiclass": parse_multiclass_rules((src_root / path).read_text(encoding="utf-8")) if path else None,
    }


def write_json(path: Path, data) -> None:
    """Write data as JSON with consistent formatting."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def validate_entities(entities: list[dict], schema: dict, resource: str, label: str) -> None:
    """Validate every entity against a JSON Schema. Exit on first error."""
    for entity in entities:
        try:
            jsonschema.validate(entity, schema)
        except jsonschema.ValidationError as exc:
            print(f"\nSchema validation error in {label} — {resource}, "
                  f"entity '{entity.get('slug', '?')}':\n  {exc.message}",
                  file=sys.stderr)
            if exc.absolute_path:
                print(f"  Path: {'.'.join(str(p) for p in exc.absolute_path)}", file=sys.stderr)
            sys.exit(1)


def write_index_html(path: Path, title: str, links: list[dict],
                     breadcrumbs: list[dict] | None = None,
                     schema: dict | None = None) -> None:
    """Write an index.html navigation page.

    links: list of {"href": "...", "label": "...", "badge": "..." (optional)}
    breadcrumbs: list of {"href": "...", "label": "..."} for navigation trail
    schema: if provided, show JSON Schema block describing the entity format
    """
    path.parent.mkdir(parents=True, exist_ok=True)

    bc_html = ""
    if breadcrumbs:
        parts = []
        for bc in breadcrumbs:
            if bc.get("href"):
                parts.append(f'<a href="{bc["href"]}">{bc["label"]}</a>')
            else:
                parts.append(f'<span>{bc["label"]}</span>')
        bc_html = f'<nav class="breadcrumbs">{"&nbsp;/&nbsp;".join(parts)}</nav>'

    items = []
    for link in links:
        badge = f' <span class="badge">{link["badge"]}</span>' if link.get("badge") else ""
        items.append(f'<li><a href="{link["href"]}">{link["label"]}</a>{badge}</li>')

    schema_html = ""
    if schema:
        import html as html_mod
        formatted = json.dumps(schema, ensure_ascii=False, indent=2)
        escaped = html_mod.escape(formatted)
        schema_html = f"""
<details open>
<summary><strong>JSON Schema</strong></summary>
<pre><code>{escaped}</code></pre>
</details>"""

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; max-width: 720px; margin: 2rem auto; padding: 0 1rem; color: #1a1a2e; background: #fafafa; }}
  h1 {{ font-size: 1.5rem; margin-bottom: .5rem; }}
  .breadcrumbs {{ font-size: .85rem; color: #666; margin-bottom: 1.5rem; }}
  .breadcrumbs a {{ color: #4361ee; text-decoration: none; }}
  .breadcrumbs a:hover {{ text-decoration: underline; }}
  ul {{ list-style: none; padding: 0; }}
  li {{ margin: .4rem 0; }}
  li a {{ color: #4361ee; text-decoration: none; font-size: 1.05rem; }}
  li a:hover {{ text-decoration: underline; }}
  .badge {{ background: #e8eaf6; color: #3949ab; padding: .15rem .5rem; border-radius: .75rem; font-size: .8rem; margin-left: .5rem; }}
  details {{ margin: 1.5rem 0; }}
  summary {{ cursor: pointer; font-size: 1.05rem; margin-bottom: .5rem; }}
  pre {{ background: #f0f0f4; padding: 1rem; border-radius: .5rem; overflow-x: auto; font-size: .85rem; line-height: 1.4; }}
  footer {{ margin-top: 2rem; font-size: .75rem; color: #999; }}
</style>
</head>
<body>
{bc_html}
<h1>{title}</h1>
{schema_html}
<ul>
{"".join(items)}
</ul>
<footer>TTRPG SRD Markdown &mdash; Static JSON API</footer>
</body>
</html>"""

    with open(path, "w", encoding="utf-8") as f:
        f.write(html)



# --- Картинки сущностей (#201) ---------------------------------------------
# Файлы лежат в репо статикой: web/public/img/{game}/{dir}/{slug}.webp. Папка ОДНА
# НА ИГРУ для существ («creatures»), потому что один слаг живёт в нескольких
# коллекциях (83 существа есть и в monsters 5.1, и в animals 5.2) — иначе у одного
# существа было бы два разных портрета. Ключ — игра + слаг.
# Спека формата и раскладки: documentation/entity-images.md.
IMAGE_DIRS = {
    "dnd": {
        "monsters": "creatures",
        "animals": "creatures",
        # Заклинания, магпредметы и обычное снаряжение (#202) — свои папки: их слаги
        # ни с чем не пересекаются. Снаряжение трёх коллекций делит одну папку «gear».
        "spells": "spells",
        "magic-items": "magic-items",
        "equipment": "gear",
        "weapons": "gear",
        "armor": "gear",
        # Варианты классовых умений и понятия правил (#380). Состояния делят папку с терминами:
        # в 5.1 они повторены терминами с теми же слагами, картинка у понятия одна.
        "class-options": "class-options",
        "actions": "rules",
        "rules-terms": "rules",
        "areas-of-effect": "rules",
        "conditions": "rules",
        # Расы 5.1 делят папку с видами 5.2: слаги совпадают, картинка у народа одна.
        "species": "species",
        "races": "species",
        "backgrounds": "backgrounds",
        "feats": "feats",
        "masteries": "masteries",
        "weapon-properties": "weapon-properties",
    },
    "daggerheart": {
        "adversaries": "creatures",
        # Карты доменов — «заклинания» Daggerheart.
        "domain-cards": "domain-cards",
    },
}
DEFAULT_IMAGES_ROOT = Path(__file__).resolve().parents[2] / "web" / "public" / "img"
DEFAULT_SITE_ORIGIN = "https://rules.omnisgm.com"


def attach_images(all_data: dict, system: str, images_root: Path, origin: str) -> int:
    """Проставить `image` тем сущностям, у которых файл РЕАЛЬНО есть.

    Ссылку вслепую не пишем: сущность без картинки поля не имеет вовсе, иначе
    потребитель (компендиум Table, og:image) получил бы битый URL. Инвариант
    проверяется test_attach_images.py — на живых данных его не поймать, там
    портрет пока есть у всех существ.
    """
    dirs = IMAGE_DIRS.get(system, {})
    if not dirs:
        return 0
    count = 0
    for (ver, lang, resource), entities in all_data.items():
        sub = dirs.get(resource)
        if not sub:
            continue
        folder = images_root / system / sub
        for e in entities:
            if (folder / f"{e['slug']}.webp").is_file():
                e["image"] = f"{origin}/img/{system}/{sub}/{e['slug']}.webp"
                count += 1
    return count


def main():
    parser = argparse.ArgumentParser(description="Generate D&D SRD JSON API")
    parser.add_argument("--src-root", required=True, help="Root directory of SRD markdown sources")
    parser.add_argument("--output-dir", required=True, help="Output directory for JSON API (e.g. site/api)")
    parser.add_argument("--individual", action="store_true",
                        help="Generate individual {slug}.json files (default: only all.json per resource)")
    parser.add_argument("--no-validate", action="store_true",
                        help="Skip JSON Schema validation (for build-time data generation without jsonschema)")
    parser.add_argument("--game", default="dnd",
                        help="Game system to build (dnd, daggerheart, …) — selects config module")
    parser.add_argument("--images-root", default=str(DEFAULT_IMAGES_ROOT),
                        help="Root of entity images (web/public/img) — presence decides the `image` field")
    parser.add_argument("--site-origin", default=DEFAULT_SITE_ORIGIN,
                        help="Origin for absolute image URLs")
    # Карта «ресурс → исходные markdown-файлы» (#219): из неё сборка сайта берёт даты
    # изменения контента для JSON-LD (и дальше для lastmod в sitemap). Знание о том, из
    # какого файла собрана коллекция, живёт здесь, в SOURCES, — дублировать его в JS нельзя.
    parser.add_argument("--site-data", action="store_true",
                        help="Сборка сайта: писать и ресурсы, которых нет в публичном API (SITE_ONLY)")
    parser.add_argument("--mechanics-root", default=str(mechanics.DEFAULT_ROOT),
                        help="Root of the mechanics files (Table#2042); read for --game dnd")
    parser.add_argument("--mapped-root", default=str(mapped.DEFAULT_ROOT),
                        help="Root of the mapper files (Table#2568); read for --game dnd")
    parser.add_argument("--emit-sources", default=None,
                        help="Path to write {ver/lang/resource: [source .md paths]} JSON")
    args = parser.parse_args()

    src_root = Path(args.src_root)
    output_dir = Path(args.output_dir)

    if not src_root.is_dir():
        print(f"Error: source root '{src_root}' not found", file=sys.stderr)
        sys.exit(1)

    cfg = load_game_config(args.game)
    SOURCES = cfg.SOURCES
    SYSTEM = cfg.SYSTEM
    SYSTEM_NAME = cfg.SYSTEM_NAME
    VERSION_NAMES = cfg.VERSION_NAMES
    SKIP_HEADINGS_SPELL = getattr(cfg, "SKIP_HEADINGS_SPELL", set())
    SKIP_HEADINGS_MONSTER = getattr(cfg, "SKIP_HEADINGS_MONSTER", set())
    SKIP_HEADINGS_EQUIPMENT = getattr(cfg, "SKIP_HEADINGS_EQUIPMENT", set())
    SKIP_HEADINGS_FEAT = getattr(cfg, "SKIP_HEADINGS_FEAT", set())

    system_dir = output_dir / SYSTEM

    # Parse all sources
    all_data: dict[tuple[str, str, str], list[dict]] = {}
    # (ver, lang, resource) → исходные файлы; у ресурса их может быть несколько
    # (оружие и доспехи собираются из той же главы «Снаряжение»).
    sources_map: dict[tuple[str, str, str], list[str]] = {}
    total_entities = 0

    for source in SOURCES:
        ver = source["ver"]
        lang = source["lang"]
        entity_type = source["type"]
        filepath = src_root / source["file"]
        heading_level = source.get("h", 0)
        after = source.get("after")
        out_resource = source.get("out")

        if not filepath.is_file():
            print(f"  Warning: {filepath} not found, skipping", file=sys.stderr)
            continue

        text = filepath.read_text(encoding="utf-8")

        if entity_type == "spell":
            entities = parse_spells(text, heading_level, lang, after, SKIP_HEADINGS_SPELL,
                                     **({"area": parse_area_51} if ver == "srd51" else {}))
            resource = "spells"
        elif entity_type == "monster":
            proficiency = source.get("proficiency")
            entities = parse_monsters(
                text, heading_level, lang, after, SKIP_HEADINGS_MONSTER,
                parse_proficiency_by_cr((src_root / proficiency).read_text(encoding="utf-8")) if proficiency else None)
            resource = out_resource or "monsters"
        elif entity_type == "magic_item":
            entities = parse_magic_items(text, heading_level, lang, after, families=ver == "srd52", bonus_families=ver == "srd51")
            resource = "magic-items"
        elif entity_type == "weapon":
            entities = parse_weapons(text, lang)
            resource = "weapons"
        elif entity_type == "armor":
            entities = parse_armor(text, lang)
            resource = "armor"
        elif entity_type == "equipment":
            entities = parse_equipment(text, heading_level, lang, after, SKIP_HEADINGS_EQUIPMENT)
            resource = "equipment"
        elif entity_type == "condition":
            entities = parse_conditions(text, heading_level, lang, after)
            resource = "conditions"
            if lang == "ru":
                backfill_name_en(entities, src_root)
        elif entity_type == "feat":
            entities = parse_feats(text, heading_level, lang, after, SKIP_HEADINGS_FEAT)
            resource = "feats"
        elif entity_type == "race":
            entities = parse_races(text, heading_level, lang, after)
            resource = "races"
        elif entity_type == "origin":
            entities = parse_origins(text, source["section"], lang)
            resource = out_resource  # "species" / "backgrounds"
        elif entity_type == "background51":
            entities = parse_backgrounds_51(text, source["section"], lang)
            resource = "backgrounds"
        elif entity_type == "class":
            entities = parse_class(text, lang)
            resource = "classes"
        elif entity_type == "subclass":
            entities = parse_subclasses(text, lang)
            resource = "subclasses"
        elif entity_type == "class_option":
            entities = parse_class_options(text, lang)
            resource = "class-options"
        elif entity_type == "glossary_defs":
            entities = parse_defs(text, source["section"], inline=source.get("inline", False), level=source.get("level", 4))
            resource = out_resource
        elif entity_type == "tagged_defs":
            entities = parse_tagged_defs(text, source["tags"])
            resource = out_resource
        elif entity_type == "untagged_defs":
            entities = parse_untagged_defs(text)
            resource = out_resource
        elif entity_type == "section_tables":
            entities = parse_section_tables(text, lang)
            resource = out_resource
        elif entity_type == "list_terms":
            entities = parse_table_terms(text, source["tables"])
            resource = "list-terms"
        elif entity_type == "languages":
            entities = parse_languages(text, lang, source["tables"])
            resource = "languages"
        elif entity_type == "price_tables":
            entities = parse_price_tables(text, lang, source["tables"])
            resource = out_resource
        elif entity_type == "toolbox":
            entities = parse_toolbox(text, lang, out_resource, source["section"], source["level"],
                                     source.get("price_table"), source.get("edition51", False))
            resource = out_resource
        elif entity_type == "ancestry":
            entities = parse_ancestries(text, lang)
            resource = "ancestries"
        elif entity_type == "community":
            entities = parse_communities(text, lang)
            resource = "communities"
        elif entity_type == "domain_card":
            entities = parse_domain_cards(text, lang)
            resource = "domain-cards"
        elif entity_type == "adversary":
            entities = parse_adversaries(text, lang)
            resource = "adversaries"
        elif entity_type == "environment":
            entities = parse_environments(text, lang)
            resource = "environments"
        elif entity_type == "dh_glossary":
            entities = parse_dh_glossary(text, lang)
            resource = "rules-terms"
        elif entity_type == "brp_skill":
            entities = parse_brp_skills(text, lang)
            resource = "skills"
        elif entity_type == "brp_profession":
            entities = parse_brp_professions(text, lang)
            resource = "professions"
        elif entity_type == "brp_spot_rule":
            entities = parse_brp_spot_rules(text, lang)
            resource = "spot-rules"
        else:
            print(f"  Warning: unknown type '{entity_type}', skipping", file=sys.stderr)
            continue

        key = (ver, lang, resource)
        rel = str(Path(src_root.name) / source["file"])  # dnd/srd-5.2/ru/07_Spells.md
        if rel not in sources_map.setdefault(key, []):
            sources_map[key].append(rel)
        extra = source.get("proficiency") and str(Path(src_root.name) / source["proficiency"])
        if extra and extra not in sources_map[key]:
            sources_map[key].append(extra)
        if key in all_data:
            all_data[key].extend(entities)
        else:
            all_data[key] = entities

        count = len(entities)
        total_entities += count
        print(f"  {ver}/{lang}/{resource}: {count} entities from {source['file']}")

    # D&D-специфичная реконсиляция name_en/area/подклассов. Daggerheart получает name_en
    # напрямую из inline-English в заголовках (extract_names в парсерах), поэтому не нужна.
    if SYSTEM == "dnd":
        # RU-оружию/доспехам — name_en + канонический слаг (сверка стат-блоков EN↔RU).
        align_stat_table_name_en(all_data)
        # RU-свойствам/мастерствам оружия и действиям — name_en по позиции (порядок определений = EN).
        align_positional_name_en(all_data, ("weapon-properties", "masteries", "actions", "rules-terms", "areas-of-effect",
                                            "mounts", "vehicles", "services"))
        # RU-заклинаниям — area (форма) по слагу из EN.
        backfill_spell_area(all_data)

        # Resolve cross-references
        resolve_cross_refs(all_data)
        disambiguate_option_slugs(all_data)
        shares = {}
        for ver, path in getattr(cfg, "CASTER_SHARE_RULES", {}).items():
            shares[ver] = parse_caster_shares((src_root / path).read_text(encoding="utf-8"))
            for lang in ("en", "ru"):
                if (ver, lang, "classes") in sources_map:
                    sources_map[(ver, lang, "classes")].append(str(Path(src_root.name) / path))
        arrays = {}
        for ver, path in getattr(cfg, "STANDARD_ARRAY_RULES", {}).items():
            arrays[ver] = parse_standard_arrays((src_root / path).read_text(encoding="utf-8"))
            for lang in ("en", "ru"):
                key = (ver, lang, "classes")
                if key in sources_map and str(Path(src_root.name) / path) not in sources_map[key]:
                    sources_map[key].append(str(Path(src_root.name) / path))
        class_errors = (pair_gear_rows(all_data) + build_equipment_groups(all_data) + build_magic_item_groups(all_data)
                        + pair_bonus_items(all_data) + pair_item_spells(all_data)
                        + attach_caster_shares(all_data, shares) + attach_standard_arrays(all_data, arrays)
                        + align_classes(all_data)
                        + resolve_always_prepared(all_data)
                        + align_class_options(all_data) + align_feat_prerequisites(all_data)
                        + build_species_lineages(all_data) + resolve_lineage_grants(all_data)
                        + build_backgrounds(all_data) + slug_spell_refs(all_data) + name_ammunition(all_data))
        class_errors = class_errors or build_choice_lists(all_data) or attach_choices(all_data)
        if class_errors:
            print("Error: классы/подклассы/варианты умений/черты/виды/предыстории/предметы (#365, #374, #478, #413, #476, #577):", file=sys.stderr)
            for msg in class_errors:
                print(f"  {msg}", file=sys.stderr)
            sys.exit(1)
        inject_spell_subclasses(all_data)
        toolbox_errors = align_toolbox(all_data, getattr(cfg, "TOOLBOX_RESOURCES", ()))
        if toolbox_errors:
            print("Error: записи главы «Gameplay Toolbox» EN/RU не в паре (#560):", file=sys.stderr)
            for msg in toolbox_errors:
                print(f"  {msg}", file=sys.stderr)
            sys.exit(1)

    # Уникальность слагов внутри (ver, lang, resource): дубль = молчаливая перезапись
    # entity-страницы/JSON-роута другой сущностью (напр. срезание «(specialty)» слепляет
    # два навыка). Fail-fast для всех 4 игр — коллизию не увидишь глазами. При срабатывании:
    # развести имена (inline-English / _FP_COLLISION_RU_EN / уникальный слаг в источнике).
    slug_errors = slug_collisions(all_data, SYSTEM)
    if slug_errors:
        print("Error: дублирующиеся слаги (молчаливая перезапись сущностей):", file=sys.stderr)
        for msg in slug_errors:
            print(f"  {msg}", file=sys.stderr)
        sys.exit(1)

    # Тип противника (DH) не должен молча выпасть из type-фасета: у ВСЕХ adversaries `type`
    # распознан (∈ 10 известных). Схема допускает type=null (общая с environments), поэтому
    # гарантия — уровнем выше. Ловит опечатку/двусловный тип в будущем апдейте SRD.
    if SYSTEM == "daggerheart":
        from parsers.daggerheart import ADVERSARY_TYPE_WORDS
        type_errors = []
        for (ver, lang, resource), entities in all_data.items():
            if resource != "adversaries":
                continue
            for e in entities:
                if e.get("type") not in ADVERSARY_TYPE_WORDS:
                    type_errors.append(f"{ver}/{lang}: '{e.get('name')}' — тип '{e.get('type')}' не распознан")
        if type_errors:
            print("Error: нераспознанный тип противника (выпадет из type-фасета):", file=sys.stderr)
            for msg in type_errors:
                print(f"  {msg}", file=sys.stderr)
            sys.exit(1)

    kit_errors = attach_kits(all_data)
    if kit_errors:
        print("Error: starting-equipment kits (Table#2568):", file=sys.stderr)
        for msg in kit_errors:
            print(f"  {msg}", file=sys.stderr)
        sys.exit(1)

    drop_api_only(all_data, args.site_data)

    # Картинки сущностей (#201): проставляем ДО валидации, чтобы схема проверила и их.
    img_count = attach_images(all_data, SYSTEM, Path(args.images_root), args.site_origin.rstrip("/"))
    if img_count:
        print(f"  images: {img_count} entities got `image`")

    # Mechanics files, checked and put into their records before the records are validated (Table#2042, #2568).
    mechanics_tree: dict[tuple[str, str], list[dict]] = {}
    if SYSTEM == "dnd" and not args.site_data:
        try:
            mechanics_tree = mechanics.load_tree(Path(args.mechanics_root), SYSTEM, SOURCES)
        except ValueError as exc:
            print(f"\nMechanics tree error: {exc}", file=sys.stderr)
            sys.exit(1)
        for (ver, resource), items in sorted(mechanics_tree.items()):
            label = f"{ver}/mechanics"
            if jsonschema is not None and not args.no_validate:
                validate_entities(items, MECHANICS_SCHEMA, resource, label)
            for item in items:
                errors = mechanics.file_errors(item, ver, resource)
                if errors:
                    print(f"\nMechanics error in {label} — {resource}, entity '{item['slug']}':\n  {errors[0]}", file=sys.stderr)
                    sys.exit(1)
        mechanics.attach(all_data, mechanics_tree)

    # Mapper files, served inline the same way (Table#2568); whether a file is fresh is check_mapped.py's report.
    mapped_carriers: set[tuple[str, str]] = set()
    if SYSTEM == "dnd" and not args.site_data:
        try:
            mapped_tree = mapped.load_tree(Path(args.mapped_root), SYSTEM, SOURCES)
        except ValueError as exc:
            print(f"\nMapper tree error: {exc}", file=sys.stderr)
            sys.exit(1)
        if jsonschema is not None and not args.no_validate:
            for (ver, resource), items in sorted(mapped_tree.items()):
                validate_entities(items, MAPPED_SCHEMA, resource, f"{ver}/mapped")
        for (ver, resource), items in sorted(mapped_tree.items()):
            for item in items:
                errors = mapped.file_errors(item)
                if errors:
                    print(f"\nMapper file error in {ver}/mapped — {resource}, entity '{item['slug']}':\n  {errors[0]}", file=sys.stderr)
                    sys.exit(1)
        mapped_carriers = mapped.attach(all_data, mapped_tree)

    def record_schema(ver: str, resource: str) -> dict | None:
        """The schema a record of `resource` is validated and published with: `mechanics` for a Codex resource, `mapped` for a resource whose records carry a mapper file."""
        schema = RESOURCE_SCHEMAS.get(resource)
        if schema and (ver, resource) in mechanics_tree:
            schema = with_mechanics(schema)
        return with_mapped(schema) if schema and (ver, resource) in mapped_carriers else schema

    # Write files and collect hierarchy info
    file_count = 0

    descriptors = {ver: system_descriptor(cfg, ver, src_root) for ver in sorted({key[0] for key in all_data})}

    # Validate all parsed entities against JSON Schemas
    if args.no_validate:
        print("  (schema validation skipped: --no-validate)", file=sys.stderr)
    elif jsonschema is None:
        print("  Warning: jsonschema not installed — skipping validation", file=sys.stderr)
    else:
        for (ver, lang, resource), entities in all_data.items():
            schema = record_schema(ver, resource)
            if schema:
                validate_entities(entities, schema, resource, f"{ver}/{lang}")
        for ver, descriptor in descriptors.items():
            validate_entities([descriptor], SYSTEM_SCHEMA, "system", ver)

    # Ресурсы только для страниц сайта: в публичный API не пишутся (решение по #412 — группа
    # снаряжения остаётся страницей, но не записью API). Проверены выше вместе с остальными.
    if not args.site_data:
        for key in [k for k in all_data if k[2] in SITE_ONLY]:
            del all_data[key]

    # Collectors for hierarchical meta files
    # ver → lang → resource → slugs
    hierarchy: dict[str, dict[str, dict[str, list[str]]]] = {}

    for (ver, lang, resource), entities in sorted(all_data.items()):
        hierarchy.setdefault(ver, {}).setdefault(lang, {})[resource] = []

        slugs = []
        for entity in entities:
            slug = entity["slug"]
            slugs.append(slug)
            if args.individual:
                write_json(system_dir / ver / lang / resource / f"{slug}.json", entity)
                file_count += 1

        slugs.sort()
        hierarchy[ver][lang][resource] = slugs

        # all.json
        write_json(
            system_dir / ver / lang / resource / "all.json",
            sorted(entities, key=lambda e: e["slug"]),
        )
        file_count += 1

    # Mechanics files (Table#2042): a resource of a Codex group without files is written as [].
    if mechanics_tree:
        for (ver, resource), items in sorted(mechanics_tree.items()):
            res_dir = system_dir / ver / "mechanics" / resource
            write_json(res_dir / "all.json", items)
            slugs = [e["slug"] for e in items]
            write_json(res_dir / "meta.json", {"resource": resource, "total": len(slugs), "slugs": slugs})
            write_index_html(res_dir / "index.html", f"{resource} — mechanics — {VERSION_NAMES.get(ver, ver)}",
                             [{"href": "all.json", "label": "all.json", "badge": f"{len(slugs)} items"}],
                             [{"href": "../../../../", "label": "api"}, {"href": "../../../", "label": SYSTEM},
                              {"href": "../../", "label": VERSION_NAMES.get(ver, ver)},
                              {"href": "../", "label": "mechanics"}, {"href": None, "label": resource}],
                             schema=MECHANICS_SCHEMA)
            file_count += 3
        for ver in sorted({key[0] for key in mechanics_tree}):
            resources = sorted(r for v, r in mechanics_tree if v == ver)
            write_index_html(system_dir / ver / "mechanics" / "index.html", f"mechanics — {VERSION_NAMES.get(ver, ver)}",
                             [{"href": f"{r}/", "label": r, "badge": str(len(mechanics_tree[(ver, r)]))} for r in resources],
                             [{"href": "../../../", "label": "api"}, {"href": "../../", "label": SYSTEM},
                              {"href": "../", "label": VERSION_NAMES.get(ver, ver)}, {"href": None, "label": "mechanics"}])
            file_count += 1

    # --- Hierarchical meta.json + index.html files ---

    base_url = "."  # relative links

    # Level 5: /dnd/{ver}/{lang}/{resource}/ — list of slugs
    for ver, langs in sorted(hierarchy.items()):
        for lang, resources in sorted(langs.items()):
            for resource, slugs in sorted(resources.items()):
                res_dir = system_dir / ver / lang / resource
                write_json(res_dir / "meta.json", {
                    "resource": resource,
                    "total": len(slugs),
                    "slugs": slugs,
                })
                file_count += 1

                links = [{"href": "all.json", "label": "all.json", "badge": f"{len(slugs)} items"}]
                if args.individual:
                    for slug in slugs:
                        links.append({"href": f"{slug}.json", "label": slug})
                bc = [
                    {"href": "../../../../", "label": "api"},
                    {"href": "../../../", "label": SYSTEM},
                    {"href": "../../", "label": VERSION_NAMES.get(ver, ver)},
                    {"href": "../", "label": lang},
                    {"href": None, "label": resource},
                ]
                write_index_html(res_dir / "index.html",
                                 f"{resource} — {lang} — {VERSION_NAMES.get(ver, ver)}",
                                 links, bc,
                                 schema=record_schema(ver, resource))
                file_count += 1

    # Level 4: /dnd/{ver}/{lang}/ — available resources
    for ver, langs in sorted(hierarchy.items()):
        for lang, resources in sorted(langs.items()):
            lang_dir = system_dir / ver / lang
            links = []
            for resource, slugs in sorted(resources.items()):
                links.append({"href": f"{resource}/", "label": resource, "badge": str(len(slugs))})

            bc = [
                {"href": "../../../", "label": "api"},
                {"href": "../../", "label": SYSTEM},
                {"href": "../", "label": VERSION_NAMES.get(ver, ver)},
                {"href": None, "label": lang},
            ]
            write_index_html(lang_dir / "index.html",
                             f"{lang} — {VERSION_NAMES.get(ver, ver)}",
                             links, bc)
            file_count += 1

    # Level 3: /dnd/{ver}/ — available languages
    for ver, langs in sorted(hierarchy.items()):
        ver_dir = system_dir / ver
        write_json(ver_dir / "system.json", descriptors[ver])
        file_count += 1
        links = [{"href": "system.json", "label": "system.json"}]
        for lang in sorted(langs):
            links.append({"href": f"{lang}/", "label": lang})
        if any(v == ver for v, _ in mechanics_tree):
            links.append({"href": "mechanics/", "label": "mechanics"})

        bc = [
            {"href": "../../", "label": "api"},
            {"href": "../", "label": SYSTEM},
            {"href": None, "label": VERSION_NAMES.get(ver, ver)},
        ]
        write_index_html(ver_dir / "index.html",
                         VERSION_NAMES.get(ver, ver),
                         links, bc)
        file_count += 1

    # Level 2: /dnd/ — available versions
    links = []
    for ver in sorted(hierarchy):
        links.append({"href": f"{ver}/", "label": VERSION_NAMES.get(ver, ver)})

    bc = [
        {"href": "../", "label": "api"},
        {"href": None, "label": SYSTEM_NAME},
    ]
    write_index_html(system_dir / "index.html",
                     SYSTEM_NAME,
                     links, bc)
    file_count += 1

    # Level 1: /api/ — доступные системы. Мультиигровой билд гонит генератор несколько
    # раз в один output-dir (dnd, затем daggerheart, …), поэтому корневой индекс не может
    # перечислять только текущую SYSTEM — иначе последний прогон затирает ссылки остальных.
    # Сканируем присутствующие системные подпапки (у каждой свой index.html из Level 2).
    system_labels = {"dnd": "Dungeons & Dragons", "daggerheart": "Daggerheart", "brp": "Basic Roleplaying"}
    system_labels[SYSTEM] = SYSTEM_NAME
    sys_links = []
    for d in sorted(output_dir.iterdir()):
        if d.is_dir() and (d / "index.html").exists():
            sys_links.append({"href": f"{d.name}/", "label": system_labels.get(d.name, d.name)})
    write_index_html(output_dir / "index.html", "TTRPG SRD API", sys_links)
    file_count += 1

    # Карта исходников (#219). Ключ — «ver/lang/resource», значение — пути от src/.
    # Мультиигровой билд зовёт генератор несколько раз в один файл, поэтому дописываем
    # к уже существующему содержимому, а не перезаписываем его.
    if args.emit_sources:
        out = Path(args.emit_sources)
        out.parent.mkdir(parents=True, exist_ok=True)
        existing = {}
        if out.is_file():
            try:
                existing = json.loads(out.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                existing = {}
        for (ver, lang, resource), files in sources_map.items():
            existing[f"{SYSTEM}/{ver}/{lang}/{resource}"] = files
        out.write_text(json.dumps(existing, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
        print(f"  sources map: {len(sources_map)} resources → {out}")

    print(f"\nDone: {file_count} files written ({total_entities} entities)")


if __name__ == "__main__":
    main()
