#!/usr/bin/env python3
"""Mapper files against a generated JSON API: which files are stale. A report: findings exit 0 (Table#2568, the
nightly refresh rewrites stale files); a broken tree or an API dir without a resource the tree needs exits 1.

A file is stale when `basedOn` or a `deps` pair is not `mapped.served_hash` of the EN and RU record as served now
(a RU record that appeared or is gone counts), or has no record.

Run: python3 .github/scripts/check_mapped.py --api <dir from generate_api.py>
"""
import argparse
import json
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import config  # noqa: E402
import jsonschema  # noqa: E402
import mapped  # noqa: E402
from schemas import MAPPED_SCHEMA  # noqa: E402

GAME = "dnd"


class ApiError(Exception):
    """A file of the API dir that cannot be read; not a fault of the mapper tree."""


class Api:
    """Records of the generated API by (version, language, resource), read once."""

    def __init__(self, root: Path):
        self.root = root
        self.cache: dict[tuple[str, str, str], dict[str, dict] | None] = {}

    def records(self, ver: str, lang: str, resource: str) -> dict[str, dict] | None:
        key = (ver, lang, resource)
        if key not in self.cache:
            path = self.root / GAME / ver / lang / resource / "all.json"
            try:
                self.cache[key] = ({r["slug"]: r for r in json.loads(path.read_text(encoding="utf-8"))}
                                   if path.is_file() else None)
            except ValueError as err:
                raise ApiError(f"{path}: not JSON ({err})") from err
        return self.cache[key]


def pair_stale(got: dict, en: dict, ru: dict | None, what: str) -> list[str]:
    """Why the {en, ru} hashes `got` do not match the records `en` and `ru`."""
    out = []
    try:
        want_en = mapped.served_hash(en)
        want_ru = mapped.served_hash(ru) if ru is not None else None
    except ValueError as err:
        return [f"{what}: {err}"]
    if got.get("en") != want_en:
        out.append(f"{what}: EN record changed ({got.get('en')} → {want_en})")
    if got.get("ru") is None and want_ru is not None:
        out.append(f"{what}: RU record appeared ({want_ru})")
    elif got.get("ru") is not None and want_ru is None:
        out.append(f"{what}: RU record gone")
    elif got.get("ru") != want_ru:
        out.append(f"{what}: RU record changed ({got.get('ru')} → {want_ru})")
    return out


def stale(item: dict, ver: str, en: dict, ru: dict | None, api: Api) -> list[str]:
    out = pair_stale(item["basedOn"], en, ru, "basedOn")
    for key, got in sorted(item["deps"].items()):
        resource, slug = key.split("/", 1)
        en_dep = (api.records(ver, "en", resource) or {}).get(slug)
        if en_dep is None:
            out.append(f"deps {key}: no EN record")
            continue
        out += pair_stale(got, en_dep, (api.records(ver, "ru", resource) or {}).get(slug), f"deps {key}")
    return out


def check(root: Path, api: Api) -> tuple[list[str], list[str], list[str]]:
    """(one summary line per resource, findings, API files the tree needs and the dir lacks)."""
    tree = mapped.load_tree(root, GAME, config.SOURCES)
    validator = jsonschema.Draft202012Validator(MAPPED_SCHEMA)
    for (ver, resource), items in sorted(tree.items()):
        for item in items:
            errors = mapped.file_errors(item) or [e.message for e in validator.iter_errors(item)]
            if errors:
                raise ValueError(f"{ver}/{resource}/{item['slug']}: {errors[0]}")
    groups = mapped.mapped_groups()
    summary, findings, missing = [], [], []
    for (ver, resource), items in tree.items():
        api_resource = groups[ver][resource]
        en, ru = api.records(ver, "en", api_resource), api.records(ver, "ru", api_resource)
        absent = [lang for lang, got in (("en", en), ("ru", ru)) if got is None]
        if absent:
            missing += [f"{GAME}/{ver}/{lang}/{api_resource}/all.json" for lang in absent]
            continue
        own = {slug: r for slug, r in en.items() if mapped.file_resource(groups[ver], api_resource, r) == resource}
        files = {item["slug"]: item for item in items}
        orphan = sorted(set(files) - set(own))
        old = 0
        for slug, item in sorted(files.items()):
            if slug in own and (why := stale(item, ver, own[slug], ru.get(slug), api)):
                old += 1
                findings += [f"{ver}/{resource}/{slug}: {line}" for line in why]
        findings += [f"{ver}/{resource}/{slug}: a file without a record" for slug in orphan]
        summary.append(f"{ver}/{resource}: {len(own)} records, {len(files)} files, "
                       f"{len(set(own) - set(files))} without a file, {len(orphan)} orphan, {old} stale")
    return summary, findings, missing


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", required=True, type=Path, help="output dir of generate_api.py")
    parser.add_argument("--root", type=Path, default=mapped.DEFAULT_ROOT, help="the mapped/ directory")
    args = parser.parse_args(argv)
    try:
        summary, findings, missing = check(args.root, Api(args.api))
    except ApiError as err:
        print(f"❌ {err}")
        return 1
    except ValueError as err:
        print(f"❌ mapper tree: {err}")
        return 1
    if missing:
        for path in missing:
            print(f"❌ {path}: not in the API dir (run generate_api.py into it first)")
        return 1
    for line in summary:
        print(line)
    for line in findings:
        print(f"• {line}")
    print(f"mapped (report only): {len(findings)} finding(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
