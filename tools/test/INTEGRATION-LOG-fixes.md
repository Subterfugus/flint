# Integration log: one build and one test pass for the review fixes

Brief: `C:\Users\Owner\flint\out\briefs\integration-fixes.md`. Test plan: the
"what the integration run must do" lists in
`out/wave-reports/flint-review-fixes-a-*.md` and `...-b-*.md`. Whoever takes
over: read this file, then continue at "Now / Next" at the end.

Conventions (as in `INTEGRATION-LOG.md`): Windows worktree
`C:\Users\Owner\.t3\worktrees\flint\m2-integration`; WSL clone `~/flint-final`
(fetch from `/mnt/c/Users/Owner/flint`, then `git merge --ff-only
origin/m2-integration`); dev build `nice -n 10` with
`sudo SKIP_COMPRESS=1 FLINT_DEV=1 ./build.sh`. Helper scripts in the agent's
scratchpad, run with `wsl.exe -d Debian --cd '~' -e bash -l FILE`.
Firm rules: one heavy job at a time (one build OR one smoke run OR one VM);
every run has a question, stop condition and budget written here first.
Budget: 5 hours (started 06:32, so ends 11:30) and 6 image builds.

Counts: builds 0, VM starts 0, smoke runs 0.

## Steps

### 1. Start (2026-12-12 06:32)
Head `405f6ed`, 19 fix commits after the last tested `8ac0c4d`. Nothing runs
in WSL. WSL 56 GB free, C: 102 GB free.

## Now / Next
Now: static sweep of the files changed since `8ac0c4d`.
Next: delete the old image and test results in `~/flint-final/out` (keep
`cache`), build one dev image from head.
