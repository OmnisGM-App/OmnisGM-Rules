"""Mapper files: Table's mapped part of a record per language, under `mapped/<game>/<srd dir>/<resource>/<slug>.json`.

Validated by generate_api.py and served inside each record of the language API as its `mapped` key (Table#2568).
`basedOn` and `deps` hold `served_hash` of the EN and RU records a file was written from.
"""

import json
from pathlib import Path

import mechanics

GROUPS_FILE = Path(__file__).resolve().parent / "mapped_groups.json"
DEFAULT_ROOT = Path(__file__).resolve().parents[2] / "mapped"
SERVED_KEYS = ("mechanics", "mapped")
INLINE_KEYS = ("basedOn", "deps", "mapper")


def mapped_groups() -> dict[str, dict[str, str]]:
    """Version code → resource with mapper files → the API resource whose records carry them."""
    return json.loads(GROUPS_FILE.read_text(encoding="utf-8"))


def served_hash(record: dict) -> str:
    """`mechanics.hash_record` of a served record without the keys Rules adds beside its text, as Table reads it."""
    return mechanics.hash_record({k: v for k, v in record.items() if k not in SERVED_KEYS}, record.get("slug", "?"))


def file_resource(groups: dict[str, str], api_resource: str, record: dict) -> str | None:
    """The resource whose file `record` of `api_resource` takes: a derived resource (ammunition) takes the records of
    its own `group` (Table `ammunitionRecords`), the resource of the same name the rest."""
    group = record.get("group")
    if group != api_resource and groups.get(group) == api_resource:
        return group
    return api_resource if groups.get(api_resource) == api_resource else None


def load_tree(root: Path, game: str, sources: list[dict]) -> dict[tuple[str, str], list[dict]]:
    """`mechanics.read_tree` of every resource with mapper files."""
    allowed = [(ver, resource) for ver, resources in mapped_groups().items() for resource in resources]
    return mechanics.read_tree(root, game, sources, allowed, "mapper")


def file_errors(item: dict) -> list[str]:
    """What `inline` reads, whatever the schema check: the envelope keys and an object part per language."""
    errors = [f"no {key}" for key in INLINE_KEYS if key not in item]
    return errors + [f"{lang}: not an object" for lang in ("en", "ru") if not isinstance(item.get(lang), dict)]


def inline(item: dict, lang: str) -> dict:
    """The `mapped` key of a record in `lang`: the file's hashes and mapper version, and its part in that language."""
    return {**{key: item[key] for key in INLINE_KEYS}, **item[lang]}


def attach(all_data: dict[tuple[str, str, str], list[dict]], tree: dict[tuple[str, str], list[dict]]) -> set[tuple[str, str]]:
    """Put `inline(file, lang)` into every record that has a file; returns the (version, API resource) pairs that got one."""
    groups = mapped_groups()
    carried = set()
    for (ver, lang, api_resource), records in all_data.items():
        files = {(resource, item["slug"]): item for (v, resource), items in tree.items() if v == ver for item in items}
        for record in records:
            item = files.get((file_resource(groups.get(ver, {}), api_resource, record), record["slug"]))
            if item is not None:
                record["mapped"] = inline(item, lang)
                carried.add((ver, api_resource))
    return carried
