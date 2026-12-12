# Integration log (stage 2: release tooling, release image, first setup, stage-2 checks)

Brief: `C:\Users\Owner\flint\out\briefs\integration-final-2.md` (read it, and the
"Where and how" + "The owner" sections of `integration-final-1.md`). Whoever
takes over: read this file top to bottom, then continue at "Next".

Conventions: Windows worktree `C:\Users\Owner\.t3\worktrees\flint\m2-integration`
(branch `m2-integration`, shared with stage 1, whose log is
`tools/test/INTEGRATION-LOG.md`); WSL clone `~/flint-final2` (fetch from
`/mnt/c/Users/Owner/flint` before every build, `git merge --ff-only
origin/m2-integration`). Screenshots: `C:\Users\Owner\flint\out\screenshots\integration-final-2\`.

## Steps

### 1. Start (2026-12-12 00:25)
Branch head at start: `751d4e3`. Stage 1 log says first dev build running.

## Next
A: run `tools/release/test-tools.sh` in WSL.
