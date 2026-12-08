"""Записи главы «Gameplay Toolbox» SRD 5.2 (#560): яды, магические заражения, ловушки, эффекты окружающей среды."""

import re

from .base import slugify
from .rule_lists import _table

HEADING = re.compile(r"^(#+) (.+?)\s*$")
ITALIC = re.compile(r"^\*([^*].*)\*$")

POISON_TYPES = {
    "Contact Poison": "contact", "Ingested Poison": "ingested", "Inhaled Poison": "inhaled", "Injury Poison": "injury",
    "Контактный яд": "contact", "Проглатываемый яд": "ingested", "Вдыхаемый яд": "inhaled", "Раневой яд": "injury",
}
CONTAGION_LINES = {"Magical Contagion", "Магическое заражение"}
TRAP_TIER = re.compile(r"(Deadly Trap|Nuisance Trap|[Сс]мертельная ловушка|[Лл]овушка-неприятность) \((?:Levels|уровни) (\d+–\d+)\)")
TRAP_JOIN = re.compile(r"\s+(?:or|или)\s+")
SEVERITY = {"deadly trap": "deadly", "nuisance trap": "nuisance", "смертельная ловушка": "deadly", "ловушка-неприятность": "nuisance"}
TRAP_LABELS = {"trigger": ("Trigger", "Триггер"), "duration": ("Duration", "Длительность")}


def _entries(lines: list[str], section: str, level: int) -> list[tuple[int, str, list[str]]]:
    """(строка заголовка с 1, заголовок, тело) записей раздела `section` уровня `level`.

    Раздел кончается на заголовке мельче уровня записей; сам заголовок раздела записью не бывает,
    даже того же уровня («#### Example Contagions» — сосед своих записей).
    """
    start = next((i for i, line in enumerate(lines) if (m := HEADING.match(line)) and m.group(2) == section), None)
    if start is None:
        raise ValueError(f"section «{section}» not found")
    out: list[tuple[int, str, list[str]]] = []
    for i in range(start + 1, len(lines)):
        m = HEADING.match(lines[i])
        if not m:
            if out:
                out[-1][2].append(lines[i])
            continue
        depth = len(m.group(1))
        if depth < level:
            break
        if depth == level:
            out.append((i + 1, m.group(2), []))
        elif out:
            out[-1][2].append(lines[i])
        else:
            raise ValueError(f"section «{section}»: heading «{m.group(2)}» before its first entry")
    return out


def _take_italic(body: list[str], name: str) -> tuple[str, list[str]]:
    """Первая непустая строка тела курсивом — вид записи; без неё запись не разобрать."""
    idx = next((i for i, line in enumerate(body) if line.strip()), None)
    m = ITALIC.match(body[idx].strip()) if idx is not None else None
    if not m:
        raise ValueError(f"«{name}»: no italic kind line")
    return m.group(1).strip(), body[:idx] + body[idx + 1:]


def _take_label(body: list[str], labels: tuple[str, ...], name: str) -> tuple[str, list[str]]:
    for i, line in enumerate(body):
        m = re.match(r"^\*\*(" + "|".join(map(re.escape, labels)) + r"):\*\*\s*(.+?)\s*$", line.strip())
        if m:
            return m.group(2), body[:i] + body[i + 1:]
    raise ValueError(f"«{name}»: no {labels[0]} line")


def _trap_tiers(line: str, name: str) -> list[dict]:
    parts = TRAP_JOIN.split(line)
    tiers = []
    for part in parts:
        m = TRAP_TIER.fullmatch(part.strip())
        if not m:
            raise ValueError(f"«{name}»: trap kind «{line}» not recognised")
        tiers.append({"severity": SEVERITY[m.group(1).lower()], "levels": m.group(2)})
    return tiers


POISON_TYPES_51 = {"contact": "contact", "ingested": "ingested", "inhaled": "inhaled", "injury": "injury",
                   "контактный": "contact", "проглатываемый": "ingested", "вдыхаемый": "inhaled", "ранящий": "injury"}
TRAP_TYPES_51 = {"Mechanical trap": "mechanical", "Magic trap": "magic",
                 "Механическая ловушка": "mechanical", "Магическая ловушка": "magic"}
_POISON_51 = re.compile(r"^\*\*_(.+?) \((.+?)\)\._\*\*\s*(.*)$")


def _poisons_51(text: str, lang: str, section: str, price_table: str) -> list[dict]:
    """Яды SRD 5.1: запись — абзац «**_Имя (Тип)._** текст» раздела, цена — строка таблицы ядов с тем же именем."""
    lines = text.split("\n")
    start = next((i for i, line in enumerate(lines) if (m := HEADING.match(line)) and m.group(2) == section), None)
    if start is None:
        raise ValueError(f"section «{section}» not found")
    prices = {row[0].lower(): (row[1].lower(), row[2]) for row in _table(text, price_table)}
    out: list[dict] = []
    for i in range(start + 1, len(lines)):
        if HEADING.match(lines[i]):
            break
        m = _POISON_51.match(lines[i])
        if m:
            name, kind = m.group(1), m.group(2).lower()
            if prices.get(name.lower(), (None,))[0] != kind:
                raise ValueError(f"«{name}»: no row of this name and type in «{price_table}»")
            if kind not in POISON_TYPES_51:
                raise ValueError(f"«{name}»: poison type «{m.group(2)}» not recognised")
            out.append({"slug": slugify(name) if lang == "en" else None, "name": name, "name_en": None, "source_line": i + 1,
                        "cost": prices[name.lower()][1], "poison_type": POISON_TYPES_51[kind], "description_md": m.group(3)})
        elif lines[i].strip() and out:
            out[-1]["description_md"] += "\n\n" + lines[i].strip()
    if len(out) != len(prices):
        raise ValueError(f"«{section}»: {len(out)} poisons, {len(prices)} rows in «{price_table}»")
    return out


def parse_toolbox(text: str, lang: str, resource: str, section: str, level: int, price_table: str | None = None,
                  edition51: bool = False) -> list[dict]:
    """Записи ресурса `resource` из раздела `section`; слаг — из EN-имени, RU получает его по позиции (`align_toolbox`).

    `edition51` — формы SRD 5.1: яд абзацем с ценой из таблицы `price_table`, у ловушки вид «Mechanical trap»
    вместо ступеней, болезнь без строки вида.
    """
    if edition51 and resource == "poisons":
        return _poisons_51(text, lang, section, price_table)
    out = []
    for line_no, heading, body in _entries(text.split("\n"), section, level):
        name, fields = heading, {}
        if resource == "poisons":
            m = re.fullmatch(r"(.+?) \((.+)\)", heading)
            if not m:
                raise ValueError(f"«{heading}»: no price in the poison heading")
            name, fields["cost"] = m.group(1), m.group(2)
            kind, body = _take_italic(body, name)
            if kind not in POISON_TYPES:
                raise ValueError(f"«{name}»: poison type «{kind}» not recognised")
            fields["poison_type"] = POISON_TYPES[kind]
        elif resource == "contagions" and not edition51:
            kind, body = _take_italic(body, name)
            if kind not in CONTAGION_LINES:
                raise ValueError(f"«{name}»: contagion kind «{kind}» not recognised")
        elif resource == "traps" and edition51:
            kind, body = _take_italic(body, name)
            if kind not in TRAP_TYPES_51:
                raise ValueError(f"«{name}»: trap kind «{kind}» not recognised")
            fields["trap_type"] = TRAP_TYPES_51[kind]
        elif resource == "traps":
            kind, body = _take_italic(body, name)
            fields["tiers"] = _trap_tiers(kind, name)
            for key, labels in TRAP_LABELS.items():
                fields[key], body = _take_label(body, labels, name)
        out.append({
            "slug": slugify(name) if lang == "en" else None,
            "name": name,
            "name_en": None,
            "source_line": line_no,
            **fields,
            "description_md": re.sub(r"\n{3,}", "\n\n", "\n".join(body)).strip(),
        })
    return out
