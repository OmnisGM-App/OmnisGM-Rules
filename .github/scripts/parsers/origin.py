"""Parser for D&D SRD 5.2 character origins — species and backgrounds."""

import re

from .base import extract_names, slugify


def parse_origins(text: str, section: str, lang: str) -> list[dict]:
    """Parse origin entries (#### Name) from a given `### {section}` block.

    section — «Background Descriptions» / «Species Descriptions» (и их RU-эквиваленты).
    Границей секции служит следующий `## ` (h2) либо конец файла, поэтому общие
    подразделы «Parts of a …» (#### Ability Scores и т.п.) вне Descriptions не попадают.
    Тело сущности (черты/особенности) → description_md.
    """
    start = text.find(f"### {section}")
    if start < 0:
        return []
    body = text[start + len(f"### {section}"):]
    # Обрезаем по следующему разделу верхнего уровня (## …).
    nxt = re.search(r"\n## ", body)
    if nxt:
        body = body[:nxt.start()]

    origins = []
    for block in re.split(r"(?m)^#### ", body)[1:]:
        heading, _, rest = block.partition("\n")
        name, name_en, slug = extract_names(heading.strip(), lang)
        origins.append({
            "slug": slug,
            "name": name,
            "name_en": name_en,
            "description_md": rest.strip(),
        })
    return origins


# --- Виды структурой и наследия (#413) --------------------------------------------------------
# Три факта вида стоят первыми строками «**Метка:** значение».
_FACTS = {"en": ("Creature Type", "Size", "Speed"), "ru": ("Тип существа", "Размер", "Скорость")}
_SIZES = {"Medium": "medium", "Small": "small", "Средний": "medium", "Маленький": "small"}
# Особенность, варианты которой — наследия вида: таблицей (строка на наследие) или абзацами
# «**Имя.**» сразу за особенностью. Объявлено руками: в тексте вариант-абзац не отличить от особенности.
# Четвёртое поле — шаблон EN-имени варианта-абзаца: абзац-вариант обязан ему отвечать, а абзац сразу
# за последним вариантом — нет, иначе пропавший или лишний вариант прошёл бы молча.
SPECIES_LINEAGES = {
    "dragonborn": ("Draconic Ancestry", "table", 10, None),
    "elf": ("Elven Lineage", "table", 3, None),
    "gnome": ("Gnomish Lineage", "paragraphs", 2, r" Gnome$"),
    "goliath": ("Giant Ancestry", "paragraphs", 6, r"\(\w+ Giant\)$"),
    "tiefling": ("Fiendish Legacy", "table", 3, None),
}
_LEAD = re.compile(r"^\*\*_?(.+?)\._?\*\*\s*(.*)$")


def _species_paragraphs(body: str) -> tuple[dict[str, str], list[dict], list[dict]]:
    """Тело вида → факты, абзацы «**Имя.** текст» по порядку и таблицы (заголовок + строки)."""
    facts: dict[str, str] = {}
    paragraphs: list[dict] = []
    tables: list[dict] = []
    lines = body.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        fact = re.match(r"^\*\*(.+?):\*\*\s*(.+)$", line)
        lead = _LEAD.match(line)
        if fact:
            facts[fact.group(1)] = fact.group(2).strip()
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not set("".join(cells)) <= set("-: "):
                    rows.append(cells)
                i += 1
            tables.append({"header": rows[0], "rows": rows[1:]})
            continue
        elif lead:
            paragraphs.append({"name": lead.group(1).strip(), "text": [lead.group(2).strip()]})
        elif line and paragraphs and not re.match(r"^(Table|Таблица):", line):
            paragraphs[-1]["text"].append(line)
        i += 1
    return facts, paragraphs, tables


# Механика наследия из EN-текста (#476); RU получает её из EN по слагу наследия в generate_api.
_KNOWN_CANTRIP = re.compile(r"know the (.+?) cantrip")
_RESISTANCE = re.compile(r"Resistance to (\w+) damage")
_RESISTANCE_FROM_TRAIT = re.compile(r"Resistance to the damage type determined by your (.+?) trait")
_DEALT_DAMAGE = re.compile(r"deal \d+d\d+ (\w+) damage")
_DARKVISION = re.compile(r"Darkvision increases to (\d+) feet")
_SPEED_AT_LEAST = re.compile(r"Speed increases to (\d+) feet")
# Постоянное чувство вида (#551): особенность названа чувством и состоит из одной этой фразы.
SENSE_KINDS = ("Darkvision", "Blindsight", "Tremorsense", "Truesight")
_SENSE = re.compile(rf"You have ({'|'.join(SENSE_KINDS)}) with a range of (\d+) feet\.")
_ITALIC = re.compile(r"(?<!\*)\*([^*]+)\*(?!\*)")
_BARE_NAME = re.compile(r"[A-Z][\w' ]+")
_LEVEL_LABEL = re.compile(r"Level (\d+)")
# Бесплатные сотворения заклинания и использования дара: фраза целиком, чтобы новая форма не прошла молча.
SPELL_USES = {
    "cast it once without a spell slot, and you regain the ability to cast it in that way when you finish a Long Rest":
        {"count": 1, "recharge": "long-rest"},
    "cast it without a spell slot a number of times equal to your Proficiency Bonus, and you regain all expended "
    "uses when you finish a Long Rest": {"count": "proficiency-bonus", "recharge": "long-rest"},
}
BENEFIT_USES = {
    "use the chosen benefit a number of times equal to your Proficiency Bonus, and you regain all expended uses "
    "when you finish a Long Rest": {"count": "proficiency-bonus", "recharge": "long-rest"},
}
TRAIT_LEVEL = re.compile(r"^(?:When you reach|Starting at) character level (\d+)\b")


def _uses(text: str, phrases: dict) -> dict | None:
    found = [uses for phrase, uses in phrases.items() if phrase in text]
    return dict(found[0]) if len(found) == 1 else None


def _lineage_grants(species: str, variant: dict, owner_text: str) -> dict:
    """`spells` — EN-имена с уровнем персонажа (слаги и `uses` дописывает generate_api по `spells`);
    `speed_min` — «Speed increases to N»: скорость не ниже N, не прибавка."""
    grants = {"spells": [], "damage_type": None, "resistances": [], "darkvision": None, "speed_min": None,
              "uses": _uses(owner_text, BENEFIT_USES)}
    if variant["details"]:
        cells = [(d["label"], d["text"]) for d in variant["details"]]
    else:
        cells = [("Level 1", variant["description_md"])]
    for label, text in cells:
        if label == "Damage Type":
            grants["damage_type"] = text.lower()
            continue
        level = _LEVEL_LABEL.fullmatch(label)
        if not level:
            raise ValueError(f"{species}: {variant['name']}: unknown lineage column {label!r}")
        if _BARE_NAME.fullmatch(text):
            names = [text]
        else:
            names = list(dict.fromkeys(_ITALIC.findall(text))) or _KNOWN_CANTRIP.findall(text)
        if variant["details"] and not names:
            raise ValueError(f"{species}: {variant['name']}: no spell in {label!r}")
        grants["spells"] += [{"name": n, "level": int(level.group(1))} for n in names]
        grants["resistances"] += [t.lower() for t in _RESISTANCE.findall(text)]
        dealt = _DEALT_DAMAGE.findall(text)
        if dealt:
            grants["damage_type"] = dealt[0].lower()
        for key, form in (("darkvision", _DARKVISION), ("speed_min", _SPEED_AT_LEAST)):
            if m := form.search(text):
                grants[key] = int(m.group(1))
    grants["_spell_uses"] = _uses(variant["description_md"] + "\n" + owner_text, SPELL_USES)
    return grants


def _species_senses(species: str, traits: list[dict]) -> list[dict]:
    senses = []
    for trait in traits:
        if trait["name"] not in SENSE_KINDS:
            continue
        form = _SENSE.fullmatch(trait["description_md"])
        if not form or form.group(1) != trait["name"]:
            raise ValueError(f"{species}: sense trait {trait['name']!r} not read: {trait['description_md']!r}")
        senses.append({"kind": trait["name"].lower(), "range": int(form.group(2))})
    return senses


def structure_species(species: list[dict], lang: str, shape: list | None = None) -> tuple[list[dict], list]:
    """Дописывает видам факты и `traits`; возвращает записи `species-lineages` и форму разбора.

    Форма — на вид `(индекс абзаца особенности с наследиями, вид, число)` или None. EN находит
    особенность по объявлению `SPECIES_LINEAGES`; RU получает форму EN и берёт те же абзацы по
    позиции. Размер RU читает из своего текста; слаги наследий RU дописывает generate_api из EN.
    `traits[].lineages` — у особенности есть варианты в `species-lineages`; сами варианты в `traits`
    не попадают. У наследия-строки таблицы её колонки лежат в `details` и собраны в текст.
    """
    en = lang == "en"
    labels = _FACTS[lang]
    if shape is not None and len(shape) != len(species):
        raise ValueError(f"species: {len(species)} in {lang}, {len(shape)} in en")
    lineages: list[dict] = []
    out_shape: list = []
    for position, sp in enumerate(species):
        name = sp["name"]
        facts, paragraphs, tables = _species_paragraphs(sp["description_md"])
        missing = [label for label in labels if label not in facts]
        if missing:
            raise ValueError(f"{name}: species facts lack {missing}")
        sizes = [code for word, code in _SIZES.items() if re.search(rf"\b{word}\b", facts[labels[1]])]
        speed = re.search(r"\d+", facts[labels[2]])
        if not sizes or not speed:
            raise ValueError(f"{name}: size {facts[labels[1]]!r} or speed {facts[labels[2]]!r} not read")
        sp["creature_type"] = facts[labels[0]]
        sp["size"] = {"text": facts[labels[1]], "options": sizes}
        sp["speed"] = int(speed.group())

        if shape is None:
            declared = SPECIES_LINEAGES.get(sp["slug"])
            spec = None
            if declared:
                index = next((i for i, par in enumerate(paragraphs) if par["name"] == declared[0]), None)
                if index is None:
                    raise ValueError(f"{name}: lineage trait {declared[0]!r} not found")
                spec = (index, declared[1], declared[2])
                if declared[3]:
                    names = [par["name"] for par in paragraphs[index + 1:index + 2 + declared[2]]]
                    stray = [n for n in names[:declared[2]] if not re.search(declared[3], n)]
                    extra = [n for n in names[declared[2]:] if re.search(declared[3], n)]
                    if stray or extra:
                        raise ValueError(f"{name}: lineages of {declared[0]!r} do not match the declaration: "
                                         f"{stray + extra}")
        else:
            spec = shape[position]
        out_shape.append(spec)

        owner_index, kind, count = spec or (None, None, 0)
        if owner_index is not None and owner_index >= len(paragraphs):
            raise ValueError(f"{name}: no paragraph {owner_index} for the lineage trait")
        inline = range(owner_index + 1, owner_index + 1 + count) if kind == "paragraphs" else range(0)
        traits: list[dict] = []
        variants: list[dict] = []
        for index, paragraph in enumerate(paragraphs):
            entry = {"name": paragraph["name"], "description_md": "\n\n".join(t for t in paragraph["text"] if t)}
            if index in inline:
                variants.append({**entry, "details": []})
            else:
                level = TRAIT_LEVEL.match(entry["description_md"]) if en else None
                traits.append({**entry, "lineages": index == owner_index,
                               "level": int(level.group(1)) if level else None})
        if kind == "table":
            if len(tables) != 1:
                raise ValueError(f"{name}: expected one lineage table, found {len(tables)}")
            header = tables[0]["header"]
            variants = []
            for row in tables[0]["rows"]:
                if len(row) != len(header):
                    raise ValueError(f"{name}: lineage row {row[0]!r} has {len(row)} cells, the header has {len(header)}")
                details = [{"label": label, "text": cell} for label, cell in zip(header[1:], row[1:])]
                variants.append({"name": row[0], "details": details,
                                 "description_md": "\n\n".join(f"**{d['label']}:** {d['text']}" for d in details)})
        elif tables:
            raise ValueError(f"{name}: a table in a species without a declared lineage table")
        if len(variants) != count:
            raise ValueError(f"{name}: {len(variants)} lineages, declared {count}")
        sp["traits"] = traits
        sp["senses"] = _species_senses(name, traits) if en else None
        owner = paragraphs[owner_index]["name"] if owner_index is not None else None
        owner_text = " ".join(paragraphs[owner_index]["text"]) if owner_index is not None else ""
        resisted = en and owner is not None and any(
            m.group(1) == owner for t in traits for m in _RESISTANCE_FROM_TRAIT.finditer(t["description_md"]))
        for variant in variants:
            key = re.search(r"\(([^)]+)\)$", variant["name"])
            lineages.append({
                "slug": f"{sp['slug']}-{slugify(key.group(1) if key else variant['name'])}" if en else None,
                "name": variant["name"],
                "name_en": None,
                "species": sp["slug"],
                "trait": owner,
                "description_md": variant["description_md"],
                "details": variant["details"],
                "grants": _lineage_grants(name, variant, owner_text) if en else None,
            })
            if resisted:
                grants = lineages[-1]["grants"]
                if grants["damage_type"] is None:
                    raise ValueError(f"{name}: {variant['name']}: {owner!r} grants resistance, the lineage has no damage type")
                grants["resistances"].append(grants["damage_type"])
    return lineages, out_shape


# --- Предыстории SRD 5.1 (#582) ---------------------------------------------------------------
_BACKGROUND_FACTS_51 = {"en": ("Skill Proficiencies", "Languages", "Equipment"), "ru": ("Владение навыками", "Языки", "Снаряжение")}
_FEATURE_51 = {"en": "Feature", "ru": "Умение"}
_LANGUAGE_COUNT_51 = {"One": 1, "Two": 2}


def parse_backgrounds_51(text: str, section: str, lang: str) -> list[dict]:
    """Предыстории SRD 5.1: записи `### Имя` раздела `## section`, три факта и умение `#### Feature: Имя`.

    Модель происхождения 2014: прибавок характеристик и черты у предыстории нет, есть языки на выбор и умение.
    Слаги навыков и число языков — из EN-текста; RU получает их и свой слаг из EN по позиции (generate_api).
    """
    from .classes import SKILLS  # noqa: PLC0415 — общий словарь навыков
    found = re.search(rf"(?m)^## {re.escape(section)}$", text)
    if not found:
        raise ValueError(f"section «{section}» not found")
    body = text[found.end():]
    end = re.search(r"(?m)^## ", body)
    labels = _BACKGROUND_FACTS_51[lang]
    out = []
    for block in re.split(r"(?m)^### ", body[:end.start()] if end else body)[1:]:
        name, _, rest = block.partition("\n")
        name = name.strip()
        pairs = re.findall(r"(?m)^\*\*(.+?):\*\*[ \t]*(.*)$", rest)
        if [label for label, _ in pairs] != list(labels) or not all(value.strip() for _, value in pairs):
            raise ValueError(f"{name}: background facts {[label for label, _ in pairs]}, expected {list(labels)}, each with a value")
        skills, languages, equipment = (value.strip() for _, value in pairs)
        parts = re.split(r"(?m)^#### ", rest)
        features = [p for p in parts[1:] if p.startswith(_FEATURE_51[lang] + ":")]
        if len(features) != 1:
            raise ValueError(f"{name}: {len(features)} «{_FEATURE_51[lang]}:» headings, one expected")
        feature_name, _, feature_text = features[0].partition("\n")
        entry = {
            "slug": slugify(name) if lang == "en" else None,
            "name": name,
            "name_en": None,
            "description_md": rest.strip(),
            "skills": {"text": skills, "slugs": None},
            "languages": {"text": languages, "choose": None},
            "equipment_md": equipment,
            "feature": {"name": feature_name.split(":", 1)[1].strip(), "description_md": feature_text.strip()},
        }
        if lang == "en":
            names = [n.strip() for n in skills.split(",")]
            count = _LANGUAGE_COUNT_51.get(languages.split(" ", 1)[0])
            if len(names) != 2 or any(n not in SKILLS for n in names):
                raise ValueError(f"{name}: two known skills expected in {skills!r}")
            if count is None or not languages.endswith("of your choice"):
                raise ValueError(f"{name}: languages {languages!r} are not «N of your choice»")
            entry["skills"]["slugs"] = [slugify(n) for n in names]
            entry["languages"]["choose"] = count
        out.append(entry)
    return out


# --- Предыстории структурой (#413) ------------------------------------------------------------
_BACKGROUND_FACTS = {
    "en": ("Ability Scores", "Feat", "Skill Proficiencies", "Tool Proficiency", "Equipment"),
    "ru": ("Характеристики", "Черта", "Владение навыками", "Владение инструментами", "Снаряжение"),
}
_SEE = re.compile(r"\s*\((?:see|см\.) [\"«][^)]*\)$")


def structure_backgrounds(backgrounds: list[dict], lang: str) -> None:
    """Дописывает предыстории её пять фактов полями; коды и слаги — только из EN-текста.

    `feat.variant` — вариант черты из скобок («Magic Initiate (Cleric)» → `cleric`); `tool.slug` —
    слаг предмета в `equipment`, а у выбора («Choose one kind of Gaming Set») — null и `tool.choose_from`
    со слагом родителя. RU получает коды и слаги из EN в generate_api; из своего текста он отдаёт форму
    (`_shape`), по которой generate_api сверяет его с EN. `equipment_md` — markdown, остальные тексты — нет.
    """
    from .classes import ABILITY_CODES, SKILLS  # noqa: PLC0415 — общий словарь кодов
    en = lang == "en"
    labels = _BACKGROUND_FACTS[lang]
    for bg in backgrounds:
        pairs = re.findall(r"(?m)^\*\*(.+?):\*\*[ \t]*(.*)$", bg["description_md"])
        facts = dict(pairs)
        if sorted(label for label, _ in pairs) != sorted(labels) or not all(value.strip() for _, value in pairs):
            raise ValueError(f"{bg['name']}: background facts {[label for label, _ in pairs]}, "
                             f"expected {list(labels)}, each with a value")
        abilities, feat, skills, tool, equipment = (facts[label].strip() for label in labels)
        feat = _SEE.sub("", feat)
        tool = _SEE.sub("", tool)
        bg["ability_scores"] = {"text": abilities, "abilities": None}
        bg["feat"] = {"text": feat, "slug": None, "variant": None}
        bg["skills"] = {"text": skills, "slugs": None}
        bg["tool"] = {"text": tool.strip("*"), "slug": None, "choose_from": None}
        bg["equipment_md"] = equipment
        # Форма из собственного текста: число характеристик и навыков, есть ли вариант черты и выбор инструмента.
        bg["_shape"] = (len(abilities.split(",")), len([n for n in re.split(r",| and | и ", skills) if n.strip()]),
                        bool(re.search(r"\([^)]+\)$", feat)), tool.startswith("*"))
        if not en:
            continue
        codes = [ABILITY_CODES.get(word.strip().lower()) for word in abilities.split(",")]
        if len(codes) != 3 or None in codes:
            raise ValueError(f"{bg['name']}: three ability scores expected in {abilities!r}")
        bg["ability_scores"]["abilities"] = codes
        named = re.fullmatch(r"(.+?)(?: \(([^)]+)\))?", feat)
        bg["feat"].update(slug=slugify(named.group(1)), variant=slugify(named.group(2)) if named.group(2) else None)
        names = [n.strip() for n in re.split(r",| and ", skills) if n.strip()]
        if len(names) != 2 or any(n not in SKILLS for n in names):
            raise ValueError(f"{bg['name']}: two known skills expected in {skills!r}")
        bg["skills"]["slugs"] = [slugify(n) for n in names]
        choice = re.fullmatch(r"\*Choose one kind of (.+?)\*", tool)
        bg["tool"].update(slug=None if choice else slugify(tool), choose_from=slugify(choice.group(1)) if choice else None)
