"""Mechanics files: the sheet form of a record for both languages, under `mechanics/<game>/<srd dir>/<resource>/<slug>.json`.

Read and validated by generate_api.py and served inside each record of the language API as its `mechanics` key
(Table#2568); the hash of the rules text a file was written for is `hash_rules_text` (the same canonical form as the importer that reads the API).
"""

import hashlib
import json
import math
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

GROUPS_FILE = Path(__file__).resolve().parent / "mechanics_groups.json"
DEFAULT_ROOT = Path(__file__).resolve().parents[2] / "mechanics"

_SLUG = re.compile(r"[a-z0-9-]+")
_MAX_SAFE_INTEGER = 2**53 - 1
_RULES_TEXT = re.compile(r"(^name\Z|_md\Z|^benefits\Z|^prerequisite\Z|^casting_time\Z|^duration\Z|^range\Z|^attunement\Z)")


def codex_groups() -> dict[str, dict[str, str]]:
    """Version code → resource → group of every resource that has mechanics files."""
    return json.loads(GROUPS_FILE.read_text(encoding="utf-8"))


def version_dirs(sources: list[dict]) -> dict[str, str]:
    """Source directory (`srd-5.2`) → version code (`srd52`), from the `file` prefixes of `cfg.SOURCES`."""
    out: dict[str, str] = {}
    for source in sources:
        out[source["file"].split("/", 1)[0]] = source["ver"]
    return out


def _check_canonical(value, path: str) -> None:
    if isinstance(value, float):
        raise ValueError(f"{path}: a float has no single JSON spelling across the two hash implementations")
    if isinstance(value, dict):
        for key, item in value.items():
            if not key.isascii():
                raise ValueError(f"{path}: a non-ASCII key «{key}» sorts differently across the two hash implementations")
            _check_canonical(item, f"{path}.{key}")
    elif isinstance(value, list):
        for i, item in enumerate(value):
            _check_canonical(item, f"{path}[{i}]")


def _js_number(value: int | float, path: str) -> str:
    """`JSON.stringify` of the number JSON.parse reads from Python's spelling of `value` (ECMA-262 Number::toString)."""
    if isinstance(value, int):
        if abs(value) > _MAX_SAFE_INTEGER:
            raise ValueError(f"{path}: {value} is beyond the integers a JS number holds exactly")
        return str(value)
    if not math.isfinite(value):
        raise ValueError(f"{path}: {value} has no JSON spelling")
    if value < 0:
        return "-" + _js_number(-value, path)
    sign, digits, exp = Decimal(repr(value)).normalize().as_tuple()
    s = "".join(map(str, digits))
    k, n = len(s), len(s) + exp
    if k <= n <= 21:
        return s + "0" * (n - k)
    if 0 < n <= 21:
        return f"{s[:n]}.{s[n:]}"
    if -6 < n <= 0:
        return "0." + "0" * -n + s
    e = n - 1
    return f"{s[0]}{'.' + s[1:] if k > 1 else ''}e{'+' if e > 0 else '-'}{abs(e)}"


def _stable_json(value, path: str) -> str:
    """Table's `stableJson` (scripts/compendium/map.mts): keys sorted by UTF-16 code units, strings as `JSON.stringify`."""
    if isinstance(value, dict):
        keys = sorted(value, key=lambda k: k.encode("utf-16-be"))
        return "{" + ",".join(f"{json.dumps(k, ensure_ascii=False)}:{_stable_json(value[k], f'{path}.{k}')}" for k in keys) + "}"
    if isinstance(value, list):
        return "[" + ",".join(_stable_json(item, f"{path}[{i}]") for i, item in enumerate(value)) + "]"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return _js_number(value, path)
    return json.dumps(value, ensure_ascii=False)


def hash_record(value, where: str = "?") -> str:
    """Table's `hashRecord`: sha256 of `_stable_json`, 16 hex. Raises ValueError on a value JSON.parse would not read back as is."""
    return hashlib.sha256(_stable_json(value, where).encode("utf-8")).hexdigest()[:16]


def hash_rules_text(record: dict) -> str:
    """`hash_record` of the rules-text keys (top-level nulls dropped); refuses floats and non-ASCII keys there."""
    text = {k: v for k, v in record.items() if _RULES_TEXT.search(k) and v is not None}
    _check_canonical(text, record.get("slug", "?"))
    return hash_record(text, record.get("slug", "?"))


def file_errors(item: dict, ver: str, resource: str) -> list[str]:
    """What `inline` reads, whatever the schema check: the served keys and both sheets; the contract group of the file's resource and a real `run.at` date."""
    errors = [f"no {key}" for key in (*INLINE_KEYS, "sheet") if key not in item]
    sheet = item.get("sheet")
    if isinstance(sheet, dict):
        errors += [f"sheet: no {lang}" for lang in ("en", "ru") if lang not in sheet]
    want = codex_groups().get(ver, {}).get(resource)
    contract, run = item.get("contract"), item.get("run")
    got = contract.get("group") if isinstance(contract, dict) else None
    if got != want:
        errors.append(f"contract.group «{got}» is not «{want}»")
    at = run.get("at") if isinstance(run, dict) else None
    try:
        if not (isinstance(at, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", at)):
            raise ValueError(at)
        date.fromisoformat(at)
    except ValueError:
        errors.append("run.at: YYYY-MM-DD")
    return errors


def _no_constant(name: str):
    """`NaN` and `Infinity` are not JSON: a file holding one would publish an `all.json` that `JSON.parse` refuses."""
    raise ValueError(f"{name} is not a JSON value")


def read_tree(root: Path, game: str, sources: list[dict], allowed: list[tuple[str, str]], kind: str) -> dict[tuple[str, str], list[dict]]:
    """(version, resource) → items (the file plus `slug`) for every allowed pair; an absent tree gives empty lists.

    Raises ValueError on an unknown version directory, a resource outside `allowed`, a non-JSON entry or a file that
    already holds `slug`; `kind` names the files in the messages.
    """
    out: dict[tuple[str, str], list[dict]] = {key: [] for key in allowed}
    base = root / game
    if not base.is_dir():
        return out
    dirs = version_dirs(sources)
    for ver_dir in sorted(base.iterdir()):
        ver = dirs.get(ver_dir.name)
        if ver is None or not ver_dir.is_dir():
            raise ValueError(f"{ver_dir}: not a version directory of {game} ({', '.join(sorted(dirs))})")
        for res_dir in sorted(ver_dir.iterdir()):
            if (ver, res_dir.name) not in out or not res_dir.is_dir():
                raise ValueError(f"{res_dir}: {ver} has no {kind} for «{res_dir.name}»")
            for entry in sorted(res_dir.iterdir(), key=lambda p: p.stem):
                if entry.suffix != ".json" or not entry.is_file():
                    raise ValueError(f"{entry}: not a .json file")
                try:
                    data = json.loads(entry.read_text(encoding="utf-8"), parse_constant=_no_constant)
                except ValueError as exc:
                    raise ValueError(f"{entry}: {exc}") from exc
                if not _SLUG.fullmatch(entry.stem):
                    raise ValueError(f"{entry}: a file name is a-z, 0-9 and -")
                if not isinstance(data, dict) or "slug" in data:
                    raise ValueError(f"{entry}: a {kind} file is an object without «slug» (the file name is the slug)")
                out[(ver, res_dir.name)].append({**data, "slug": entry.stem})
    return out


def load_tree(root: Path, game: str, sources: list[dict]) -> dict[tuple[str, str], list[dict]]:
    """`read_tree` of every resource with mechanics."""
    allowed = [(ver, resource) for ver, resources in codex_groups().items() for resource in resources]
    return read_tree(root, game, sources, allowed, "mechanics")


INLINE_KEYS = ("status", "basedOn", "contract", "by", "reviewed")


def inline(item: dict, lang: str) -> dict:
    """The `mechanics` key of a record in `lang`: the file's state, its sheet in that language, its gaps and block reasons."""
    out = {key: item[key] for key in INLINE_KEYS}
    out["sheet"] = item["sheet"][lang]
    for key in ("gaps", "blocked"):
        if key in item:
            out[key] = item[key]
    return out


def attach(all_data: dict[tuple[str, str, str], list[dict]], tree: dict[tuple[str, str], list[dict]]) -> None:
    """Put `inline(file, lang)` into every record of (version, lang, resource) that has a file in the tree."""
    for (ver, lang, resource), records in all_data.items():
        files = {item["slug"]: item for item in tree.get((ver, resource), [])}
        for record in records:
            item = files.get(record["slug"])
            if item is not None:
                record["mechanics"] = inline(item, lang)
