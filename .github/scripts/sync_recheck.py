"""Re-run the merge gate of the PRs whose verdict a change outside them made stale. Nothing else starts a gate run there.

MODE (env), REPO always:
- `sync` (the default; BASE = the default branch, claude-plugins#42): after a push to the default branch, every open
  template-sync PR. The gate compares a `sync/templates-*` PR's copies at its head and in GitHub's test merge as of its
  run; the rulesets do not require an up-to-date branch, so a later push to the base would otherwise merge on a stale verdict.
- `children` (BASE = the pushed branch, PUSHED = its new tip, claude-plugins#82): after a push to any other branch, every
  open PR based on it (the PR above in a stack). Its CI ran on the old tip and does not run again; the re-run gate says so
  (merge_gate.ci_base_check). A PR whose record already holds the pushed tip (`gh stack push` pushed it too) is left alone
  unless its newest gate run ended red: that red may be the refusal of a tip pushed and taken back since. The price is one
  more gate run for a PR that is red for another reason (it waits for a review or a label).
- `pr` (PR = the number, #82): after a retarget (`edited` with a changed base), that PR.
In every mode the run that is re-run is the newest one of the PR's head (the merge box reads it). Nothing is re-run behind a
run that waits for the gate's group (it would be cancelled): that run is waited for, a minute at a stretch. The PR is read
first on every pass: a closed PR or a moved head is left alone, two open PRs of one branch are named and fail the job.
A copy of templates/workflows/sync_recheck.py in claude-plugins.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
import urllib.parse

from merge_gate import CI_BASE, LABEL_COPY, SYNC_PREFIX, gh_json
from merge_gate import GitHub as Gate

GATE_WORKFLOW = "merge-gate.yml"
# A run that has not started reads the PR and its test merge live when it starts (merge_gate.merge_commit).
HELD = {"pending", "waiting", "requested"}       # waits for the gate's concurrency group: a run queued now cancels it
NOT_STARTED = {"queued", *HELD}


def sync_pulls(pulls: list[dict]) -> list[dict]:
    """The open PRs the merge gate exempts as template copies: a sync branch or the `plugin-copy` label."""
    return [p for p in pulls if p["head"]["ref"].startswith(SYNC_PREFIX)
            or LABEL_COPY in {l["name"] for l in p.get("labels") or []}]


def latest_run(runs: list[dict]) -> dict | None:
    """The newest `pull_request` run of the gate on one head; a re-run keeps its id and bumps run_attempt."""
    runs = [r for r in runs if r.get("event") == "pull_request"]
    return max(runs, key=lambda r: (r["created_at"], r["id"])) if runs else None


class GitHub:
    def __init__(self, repo: str):
        self.repo = repo

    def open_pulls(self, base: str) -> list[dict]:
        # any pushed branch gets here: `+`, `#` or `&` in its name would reshape the query and list the PRs of another base
        pages = gh_json(f"repos/{self.repo}/pulls?state=open&base={urllib.parse.quote(base, safe='')}&per_page=100", "--paginate")
        return [p for page in pages for p in page]

    def gate_runs(self, sha: str, branch: str) -> list[dict]:
        return gh_json("-X", "GET", f"repos/{self.repo}/actions/workflows/{GATE_WORKFLOW}/runs",
                       "-f", f"head_sha={sha}", "-f", f"branch={branch}", "-f", "event=pull_request")["workflow_runs"]

    def branch_runs(self, branch: str) -> list[dict]:
        """The newest gate runs of a branch on any head (100: a head gets several runs within a second)."""
        return gh_json("-X", "GET", f"repos/{self.repo}/actions/workflows/{GATE_WORKFLOW}/runs",
                       "-f", f"branch={branch}", "-f", "event=pull_request", "-F", "per_page=100")["workflow_runs"]

    def branch_pulls(self, branch: str, owner: str | None = None) -> list[dict]:
        """The open PRs whose head is this branch of `owner` (the repo's own owner by default)."""
        head = urllib.parse.quote(f"{owner or self.repo.split('/')[0]}:{branch}", safe=":")
        return gh_json(f"repos/{self.repo}/pulls?state=open&head={head}&per_page=10")

    def run_state(self, run_id: int) -> tuple[str, int]:
        r = gh_json(f"repos/{self.repo}/actions/runs/{run_id}")
        return r["status"], r.get("run_attempt", 1)

    def rerun(self, run_id: int) -> None:
        subprocess.run(["gh", "run", "rerun", str(run_id), "--repo", self.repo], check=True)

    def pull(self, num: str) -> dict:
        return gh_json(f"repos/{self.repo}/pulls/{num}")

    def gate_state(self, num: int) -> dict:
        """The gate's state comment of a PR ({} when it has none)."""
        return Gate(self.repo, str(num)).state()[1]


def recheck_one(gh, p: dict, wait, clock, deadline: float, no_run: int = 1, settled=None) -> int:
    """`no_run`: the exit code for a PR with no gate run on its head (a sync PR must have one; a PR in conflict has none).
    `settled`: asked at the top of every pass; its words, when it has any, are why nothing is re-run (they may become
    true while a run in progress is waited for).
    Always the NEWEST run of the head: the merge box reads it (Rules#449), whatever an older run of the head says."""
    num, sha, ref = p["number"], p["head"]["sha"], p["head"]["ref"]
    repo = p["head"].get("repo") or {}                                           # null once a fork is deleted
    owner, fork = (repo.get("owner") or {}).get("login"), repo.get("full_name")  # a fork's branch is not the repo's
    run = latest_run(gh.gate_runs(sha, ref))
    if run is None:
        print(f"#{num}: no Merge gate run on {sha[:8]} — nothing to re-run; the PR waits for its gate")
        return no_run
    status, attempt, held_until = run["status"], run.get("run_attempt", 1), None
    while True:
        # The PR is read first on every pass, before anything is waited for or said about its run, and nothing is re-run on
        # a guess: a re-run replays the payload of its head, and a `labeled` one would bind a label to a head that is no
        # longer the PR's (claude-review.yml, Rules#447).
        # A read that fails on a pass that only goes on to wait decides nothing: the pass where the run has ended reads again.
        try:
            mine = gh.branch_pulls(ref, owner)
        except RuntimeError as e:
            if not (status == "in_progress" and clock() < deadline):
                raise
            print(f"#{num}: the PR could not be read ({e}) — it is read again before anything is re-run")
            mine = [{"number": num, "head": {"sha": sha}}]
        if len(mine) > 1:
            print(f"#{num}: {len(mine)} open PRs share the branch {ref} — their gate runs cannot be told apart "
                  f"(a run names the PRs of its branch, not the one that started it); re-run the gate of #{num} by hand")
            return 1
        if not mine or mine[0]["number"] != num or mine[0]["head"]["sha"] != sha:
            print(f"#{num}: closed, or its head moved from {sha[:8]} — the gate run of a new head reads the live base itself")
            return 0
        why = settled() if settled is not None else ""
        if why:
            print(f"#{num}: {why} — nothing to re-run")
            return 0
        if status in NOT_STARTED:
            print(f"#{num}: Merge gate run {run['id']} is {status} — it reads the live base when it starts")
            return 0
        if status == "in_progress" and clock() < deadline:
            wait(10)
            status, attempt, held_until = *gh.run_state(run["id"]), None      # the minute below is for one stretch of waiting
            continue
        if status != "completed":
            print(f"#{num}: Merge gate run {run['id']} is still {status} — re-run it by hand once it ends")
            return 1
        # The gate's group is per PR, whatever the head: one run holds it, one waits for it, and a run queued now cancels the
        # one that waits. A `queued` run already holds the group (a re-run behind it only waits). The wait is short: the
        # holder may itself wait for the runner this job sits on (claude-review.yml, News#173).
        # A run of the same branch name in another repository (a fork) is in another PR's group.
        held = next((r for r in gh.branch_runs(ref) if r["status"] in HELD
                     and (not fork or (r.get("head_repository") or {}).get("full_name") in (None, fork))), None)
        if held is not None:
            held_until = min(deadline, clock() + 60) if held_until is None else held_until
            if clock() >= held_until:
                print(f"#{num}: Merge gate run {held['id']} is still {held['status']} — run {run['id']} is not re-run behind it "
                      f"(that would cancel it); re-run run {run['id']} by hand once the gate's queue is free")
                return 1
            wait(5)
            status, attempt = gh.run_state(run["id"])
            continue
        try:
            gh.rerun(run["id"])
        except subprocess.CalledProcessError as e:
            # right after another job's rerun the run still reads `completed` for a while (claude-review.yml): wait for
            # its status or attempt to move, every 5 s for up to 60 s within the shared deadline, then decide again
            until = min(deadline, clock() + 60)
            while True:
                now_status, now_attempt = gh.run_state(run["id"])
                if now_status != "completed" or now_attempt > attempt:
                    break
                if clock() >= until:
                    print(f"#{num}: GitHub keeps refusing to re-run Merge gate run {run['id']} ({e}; its reason is in the log "
                          f"above) — re-run it by hand; only a run past GitHub's re-run window needs a new commit on the PR")
                    return 1
                wait(5)
            status, attempt = now_status, now_attempt
            continue
        print(f"#{num}: re-ran Merge gate run {run['id']} on {sha[:8]}")
        return 0


def recheck(gh, base: str, wait=time.sleep, clock=time.monotonic, budget: float = 300) -> int:
    """Re-runs the latest gate run of each open sync PR into `base`; a run in progress may have read the base before
    the push, so it is waited for (one deadline for the whole loop). 1 when any PR could not be re-checked."""
    deadline, rc = clock() + budget, 0
    for p in sync_pulls(gh.open_pulls(base)):
        try:
            rc |= recheck_one(gh, p, wait, clock, deadline)
        except (RuntimeError, subprocess.CalledProcessError) as e:
            print(f"#{p['number']}: {e}")
            rc = 1
    return rc


def built_on(state: dict, head: str, tip: str, base: str | None = None) -> bool:
    """Whether the gate's record says the CI of `head` was started on `tip` (merge_gate.ci_base_record: the first parent
    of the test merge, or the head under it in a `gh stack` stack) for a PR into `base`: a record of another base ref is
    what the gate refuses first, whatever its commits."""
    rec = state.get(CI_BASE)
    return (bool(tip) and isinstance(rec, dict) and rec.get("head") == head and rec.get("ref") in (None, base)
            and tip in (rec.get("sha"), rec.get("under")))


def settled_red(gh, p: dict) -> bool:
    """Whether the newest gate run of the PR's head has ended and is not green: its verdict may be the refusal of an
    earlier tip of the base (a push that was undone since), which only a re-run takes back."""
    run = latest_run(gh.gate_runs(p["head"]["sha"], p["head"]["ref"]))
    return run is not None and run["status"] == "completed" and run.get("conclusion") != "success"


def recheck_children(gh, base: str, pushed: str, wait=time.sleep, clock=time.monotonic, budget: float = 300) -> int:
    """Re-runs the latest gate run of each open PR into `base` after a push to it, but for a PR whose CI was started on
    the pushed tip and whose newest gate run is green or has not ended (asked again after every wait: the record of a run
    in progress appears when it ends). A run that has not ended reads the base late in
    its work, so it nearly always reads this tip; a re-run that read an earlier tip just before a push back to the
    recorded one ends red and is not taken back here (a hole: «Re-run jobs» on it).
    A PR with no gate run on its head (a conflict) is named and is no failure: it has no verdict to go stale."""
    deadline, rc = clock() + budget, 0
    for p in gh.open_pulls(base):
        def settled(p=p) -> str:
            try:
                done = built_on(gh.gate_state(p["number"]), p["head"]["sha"], pushed, base) and not settled_red(gh, p)
            except RuntimeError as e:      # the record only spares a re-run: unread, it proves nothing and the run is re-run
                print(f"#{p['number']}: the gate's record could not be read ({e}) — re-running without it")
                return ""
            return f"its CI was started on {pushed[:8]}" if done else ""
        try:
            rc |= recheck_one(gh, p, wait, clock, deadline, no_run=0, settled=settled)
        except (RuntimeError, subprocess.CalledProcessError) as e:
            print(f"#{p['number']}: {e}")
            rc = 1
    return rc


def recheck_pr(gh, num: str, wait=time.sleep, clock=time.monotonic, budget: float = 300) -> int:
    """Re-runs the latest gate run of one PR (after its retarget). A closed PR is left alone."""
    p = gh.pull(num)
    if p.get("state") != "open":
        print(f"#{num}: not open — nothing to re-run")
        return 0
    return recheck_one(gh, p, wait, clock, clock() + budget, no_run=0)


def main() -> int:
    gh, env, mode = GitHub(os.environ["REPO"]), os.environ, os.environ.get("MODE") or "sync"
    if mode == "sync":
        return recheck(gh, env["BASE"])
    if mode == "children":
        return recheck_children(gh, env["BASE"], env.get("PUSHED", ""))
    if mode == "pr":
        return recheck_pr(gh, env["PR"])
    print(f"unknown MODE {mode!r}: sync, children or pr")
    return 1


if __name__ == "__main__":
    sys.exit(main())
