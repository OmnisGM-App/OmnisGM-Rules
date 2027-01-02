"""Tests for sync_recheck. Run: python3 .github/scripts/test_sync_recheck.py (in a repo copy) /
python3 templates/workflows/test_sync_recheck.py."""
import io
import os
import re
import subprocess
import unittest
from contextlib import redirect_stdout
from unittest import mock

import sync_recheck as sr

HERE = os.path.dirname(os.path.abspath(__file__))


def pr(num, ref, sha):
    return {"number": num, "head": {"ref": ref, "sha": sha}}


def run(rid, at, status="completed", event="pull_request", conclusion="success"):
    return {"id": rid, "created_at": at, "status": status, "event": event, "conclusion": conclusion if status == "completed" else None}


class Fake:
    def __init__(self, pulls, runs, statuses=(), fail_rerun=(), attempts=()):
        """fail_rerun: one refused `gh run rerun` per occurrence of a run id."""
        self.pulls, self.runs, self.statuses, self.fail_rerun = pulls, runs, list(statuses), list(fail_rerun)
        self.attempts = list(attempts)
        self.reran, self.asked_base, self.asked_runs = [], None, []
        self.states, self.asked_states, self.one = {}, [], None
        self.runs_seq, self.branch_seq, self.live, self.asked_branches, self.live_seq = {}, None, {}, [], {}

    def gate_state(self, num):
        self.asked_states.append(num)
        got = self.states.get(num, {})
        if isinstance(got, list): got = got.pop(0) if len(got) > 1 else got[0]    # a record that appears later
        if isinstance(got, Exception): raise got
        return got

    def _all(self):
        return self.pulls + ([self.one] if self.one else [])

    def branch_runs(self, branch):
        """Scripted per call (the last answer stays), else the runs of the PRs of that branch."""
        self.asked_branches.append(branch)
        if self.branch_seq is not None:
            return self.branch_seq.pop(0) if len(self.branch_seq) > 1 else self.branch_seq[0]
        return [r for p in self._all() if p["head"]["ref"] == branch for r in self.runs.get(p["head"]["sha"], [])]

    def branch_pulls(self, branch, owner=None):
        self.asked_owner = owner
        seq = self.live_seq.get(branch)
        if seq:
            got = seq.pop(0) if len(seq) > 1 else seq[0]
            if isinstance(got, Exception): raise got
            return got
        got = self.live.get(branch)
        if isinstance(got, Exception): raise got
        return [p for p in self._all() if p["head"]["ref"] == branch and p.get("state", "open") == "open"] if got is None else got

    def pull(self, num):
        return self.one

    def open_pulls(self, base):
        self.asked_base = base
        return self.pulls

    def gate_runs(self, sha, branch):
        self.asked_runs.append((sha, branch))
        seq = self.runs_seq.get(sha)
        if seq:
            got = seq.pop(0) if len(seq) > 1 else seq[0]
            if isinstance(got, Exception): raise got
            return got
        return self.runs.get(sha, [])

    def run_state(self, run_id):
        self.polls = getattr(self, "polls", 0) + 1
        if self.polls > 100:
            raise AssertionError("polled past any deadline")
        status = self.statuses.pop(0) if self.statuses else "in_progress"
        return status, self.attempts.pop(0) if self.attempts else 1

    def rerun(self, run_id):
        if run_id in self.fail_rerun:
            self.fail_rerun.remove(run_id)
            raise subprocess.CalledProcessError(1, ["gh", "run", "rerun", str(run_id)])
        self.reran.append(run_id)


class Clock:
    """Each wait advances the clock by the waited seconds."""
    def __init__(self):
        self.t, self.waited = 0.0, 0

    def __call__(self):
        return self.t

    def wait(self, s):
        self.t += s
        self.waited += 1


def recheck(fake, budget=300):
    out, clock = io.StringIO(), Clock()
    with redirect_stdout(out):
        rc = sr.recheck(fake, "dev", wait=clock.wait, clock=clock, budget=budget)
    return rc, out.getvalue(), clock.waited


class Recheck(unittest.TestCase):
    def test_reruns_the_newest_pull_request_run_of_each_sync_pr_only(self):
        f = Fake([pr(1, "sync/templates-abc-1-1", "s1"), pr(2, "feat/x", "s2"), pr(3, "sync/templates-def-2-1", "s3")],
                 {"s1": [run(10, "2026-11-10T09:00:00Z"), run(11, "2026-11-10T09:05:00Z"), run(12, "2026-11-10T09:09:00Z", event="workflow_dispatch")],
                  "s2": [run(20, "2026-11-10T09:00:00Z")],
                  "s3": [run(30, "2026-11-10T09:00:00Z")]})
        rc, out, _ = recheck(f)
        self.assertEqual((rc, f.reran, f.asked_base), (0, [11, 30], "dev"))
        self.assertEqual(f.asked_runs, [("s1", "sync/templates-abc-1-1"), ("s3", "sync/templates-def-2-1")])
        self.assertIn("#1: re-ran Merge gate run 11 on s1", out)

    def test_same_timestamp_picks_the_higher_id(self):
        f = Fake([pr(1, "sync/templates-a", "s1")], {"s1": [run(40, "2026-11-10T09:00:00Z"), run(41, "2026-11-10T09:00:00Z")]})
        self.assertEqual((recheck(f)[0], f.reran), (0, [41]))

    def test_a_run_in_progress_is_waited_for_then_rerun(self):
        f = Fake([pr(1, "sync/templates-a", "s1")], {"s1": [run(10, "2026-11-10T09:00:00Z", status="in_progress")]},
                 statuses=["in_progress", "completed"])
        self.assertEqual((recheck(f)[0], f.reran, f.statuses), (0, [10], []))

    def test_a_run_not_started_is_left_alone_without_waiting(self):
        for status in ("queued", "pending", "waiting", "requested"):
            f = Fake([pr(1, "sync/templates-a", "s1")], {"s1": [run(10, "2026-11-10T09:00:00Z", status=status)]})
            rc, out, waited = recheck(f)
            self.assertEqual((rc, f.reran, waited), (0, [], 0), status)
            self.assertIn(f"#1: Merge gate run 10 is {status} — it reads the live base", out)

    def test_a_run_that_never_ends_is_not_rerun_and_fails_the_job(self):
        f = Fake([pr(1, "sync/templates-a", "s1"), pr(2, "sync/templates-b", "s2")],
                 {"s1": [run(10, "2026-11-10T09:00:00Z", status="in_progress")], "s2": [run(20, "2026-11-10T09:00:00Z")]},
                 statuses=["in_progress"] * 3)
        rc, out, waited = recheck(f, budget=30)
        self.assertEqual((rc, f.reran, waited), (1, [20], 3))
        self.assertIn("#1: Merge gate run 10 is still in_progress", out)

    def test_one_deadline_for_the_whole_loop(self):
        f = Fake([pr(1, "sync/templates-a", "s1"), pr(2, "sync/templates-b", "s2")],
                 {"s1": [run(10, "2026-11-10T09:00:00Z", status="in_progress")],
                  "s2": [run(20, "2026-11-10T09:00:00Z", status="in_progress")]},
                 statuses=["in_progress"] * 3)
        rc, out, waited = recheck(f, budget=30)
        self.assertEqual((rc, f.reran, waited), (1, [], 3))
        self.assertIn("#2: Merge gate run 20 is still in_progress", out)

    def test_a_failure_on_one_pr_is_named_and_the_next_pr_is_still_rerun(self):
        f = Fake([pr(1, "sync/templates-a", "s1"), pr(2, "sync/templates-b", "s2")],
                 {"s1": [run(10, "2026-11-10T09:00:00Z")], "s2": [run(20, "2026-11-10T09:00:00Z")]},
                 statuses=["completed"] * 13, fail_rerun={10})
        rc, out, _ = recheck(f)
        self.assertEqual((rc, f.reran), (1, [20]))
        self.assertRegex(out, r"#1: GitHub keeps refusing to re-run Merge gate run 10 \(Command .*rerun', '10'.* returned non-zero")

    def test_a_rerun_refused_because_the_run_was_re_run_meanwhile_is_not_a_failure(self):
        f = Fake([pr(1, "sync/templates-a", "s1")], {"s1": [run(10, "2026-11-10T09:00:00Z")]}, statuses=["queued"], fail_rerun={10})
        rc, out, _ = recheck(f)
        self.assertEqual((rc, f.reran, f.statuses), (0, [], []))
        self.assertIn("#1: Merge gate run 10 is queued — it reads the live base", out)

    def test_a_refused_rerun_waits_out_the_stale_completed_window(self):
        f = Fake([pr(1, "sync/templates-a", "s1")], {"s1": [run(10, "2026-11-10T09:00:00Z")]},
                 statuses=["completed", "completed", "queued"], fail_rerun={10})
        rc, out, waited = recheck(f)
        self.assertEqual((rc, f.reran, waited), (0, [], 2))
        self.assertIn("is queued", out)

    def test_a_refused_rerun_counts_a_new_attempt_even_while_completed(self):
        f = Fake([pr(1, "sync/templates-a", "s1")], {"s1": [dict(run(10, "2026-11-10T09:00:00Z"), run_attempt=2)]},
                 statuses=["completed"] * 20, attempts=[2, 2, 3], fail_rerun={10})
        self.assertEqual((recheck(f)[::2], f.reran), ((0, 2), [10]))

    def test_a_refused_rerun_that_reveals_a_run_in_progress_waits_for_it_and_reruns(self):
        f = Fake([pr(1, "sync/templates-a", "s1")], {"s1": [run(10, "2026-11-10T09:00:00Z")]},
                 statuses=["in_progress", "in_progress", "completed"], attempts=[2, 2, 2], fail_rerun={10})
        rc, out, waited = recheck(f)
        self.assertEqual((rc, f.reran, waited), (0, [10], 2))
        self.assertIn("#1: re-ran Merge gate run 10 on s1", out)

    def test_a_second_refusal_on_the_grown_attempt_waits_for_that_attempt_to_move(self):
        f = Fake([pr(1, "sync/templates-a", "s1")], {"s1": [run(10, "2026-11-10T09:00:00Z")]},
                 statuses=["completed"] * 20, attempts=[2] * 20, fail_rerun=[10, 10])
        self.assertEqual((recheck(f)[0], f.reran), (1, []))

    def test_the_attempt_seen_while_waiting_in_progress_is_the_baseline_of_a_refusal(self):
        f = Fake([pr(1, "sync/templates-a", "s1")], {"s1": [run(10, "2026-11-10T09:00:00Z", status="in_progress")]},
                 statuses=["in_progress"] + ["completed"] * 20, attempts=[2] * 21, fail_rerun=[10])
        self.assertEqual((recheck(f)[0], f.reran), (1, []))

    def test_a_refused_rerun_waits_no_longer_than_the_shared_deadline(self):
        f = Fake([pr(1, "sync/templates-a", "s1")], {"s1": [run(10, "2026-11-10T09:00:00Z")]},
                 statuses=["completed"] * 20, fail_rerun={10})
        self.assertEqual(recheck(f, budget=20)[::2], (1, 4))

    def test_a_refused_rerun_still_completed_after_60_s_is_a_failure(self):
        f = Fake([pr(1, "sync/templates-a", "s1")], {"s1": [run(10, "2026-11-10T09:00:00Z")]},
                 statuses=["completed"] * 20, fail_rerun={10})
        rc, out, waited = recheck(f)
        self.assertEqual((rc, waited), (1, 12))
        self.assertRegex(out, r"#1: GitHub keeps refusing to re-run Merge gate run 10 \(Command .*rerun', '10'.* returned non-zero[^\n]*\) — "
                              r"re-run it by hand; only a run past GitHub's re-run window needs a new commit on the PR\n")

    def test_an_api_error_on_one_pr_is_named_and_the_next_pr_is_still_rerun(self):
        class Broken(Fake):
            def gate_runs(self, sha, branch):
                if sha == "s1":
                    raise RuntimeError("gh api …: HTTP 502")
                return super().gate_runs(sha, branch)
        f = Broken([pr(1, "sync/templates-a", "s1"), pr(2, "sync/templates-b", "s2")], {"s2": [run(20, "2026-11-10T09:00:00Z")]})
        rc, out, _ = recheck(f)
        self.assertEqual((rc, f.reran), (1, [20]))
        self.assertIn("#1: gh api …: HTTP 502", out)

    def test_a_sync_pr_without_a_gate_run_fails_the_job(self):
        f = Fake([pr(1, "sync/templates-a", "s1")], {"s1": [run(10, "2026-11-10T09:00:00Z", event="workflow_dispatch")]})
        rc, out, _ = recheck(f)
        self.assertEqual((rc, f.reran), (1, []))
        self.assertIn("#1: no Merge gate run on s1", out)

    def test_a_plugin_copy_pr_on_any_branch_is_re_checked_too(self):
        labelled = dict(pr(4, "ci/copies", "s4"), labels=[{"name": "plugin-copy"}])
        f = Fake([labelled, dict(pr(5, "ci/other", "s5"), labels=[{"name": "area/ci"}])],
                 {"s4": [run(40, "2026-11-10T09:00:00Z")], "s5": [run(50, "2026-11-10T09:00:00Z")]})
        self.assertEqual((recheck(f)[0], f.reran), (0, [40]))

    def test_no_open_sync_pr_does_nothing(self):
        f = Fake([pr(2, "feat/sync/templates-x", "s2")], {"s2": [run(20, "2026-11-10T09:00:00Z")]})
        self.assertEqual((recheck(f)[0], f.reran), (0, []))


def children(fake, base="feat/low", pushed="low2", budget=300):
    out, clock = io.StringIO(), Clock()
    with redirect_stdout(out):
        rc = sr.recheck_children(fake, base, pushed, wait=clock.wait, clock=clock, budget=budget)
    return rc, out.getvalue(), clock.waited


class StaleBase(unittest.TestCase):
    """claude-plugins#82: the PRs whose CI was started on another base get their gate re-run, which then says so."""
    K = sr.CI_BASE

    def test_a_push_to_a_branch_reruns_the_gate_of_every_open_pr_based_on_it(self):
        fake = Fake([pr(5, "feat/up", "u1"), pr(6, "sync/templates-x", "s1"), pr(7, "feat/other", "o1")],
                    {"u1": [run(1, "2026-01-01T00:00:00Z"), run(2, "2026-01-02T00:00:00Z")], "s1": [run(3, "2026-01-01T00:00:00Z")],
                     "o1": [run(4, "2026-01-01T00:00:00Z")]})
        rc, out, _ = children(fake)
        self.assertEqual((rc, fake.reran, fake.asked_base), (0, [2, 3, 4], "feat/low"))   # any PR into it, not template copies alone
        self.assertEqual(fake.asked_states, [5, 6, 7])
        self.assertIn("#5: re-ran Merge gate run 2 on u1", out)

    def test_a_pr_whose_ci_was_started_on_the_pushed_tip_is_left_alone(self):
        runs = {"u1": [run(1, "2026-01-01T00:00:00Z")]}
        for why, rec, rerun in (("the tip is the recorded first parent (a chain)", {"head": "u1", "ref": "feat/low", "sha": "low2"}, False),
                                ("the tip is the head under the test merge (a native stack)", {"head": "u1", "sha": "m", "under": "low2"}, False),
                                ("the record is of another head", {"head": "u0", "sha": "low2", "under": "low2"}, True),
                                ("another tip", {"head": "u1", "sha": "low1", "under": "low0"}, True),
                                ("a record of another base ref, whatever its commits", {"head": "u1", "ref": "feat/other", "sha": "low2", "under": "low2"}, True),
                                ("no record", None, True), ("a record that is no map", "low2", True),
                                ("a record without the commits", {"head": "u1"}, True)):
            fake = Fake([pr(5, "feat/up", "u1")], runs)
            fake.states = {5: {} if rec is None else {self.K: rec}}
            rc, out, _ = children(fake)
            self.assertEqual((rc, fake.reran), (0, [1] if rerun else []), why)
            self.assertEqual("#5: its CI was started on low2 — nothing to re-run" in out, not rerun, why)
        # a push to the base that was undone (a force push back to the recorded tip): the red verdict of the tip in between
        # is taken back by a re-run only; a run that has not ended reads the live base itself
        rec = {self.K: {"head": "u1", "sha": "low2"}}
        for why, newest, rerun in (("red", run(2, "2026-01-02T00:00:00Z", conclusion="failure"), [2]),
                                   ("cancelled", run(2, "2026-01-02T00:00:00Z", conclusion="cancelled"), [2]),
                                   ("timed out (the gate's job has five minutes)", run(2, "2026-01-02T00:00:00Z", conclusion="timed_out"), [2]),
                                   ("green after an older red", run(2, "2026-01-02T00:00:00Z"), []),
                                   ("in progress", run(2, "2026-01-02T00:00:00Z", "in_progress"), []),
                                   ("queued", run(2, "2026-01-02T00:00:00Z", "queued"), [])):
            fake = Fake([pr(5, "feat/up", "u1")], {"u1": [run(1, "2026-01-01T00:00:00Z", conclusion="failure"), newest,
                                                     run(3, "2026-01-03T00:00:00Z", event="workflow_dispatch", conclusion="failure")]})
            fake.states = {5: rec}
            rc, out, waited = children(fake)
            self.assertEqual((rc, fake.reran, waited), (0, rerun, 0), why)
            self.assertEqual("nothing to re-run" in out, not rerun, why)
            self.assertEqual(set(fake.asked_runs), {("u1", "feat/up")}, why)     # by the head AND its branch: a sha alone finds the run of another PR
        fake = Fake([pr(5, "feat/up", "u1")], {})
        fake.states = {5: rec}
        self.assertEqual((children(fake)[0], fake.reran), (0, []))               # a matching record and no run at all: no failure
        self.assertFalse(sr.settled_red(Fake([], {}), pr(5, "feat/up", "u1")))   # (the run list is read anew: it may be empty by then)
        # no pushed sha (the variable is missing): nothing is proven, everything is re-run; None never equals a missing `under`
        for pushed in ("", None):
            fake = Fake([pr(5, "feat/up", "u1")], runs)
            fake.states = {5: {self.K: {"head": "u1", "sha": "low2"}}}
            rc, _, _ = children(fake, pushed=pushed)
            self.assertEqual((rc, fake.reran), (0, [1]), pushed)
        self.assertFalse(sr.built_on({self.K: {"head": "u1", "sha": "x"}}, "u1", None))
        self.assertFalse(sr.built_on({self.K: {"head": "u1", "sha": ""}}, "u1", ""))

    def test_a_child_without_a_gate_run_is_named_and_is_no_failure(self):
        fake = Fake([pr(5, "feat/up", "u1"), pr(6, "feat/up2", "u2")], {"u2": [run(9, "2026-01-01T00:00:00Z")]})
        rc, out, _ = children(fake)
        self.assertEqual((rc, fake.reran), (0, [9]))            # a PR in conflict has no test merge and no run: nothing stale to be green
        self.assertIn("#5: no Merge gate run on u1", out)
        rc, _, _ = recheck(Fake([pr(5, "sync/templates-x", "u1")], {}))
        self.assertEqual(rc, 1)                                 # a sync PR must have one: unchanged

    def test_an_unreadable_record_spares_no_rerun_and_a_refused_rerun_fails_the_job_with_the_next_pr_still_done(self):
        fake = Fake([pr(5, "feat/up", "u1"), pr(6, "feat/up2", "u2")], {"u1": [run(1, "2026-01-01T00:00:00Z")], "u2": [run(2, "2026-01-01T00:00:00Z")]})
        fake.states = {5: RuntimeError("gh api comments: HTTP 502")}
        rc, out, _ = children(fake)
        self.assertEqual((rc, fake.reran), (0, [1, 2]))            # the record only spares a re-run: unread, the run is re-run
        self.assertIn("#5: the gate's record could not be read (gh api comments: HTTP 502) — re-running without it", out)
        # the same for the run list the record's answer needs (asked only when the record matches)
        fake = Fake([pr(5, "feat/up", "u1")], {}, statuses=["completed"])
        fake.runs_seq = {"u1": [[run(1, "2026-01-01T00:00:00Z")], RuntimeError("gh api runs: HTTP 502")]}
        fake.states = {5: {self.K: {"head": "u1", "sha": "low2"}}}
        self.assertEqual((children(fake)[0], fake.reran), (0, [1]))
        # a read of the PR that fails while its run is only waited for drops nothing: the pass where the run has ended reads again
        fake = Fake([pr(5, "feat/up", "u1")], {"u1": [run(1, "2026-01-01T00:00:00Z", "in_progress")]}, statuses=["in_progress", "completed"])
        fake.live_seq = {"feat/up": [[pr(5, "feat/up", "u1")], RuntimeError("gh api pulls: HTTP 502"), [pr(5, "feat/up", "u1")]]}
        rc, out, _ = children(fake)
        self.assertEqual((rc, fake.reran), (0, [1]))
        self.assertIn("#5: the PR could not be read (gh api pulls: HTTP 502)", out)
        # ...and on that pass a failed read still re-runs nothing
        fake = Fake([pr(5, "feat/up", "u1")], {"u1": [run(1, "2026-01-01T00:00:00Z", "in_progress")]}, statuses=["completed"])
        fake.live_seq = {"feat/up": [[pr(5, "feat/up", "u1")], RuntimeError("gh api pulls: HTTP 502")]}
        self.assertEqual((children(fake)[0], fake.reran), (1, []))
        fake = Fake([pr(5, "feat/up", "u1"), pr(6, "feat/up2", "u2")], {"u1": [run(1, "2026-01-01T00:00:00Z")], "u2": [run(2, "2026-01-01T00:00:00Z")]},
                    statuses=["completed"] * 40, fail_rerun=[1])
        rc, out, _ = children(fake)
        self.assertEqual((rc, fake.reran), (1, [2]))                # refused and still `completed` after the wait
        self.assertIn("#5: GitHub keeps refusing to re-run Merge gate run 1 (Command '['gh', 'run', 'rerun', '1']'", out)

    def test_no_open_pr_on_the_pushed_branch_does_nothing(self):
        fake = Fake([], {})
        self.assertEqual((children(fake)[0], fake.reran, fake.asked_states, fake.asked_runs), (0, [], [], []))

    def test_a_run_that_waits_for_the_gates_group_is_waited_for_and_the_newest_run_is_still_rerun(self):
        # the newest run is completed (a green of the old base), an older run of the head was re-run and waits in the group
        old, new = "2026-01-01T00:00:00Z", "2026-01-02T00:00:00Z"
        for mode, ref, call in (("children", "feat/up", children), ("sync", "sync/templates-x", recheck)):
            for status in sorted(sr.HELD):
                fake = Fake([pr(5, ref, "u1")], {"u1": [run(1, old, status), run(2, new)]}, statuses=["completed"] * 40)
                fake.branch_seq = [[run(1, old, status), run(2, new)], [run(1, old, "in_progress"), run(2, new)]]
                rc, out, waited = call(fake)
                self.assertEqual((rc, fake.reran, waited, fake.asked_branches), (0, [2], 1, [ref, ref]), (mode, status))
                # it never leaves the state: a minute at most, then the PR is named and the job is red
                fake = Fake([pr(5, ref, "u1")], {"u1": [run(1, old, status), run(2, new)]}, statuses=["completed"] * 40)
                rc, out, waited = call(fake)
                self.assertEqual((rc, fake.reran, waited), (1, [], 12), (mode, status))
                self.assertIn(f"#5: Merge gate run 1 is still {status} — run 2 is not re-run behind it", out, (mode, status))
                rc, _, waited = call(Fake([pr(5, ref, "u1")], {"u1": [run(1, old, status), run(2, new)]}, statuses=["completed"] * 40), budget=20)
                self.assertEqual((rc, waited), (1, 4), (mode, status))             # and never past the shared deadline
            # a queued run holds the group already: a re-run behind it only waits, so nothing is waited for here
            fake = Fake([pr(5, ref, "u1")], {"u1": [run(1, old, "queued"), run(2, new)]})
            self.assertEqual(call(fake)[::2] + (fake.reran,), (0, 0, [2]), mode)
        # a run of another head of the branch waits in the same group (the PR was pushed and labelled meanwhile)
        fake = Fake([pr(5, "feat/up", "u1")], {"u1": [run(2, new)]}, statuses=["completed"] * 40)
        fake.branch_seq = [[run(2, new), run(9, new, "pending")]]
        self.assertEqual((children(fake)[0], fake.reran), (1, []))
        # ...and its head is the PR's new one: the PR is read before the wait, so nothing is waited for, said or failed
        for live in ([pr(5, "feat/up", "u2")], []):
            fake = Fake([pr(5, "feat/up", "u1")], {"u1": [run(2, new)]}, statuses=["completed"] * 40)
            fake.branch_seq, fake.live = [[run(2, new), run(9, new, "pending")]], {"feat/up": live}
            rc, out, waited = children(fake)
            self.assertEqual((rc, fake.reran, waited), (0, [], 0), live)
            self.assertNotIn("by hand", out, live)
        # the newest run itself was re-run by somebody meanwhile: it reads the live base when it starts
        fake = Fake([pr(5, "feat/up", "u1")], {"u1": [run(2, new)]}, statuses=["pending"])
        fake.branch_seq = [[run(2, new, "pending")]]
        rc, out, _ = children(fake)
        self.assertEqual((rc, fake.reran), (0, []))
        self.assertIn("#5: Merge gate run 2 is pending — it reads the live base when it starts", out)
        # an older run in progress holds nothing back
        fake = Fake([pr(5, "feat/up", "u1")], {"u1": [run(3, old, "in_progress"), run(2, new)]})
        self.assertEqual((children(fake)[0], fake.reran), (0, [2]))

    def test_the_pr_is_read_again_right_before_the_rerun(self):
        runs = {"u1": [run(1, "2026-01-01T00:00:00Z")]}
        for why, live, rc_want, line in (
                ("its head moved", [pr(5, "feat/up", "u2")], 0, "#5: closed, or its head moved from u1 — the gate run of a new head reads the live base itself"),
                ("closed", [], 0, "#5: closed, or its head moved from u1"),
                ("the branch now heads another PR", [pr(8, "feat/up", "u1")], 0, "#5: closed, or its head moved from u1"),
                ("two open PRs of one branch", [pr(5, "feat/up", "u1"), pr(8, "feat/up", "u1")], 1, "#5: 2 open PRs share the branch feat/up")):
            fake = Fake([pr(5, "feat/up", "u1")], runs)
            fake.live = {"feat/up": live}
            rc, out, _ = children(fake)
            self.assertEqual((rc, fake.reran), (rc_want, []), why)
            self.assertIn(line, out, why)
        # the head moves while a run in progress is waited for: the read is after the wait, not before the loop
        fake = Fake([pr(5, "feat/up", "u1")], {"u1": [run(1, "2026-01-01T00:00:00Z", "in_progress")]}, statuses=["completed"])
        fake.live_seq = {"feat/up": [[pr(5, "feat/up", "u1")], [pr(5, "feat/up", "u2")]]}
        rc, _, waited = children(fake)
        self.assertEqual((rc, fake.reran, waited), (0, [], 1))
        # ...and while a run that waits for the group is waited for; the record is asked again after that wait too
        at, rec = "2026-01-01T00:00:00Z", {self.K: {"head": "u1", "sha": "low2"}}
        for why, seq, states in (("the head moves", [[pr(5, "feat/up", "u1")], [pr(5, "feat/up", "u2")]], {}),
                                 ("the record appears", None, {5: [{}, rec]})):
            fake = Fake([pr(5, "feat/up", "u1")], {"u1": [run(1, at)]}, statuses=["completed"])
            fake.branch_seq, fake.states = [[run(9, at, "pending")], []], states
            if seq: fake.live_seq = {"feat/up": seq}
            rc, _, waited = children(fake)
            self.assertEqual((rc, fake.reran, waited), (0, [], 1), why)
        # a closed PR is not waited for, whatever its run does, and two PRs of one branch are named before the run's state is read
        for status in ("in_progress", "queued", "pending"):
            fake = Fake([pr(5, "feat/up", "u1")], {"u1": [run(1, at, status)]})
            fake.live = {"feat/up": []}
            self.assertEqual(children(fake)[::2] + (fake.reran,), (0, 0, []), status)
            fake.live = {"feat/up": [pr(5, "feat/up", "u1"), pr(8, "feat/up", "u1")]}
            rc, out, _ = children(fake)
            self.assertEqual(rc, 1, status)
            self.assertIn("#5: 2 open PRs share the branch feat/up", out, status)
        # a PR whose fork was deleted (`head.repo: null`) is read under the repo's owner, found closed, and the next PR is done
        gone = pr(5, "feat/up", "u1"); gone["head"]["repo"] = None
        fake = Fake([gone, pr(6, "feat/up2", "u2")], {"u1": [run(1, at)], "u2": [run(2, at)]})
        fake.live = {"feat/up": []}
        self.assertEqual((children(fake)[0], fake.reran, fake.asked_owner), (0, [2], None))
        # a read that fails is no permission: nothing is re-run, the job is red, the next PR is still done
        fake = Fake([pr(5, "feat/up", "u1"), pr(6, "feat/up2", "u2")], {"u1": [run(1, "2026-01-01T00:00:00Z")], "u2": [run(2, "2026-01-01T00:00:00Z")]})
        fake.live = {"feat/up": RuntimeError("gh api pulls: HTTP 502")}
        self.assertEqual((children(fake)[0], fake.reran), (1, [2]))
        # the same read in the two other modes
        fake = Fake([pr(5, "sync/templates-x", "s1")], {"s1": [run(1, "2026-01-01T00:00:00Z")]})
        fake.live = {"sync/templates-x": [pr(5, "sync/templates-x", "s2")]}
        self.assertEqual((recheck(fake)[0], fake.reran), (0, []))
        fake = Fake([], {"u1": [run(1, "2026-01-01T00:00:00Z")]})
        fake.one = {**pr(5, "feat/up", "u1"), "state": "open"}
        fake.live = {"feat/up": [pr(5, "feat/up", "u2")]}
        self.assertEqual((self.one(fake)[0], fake.reran, fake.asked_owner), (0, [], None))
        # a PR from a fork is looked for under the fork's owner
        fork = pr(5, "feat/up", "u1"); fork["head"]["repo"] = {"owner": {"login": "someone"}, "full_name": "someone/r"}
        fake = Fake([fork], {"u1": [run(1, "2026-01-01T00:00:00Z")]})
        self.assertEqual((children(fake)[0], fake.reran, fake.asked_owner), (0, [1], "someone"))
        # a run that waits on a branch of the same name in another repository is in another PR's group
        for where, rc_want, reran in (("o/r", 0, [1]), ("someone/r", 1, []), (None, 1, [])):
            fake = Fake([fork], {"u1": [run(1, "2026-01-01T00:00:00Z")]}, statuses=["completed"] * 40)
            fake.branch_seq = [[{**run(9, "2026-01-01T00:00:00Z", "pending"), "head_repository": where and {"full_name": where}}]]
            self.assertEqual((children(fake)[0], fake.reran), (rc_want, reran), where)
        own = pr(5, "feat/up", "u1"); own["head"]["repo"] = {"owner": {"login": "o"}, "full_name": "o/r"}
        fake = Fake([own], {"u1": [run(1, "2026-01-01T00:00:00Z")]}, statuses=["completed"] * 40)
        fake.branch_seq = [[{**run(9, "2026-01-01T00:00:00Z", "pending"), "head_repository": {"full_name": "someone/r"}}]]
        self.assertEqual((children(fake)[0], fake.reran), (0, [1]))

    def test_a_run_in_progress_is_waited_for_under_one_deadline_in_the_new_modes(self):
        at = "2026-01-01T00:00:00Z"
        fake = Fake([pr(5, "feat/up", "u1"), pr(6, "feat/up2", "u2")], {"u1": [run(1, at, "in_progress")], "u2": [run(2, at, "in_progress")]},
                    statuses=["in_progress"] * 3)
        rc, out, waited = children(fake, budget=30)
        self.assertEqual((rc, fake.reran, waited), (1, [], 3))                    # one budget for the loop, not one per PR
        self.assertIn("#6: Merge gate run 2 is still in_progress — re-run it by hand once it ends", out)
        fake = Fake([pr(5, "feat/up", "u1")], {"u1": [run(1, at, "in_progress")]}, statuses=["in_progress", "completed"])
        self.assertEqual((children(fake)[0], fake.reran), (0, [1]))
        fake = Fake([], {"u1": [run(1, at, "in_progress")]}, statuses=["in_progress", "completed"])
        fake.one = {**pr(5, "feat/up", "u1"), "state": "open"}
        self.assertEqual((self.one(fake)[0], fake.reran), (0, [1]))
        # the limits prod runs with (main() passes none): a run in progress is waited for, and not for ever
        fake, clock = Fake([pr(5, "feat/up", "u1")], {"u1": [run(1, at, "in_progress")]}, statuses=["in_progress", "completed"]), Clock()
        with redirect_stdout(io.StringIO()):
            rc = sr.recheck_children(fake, "feat/low", "low2", wait=clock.wait, clock=clock)
        self.assertEqual((rc, fake.reran), (0, [1]))
        fake = Fake([], {"u1": [run(1, at, "in_progress")]})
        fake.one = {**pr(5, "feat/up", "u1"), "state": "open"}
        self.assertEqual((self.one(fake)[0], fake.reran), (1, []))
        # the minute for a run that waits for the group starts anew after a wait for the newest run in between
        fake = Fake([pr(5, "feat/up", "u1")], {"u1": [run(1, at)]}, statuses=["in_progress"] + ["in_progress"] * 11 + ["completed"] * 3)
        fake.branch_seq = [[run(9, at, "pending")]] + [[run(9, at, "pending")], [run(9, at, "pending")], []]
        rc, _, _ = children(fake)
        self.assertEqual((rc, fake.reran), (0, [1]))

    def test_the_record_is_asked_again_after_the_wait_for_a_run_in_progress(self):
        # after `gh stack push` the child's own run is still going and has written no record yet
        at, rec = "2026-01-01T00:00:00Z", {self.K: {"head": "u1", "sha": "low2"}}
        fake = Fake([pr(5, "feat/up", "u1")], {"u1": [run(1, at, "in_progress")]}, statuses=["completed"])
        fake.states = {5: [{}, rec]}
        rc, out, waited = children(fake)
        self.assertEqual((rc, fake.reran, waited), (0, [], 1))
        self.assertIn("#5: its CI was started on low2 — nothing to re-run", out)
        # the record appears and the run ended red: that red may be of an earlier tip, so it is still re-run
        fake = Fake([pr(5, "feat/up", "u1")], {}, statuses=["completed"])
        fake.runs_seq = {"u1": [[run(1, at, "in_progress")], [run(1, at, conclusion="failure")]]}
        fake.states = {5: [{}, rec]}
        fake.live = {"feat/up": [pr(5, "feat/up", "u1")]}
        fake.branch_seq = [[]]
        self.assertEqual((children(fake)[0], fake.reran), (0, [1]))

    def one(self, fake, num="5"):
        out, clock = io.StringIO(), Clock()
        with redirect_stdout(out):
            rc = sr.recheck_pr(fake, num, wait=clock.wait, clock=clock)
        return rc, out.getvalue()

    def test_a_retarget_reruns_the_gate_of_that_pr(self):
        fake = Fake([], {"u1": [run(1, "2026-01-01T00:00:00Z"), run(2, "2026-01-02T00:00:00Z")]})
        fake.one = {**pr(5, "feat/up", "u1"), "state": "open"}
        rc, out = self.one(fake)
        self.assertEqual((rc, fake.reran, fake.asked_states), (0, [2], []))   # no record is read: the base ref changed, the gate decides
        self.assertIn("#5: re-ran Merge gate run 2 on u1", out)
        fake = Fake([], {"u1": [run(1, "2026-01-01T00:00:00Z")]})
        fake.one = {**pr(5, "feat/up", "u1"), "state": "closed"}
        rc, out = self.one(fake)
        self.assertEqual((rc, fake.reran), (0, []))
        self.assertIn("#5: not open", out)
        fake = Fake([], {})
        fake.one = {**pr(5, "feat/up", "u1"), "state": "open"}
        self.assertEqual(self.one(fake)[0], 0)                                # in conflict after the retarget: no run, no failure

    def test_main_picks_the_mode(self):
        seen = []
        modes = {"recheck": lambda gh, base: seen.append(("sync", base)) or 0,
                 "recheck_children": lambda gh, base, pushed: seen.append(("children", base, pushed)) or 0,
                 "recheck_pr": lambda gh, num: seen.append(("pr", num)) or 0}
        with mock.patch.multiple(sr, **modes):
            for env, want in (({"BASE": "dev"}, ("sync", "dev")), ({"MODE": "", "BASE": "dev"}, ("sync", "dev")), ({"MODE": "sync", "BASE": "dev"}, ("sync", "dev")),
                              ({"MODE": "children", "BASE": "feat/low", "PUSHED": "abc"}, ("children", "feat/low", "abc")),
                              ({"MODE": "children", "BASE": "feat/low"}, ("children", "feat/low", "")),
                              ({"MODE": "pr", "PR": "7", "BASE": "x"}, ("pr", "7"))):
                with mock.patch.dict(os.environ, {"REPO": "o/r", **env}, clear=True):
                    self.assertEqual(sr.main(), 0, env)
                self.assertEqual(seen.pop(), want, env)
            with mock.patch.dict(os.environ, {"REPO": "o/r", "MODE": "all", "BASE": "dev"}, clear=True), redirect_stdout(io.StringIO()) as out:
                self.assertEqual(sr.main(), 1)
            self.assertEqual(seen, [])
            self.assertIn("unknown MODE 'all'", out.getvalue())


class ProdGitHub(unittest.TestCase):
    def test_the_api_calls_and_their_arguments(self):
        calls = []

        def fake_gh_json(*args, **kw):
            calls.append(args)
            if args[0] == "repos/o/r/pulls/7":
                return {"number": 7}
            if args[0] == "repos/o/r/issues/7/comments":
                return [[{"body": "hi", "user": {"login": "x"}},
                         {"id": 3, "body": '<!-- merge-gate-state {"ci-base": {"head": "h"}} -->', "user": {"login": "github-actions[bot]"}}]]
            if args[0].startswith("repos/o/r/pulls"):
                return [[{"n": 1}], [{"n": 2}]]
            if args[:2] == ("-X", "GET"):
                return {"workflow_runs": ["r"]}
            return {"status": "completed", "run_attempt": 3}

        gh = sr.GitHub("o/r")
        with mock.patch.object(sr, "gh_json", side_effect=fake_gh_json), mock.patch.object(sr.subprocess, "run") as srun:
            self.assertEqual(gh.open_pulls("dev"), [{"n": 1}, {"n": 2}])
            gh.open_pulls("fix/c#-a+b&state=all")                 # a branch name is a value of the query, whatever git allows in it
            self.assertEqual(calls.pop(), ("repos/o/r/pulls?state=open&base=fix%2Fc%23-a%2Bb%26state%3Dall&per_page=100", "--paginate"))
            self.assertEqual(gh.gate_runs("abc", "sync/templates-x"), ["r"])
            self.assertEqual(gh.branch_runs("feat/a+b"), ["r"])
            self.assertEqual(calls.pop(), ("-X", "GET", "repos/o/r/actions/workflows/merge-gate.yml/runs",
                                           "-f", "branch=feat/a+b", "-f", "event=pull_request", "-F", "per_page=100"))
            gh.branch_pulls("fix/c#-a+b")
            self.assertEqual(calls.pop(), ("repos/o/r/pulls?state=open&head=o:fix%2Fc%23-a%2Bb&per_page=10",))
            gh.branch_pulls("x", "someone")
            self.assertEqual(calls.pop(), ("repos/o/r/pulls?state=open&head=someone:x&per_page=10",))
            self.assertEqual(gh.run_state(7), ("completed", 3))
            gh.rerun(7)
            self.assertEqual(gh.pull("7"), {"number": 7})
            import merge_gate
            with mock.patch.object(merge_gate, "gh_json", side_effect=fake_gh_json):
                self.assertEqual(gh.gate_state(7), {"ci-base": {"head": "h"}})     # the gate's own reader, its own comment only
        self.assertEqual(calls[3:], [("repos/o/r/pulls/7",), ("repos/o/r/issues/7/comments", "--paginate")])
        self.assertEqual(calls[:3], [
            ("repos/o/r/pulls?state=open&base=dev&per_page=100", "--paginate"),
            ("-X", "GET", "repos/o/r/actions/workflows/merge-gate.yml/runs",
             "-f", "head_sha=abc", "-f", "branch=sync/templates-x", "-f", "event=pull_request"),
            ("repos/o/r/actions/runs/7",),
        ])
        srun.assert_called_once_with(["gh", "run", "rerun", "7", "--repo", "o/r"], check=True)


def workflow(name):
    for candidate in (os.path.join(HERE, name), os.path.join(HERE, "..", "workflows", name)):
        if os.path.exists(candidate):
            with open(candidate, encoding="utf-8") as f:
                return f.read()
    raise AssertionError(f"{name} not found next to the script or in ../workflows")


class WorkflowContract(unittest.TestCase):
    def test_push_trigger_job_level_guard_and_concurrency_and_the_rights_it_uses(self):
        yml = workflow("sync-recheck.yml")
        self.assertRegex(yml, r"(?m)^on:\n  push:\n  pull_request:\n    types: \[edited\]\n\njobs:\n")
        self.assertNotRegex(yml, r"(?m)^concurrency:")
        job = yml.split("\n  recheck:\n", 1)[1]
        self.assertTrue(job.startswith("    if: github.event_name == 'push' && github.ref == format('refs/heads/{0}', github.event.repository.default_branch)\n"))
        self.assertRegex(job, r"\n    concurrency:\n      group: sync-recheck\n      cancel-in-progress: false\n")
        self.assertRegex(job, r"(?m)^      actions: write\b")
        self.assertIn("python3 .github/scripts/sync_recheck.py", job)

    def test_the_stale_base_job_runs_on_a_push_to_a_branch_and_on_a_retarget_only(self):
        yml = workflow("sync-recheck.yml")
        job = yml.split("\n  stale-base:\n", 1)[1].split("\n  recheck:\n", 1)[0]
        cond = " ".join(job.split("    concurrency:", 1)[0].split())
        self.assertEqual(cond, "if: >- (github.event_name == 'push' && startsWith(github.ref, 'refs/heads/') && !github.event.deleted && !github.event.created "
                               "&& github.ref != format('refs/heads/{0}', github.event.repository.default_branch)) "
                               "|| (github.event_name == 'pull_request' && github.event.changes.base.ref.from != '')")
        # one at a time per branch or PR, and never cancelled: a re-run that did not happen leaves a green stale verdict
        self.assertRegex(job, r"\n    concurrency:\n      group: sync-recheck-\$\{\{ github\.event\.pull_request\.number \|\| github\.ref \}\}\n      cancel-in-progress: false\n")
        for line in ("      GH_TOKEN: ${{ github.token }}", "      REPO: ${{ github.repository }}", "      actions: write", "      pull-requests: read", "      issues: read", "      contents: read",
                     "      MODE: ${{ github.event_name == 'push' && 'children' || 'pr' }}", "      BASE: ${{ github.ref_name }}",
                     "      PUSHED: ${{ github.sha }}", "      PR: ${{ github.event.pull_request.number }}",
                     "        run: python3 .github/scripts/sync_recheck.py"):
            self.assertRegex(job + "\n", "\n" + re.escape(line) + r"( +#[^\n]*)?\n", line)
        # the script of the default branch, as the job of the sync PRs always ran: a pushed branch does not bring its own
        self.assertIn("      - uses: actions/checkout@v7\n        with:\n          ref: ${{ github.event.repository.default_branch }}\n"
                      "          sparse-checkout: .github/scripts\n      - name: Ensure gh CLI in PATH\n", job)
        self.assertNotIn("TEMPLATES", job)                      # the token that reads the templates stays in the gate's job
        # the job of the sync PRs is not started by the new trigger: on `pull_request` github.ref is the PR's merge ref
        rest = yml.split("\n  recheck:\n", 1)[1]
        self.assertNotIn("MODE:", rest)
        # and it says so itself: the ref of an `edited` event of a merged PR is the branch it was merged into
        self.assertIn("\n    if: github.event_name == 'push' && github.ref == format('refs/heads/{0}', github.event.repository.default_branch)\n", "\n" + rest)

    def test_the_gate_workflow_it_reruns_exists(self):
        self.assertEqual(sr.GATE_WORKFLOW, "merge-gate.yml")
        self.assertIn("name: Merge gate", workflow(sr.GATE_WORKFLOW))


if __name__ == "__main__":
    unittest.main()
