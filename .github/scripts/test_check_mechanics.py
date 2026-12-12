#!/usr/bin/env python3
"""check_mechanics.py on a throwaway git repo and API dir with invented records.

Run: python3 .github/scripts/test_check_mechanics.py
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))
import check_mechanics  # noqa: E402
import mechanics  # noqa: E402

# A git hook exports GIT_DIR and GIT_INDEX_FILE: left in place, the throwaway repo's commands write into this checkout.
for key in [k for k in os.environ if k.startswith("GIT_")]:
    del os.environ[key]

failures = []


def eq(name, got, want):
    if got != want:
        failures.append(f"{name}: got {got!r}, want {want!r}")


GLOW = {"slug": "glow", "name": "Glow", "description_md": "You shine dimly."}
HUSH = {"slug": "hush", "name": "Hush", "description_md": "Sound fades around you."}
FIZZ = {"slug": "fizz", "name": "Fizz", "description_md": "A small spark pops."}
API = {("srd52", "conditions"): [GLOW, HUSH], ("srd52", "spells"): [FIZZ]}


def api_dir(tmp: Path, records=API, skip=()) -> Path:
    root = tmp / "api"
    for ver, resources in mechanics.codex_groups().items():
        for resource in resources:
            if (ver, resource) in skip:
                continue
            path = root / "dnd" / ver / "en" / resource / "all.json"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(records.get((ver, resource), [])), encoding="utf-8")
    return root


def file_of(record, **extra):
    return {"basedOn": mechanics.hash_rules_text(record), "reviewed": False, **extra}


def git(repo: Path, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def write(repo: Path, files: dict):
    for rel, body in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if body is None:
            path.unlink()
        else:
            path.write_text(body if isinstance(body, str) else json.dumps(body), encoding="utf-8")


def repo_with(tmp: Path, base: dict, head: dict) -> Path:
    repo = tmp / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    top = subprocess.run(["git", "-C", str(repo), "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True)
    if Path(top.stdout.strip()).resolve() != repo.resolve():
        raise SystemExit(f"the throwaway repo resolves to {top.stdout.strip()}, not {repo}")
    git(repo, "config", "user.email", "t@example.invalid")
    git(repo, "config", "user.name", "t")
    write(repo, {"README": "x", **base})
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "base")
    git(repo, "branch", "base")
    write(repo, head)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "head", "--allow-empty")
    return repo


def run(*argv, env=None):
    old = os.environ.get("MECHANICS_COMPLETE")
    if env is None:
        os.environ.pop("MECHANICS_COMPLETE", None)
    else:
        os.environ["MECHANICS_COMPLETE"] = env
    out = io.StringIO()
    try:
        with redirect_stdout(out):
            code = check_mechanics.main(list(argv))
    finally:
        if old is None:
            os.environ.pop("MECHANICS_COMPLETE", None)
        else:
            os.environ["MECHANICS_COMPLETE"] = old
    return code, out.getvalue().splitlines()


C52 = "mechanics/dnd/srd-5.2/conditions"


def changed(name, head, base=None, skip=(), records=API):
    tmp = Path(tempfile.mkdtemp())
    try:
        repo = repo_with(tmp, base or {}, head)
        return run("--api", str(api_dir(tmp, records, skip)), "--root", str(repo / "mechanics"), "--changed", "base")
    finally:
        shutil.rmtree(tmp)


# --- --changed ---
eq("changed: a fresh file passes", changed("fresh", {f"{C52}/glow.json": file_of(GLOW)}),
   (0, ["mechanics --changed: 0 finding(s)"]))
eq("changed: a file outside mechanics/ is not read", changed("outside", {"other/x.json": "{"}),
   (0, ["mechanics --changed: 0 finding(s)"]))
eq("changed: a renamed file is checked under its new path",
   changed("renamed", {f"{C52}/glow.json": None, f"{C52}/nope.json": file_of(GLOW)}, base={f"{C52}/glow.json": file_of(GLOW)}),
   (1, [f"❌ {C52}/nope.json: «nope» is not a record of srd52/en/conditions", "mechanics --changed: 1 finding(s)"]))
eq("changed: a deleted file passes", changed("deleted", {f"{C52}/glow.json": None}, base={f"{C52}/glow.json": file_of(GLOW)}),
   (0, ["mechanics --changed: 0 finding(s)"]))
bad = changed("every violation", {
    "mechanics/dnd/srd-9/spells/fizz.json": file_of(FIZZ),
    "mechanics/dnd/srd-5.1/conditions/glow.json": file_of(GLOW),
    f"{C52}/nope.json": file_of(GLOW),
    f"{C52}/glow.json": file_of(HUSH),
    f"{C52}/hush.json": file_of(GLOW, reviewed=True),
    "mechanics/dnd/srd-5.2/spells/fizz.txt": "x",
    "mechanics/dnd/srd-5.2/fizz.json": "{}",
    "mechanics/daggerheart/srd-5.2/spells/fizz.json": file_of(FIZZ),
    "mechanics/dnd/srd-5.2/spells/fizz.json": "{",
})
eq("changed: every violation is listed, exit 1", bad, (1, [
    "❌ mechanics/daggerheart/srd-5.2/spells/fizz.json: not mechanics/dnd/<version>/<resource>/<slug>.json",
    "❌ mechanics/dnd/srd-5.1/conditions/glow.json: srd51 has no mechanics for «conditions»",
    f"❌ {C52}/glow.json: basedOn {mechanics.hash_rules_text(HUSH)} is not {mechanics.hash_rules_text(GLOW)}, the hash of the rules text",
    f"❌ {C52}/hush.json: basedOn {mechanics.hash_rules_text(GLOW)} is not {mechanics.hash_rules_text(HUSH)}, the hash of the rules text",
    f"❌ {C52}/nope.json: «nope» is not a record of srd52/en/conditions",
    "❌ mechanics/dnd/srd-5.2/fizz.json: not mechanics/dnd/<version>/<resource>/<slug>.json",
    "❌ mechanics/dnd/srd-5.2/spells/fizz.json: not JSON (Expecting property name enclosed in double quotes: line 1 column 2 (char 1))",
    "❌ mechanics/dnd/srd-5.2/spells/fizz.txt: not mechanics/dnd/<version>/<resource>/<slug>.json",
    "❌ mechanics/dnd/srd-9/spells/fizz.json: «srd-9» is not a version directory (srd-5.1, srd-5.2)",
    "mechanics --changed: 9 finding(s)",
]))
eq("changed: a file that is not an object", changed("list", {f"{C52}/glow.json": "[]"}),
   (1, [f"❌ {C52}/glow.json: not a JSON object", "mechanics --changed: 1 finding(s)"]))
missing_api = changed("no api", {f"{C52}/glow.json": file_of(GLOW), f"{C52}/hush.json": file_of(HUSH)}, skip={("srd52", "conditions")})
eq("changed: a resource missing from the API dir is one root cause", missing_api[0], 1)
eq("changed: … named once", [line.endswith(f"{os.sep.join(('dnd', 'srd52', 'en', 'conditions', 'all.json'))}: not in the API dir (run generate_api.py into it first)")
                              for line in missing_api[1][:-1]], [True])
ZAP = {"slug": "zap", "name": "Zap", "range": 1.5}
eq("changed: a float in the rules text is a finding, not a crash",
   changed("float", {"mechanics/dnd/srd-5.2/spells/zap.json": {"basedOn": "0" * 16}}, records={("srd52", "spells"): [ZAP]}),
   (1, ["❌ mechanics/dnd/srd-5.2/spells/zap.json: zap.range: a float has no single JSON spelling across the two hash implementations",
        "mechanics --changed: 1 finding(s)"]))
tmp = Path(tempfile.mkdtemp())
try:
    repo = repo_with(tmp, {f"{C52}/glow.json": file_of(HUSH)}, {"other/y.txt": "y"})
    git(repo, "checkout", "-q", "base")
    write(repo, {f"{C52}/glow.json": file_of(GLOW)})
    git(repo, "commit", "-qam", "base moves on")
    git(repo, "checkout", "-q", "main")
    eq("changed: a file the base rewrote after the fork is not the PR's",
       run("--api", str(api_dir(tmp)), "--root", str(repo / "mechanics"), "--changed", "base"),
       (0, ["mechanics --changed: 0 finding(s)"]))
    try:
        run("--api", str(api_dir(tmp)), "--root", str(repo / "mechanics"), "--changed", "")
        failures.append("changed: an empty base: no error")
    except SystemExit as err:
        eq("changed: an empty base fails loudly", str(err), "--changed: an empty base ref")
finally:
    shutil.rmtree(tmp)
tmp = Path(tempfile.mkdtemp())
try:
    repo = repo_with(tmp, {}, {})
    try:
        run("--api", str(api_dir(tmp)), "--root", str(repo / "mechanics"), "--changed", "no-such-base")
        failures.append("changed: an unknown base: no error")
    except SystemExit as err:
        eq("changed: an unknown base fails loudly", str(err).startswith("git diff against no-such-base failed"), True)
finally:
    shutil.rmtree(tmp)


# --- --complete ---
def complete(files, *extra, env=None, records=API, skip=()):
    tmp = Path(tempfile.mkdtemp())
    try:
        root = tmp / "mechanics"
        write(tmp, {f"mechanics/{rel}": body for rel, body in files.items()})
        return run("--api", str(api_dir(tmp, records, skip)), "--root", str(root), "--complete", *extra, env=env)
    finally:
        shutil.rmtree(tmp)


DIRTY = {
    "dnd/srd-5.2/conditions/glow.json": file_of(HUSH),
    "dnd/srd-5.2/conditions/ghost.json": file_of(GLOW),
    "dnd/srd-5.2/spells/fizz.json": file_of(GLOW, reviewed=True),
}
code, out = complete(DIRTY)
eq("complete: a summary line per resource", [line for line in out if line.startswith("srd52/conditions")],
   ["srd52/conditions: 2 records, 2 files, 1 missing, 1 orphan, 1 stale"])
eq("complete: summary for every resource with mechanics", sum(1 for line in out if line.count("/") == 1 and "records" in line), 8)
eq("complete: missing, orphan and unreviewed stale are listed; a reviewed stale file is not", [line for line in out if line.startswith("•")], [
    "• srd52/conditions: no file for hush",
    "• srd52/conditions/ghost: a file without a record",
    f"• srd52/conditions/glow: basedOn {mechanics.hash_rules_text(HUSH)} is not {mechanics.hash_rules_text(GLOW)}, the hash of the rules text",
])
eq("complete: switch off reports and exits 0", (code, out[-1]), (0, "mechanics --complete (report only): 3 finding(s)"))
eq("complete: switch on fails on a finding", complete(DIRTY, env="true")[0], 1)
eq("complete: a switch value other than 'true' reports only", complete(DIRTY, env="True")[0], 0)
waived = complete(DIRTY, "--labels", "x, mechanics/waive-complete", env="true")
eq("complete: the waiver label passes with the report", (waived[0], waived[1][-1]), (0, "mechanics --complete (enforced, waived): 3 finding(s)"))
eq("complete: with the switch off the waiver label changes nothing",
   complete(DIRTY, "--labels", "mechanics/waive-complete")[1][-1], "mechanics --complete (report only): 3 finding(s)")
eq("complete: another label does not waive", complete(DIRTY, "--labels", "mechanics/waive", env="true")[0], 1)
eq("complete: a label that only contains the waiver does not waive", complete(DIRTY, "--labels", "mechanics/waive-complete-later", env="true")[0], 1)
clean = complete({"dnd/srd-5.2/conditions/glow.json": file_of(GLOW), "dnd/srd-5.2/conditions/hush.json": file_of(HUSH),
                  "dnd/srd-5.2/spells/fizz.json": file_of(FIZZ)}, env="true")
eq("complete: a full fresh tree passes the switch", (clean[0], clean[1][-1]), (0, "mechanics --complete (enforced): 0 finding(s)"))
many = {("srd52", "conditions"): [{"slug": f"c{i:02}", "name": f"C{i}"} for i in range(11)],
        ("srd52", "spells"): [{"slug": f"s{i:02}", "name": f"S{i}"} for i in range(10)]}
eq("complete: a missing list longer than ten is cut after ten, a list of ten is whole",
   [line for line in complete({}, records=many)[1] if "no file" in line],
   ["• srd52/spells: no file for s00, s01, s02, s03, s04, s05, s06, s07, s08, s09",
    "• srd52/conditions: no file for c00, c01, c02, c03, c04, c05, c06, c07, c08, c09 and 1 more"])
eq("complete: a broken tree fails", complete({"dnd/srd-9/x/y.json": {}})[0], 1)
no_api = complete({}, "--labels", "mechanics/waive-complete", env="true", skip={("srd52", "conditions")})
eq("complete: a resource missing from the API dir fails whatever the switch and the waiver", (no_api[0], no_api[1][-1]),
   (1, "mechanics --complete: the API dir is incomplete, 1 resource(s) missing"))
eq("complete: … also with the switch off", complete({}, skip={("srd52", "conditions")})[0], 1)
eq("complete: … the missing resource is named", [line.endswith(f"{os.sep.join(('dnd', 'srd52', 'en', 'conditions', 'all.json'))}: not in the API dir (run generate_api.py into it first)")
                                                 for line in no_api[1] if line.startswith("❌")], [True])

if failures:
    print(f"❌ check_mechanics ({len(failures)}):")
    for f in failures:
        print(f"  — {f}")
    sys.exit(1)
print("✅ check_mechanics: changed files, completeness, switch and waiver")
