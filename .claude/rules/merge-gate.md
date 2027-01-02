# Merge gate: labels, who sets them, how to merge

<!-- template: claude-plugins/templates/merge-gate.md -->

The ruleset of the default branch requires the `Merge gate` check
(`.github/workflows/merge-gate.yml`), which turns `gate/*` labels and `release/smoke` into a merge condition (`snapshots-review-needed` is only a marker). This file says who may set each label and how a PR is merged.

## The labels

| Label | Meaning | Who sets it | Who removes it |
|---|---|---|---|
| `gate/snapshots-approved` | the owner has looked at every changed screenshot baseline in the PR | **the owner only, by hand** | the gate once a commit of the PR itself changes a baseline after the approval; the owner |
| `gate/snapshots-review-needed` | changed baselines wait for the owner's look | **the gate only** | the gate: approval on, or no baselines left |
| `gate/matrix-passed` | the full Playwright matrix is green on the current head (`EXIT=0`, numbers in the PR body) | the agent or the owner, after the run on that head, with the head already pushed | the gate once the head differs from the one it was applied on |
| `gate/matrix-partial` | the tests the coverage map selects are green on the current head, every project; not for a release | `matrix_run.sh` | as `gate/matrix-passed` |
| `gate/matrix-not-needed` | the diff does not touch UI; the PR body or the gate's summary says so | the agent, the owner, or the gate per `.github/matrix-free-paths` | whoever adds UI; the gate: its own, and a hand-set one once later commits leave `matrix-free-paths` (not Dependabot's) |
| `gate/review-passed` | the last auto-review round ended with 0 ❗ | **claude-review.yml only** | claude-review.yml on a round with ❗; anyone who wants another round (removing it starts one after a green CI) |
| `gate/review-not-needed` | the owner exempted this PR from the review: no rounds, `gate/review-passed` is not awaited; holds until the merge | **the owner only, by hand** | the owner; removing it starts a round |
| `release/smoke` | release PR only: its smoke on stage passed | the release skill's script, never a hand | the gate once the tree differs; that script |
| `gate/review-skipped` | the owner paused the review (Actions variable `REVIEW_PAUSED` = `true`): no rounds, `gate/review-passed` is not awaited | the gate; `omnisgm-review-pause on` | `omnisgm-review-pause off` (starts a round); the gate when no pause holds (starts none) |

Required: exactly one matrix label always (a release: not `gate/matrix-partial`); `release/smoke` on a release PR; `gate/review-passed` unless the review is paused, the owner set `gate/review-not-needed`, or the author is
dependabot or the PR is a release (`release/*` → `master` only; `dev` → `master` needs `gate/review-passed`; the shape of a `release/*`
head is not checked); `gate/snapshots-approved` when
the PR changes any `*-snapshots/` file (not release PRs: approved in
feature PRs). Dependabot gets `gate/matrix-not-needed` from `dependabot.yml`. Head-bound labels are bound to the
head they were applied on (the gate's state comment): `gate/matrix-passed` or `gate/matrix-partial` applied on
another head is removed, `release/smoke` with another tree. `gate/snapshots-approved` goes when the PR's own baselines changed since the approved head
(a base merge's do not count, a conflict resolution in one does; after a rebase the blobs are compared) or cannot be told; otherwise it stays,
re-bound, as every head-bound label is on the same tree. With no head recorded (its `labeled` run was
superseded) the gate binds it, and `release/smoke`, to the last commit GitHub saw before the label (its first branch check suite vs the label);
none or a later force-push removes it; unreadable data waits. `gate/snapshots-review-needed` helps the owner find PRs awaiting a
screenshot look: on while the PR has changed baselines and no approval, never a failure, a WAIT or a block;
failing to add or remove it is a notice only. It must exist in the repo. `gate/review-passed` counts only when the review workflow applied
it — a hand-set one is reported, ignored.

**Template copies.** A `sync/templates-*` PR (label `plugin-copy`, opened by claude-plugins `sync-templates.yml`) needs no other label and gets no review round; never edit or push to it — change the template in claude-plugins and the next sync replaces the PR. The gate blocks it, with the reason, when a changed file is not a MODIFIED copy of a template (`.claude/rules/*.md` or a path of `WORKFLOW_COPIES` in `merge_gate.py`; the sync also ADDS a missing workflow copy, with the settings lines of the repo's `merge-gate.yml`) or differs from it outside the repo's settings lines (`runs-on`, `CI_CHECK`, the Node version); labels do not lift the block. A rule template a repo does not carry yet, a change of its settings lines and the wiring of a new test file into its CI go through an ordinary PR.

**PR checks report:** `pr-checks-report.yml`, not required, its own group `pr-checks-<PR>`, no label events,
so the verdict never waits for it. It runs `run_pr_checks.py` once per check group and writes the findings to the job summary, never a status. A repo without the script copies gets «PR checks: not rolled out in this repo». Before the push:
`CHECK pr --local --base <base> --repo <R> --pr <N>`.

## Rules for an agent (Claude Code and anything acting with the owner's token)

1. **Never set `gate/snapshots-approved`.** The token cannot tell the agent from the owner, so the
   rule is procedural: new or changed baselines are reviewed by a human eye, and the agent's job ends
   at "baselines regenerated, here is what changed" in the PR body. The gate's message says the
   same: it waits for a human. **Never set `gate/review-not-needed`** — the owner's.
2. **Never set `gate/review-passed`** — the review workflow owns it. **Never touch `REVIEW_PAUSED`** without the owner's word for this repo. To ask for another round, remove
   the label (a round starts after a green CI) or push: a push without the label starts a round after CI by itself.
   **When to remove it yourself:** the label was earned by the head
   the clean round read; a push that changes behaviour after it would merge unreviewed. Remove the label
   BEFORE that push and say why in the round comment when at least one holds:
   - product code changes behaviour beyond what a finding of the labelling round names — a new branch,
     condition, data shape, query, API call or effect the thread did not ask for, in any file, including
     files the clean round never saw;
   - a medium finding was fixed by a different approach than the one named in the thread, not by the
     reviewer's own line;
   - gate, review, CI, deploy or security logic changed (workflows, the gate script, access rules) in anything
     but a comment;
   - the diff since the labelled head is over ~50 lines of non-test, non-doc code beyond the recipes of the
     labelling round's findings (a guideline, not a gate).
   Keep the label and push without a round when the push is only: tests, comments, docs, the PR body,
   a rename with no logic change, a base merge, or fixes of the labelling round's findings exactly
   as their threads describe them.
   **A base merge never removes it:** neither a clean
   merge of the base nor one whose conflicts were resolved by hand; the base was reviewed in its own PRs.
   In doubt — remove: a wasted round costs minutes, an unreviewed change costs a release.
   **Not a reason to remove it:** a medium or a remark of the labelling round, fixed as its thread says in the files it names — one push, label kept (`review-response.md` step 6). Exceptions: the bullets above (the gate/review/CI/deploy/security bullet holds for recipe fixes too), a ❗, or new work the owner asked for in this PR.
2b. **Matrix after review, not before.** The full matrix (and targeted e2e re-runs) wait until the auto-review
   and its fix rounds are done: one matrix on the final head. Before review — unit tests and the local CI script;
   an early matrix is machine time lost to the first fix commit. A PR with changed `*-snapshots/` baselines waits for the owner's `gate/snapshots-approved` as well
   before the matrix: a rejected frame is re-shot and re-run, the same lost time. Re-shooting the
   baselines the PR itself touches is part of the change, not of the matrix: `authoring-e2e.md` rule 6.
   **Targeted run first:** `matrix_run.sh` runs the specs the PR adds or modifies alone, posts `## Targeted run`
   (body, comment); red stops it: no full run, no label.
   **The matrix runs on the current base:** right before it merge the live base
   into the PR. If another PR into the same base will land by itself (auto-merge on, a matrix label, not
   `DIRTY`), wait for it to land first, then merge the base and start the matrix: a matrix taken before that
   merge is stale once the other PR lands. A PR armed before its own matrix is not waited for, so two such PRs do not deadlock; `--skip-automerge-wait` is only for a PR stuck with a matrix label (red
   CI, a gate it will never pass), named in the PR body. A merge with conflicts stops the matrix until resolved by
   hand. The `omnisgm-matrix` skill does it as the first step (refuses while an
   auto-merge into the base is pending, merges and pushes the base, stops on a conflict, then rebuilds and waits a minute,
   `authoring-e2e.md` rule 8); `matrix_run.sh <PR#> --sync-only` is the base sync alone.
   Without `.claude/matrix.json`, by hand.
   Not for a release PR or a carried-over matrix (rule 3), nor for Dependabot (`gate/matrix-not-needed`).
3. `gate/matrix-passed` only after the full matrix on the exact head you label, with the numbers
   in the PR body, and only under "Failed and flaky tests" below; a targeted run is not the matrix. `gate/matrix-partial`: the same for
   the selected tests plus the targeted run, maps unchanged; only a full matrix carries over to a release. `gate/matrix-not-needed` only when
   no UI file is in the diff and the PR body (or the gate's summary) says so. Two release-only exceptions (Table), the labelled head having the matrix TREE, root `release-notes/` aside: (a) the matrix of the
   last feature PR counts for the `dev` head when that PR's head contained the `dev` it was squash-merged
   on or, for the top of a merged stack, has its squash's tree, and nothing matrix-relevant landed after it (after the FIXME carry-over below, the release
   body names that PR's `<matrix head>`); (b) a release cut with a `dev`
   head's tree (Table: `master` merged into it, tree kept; notes commits on top) carries that head's matrix. The PR body names the matrix head and why it carries over.
   Third carry-over, for flakes: the
   `// FIXME(#N)` lines of "Failed and flaky tests" are written after the run, so they land in a commit the
   matrix never saw. When `git diff <matrix head> <live head>` consists only of comment lines inside the repo's
   Playwright test directory (no spec logic, baseline or product file), the matrix of `<matrix head>` counts for the
   live head; the PR body names both SHAs. So do the maps that run wrote, as written. Anything else there means a new matrix. A fourth: a lower PR of a stack, its head an ancestor of the matrix head (`--stack`, "Stacked PRs"). The whole step —
   preconditions, run, numbers, label, carry-over — is the skill `omnisgm-matrix` of the omnisgm plugin
   (`matrix_run.sh <PR#> [--stack] [--carry <matrix head>]`, configured by the repo's `.claude/matrix.json`), not hand-run commands.
4. The gate is a status check, not a reviewer: a green gate is the condition, "How to merge" below says who
   merges (the agent itself; the owner's are `gate/snapshots-approved` on changed baselines and the word for a release).
   Its colours: **green** = every required label holds on this head; **red** = either something is still
   awaited (the job log says `waiting: …` — a review round, a label, a label event the API has not listed yet)
   or a contradiction to fix by hand (two matrix labels, a label applied by the wrong actor, a label without a
   recorded head, CI run on another base: push) or an error of the gate run itself. A label event re-runs the job (the review workflow's
   label re-runs it through `gh run rerun`), so a waiting PR goes green once the label lands; a lagging events
   list is the one case for "Re-run jobs" on the gate run by hand. A waiting PR is a red run and mails a
   failure on every push. CI is its own required check. The verdict is the status of
   the job `Merge gate` itself: an API check run lands in the oldest check suite of that SHA
   and is hidden from the merge box as soon as the gate re-runs on a label or the head is shared
   with another branch; a `workflow_dispatch` run is attached to no PR and never counts.
   The ruleset requires `Merge gate` (the job) next to the CI check.

## Failed and flaky tests

- **A failed test blocks the merge. No exceptions**, whether or not the test is in the diff. Fix it
  (or the run) and run the matrix again.
- **A flaky test (failed, then passed on retry) does not block the merge** once all three hold:
  1. **An issue.** The flake is filed as an issue, or an occurrence is added to the existing one. A
     test that passed on retry is a discovered race, not a re-taken exam.
  2. **A link in the code, in the same PR.** Above the test: `// FIXME(#N): flaky — <one-line
     symptom>`, so whoever edits the test sees that the race is known.
  3. **A note in the PR body.** The flaky count and the issue numbers go next to the matrix numbers.
- **The line comes out with the fix.** The PR that fixes the race removes its `FIXME`.
- **A flake that cannot be reproduced** gets its issue closed as not planned, with the evidence, and
  its `FIXME` line removed. A stale link misleads more than none.

## How to merge

- **Who merges.** The agent merges its own PR itself once it
  is ready: CI and `Merge gate` green on the final head, `gate/review-passed` set by the workflow (or the owner's `gate/review-not-needed`), an honest
  matrix label (the full or, not for a release, the partial matrix on this head, or `gate/matrix-not-needed` with the one-line reason in the
  body or the gate's summary), every review thread answered and resolved, no round in flight. That covers PRs that edit the gate,
  the review workflow or the rules, and the release PR once the release skill's checklist holds
  AND the owner has given an explicit word for that release. Any other PR needs the owner's hand only for
  `gate/snapshots-approved` on changed `*-snapshots/` baselines — a human confirms the frames in GitHub; then the agent merges it. In
  `claude-plugins` the same readiness criteria apply.
- **A merge command, when the owner does give one, covers one PR**: the PR it was said about — not a stack
  whose order the reviewer suggested, not "the next one" after "merge and take the next task" (that permits
  starting the task, not merging its PR), not an "if it goes green — merge" from an earlier exchange. A PR
  that is not ready is reported as not ready, never merged on a command alone (`--admin` is never used).
- **Squash, never `--admin`.** `gh pr merge N --squash --delete-branch --match-head-commit <sha>`, or `--auto --squash` to
  merge on green required checks (CI + `Merge gate`). `--auto` is armed only once
  every review thread is answered and resolved and no round is running (`review-response.md`, merge
  readiness): the checks do not know about threads. An admin merge is the owner's own, in an emergency.
- **Stacked PRs.** A slice that does not ship alone goes as a `gh stack` stack, never hand-chained branches. Open PRs as drafts; mark ready one at a time, bottom up, the next once the one below has `gate/review-passed`, `gate/review-skipped` or `gate/review-not-needed`. Each is gated as usual. One matrix runs on the top PR, `matrix_run.sh <top> --stack` copies it down. Merge the stack only whole: `gh stack merge <top> --yes --squash`, never `gh pr merge` a PR whose base is not the default branch. A retarget or rebase that only drops commits already in the base keeps `gate/review-passed` (`git range-diff`, named in the PR body).
- **`master` is the only branch merged without squash** (Table: the release PR `release/YYYY-MM-DD` →
  `master`, cut from the `dev` head, see CLAUDE.md "Release flow", is `--merge`: it keeps the history of `dev`); everything else — squash.
  A repo without a release branch (Rules, News) squashes every PR.
- **A PR that edits the gate itself** (`merge-gate.yml`, `merge_gate.py`, `claude-review.yml`) runs its own version of the check, so the gate's verdict on it is self-reported: it is merged under the ordinary readiness criteria (the agent itself), the author reading its own diff with that in mind.
- A green check on an old head is none: after a push wait for CI and the gate.
