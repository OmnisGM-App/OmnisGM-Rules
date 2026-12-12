#!/usr/bin/env python3
"""Mechanics files against a generated JSON API: the files a PR touches, and the whole tree.

  --changed <base>  every file under mechanics/ the PR adds or modifies: its path names a version and a resource with
                    mechanics, the slug is an EN record of the API, `basedOn` is the hash of that record's rules text (reviewed files too).
                    A deleted file passes here; --complete judges what is left. Exit 1 on any finding.
  --complete        every EN record of a resource with mechanics has a file, every file has a record, every unreviewed
                    file has a fresh `basedOn`. Report only, unless MECHANICS_COMPLETE is 'true': then exit 1 on a
                    finding, except when --labels holds `mechanics/waive-complete`. A resource missing from the API
                    dir or a broken tree exits 1 in both modes.

Run: python3 .github/scripts/check_mechanics.py --api <dir from generate_api.py> (--changed <base> | --complete)
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import config  # noqa: E402
import mechanics  # noqa: E402

GAME = "dnd"
WAIVER = "mechanics/waive-complete"


class Api:
    """EN records of the generated API by (version, resource), read once; a missing file is one finding."""

    def __init__(self, root: Path):
        self.root = root
        self.cache: dict[tuple[str, str], dict[str, dict] | None] = {}
        self.missing: list[str] = []

    def records(self, ver: str, resource: str) -> dict[str, dict] | None:
        key = (ver, resource)
        if key not in self.cache:
            path = self.root / GAME / ver / "en" / resource / "all.json"
            if path.is_file():
                self.cache[key] = {r["slug"]: r for r in json.loads(path.read_text(encoding="utf-8"))}
            else:
                self.cache[key] = None
                self.missing.append(f"{path}: not in the API dir (run generate_api.py into it first)")
        return self.cache[key]


def stale(item: dict, record: dict) -> str | None:
    """Why `basedOn` does not match the record's rules text, or None."""
    try:
        want = mechanics.hash_rules_text(record)
    except ValueError as err:
        return str(err)
    got = item.get("basedOn")
    return None if got == want else f"basedOn {got} is not {want}, the hash of the rules text"


def changed_paths(base: str, repo: Path) -> list[str]:
    if not base:
        raise SystemExit("--changed: an empty base ref")
    run = subprocess.run(
        ["git", "-C", str(repo), "diff", "--name-only", "--no-renames", "--diff-filter=AM", f"{base}...HEAD", "--", "mechanics/"],
        capture_output=True, text=True)
    if run.returncode != 0:
        raise SystemExit(f"git diff against {base} failed: {run.stderr.strip()}")
    return [p for p in run.stdout.splitlines() if p]


def check_changed(paths: list[str], repo: Path, api: Api) -> list[str]:
    dirs = mechanics.version_dirs(config.SOURCES)
    groups = mechanics.codex_groups()
    findings = []
    for rel in paths:
        parts = Path(rel).parts
        if len(parts) != 5 or parts[1] != GAME or not rel.endswith(".json"):
            findings.append(f"{rel}: not mechanics/{GAME}/<version>/<resource>/<slug>.json")
            continue
        ver = dirs.get(parts[2])
        resource, slug = parts[3], parts[4][:-len(".json")]
        if ver is None:
            findings.append(f"{rel}: «{parts[2]}» is not a version directory ({', '.join(sorted(dirs))})")
            continue
        if resource not in groups.get(ver, {}):
            findings.append(f"{rel}: {ver} has no mechanics for «{resource}»")
            continue
        records = api.records(ver, resource)
        if records is None:
            continue
        record = records.get(slug)
        if record is None:
            findings.append(f"{rel}: «{slug}» is not a record of {ver}/en/{resource}")
            continue
        try:
            item = json.loads((repo / rel).read_text(encoding="utf-8"))
        except ValueError as err:
            findings.append(f"{rel}: not JSON ({err})")
            continue
        why = stale(item, record) if isinstance(item, dict) else "not a JSON object"
        if why:
            findings.append(f"{rel}: {why}")
    return api.missing + findings


def check_complete(root: Path, api: Api) -> tuple[list[str], list[str]]:
    """(one summary line per resource, findings)."""
    tree = mechanics.load_tree(root, GAME, config.SOURCES)
    summary, findings = [], []
    for (ver, resource), items in tree.items():
        records = api.records(ver, resource)
        if records is None:
            continue
        files = {item["slug"]: item for item in items}
        missing = sorted(set(records) - set(files))
        orphan = sorted(set(files) - set(records))
        old = [(slug, why) for slug, item in sorted(files.items())
               if slug in records and not item.get("reviewed") and (why := stale(item, records[slug]))]
        summary.append(f"{ver}/{resource}: {len(records)} records, {len(files)} files, "
                       f"{len(missing)} missing, {len(orphan)} orphan, {len(old)} stale")
        if missing:
            shown = ", ".join(missing[:10]) + (f" and {len(missing) - 10} more" if len(missing) > 10 else "")
            findings.append(f"{ver}/{resource}: no file for {shown}")
        findings += [f"{ver}/{resource}/{slug}: a file without a record" for slug in orphan]
        findings += [f"{ver}/{resource}/{slug}: {why}" for slug, why in old]
    return summary, findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", required=True, type=Path, help="output dir of generate_api.py")
    parser.add_argument("--root", type=Path, default=mechanics.DEFAULT_ROOT, help="the mechanics/ directory")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--changed", metavar="BASE")
    mode.add_argument("--complete", action="store_true")
    parser.add_argument("--labels", default="", help="comma-separated labels of the PR")
    args = parser.parse_args(argv)
    api = Api(args.api)
    if args.changed is not None:
        repo = args.root.resolve().parent
        findings = check_changed(changed_paths(args.changed, repo), repo, api)
        for line in findings:
            print(f"❌ {line}")
        print(f"mechanics --changed: {len(findings)} finding(s)")
        return 1 if findings else 0
    try:
        summary, findings = check_complete(args.root, api)
    except ValueError as err:
        print(f"❌ mechanics tree: {err}")
        return 1
    if api.missing:
        for line in api.missing:
            print(f"❌ {line}")
        print(f"mechanics --complete: the API dir is incomplete, {len(api.missing)} resource(s) missing")
        return 1
    for line in summary:
        print(line)
    for line in findings:
        print(f"• {line}")
    enforced = os.environ.get("MECHANICS_COMPLETE") == "true"
    waived = WAIVER in [label.strip() for label in args.labels.split(",")]
    failed = bool(findings) and enforced and not waived
    state = "enforced" if enforced else "report only"
    print(f"mechanics --complete ({state}{', waived' if enforced and waived else ''}): {len(findings)} finding(s)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
