"""Parser for D&D SRD 5.2 class chapters (03_Classes/*.md): classes and subclasses (#365).

Language-invariant codes (abilities, skills, spellcasting, progression column keys) are
read from EN only; armor and weapon `categories` and `other` are read from the text of each language
(generate_api.align_classes checks RU against EN); RU entities carry None there (progression values as a list in column order)
until generate_api.align_classes copies them by position.
"""

import re
from collections import Counter

from .base import slugify

ABILITY_CODES = {"strength": "str", "dexterity": "dex", "constitution": "con",
                 "intelligence": "int", "wisdom": "wis", "charisma": "cha"}
SKILLS = {"Acrobatics", "Animal Handling", "Arcana", "Athletics", "Deception", "History",
          "Insight", "Intimidation", "Investigation", "Medicine", "Nature", "Perception",
          "Performance", "Persuasion", "Religion", "Sleight of Hand", "Stealth", "Survival"}

_TRAIT_KEYS = {
    "Primary Ability": "primary_ability", "Основная характеристика": "primary_ability",
    "Hit Point Die": "hit_die", "Кость Хитов": "hit_die",
    "Saving Throw Proficiencies": "saving_throws", "Владение спасбросками": "saving_throws",
    "Skill Proficiencies": "skills", "Владение навыками": "skills",
    "Weapon Proficiencies": "weapons", "Владение оружием": "weapons",
    "Tool Proficiencies": "tools", "Владение инструментами": "tools",
    "Armor Training": "armor", "Владение доспехами": "armor",
    "Starting Equipment": "starting_equipment", "Начальное снаряжение": "starting_equipment",
}

_FEATURE_RE = re.compile(r"^#{3,4} (?:Level|Уровень) (\d+): (.+)$")
_SUBCLASS_RE = {"en": re.compile(r"^### (.+?) Subclass: (.+)$"),
                "ru": re.compile(r"^### Подкласс (.+?): (.+)$")}
_TABLE_TITLE_RE = re.compile(r"^(?:Table|Таблица): (.+)$")
_SLOT_COLUMNS = [str(n) for n in range(1, 10)]


def _clean(line: str) -> str:
    return line.replace("**", "").strip()


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _is_separator(cells: list[str]) -> bool:
    joined = "".join(cells)
    return bool(joined) and set(joined) <= set("-: ")


def _tables(lines: list[str]) -> list[dict]:
    """Every markdown table as {title, header, rows}; title is the preceding `Table:` line."""
    out = []
    title = None
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        m = _TABLE_TITLE_RE.match(line)
        if m:
            title = m.group(1).strip()
        elif line.startswith("|"):
            block = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                block.append(_cells(lines[i]))
                i += 1
            rows = [c for c in block[1:] if not _is_separator(c)]
            out.append({"title": title, "header": block[0], "rows": rows})
            title = None
            continue
        elif line.startswith("#"):
            title = None
        i += 1
    return out


def _feature_blocks(lines: list[str], lang: str | None = None) -> list[dict]:
    """`Level N: Name` headings (### or ####); the body runs to the next heading of any level.
    With `lang`, subclass headings are tracked too: `subclass` is its name (None for the class)."""
    out = []
    current = None
    subclass = None
    for line in lines:
        if line.startswith("#"):
            current = None
            m = _SUBCLASS_RE[lang].match(_clean(line)) if lang else None
            if m:
                subclass = m.group(2).strip()
                continue
            m = _FEATURE_RE.match(_clean(line))
            if m:
                current = {"level": int(m.group(1)), "name": m.group(2).strip(),
                           "subclass": subclass, "body": []}
                out.append(current)
        elif current is not None:
            current["body"].append(line)
    return out


# Прибавка без выбора (#479): «Your Strength and Constitution scores increase by 4, to a maximum of 25».
_FIXED_INCREASE = re.compile(r"Your ((?:\w+, )*\w+(?:,? and \w+)?) scores? increases? by (\d+), "
                             r"to a maximum of (\d+)\.")
_FIXED_INCREASE_HINT = re.compile(r"(?i)\b(?:strength|dexterity|constitution|intelligence|wisdom|charisma)"
                                  r"\b[^.]*\bscores?\b[^.]*\bincreases? by \d")


def _ability_increases(feature: str, body: str) -> list[dict]:
    out = []
    for m in _FIXED_INCREASE.finditer(body):
        names = re.split(r",? and |, ", m.group(1).lower())
        if not set(names) <= set(ABILITY_CODES):
            raise ValueError(f"«{feature}»: unknown ability in {m.group(0)!r}")
        out.append({"abilities": [ABILITY_CODES[n] for n in names], "amount": int(m.group(2)),
                    "max": int(m.group(3))})
    if _FIXED_INCREASE_HINT.search(_FIXED_INCREASE.sub("", body)):
        raise ValueError(f"«{feature}»: an ability score increase in an unknown form")
    return out


# Атаки за действие Attack и базовый КД (#503): один ключ на разные классы, правила мультикласса —
# `src/dnd/srd-5.2/en/02_CharacterCreation.md` «Extra Attack» и «Unarmored Defense».
ATTACK_KEYS = ("extra-attack",)
ARMOR_CLASS_GROUPS = ("base-formula",)
_ATTACK_COUNTS = {"twice": 2, "three times": 3, "four times": 4, "two": 2, "three": 3}
_ATTACKS = re.compile(r"(?:You gain the Extra Attack feature for your (pact weapon) only\. With that feature, y|Y)"
                      r"ou can attack (twice|three times|four times)(?: with the weapon)? instead of once "
                      r"when(?:ever)? you take the Attack action on your turn\.")
_ATTACKS_RAISED = re.compile(r"The Extra Attack of your (.+?) invocation confers (two|three) extra attacks rather than one\.")
_ATTACKS_HINT = re.compile(r"(?i)\bextra attacks?\b|\binstead of once\b")
_BASE_AC = re.compile(r"While you aren't wearing (?:any )?armor( or wielding a Shield)?, your base Armor Class equals "
                      r"(\d+) plus your ((?:\w+, )*\w+(?:,? and \w+)?) modifiers?\."
                      r"(?: You can use a Shield and still gain this benefit\.)?")
_BASE_AC_HINT = re.compile(r"(?i)\bbase Armor Class\b|\bArmor Class equals\b")


def _attacks(feature: str, body: str, options: dict | None = None) -> dict | None:
    """`options` — варианты главы по имени: «The Extra Attack of your X invocation» берёт оружие у X."""
    found = [{"key": ATTACK_KEYS[0], "count": _ATTACK_COUNTS[m.group(2)], "weapon": "pact" if m.group(1) else None}
             for m in _ATTACKS.finditer(body)]
    for m in _ATTACKS_RAISED.finditer(body):
        base = (options or {}).get(m.group(1))
        base_attacks = _attacks(m.group(1), base["description_md"], options) if base else None
        if base_attacks is None:
            raise ValueError(f"«{feature}»: raises the Extra Attack of «{m.group(1)}», which grants none")
        found.append({**base_attacks, "count": 1 + _ATTACK_COUNTS[m.group(2)]})
    if _ATTACKS_HINT.search(_ATTACKS_RAISED.sub("", _ATTACKS.sub("", body))) or len(found) > 1:
        raise ValueError(f"«{feature}»: attacks per Attack action in an unknown form")
    return found[0] if found else None


def _armor_class(feature: str, body: str) -> dict | None:
    found = []
    for m in _BASE_AC.finditer(body):
        names = re.split(r",? and |, ", m.group(3).lower())
        if not set(names) <= set(ABILITY_CODES):
            raise ValueError(f"«{feature}»: unknown ability in {m.group(0)!r}")
        found.append({"group": ARMOR_CLASS_GROUPS[0], "base": int(m.group(2)), "abilities": [ABILITY_CODES[n] for n in names],
                      "shield": m.group(1) is None, "armor": False})
    if _BASE_AC_HINT.search(_BASE_AC.sub("", body)) or len(found) > 1:
        raise ValueError(f"«{feature}»: a base Armor Class in an unknown form")
    return found[0] if found else None


def _features(lines: list[str], lang: str) -> list[dict]:
    """`ability_increases`, `attacks`, `armor_class` — из EN; у RU до generate_api.align_classes первое None, двух других нет."""
    return [{"level": f["level"], "name": f["name"],
             "description_md": "\n".join(f["body"]).strip(),
             "ability_increases": _ability_increases(f["name"], "\n".join(f["body"])) if lang == "en" else None,
             **({"attacks": _attacks(f["name"], "\n".join(f["body"])),
                 "armor_class": _armor_class(f["name"], "\n".join(f["body"]))} if lang == "en" else {})}
            for f in _feature_blocks(lines)]


# «You always have the *X* spell prepared» в теле умения класса (#366). Таблицы подклассов и выбор
# игрока («the chosen spells», «those spells») сюда не попадают: в них нет имени заклинания курсивом.
_ALWAYS_PREPARED = {
    "en": r"always have the ((?:\*[^*]+\*(?:,? and |, )?)+) spells? prepared",
    "ru": r"всегда (?:подготовлено заклинание|держите подготовленными заклинания) ((?:\*[^*]+\*(?: и |, )?)+)",
}
# Предложение с именем заклинания курсивом и словами «always … prepared» в любом порядке, которое
# шаблон выше не разобрал, роняет сборку.
_ALWAYS_PREPARED_HINT = {
    "en": r"(?i)always[^.;]*\*[^.;]*prepared|\*[^.;]*always[^.;]*prepared|\*[^.;]*prepared[^.;]*always",
    "ru": r"(?i)всегда[^.;]*подготовл[^.;]*\*|всегда[^.;]*\*[^.;]*подготовл|\*[^.;]*всегда[^.;]*подготовл"
          r"|\*[^.;]*подготовл[^.;]*всегда",
}


_FREE_CAST = "without expending a spell slot"
_FREE_ONCE_MORE = re.compile(r"can't do so in this way again until|before you can cast it in this way again")
_FREE_TIMES = re.compile(r"\b(?:\d+|three|four|five|six) times\b")
_FREE_COLUMN = re.compile(r"as shown in the (.+?) column")


def _free_casts(f: dict, columns: list[dict], name: str) -> dict | None:
    """Бесплатные сотворения строки (Table#1523): `count` на уровне умения, `column` — ключ прогрессии, если число растёт."""
    text = f["description_md"]
    sentences = re.split(r"(?<=\.)\s+", text)
    at = next((i for i, x in enumerate(sentences) if _FREE_CAST in x), None)
    if at is None:
        return None
    sentence, window = sentences[at], " ".join(sentences[at:at + 2])
    count = (2 if re.search(r"\btwice\b", sentence) else 1
             if re.search(r"\bonce\b", sentence) or _FREE_ONCE_MORE.search(window) else None)
    if (count is None or _FREE_TIMES.search(sentence) or "Long Rest" not in window
            or re.search(r"\bShort\b", window)):
        raise ValueError(f"{name}: «{f['name']}» casts an always prepared spell for free in an unknown form")
    column = None
    if m := _FREE_COLUMN.search(text):
        column = next((c["key"] for c in columns if c["name"] == m.group(1)), None)
        if column is None:
            raise ValueError(f"{name}: «{f['name']}»: no progression column {m.group(1)!r}")
    return {"count": count, "column": column, "recharge": "long-rest"}


def _always_prepared(features: list[dict], lang: str, name: str, columns: list[dict]) -> list[dict]:
    """Заклинания, которые класс держит подготовленными всегда: форма как у подкласса, `choice` — null.

    `spells` — ИМЕНА до резолва в слаги в generate_api; `feature` — имя умения-владельца; `uses` — из EN.
    """
    out = []
    for f in features:
        spells = [spell for found in re.finditer(_ALWAYS_PREPARED[lang], f["description_md"])
                  for spell in re.findall(r"\*([^*]+)\*", found.group(1))]
        if re.search(_ALWAYS_PREPARED_HINT[lang], re.sub(_ALWAYS_PREPARED[lang], "", f["description_md"])):
            raise ValueError(f"{name}: «{f['name']}» names an always prepared spell in an unknown form")
        if spells:
            out.append({"level": f["level"], "spells": spells, "choice": None, "feature": f["name"],
                        "uses": _free_casts(f, columns, name) if lang == "en" else None})
    return out


def _abilities(text: str) -> list[str]:
    found = re.findall(r"[A-Za-z]+", text)
    codes = [ABILITY_CODES[w.lower()] for w in found if w.lower() in ABILITY_CODES]
    if not codes:
        raise ValueError(f"no ability in {text!r}")
    return codes


def _skills(text: str, lang: str) -> dict:
    m = re.search(r"\d+", text)
    if not m:
        raise ValueError(f"no skill count in {text!r}")
    out = {"text": text, "choose": int(m.group()), "options": None}
    if lang != "en":
        return out
    if re.match(r"Choose any \d+ skills", text):
        return out  # любой навык — options остаётся null
    listed = text.split(":", 1)[1]
    names = [re.sub(r"^or ", "", n.strip()) for n in listed.split(",")]
    unknown = [n for n in names if n not in SKILLS]
    if unknown:
        raise ValueError(f"unknown skills {unknown} in {text!r}")
    out["options"] = [slugify(n) for n in names]
    return out


# Категории доспехов: слово текста → код. Словарь закрыт: слово вне него роняет сборку (#531).
_ARMOR_WORDS = {
    "en": (("light", r"light"), ("medium", r"medium"), ("heavy", r"heavy"), ("shield", r"shields?")),
    "ru": (("light", r"лёгк\w+"), ("medium", r"средн\w+"), ("heavy", r"тяжёл\w+"), ("shield", r"щит\w*")),
}
# Служебные слова вокруг категорий: «training with Light armor», «Нет», «а также».
_ARMOR_FILLER = {"en": r"armor|and|none|training|proficiency|with",
                 "ru": r"доспех\w*|и|а|также|нет|владение"}


def _armor(text: str, lang: str, name: str) -> dict:
    """categories — категории доспехов из текста обоих языков; other — остаток, не покрытый ими.

    У доспехов остатка нет («Light and Medium armor and Shields» покрыт целиком): слово вне
    `_ARMOR_WORDS` и `_ARMOR_FILLER` роняет сборку, а не уходит молча в `other`.
    """
    rest = text.lower()
    cats = []
    for code, word in _ARMOR_WORDS[lang]:
        if re.search(rf"\b{word}\b", rest):
            cats.append(code)
            rest = re.sub(rf"\b{word}\b", " ", rest)
    rest = re.sub(rf"\b(?:{_ARMOR_FILLER[lang]})\b", " ", rest)
    if left := re.findall(r"\w+", rest):
        raise ValueError(f"{name}: unknown armor proficiency fragment {' '.join(left)!r} in {text!r}")
    return {"text": text, "categories": cats, "other": ""}


# Оружие: фрагмент текста → категория целиком (simple / martial) либо "other" — частичное владение.
# Словарь закрыт: незнакомый фрагмент роняет сборку (#531).
_WEAPON_FRAGMENTS = {
    "en": ((r"^(?:proficiency with )?Simple(?: weapons)?$", "simple"),
           (r"^(?:proficiency with )?Martial(?: weapons)?$", "martial"),
           (r"^Martial weapons that have the [A-Z]\w*(?: or [A-Z]\w*)* property$", "other")),
    "ru": ((r"^(?:владение простым оружием|[Пп]ростое(?: оружие)?)$", "simple"),
           (r"^(?:владение воинским оружием|[Вв]оинское(?: оружие)?)$", "martial"),
           (r"^воинское оружие со свойством [А-ЯЁ]\w*(?: или [А-ЯЁ]\w*)*$", "other")),
}
# «Simple and Martial weapons» и «Простое оружие и воинское оружие со свойством…»: «and» между фрагментами.
_WEAPON_SPLIT = {"en": r"\s+and\s+", "ru": r"\s+и\s+"}


def _weapons(text: str, lang: str, name: str) -> dict:
    """categories — категории целиком; other — фрагмент, который они не покрывают («Martial weapons that
    have the Light property» у монаха), "" когда категории покрывают весь текст. Тот же разбор для EN и RU."""
    cats, other = [], ""
    for fragment in re.split(_WEAPON_SPLIT[lang], text.strip()):
        if not fragment:
            continue
        kind = next((k for pattern, k in _WEAPON_FRAGMENTS[lang] if re.match(pattern, fragment)), None)
        if kind is None:
            raise ValueError(f"{name}: unknown weapon proficiency fragment {fragment!r} in {text!r}")
        if kind == "other":
            if other:
                raise ValueError(f"{name}: second partial weapon fragment {fragment!r} in {text!r}")
            other = fragment
        else:
            cats.append(kind)
    return {"text": text, "categories": [c for c in ("simple", "martial") if c in cats], "other": other}


_MULTICLASS_HEADING = {"en": "As a Multiclass Character", "ru": "Как мультиклассовый персонаж"}
_HIT_DIE = {"en": "Hit Point Die", "ru": "Кость Хитов"}
# Строка без перечня: второй класс даёт только кость хитов. Любая другая строка без двоеточия роняет сборку.
_MULTICLASS_BARE = {"en": r"Gain the Hit Point Die(?: trait)? from the Core \w+ Traits table\.",
                    "ru": r"Получите (?:черту )?Кость Хитов из таблицы Основные черты \w+\."}
# Что даёт второй класс: фрагмент строки → вид владения. Словарь закрыт — незнакомый фрагмент роняет сборку.
_MULTICLASS_KINDS = {
    "en": ((r"^proficiency with Martial weapons$", "weapons"),
           (r"^training with .+$", "armor"),
           (r"^proficiency in one skill of your choice(?: from the \w+'s skill list)?$", "skills"),
           (r"^proficiency with (?:one Musical Instrument of your choice|Thieves' Tools)$", "tools")),
    "ru": ((r"^владение воинским оружием$", "weapons"),
           (r"^владение .*(?:доспехами|щитами)$", "armor"),
           (r"^владение одним навыком (?:по вашему выбору|на ваш выбор из списка навыков \w+)$", "skills"),
           (r"^владение (?:одним музыкальным инструментом по вашему выбору|воровскими инструментами)$", "tools")),
}
# «Light and Medium armor and Shields» и «Лёгкими и Средними доспехами, а также щитами» — один фрагмент.
_MULTICLASS_SPLIT = {"en": r",\s*(?:and\s+)?|\s+and\s+(?=training|proficiency)",
                     "ru": r",(?!\s*а также)\s*|\s+и\s+(?=владение)"}


def _tool(text: str, lang: str) -> dict:
    """slug — у одного названного инструмента (EN); инструмент на выбор объявлен в choices.py, slug null."""
    named = lang == "en" and not re.search(r"^Choose |of your choice", text)
    return {"text": text, "slug": slugify(re.sub(r"^proficiency with ", "", text)) if named else None}


def _multiclass(lines: list[str], lang: str, name: str, class_skills: dict) -> dict:
    """Владения второго класса из первой строки раздела «As a Multiclass Character» (#414).

    Форма — как у `proficiencies`; пустое владение — текст "" и категории []. `text` — фрагмент строки
    как в правилах («training with Light armor»), а не значение из таблицы черт. `skills.options` —
    список навыков класса, когда выбор «из списка класса», и null при любом навыке.
    """
    start = next((i for i, l in enumerate(lines)
                  if l.startswith("#") and _clean(l).lstrip("# ").strip() == _MULTICLASS_HEADING[lang]), None)
    line = next((l.strip()[2:].strip() for l in lines[start + 1:] if l.strip().startswith("- ")),
                None) if start is not None else None
    if not line:
        raise ValueError(f"{name}: no «{_MULTICLASS_HEADING[lang]}» line")
    if _HIT_DIE[lang] not in line:
        raise ValueError(f"{name}: multiclass line without the hit die: {line!r}")
    found: dict[str, str] = {}
    if ":" in line:
        for fragment in re.split(_MULTICLASS_SPLIT[lang], line.split(":", 1)[1].strip().rstrip(".")):
            fragment = fragment.strip()
            if fragment == _HIT_DIE[lang]:
                continue
            kind = next((k for pattern, k in _MULTICLASS_KINDS[lang] if re.match(pattern, fragment)), None)
            if not kind:
                raise ValueError(f"{name}: unknown multiclass trait {fragment!r}")
            if kind in found:
                raise ValueError(f"{name}: second multiclass {kind} trait {fragment!r}")
            found[kind] = fragment
    elif not re.fullmatch(_MULTICLASS_BARE[lang], line):
        raise ValueError(f"{name}: unknown multiclass line: {line!r}")
    en = lang == "en"
    armor = _armor(found.get("armor", ""), lang, name)
    if "armor" in found and not armor["categories"]:
        raise ValueError(f"{name}: no armor category in {found['armor']!r}")
    skills = None
    if "skills" in found:
        from_class = bool(re.search(r"skill list|из списка", found["skills"]))
        skills = {"text": found["skills"], "choose": 1,
                  "options": class_skills["options"] if en and from_class else None}
        if en and from_class and not class_skills["options"]:
            raise ValueError(f"{name}: multiclass skill from the class list, but the class has none")
    return {
        "armor": armor,
        "weapons": _weapons(found.get("weapons", ""), lang, name),
        "tools": _tool(found["tools"], lang) if "tools" in found else None,
        "skills": skills,
    }


def _slot_count(cell: str, level: str, name: str) -> int:
    if cell == "—":
        return 0
    if not cell.isdigit():
        raise ValueError(f"{name}: progression level {level}: spell slot cell {cell!r}")
    return int(cell)


def _progression(table: dict, lang: str, name: str) -> dict:
    header = table["header"]
    extra = [(i, h) for i, h in enumerate(header) if i > 2 and h not in _SLOT_COLUMNS]
    keys = [slugify(h) if lang == "en" else None for _, h in extra]
    slot_idx = [i for i, h in enumerate(header) if h in _SLOT_COLUMNS]
    rows = []
    for cells in table["rows"]:
        slots = None
        if slot_idx:
            slots = [0] * 9
            for i in slot_idx:
                slots[int(header[i]) - 1] = _slot_count(cells[i], cells[0], name)
        feats = [] if cells[2] in ("—", "") else [f.strip() for f in cells[2].split(",")]
        rows.append({
            "level": int(cells[0]),
            "proficiency_bonus": int(cells[1]),
            "features": feats,
            "values": ({k: cells[i] for k, (i, _) in zip(keys, extra)} if lang == "en"
                       else [cells[i] for i, _ in extra]),
            "spell_slots": slots,
        })
    return {"columns": [{"key": k, "name": h} for k, (_, h) in zip(keys, extra)], "rows": rows}


# Замена подготовленного заклинания на коротком отдыхе (#491): Memorize Spell волшебника.
_SHORT_REST_SWAP = re.compile(r"Whenever you finish a Short Rest, you can [^.]*?\breplace (one|any) of the level (\d)\+ "
                              r"[^.]*?spells you have prepared")
_SHORT_REST_SWAP_HINT = re.compile(r"(?i)short rest[^.]*\b(?:replace|change|swap)[^.]*\bprepared")


def _short_rest_swap(features: list[dict]) -> dict | None:
    found = []
    for f in features:
        m = _SHORT_REST_SWAP.search(f["description_md"])
        if m:
            found.append({"feature": f["name"], "level": f["level"], "count": m.group(1),
                          "min_spell_level": int(m.group(2))})
        elif _SHORT_REST_SWAP_HINT.search(f["description_md"]):
            raise ValueError(f"«{f['name']}»: a short-rest swap of prepared spells in an unknown form")
    if len(found) > 1:
        raise ValueError(f"short-rest swaps in {[s['feature'] for s in found]}")
    return found[0] if found else None


def _spellcasting(features: list[dict], progression: dict) -> dict | None:
    for f in features:
        body = f["description_md"]
        m = re.search(r"\*\*Spellcasting Ability\.\*\* (\w+) is", body)
        if not m:
            continue
        change = re.search(r"\*\*Changing Your Prepared Spells\.\*\* ([^\n]+)", body)
        if not change:
            raise ValueError(f"{f['name']}: no «Changing Your Prepared Spells» paragraph")
        rule = change.group(1)
        if "finish a Long Rest" in rule:
            change_on = "long_rest"
        elif re.search(r"gain an? \w+ level", rule):
            change_on = "level_up"
        else:
            raise ValueError(f"{f['name']}: unknown prepared-spell change rule {rule!r}")
        keys = {c["key"] for c in progression["columns"]}
        return {
            "feature": f["name"],
            "level": f["level"],
            "ability": ABILITY_CODES[m.group(1).lower()],
            "change_on": change_on,
            "change_count": "one" if "replace one spell" in rule else "any",
            "prepare_from": "spellbook" if "spellbook" in rule else "class_list",
            "slots": "pact" if "slot-level" in keys else "standard",
            "short_rest_swap": _short_rest_swap(features),
        }
    return None


_CASTER_SHARES = {"full": re.compile(r"^- All your levels in the (.+) classes$", re.M),
                  "half": re.compile(r"^- Half your levels(?: \([^)]*\))? in the (.+) classes$", re.M)}


def parse_caster_shares(text: str) -> dict[str, str]:
    """EN class name → `full` | `half` from the multiclass Spell Slots list of the character creation chapter.

    Raises ValueError unless each share has exactly one line there."""
    out = {}
    for share, pattern in _CASTER_SHARES.items():
        found = pattern.findall(text)
        if len(found) != 1:
            raise ValueError(f"multiclass Spell Slots: {len(found)} «{share}» lines")
        for name in re.split(r",? and |, ", found[0]):
            out[name] = share
    return out


_ARRAY_HEADER = ["Class", "Str.", "Dex.", "Con.", "Int.", "Wis.", "Cha."]
_ARRAY_CAPTION = "Table: Standard Array by Class"


def parse_standard_arrays(text: str) -> dict[str, dict[str, int]]:
    """EN class name → ability code → score, from the «Standard Array by Class» table of the character creation chapter.

    Raises ValueError when the table is missing or empty, its header differs, a class has two rows,
    a row is not six integers or a row holds other scores than most rows."""
    lines = text.split("\n")
    if lines.count(_ARRAY_CAPTION) != 1:
        raise ValueError(f"Standard Array by Class: {lines.count(_ARRAY_CAPTION)} tables")
    rows = []
    for line in lines[lines.index(_ARRAY_CAPTION) + 1:]:
        if line.startswith("|"):
            rows.append([cell.strip() for cell in line.strip("|").split("|")])
        elif rows:
            break
    if not rows or rows[0] != _ARRAY_HEADER:
        raise ValueError(f"Standard Array by Class: header {rows[:1]}")
    out = {}
    for name, *cells in rows[2:]:
        if len(cells) != 6 or not all(cell.isdigit() for cell in cells):
            raise ValueError(f"Standard Array by Class: «{name}» is not six scores")
        if name in out:
            raise ValueError(f"Standard Array by Class: «{name}» has two rows")
        out[name] = dict(zip(ABILITY_CODES.values(), map(int, cells)))
    if not out:
        raise ValueError("Standard Array by Class: no rows")
    scores = Counter(tuple(sorted(row.values())) for row in out.values()).most_common(1)[0][0]
    uneven = [name for name, row in out.items() if tuple(sorted(row.values())) != scores]
    if uneven:
        raise ValueError(f"Standard Array by Class: rows with other scores {uneven}")
    return out


def _subclass_starts(lines: list[str], lang: str) -> list[tuple[int, str, str]]:
    out = []
    for i, line in enumerate(lines):
        m = _SUBCLASS_RE[lang].match(_clean(line))
        if m:
            out.append((i, m.group(1).strip(), m.group(2).strip()))
    return out


def parse_class(text: str, lang: str) -> list[dict]:
    """One class record from a class chapter; everything after the first subclass heading is skipped."""
    lines = text.split("\n")
    name = next((_clean(l)[3:] for l in lines if l.startswith("## ")), None)
    if not name:
        return []
    starts = _subclass_starts(lines, lang)
    class_lines = lines[:starts[0][0]] if starts else lines
    tables = _tables(class_lines)

    traits: dict[str, str] = {}
    for label, value, *_ in tables[0]["rows"]:
        key = _TRAIT_KEYS.get(label)
        if not key:
            raise ValueError(f"{name}: unknown core trait {label!r}")
        traits[key] = value
    missing = {"primary_ability", "hit_die", "saving_throws", "skills", "weapons", "armor",
               "starting_equipment"} - set(traits)
    if missing:
        raise ValueError(f"{name}: core traits table lacks {sorted(missing)}")
    die = re.search(r"[dDкКдД](\d+)", traits["hit_die"])
    if not die:
        raise ValueError(f"{name}: no die in {traits['hit_die']!r}")

    prog_table = next((t for t in tables if t["header"][0] in ("Level", "Уровень")), None)
    if not prog_table:
        raise ValueError(f"{name}: no class progression table")
    progression = _progression(prog_table, lang, name)
    features = _features(class_lines, lang)
    en = lang == "en"
    skills = _skills(traits["skills"], lang)
    return [{
        "slug": slugify(name) if en else None,
        "name": name,
        "name_en": None,
        "hit_die": int(die.group(1)),
        "primary_ability": {"text": traits["primary_ability"],
                            "abilities": _abilities(traits["primary_ability"]) if en else None,
                            "require": ("any" if " or " in traits["primary_ability"] else "all")
                                       if en else None},
        "saving_throws": _abilities(traits["saving_throws"]) if en else None,
        "proficiencies": {
            "armor": _armor(traits["armor"], lang, name),
            "weapons": _weapons(traits["weapons"], lang, name),
            "tools": _tool(traits["tools"], lang) if "tools" in traits else None,
            "skills": skills,
        },
        "multiclass": _multiclass(class_lines, lang, name, skills),
        "starting_equipment": traits["starting_equipment"],
        "progression": progression,
        "features": features,
        "always_prepared": _always_prepared(features, lang, name, progression["columns"]),
        "spellcasting": _spellcasting(features, progression) if en else None,
    }]


def _spell_tables(lines: list[str]) -> list[dict]:
    """Subclass spell tables: two columns, `<Class> Level | …Spells`, integer level rows."""
    out = []
    for t in _tables(lines):
        if len(t["header"]) != 2 or not re.search(r"Level|Уровень", t["header"][0]):
            continue
        rows = []
        for level, spells in t["rows"]:
            if not level.isdigit():
                raise ValueError(f"table {t['title']!r}: level cell {level!r}")
            rows.append({"level": int(level),
                         "spells": [s.strip() for s in spells.split(",") if s.strip()]})
        out.append({"title": t["title"], "rows": rows})
    return out


def parse_subclasses(text: str, lang: str) -> list[dict]:
    """Subclass records; `always_prepared` holds spell NAMES until generate_api resolves them to slugs.

    Several spell tables in one subclass are alternatives (Circle of the Land: one per land),
    so each row then carries `choice` = {key, name} of its table; a single table gives choice null.
    """
    lines = text.split("\n")
    class_name = next((_clean(l)[3:] for l in lines if l.startswith("## ")), "")
    starts = _subclass_starts(lines, lang)
    out = []
    for n, (start, _, name) in enumerate(starts):
        end = starts[n + 1][0] if n + 1 < len(starts) else len(lines)
        section = lines[start + 1:end]
        first_feature = next((i for i, l in enumerate(section) if _FEATURE_RE.match(_clean(l))),
                             len(section))
        features = _features(section, lang)
        casting = _spellcasting(features, {"columns": []}) if lang == "en" else None
        tables = _spell_tables(section)
        always = []
        for t in tables:
            choice = None
            if len(tables) > 1:
                choice = {"key": slugify(t["title"]) if lang == "en" else None, "name": t["title"]}
            always += [{**row, "choice": choice} for row in t["rows"]]
        out.append({
            "slug": slugify(name) if lang == "en" else None,
            "name": name,
            "name_en": None,
            "class": slugify(class_name) if lang == "en" else None,
            "description_md": "\n".join(section[:first_feature]).strip(),
            "features": features,
            "always_prepared": always,
            # Доля трети (#477): в SRD 5.2.1 такого подкласса и правила округления для него нет.
            "spellcasting": {**casting, "caster": "third"} if casting else None,
        })
    return out


# --- Варианты классовых умений (#374) -------------------------------------------------------
# Два вида списков. Раздел «### … Options» / «### Опции …» с вариантами-#### (воззвания,
# метамагия) — родитель тот, чьё тело ссылается на раздел в кавычках. И варианты абзацами
# «**Имя.**» в теле умения после фразы-маркера («one of the following options…», у Fighting
# Style — «you can choose the option below» вместо черты); список-
# расширение («…are now among your Cunning Strike options») пополняет ближайший предыдущий
# базовый список главы, и тогда умение-источник — granted_by.

_OPTION_SECTION_RE = {"en": re.compile(r"^### (.+ Options)$"), "ru": re.compile(r"^### (Опции .+)$")}
_LIST_MARKER_RE = {
    "en": re.compile(r"one of the following (?:sacred roles|(?:feature )?options|(?:[\w ]+ )?effects)"
                     r"|following effect options|following effects are now among"
                     r"|following [\w ]+ option\b|choose the option below"),
    "ru": re.compile(r"од(?:ин|н\w+) из следующих (?:священных ролей|опций|эффектов)"
                     r"|следующие варианты эффектов|[Сс]ледующие эффекты теперь входят"
                     r"|следующую опцию|выбрать опцию ниже"),
}
_EXTENSION_RE = {"en": re.compile(r"now among your|You gain the following [\w ]+ option\b"),
                 "ru": re.compile(r"теперь входят в|следующую опцию")}
# «Выбрал и держишь» — фраза-маркер с «of your choice» или альтернатива черте боевого стиля
# («Instead of choosing one of those feats, you can choose the option below»: Blessed Warrior).
_LEARNED_RE = {"en": re.compile(r"of your choice|choose the option below"),
               "ru": re.compile(r"на свой выбор|выбрать опцию ниже")}
_COST_WORD = r"(?:Cost|Стоимость)"
_BOLD_OPTION_RE = re.compile(rf"^\*\*(.+?)(?: \({_COST_WORD}: ([^)]+)\))?\.\*\* ?(.*)$")
_INLINE_OPTION_RE = re.compile(rf"\*([^*]+?) \({_COST_WORD}: ([^)]+)\)\.\* (.+)$")
_META_LINE_RE = re.compile(r"^\*(Prerequisite|Требование|Cost|Стоимость): (.+)\*$")
_REPEATABLE_RE = re.compile(r"^\*\*(?:Repeatable|Повторяемое)\.\*\*")
_CANTRIP_PREREQS = {"a Warlock Cantrip That Deals Damage": "damage",
                    "a Warlock Cantrip That Deals Damage via an Attack Roll": "damage-attack-roll"}
_COST_FORMS = {re.compile(r"(\d+) (?:Sorcery Points?|очк\w+ чародейства)"): "sorcery-point",
               re.compile(r"(\d+)d6"): "sneak-attack-die"}
COST_UNITS = tuple(_COST_FORMS.values())
CANTRIP_PREREQS = tuple(_CANTRIP_PREREQS.values())


def _option_cost(text: str) -> dict:
    """Closed set of units: an unknown cost form is a build error, not a free-text field."""
    for form, unit in _COST_FORMS.items():
        m = form.fullmatch(text)
        if m:
            return {"text": text, "amount": int(m.group(1)), "unit": unit}
    raise ValueError(f"unknown option cost {text!r}")


def _option_prerequisites(text: str, lang: str) -> dict:
    """level / options (EN invocation NAMES until generate_api resolves them) / cantrip — from EN;
    RU keeps its own text and gets the codes from EN by position."""
    if lang != "en":
        return {"text": text, "level": None, "options": None, "cantrip": None}
    out = {"text": text, "level": None, "options": [], "cantrip": None}
    for part in text.split(", "):
        m = re.fullmatch(r"Level (\d+)\+ \w+", part)
        if m:
            out["level"] = int(m.group(1))
        elif part in _CANTRIP_PREREQS:
            out["cantrip"] = _CANTRIP_PREREQS[part]
        elif part.endswith(" Invocation"):
            out["options"].append(part[:-len(" Invocation")])
        else:
            raise ValueError(f"unknown prerequisite {part!r} in {text!r}")
    return out


def _paragraphs(body: list[str]) -> list[str]:
    return [p.strip() for p in "\n".join(body).split("\n\n") if p.strip()]


def _ref(feature: dict | None, en: bool) -> dict | None:
    if feature is None:
        return None
    return {"key": slugify(feature["name"]) if en else None, "name": feature["name"],
            "level": feature["level"]}


def _option(name, body_md, cost, prereq, repeatable, feature, granted_by, selection,
            class_name, en) -> dict:
    return {
        "slug": slugify(name) if en else None,
        "name": name,
        "name_en": None,
        "class": slugify(class_name) if en else None,
        "subclass": (slugify(feature["subclass"]) if feature["subclass"] else None) if en else None,
        "feature": _ref(feature, en),
        "granted_by": _ref(granted_by, en),
        "selection": selection,
        "prerequisites": prereq,
        "cost": cost,
        "repeatable": repeatable,
        "description_md": body_md,
    }


def _section_options(lines, features, class_name, lang) -> list[dict]:
    """«### … Options» sections: each #### is an option; leading *Prerequisite:*/*Cost:* lines
    become fields and leave description_md."""
    en = lang == "en"
    out = []
    i = 0
    while i < len(lines):
        m = _OPTION_SECTION_RE[lang].match(lines[i].strip())
        if not m:
            i += 1
            continue
        title = m.group(1)
        quoted = (f'"{title}"', f"«{title}»")
        parent = next((f for f in features if f["subclass"] is None
                       and any(q in "\n".join(f["body"]) for q in quoted)), None)
        if parent is None:
            raise ValueError(f"{class_name}: no feature refers to section {title!r}")
        i += 1
        items = []
        while i < len(lines) and not re.match(r"^#{1,3} ", lines[i]):
            if lines[i].startswith("#### "):
                items.append({"name": _clean(lines[i])[5:], "body": []})
            elif items:
                items[-1]["body"].append(lines[i])
            i += 1
        if not items:
            raise ValueError(f"{class_name}: section {title!r} has no options")
        for it in items:
            paras = _paragraphs(it["body"])
            cost = prereq = None
            while paras and (meta := _META_LINE_RE.match(paras[0])):
                if meta.group(1) in ("Cost", "Стоимость"):
                    cost = _option_cost(meta.group(2))
                else:
                    prereq = _option_prerequisites(meta.group(2), lang)
                paras.pop(0)
            out.append(_option(it["name"], "\n\n".join(paras), cost, prereq,
                               any(_REPEATABLE_RE.match(p) for p in paras),
                               parent, None, "learned", class_name, en))
    return out


def _inline_options(features, class_name, lang) -> list[dict]:
    en = lang == "en"
    out = []
    bases = []  # базовые списки главы — родители для списков-расширений
    for f in features:
        paras = _paragraphs(f["body"])
        first = next((n for n, p in enumerate(paras) if _BOLD_OPTION_RE.match(p)), len(paras))
        intro = " ".join(paras[:first])
        marker = _LIST_MARKER_RE[lang].search(intro)
        if not marker:
            continue
        extension = bool(_EXTENSION_RE[lang].search(intro))
        base = None
        if extension:
            # EN называет пополняемый список по имени; RU склоняет имя («Хитрого удара»), поэтому
            # там берём последний базовый список, а промах ловит сверка формы RU↔EN (уровень родителя).
            named = [b for b in bases if b["feature"]["name"] in intro] if lang == "en" else bases[-1:]
            if not named:
                raise ValueError(f"{class_name}: {f['name']!r} extends no earlier option list")
            base = named[-1]
        sentence = re.split(r"(?<=[.!?])\s", intro[marker.start():], maxsplit=1)[0]
        selection = base["selection"] if extension else (
            "learned" if _LEARNED_RE[lang].search(sentence) else "on_use")
        parent, granted_by = (base["feature"], f) if extension else (f, None)
        items = []
        inline = _INLINE_OPTION_RE.search(paras[first - 1]) if first else None
        if inline and first == len(paras):
            items.append([inline.group(1), inline.group(2), [inline.group(3)]])
        for p in paras[first:]:
            m = _BOLD_OPTION_RE.match(p)
            if m:
                items.append([m.group(1), m.group(2), [m.group(3)] if m.group(3) else []])
            else:
                items[-1][2].append(p)  # абзац-продолжение варианта («To use this effect…»)
        if not items:
            raise ValueError(f"{class_name}: {f['name']!r} announces options but lists none")
        for name, cost, body in items:
            out.append(_option(name, "\n\n".join(body), _option_cost(cost) if cost else None,
                               None, False, {**parent, "subclass": f["subclass"]}, granted_by,
                               selection, class_name, en))
        if not extension:
            bases.append({"feature": f, "selection": selection})
    return out


def parse_class_options(text: str, lang: str) -> list[dict]:
    """Class feature options (Eldritch Invocations, Metamagic, Cunning Strike, Divine Order…), #374.

    EN/RU chapters are line-paired: generate_api.align_class_options copies slug, name_en and
    the codes to RU by position and resolves prerequisite invocation names to slugs.
    """
    lines = text.split("\n")
    class_name = next((_clean(l)[3:] for l in lines if l.startswith("## ")), None)
    if not class_name:
        return []
    features = _feature_blocks(lines, lang)
    options = _section_options(lines, features, class_name, lang) + _inline_options(features, class_name, lang)
    if lang == "en":
        by_name = {o["name"]: o for o in options}
        for o in options:
            o["attacks"] = _attacks(o["name"], o["description_md"], by_name)
            if _armor_class(o["name"], o["description_md"]):
                raise ValueError(f"{class_name}: option «{o['name']}» sets a base Armor Class; class options carry no armor_class")
    return options
