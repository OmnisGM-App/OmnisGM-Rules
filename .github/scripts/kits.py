"""Starting-equipment kits of SRD 5.2 classes and backgrounds: «Choose A or B: (A) …; or (B) …» → structured options.

Port of the OmnisGM-Table kit parser (`scripts/compendium/kits.mts`, Table#2568): same grammar, same errors. Structure and
items come from the EN line, item names from the catalog of the record's language, labels and details from its own line.
"""
import re

KIT_VERSIONS = ("srd52",)
KIT_RESOURCES = ("classes", "backgrounds")
KIT_CATALOG = ("weapons", "armor", "equipment")

AMMUNITION = "ammunition"

GROUPS = {
    "arcane focus": ("group", "arcane-focus"),
    "druidic focus": ("group", "druidic-focus"),
    "holy symbol": ("group", "holy-symbol"),
    "musical instrument": ("group", "musical-instrument"),
    "gaming set": ("group", "gaming-set"),
    "artisan's tools": ("tool_type", "artisan-tools"),
}

NAMED = {"Spellbook", "Druidic Focus (Quarterstaff)", "Arcane Focus (Quarterstaff)"}

COINS = {"GP": "gp", "SP": "sp", "CP": "cp", "EP": "ep", "PP": "pp"}
COINS_RU = {"gp": "зм"}

HEADER = re.compile(r"^(?:Choose|Выберите)\s+([^:]+):\s*(.+)\Z")
OPTION = re.compile(r"^\((.)\)\s*(.*)\Z")
TAIL_COINS = re.compile(r"(?:^|,\s+|,?\s+(?:and|и)\s+)([0-9]+)\s+(GP|SP|CP|EP|PP|зм)\Z")
TIED_TO_TOOL = re.compile(r"same as above|tool proficiency above")
STRAY_COINS = re.compile(r"^(?:and |и )?[0-9]+\s+(?:[A-Z]{2}|[а-я]{2})\Z")
ENTRY_SPLIT = re.compile(r",\s+(?!выбранн)(?![^()]*\))")
COUNTED = re.compile(r"^([0-9]+)\s+(.+)\Z")
BRACKETS = re.compile(r"^(.+?)\s+\((.+)\)\Z")
PIECES = re.compile(r"^([0-9]+)\s+\S+\Z")
FACT = re.compile(r"^\*\*([^*]+?):\*\*\s*([\s\S]*)\Z")


class KitError(ValueError):
    def __init__(self, *messages: str):
        super().__init__("\n".join(messages))
        self.messages = list(messages)


def _options(where: str, line: str) -> list[dict]:
    header = HEADER.match(line.replace("*", "").strip())
    if not header:
        raise KitError(f"{where}: «{line[:40]}» is not a «Choose A or B: …» line")
    letters = [word for word in re.split(r",\s*|\s+", header[1]) if len(word) == 1]
    parts = [re.sub(r"^(?:or|или)\s+", "", part, count=1) for part in re.split(r";\s*", header[2])]
    parsed = []
    for part in parts:
        option = OPTION.match(part)
        if not option:
            raise KitError(f"{where}: option «{part[:40]}» does not start with its letter")
        coins = TAIL_COINS.search(option[2])
        rest = option[2][:coins.start()] if coins else option[2]
        entries = ENTRY_SPLIT.split(rest) if rest else []
        stray = next((entry for entry in entries if STRAY_COINS.match(entry)), None)
        if stray is not None:
            raise KitError(f"{where}: coins «{stray}» are not the last entry of option {option[1]}")
        parsed.append({"letter": option[1], "entries": entries,
                       "coins": {"amount": int(coins[1]), "unit": coins[2]} if coins else None})
    got = ",".join(option["letter"] for option in parsed)
    if got != ",".join(letters) or not parsed:
        raise KitError(f"{where}: options «{got}» do not match the header «{header[1]}»")
    return parsed


def _js_number(text) -> str:
    return str(int(text)) if isinstance(text, float) and text.is_integer() else str(text)


class _Finder:
    def __init__(self, where: str, catalog: dict):
        self.where = where
        self.catalog = catalog
        self.by_name: dict[str, list[tuple[str, str]]] = {}
        for resource in ("weapons", "armor"):
            for record in catalog[resource]:
                self._add(resource, record)
        for record in catalog["equipment"]:
            self._add(AMMUNITION if record.get("group") == AMMUNITION else "equipment", record)

    def _add(self, resource: str, record: dict) -> None:
        self.by_name.setdefault(record["name"].lower(), []).append((resource, record["slug"]))

    def exact(self, name: str):
        found = self.by_name.get(name.lower())
        if found and len(found) > 1:
            raise KitError(f"{self.where}: «{name}» names {len(found)} records")
        return found[0] if found else None

    def inverted(self, name: str):
        words = name.split(" ")
        return self.exact(f"{words[-1]}, {' '.join(words[:-1])}") if len(words) > 1 else None

    def record(self, name: str, plural: bool):
        hit = self.exact(name)
        if hit is None:
            hit = self.inverted(name)
        if hit is not None:
            return hit
        if plural and name.endswith("s"):
            hit = self.exact(name[:-1])
            if hit is None and name.endswith("es"):
                hit = self.exact(name[:-2])
            return hit
        return None

    def members(self, group: tuple[str, str]) -> list[tuple[str, str]]:
        field, key = group
        found = [item for item in self.catalog["equipment"] if item.get(field) == key]
        if not found:
            raise KitError(f"{self.where}: no equipment record has {field} «{key}»")
        return [("equipment", item["slug"]) for item in found]

    def member(self, group: tuple[str, str], name: str):
        field, key = group
        record = next((item for item in self.catalog["equipment"]
                       if item.get(field) == key and item["name"].lower() == name.lower()), None)
        return ("equipment", record["slug"]) if record else None

    def whole(self, found: tuple[str, str], count: int) -> int:
        resource, slug = found
        if resource == AMMUNITION:
            item = next((item for item in self.catalog["equipment"] if item["slug"] == slug), None)
            quantity = item.get("quantity", "NaN") if item else "NaN"
            bundle = 0 if quantity is None else quantity if isinstance(quantity, (int, float)) else "NaN"
        else:
            bundle = 1
        whole = isinstance(bundle, (int, float)) and not isinstance(bundle, bool) and float(bundle).is_integer()
        if not whole or bundle < 1 or count % bundle:
            raise KitError(f"{self.where}: {count} of {slug} is not whole bundles of {_js_number(bundle)}")
        return count


def _shape(where: str, entry: str, find: _Finder) -> dict:
    counted = COUNTED.match(entry)
    count = int(counted[1]) if counted else 1
    text = counted[2] if counted else entry
    plain = find.record(text, counted is not None)
    if plain is not None:
        return {"kind": "item", "found": plain, "count": find.whole(plain, count), "detail": False}

    brackets = BRACKETS.match(text)
    if brackets:
        base, inner = brackets[1], brackets[2]
        record = find.record(base, False)
        pieces = PIECES.match(inner)
        if record is not None:
            return {"kind": "item", "found": record, "count": count * int(pieces[1]) if pieces else count,
                    "detail": not pieces}
        group = GROUPS.get(base.lower())
        member = find.member(group, inner) if group else None
        if member is not None:
            return {"kind": "item", "found": member, "count": count, "detail": False}
        if group and TIED_TO_TOOL.search(inner):
            return {"kind": "choice", "count": count, "options": find.members(group), "tool": True}

    tied = bool(TIED_TO_TOOL.search(text))
    phrase = re.sub(r"\s+chosen for the tool proficiency above\Z", "", re.sub(r"\s+of your choice\Z", "", text, count=1), count=1)
    groups = [GROUPS.get(name.lower()) for name in re.split(r"\s+or\s+", phrase)]
    if all(groups):
        return {"kind": "choice", "count": count, "options": [m for g in groups for m in find.members(g)], "tool": tied}

    if text in NAMED:
        return {"kind": "named", "count": count}
    raise KitError(f"{where}: entry «{entry}» is neither a record, a group nor a known named entry")


def _numbers(text: str) -> str:
    return ",".join(re.findall(r"[0-9]+", text))


def _coin_text(coins) -> str:
    return f"{coins['amount'] if coins else ''} {coins['unit'] if coins else ''}"


def parse_kits(where: str, en_line: str, t_line: str, en: dict, t: dict) -> list[dict]:
    """Kit options in the language of `t_line`: structure and items from `en_line`, item names from catalog `t`,
    choice labels, named entries and details from the same-position entry of `t_line`."""
    find = _Finder(where, en)
    names = {f"{resource}/{record['slug']}": record["name"] for resource in KIT_CATALOG for record in t[resource]}
    translated = _options(where, t_line)
    source = _options(where, en_line)
    if len(translated) != len(source):
        raise KitError(f"{where}: {len(translated)} translated options against {len(source)}")

    kits = []
    for option, own in zip(source, translated):
        at = f"{where} ({option['letter']})"
        if len(own["entries"]) != len(option["entries"]):
            raise KitError(f"{at}: {len(own['entries'])} translated entries against {len(option['entries'])}")
        currency = COINS.get(option["coins"]["unit"]) if option["coins"] else None
        own_unit = (option["coins"] or {}).get("unit") if en_line == t_line else COINS_RU.get(currency) if currency else None
        own_coins = own["coins"] or {}
        if own_coins.get("amount") != (option["coins"] or {}).get("amount") or own_coins.get("unit") != own_unit:
            raise KitError(f"{at}: translated coins «{_coin_text(own['coins'])}» differ from «{_coin_text(option['coins'])}»")

        def name_of(found: tuple[str, str]) -> str:
            resource, slug = found
            name = names.get(f"{'equipment' if resource == AMMUNITION else resource}/{slug}")
            if not name:
                raise KitError(f"{at}: record {resource}/{slug} is missing in the translated list")
            return name

        items = []
        for entry, text in zip(option["entries"], own["entries"]):
            if _numbers(text) != _numbers(entry):
                raise KitError(f"{at}: translated entry «{text}» has other numbers than «{entry}»")
            shape = _shape(at, entry, find)
            label = COUNTED.sub(r"\2", text, count=1)
            label = label[:1].upper() + label[1:]
            if shape["kind"] == "choice":
                choice = {"kind": "choice", "name": label, "count": shape["count"],
                          "options": [{"resource": r, "slug": s, "name": name_of((r, s))} for r, s in shape["options"]]}
                if shape["tool"]:
                    choice["tool"] = True
                items.append(choice)
                continue
            if shape["kind"] == "named":
                items.append({"kind": "named", "name": label, "count": shape["count"]})
                continue
            resource, slug = shape["found"]
            name = name_of(shape["found"])
            detail = None
            if shape["detail"]:
                brackets = BRACKETS.match(text)
                detail = brackets[2] if brackets else None
                if not detail:
                    raise KitError(f"{at}: translated entry «{text}» lost its detail in brackets")
            item = {"kind": "item", "resource": resource, "slug": slug, "name": name, "count": shape["count"]}
            if detail:
                item["detail"] = detail
            items.append(item)

        kits.append({"key": option["letter"], "letter": own["letter"], "items": items,
                     "coins": {currency: option["coins"]["amount"]} if currency else {}})
    return kits


def _md(value) -> str:
    return value if isinstance(value, str) and value.strip() else ""


def kit_line(where: str, resource: str, en: dict, record: dict) -> str:
    """The kit line of a record: the class field; of a background, the «Equipment» paragraph at the EN position."""
    if resource == "classes":
        return _md(record.get("starting_equipment"))
    at = next((i for i, para in enumerate(re.split(r"\n{2,}", _md(en.get("description_md"))))
               if (fact := FACT.match(para)) and fact[1] == "Equipment"), -1)
    paras = re.split(r"\n{2,}", _md(record.get("description_md")))
    fact = FACT.match(paras[at]) if 0 <= at < len(paras) else None
    if not fact:
        raise KitError(f"{where}: no «Equipment:» paragraph")
    return fact[2]


def records_kits(resource: str, records: list[dict], en_records: list[dict], en_catalog: dict, catalog: dict) -> dict[str, list]:
    """Kits of every record by slug; the EN record of the same slug gives the structure. Raises one KitError with the
    messages of every refused record."""
    en_by_slug = {record["slug"]: record for record in en_records}
    kits, refused = {}, []
    for record in records:
        where = f"{resource}/{record['slug']}"
        en = en_by_slug.get(record["slug"])
        try:
            if en is None:
                raise KitError(f"{where}: missing in en")
            kits[record["slug"]] = parse_kits(where, kit_line(where, resource, en, en),
                                              kit_line(where, resource, en, record), en_catalog, catalog)
        except KitError as err:
            refused += err.messages
    if refused:
        raise KitError(*refused)
    return kits


def attach_kits(all_data: dict) -> list[str]:
    """`kits` into the classes and backgrounds of KIT_VERSIONS, from the API catalog (site-only records left out)."""
    errors: list[str] = []
    for (ver, lang, resource) in [k for k in all_data if k[0] in KIT_VERSIONS and k[2] in KIT_RESOURCES]:
        def catalog(of_lang):
            return {r: [e for e in all_data.get((ver, of_lang, r), []) if not e.get("_site_only")] for r in KIT_CATALOG}
        records = all_data[(ver, lang, resource)]
        try:
            kits = records_kits(resource, records, all_data.get((ver, "en", resource), []), catalog("en"), catalog(lang))
        except KitError as err:
            errors += [f"{ver}/{lang}: {message}" for message in err.messages]
            continue
        for record in records:
            record["kits"] = kits[record["slug"]]
    return errors
