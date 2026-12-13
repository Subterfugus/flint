# flint-archive-keyring (ready, not active)

This folder is laid out exactly like a package in `packages/`, but
`packages/build-debs.sh` doesn't see it here, so nothing in it reaches the
image yet. It holds what a stick needs to trust Flint's apt repository:

| File on the stick | What it does |
|---|---|
| `/usr/share/keyrings/flint-archive-keyring.pgp` | Flint's public signing key (copied from `tools/repo/keys/` by `prepare.sh`) |
| `/etc/apt/sources.list.d/flint.sources` | the repository's address, and "only Flint's key may sign it" |
| `/etc/apt/preferences.d/flint-archive.pref` | "only `flint-*` packages may come from it" |

## Switching it on

Only once the signing key exists and the repository is live (see
`docs/design/flint-apt-repo.md`, "Publishing an update: one-time setup").
Before that, every stick would show an error on each update check.

1. The public key is committed as `tools/repo/keys/flint-archive-keyring.pgp`.
2. In `root/etc/apt/sources.list.d/flint.sources`, replace `CHANGE-ME` with
   the GitHub account name (the build refuses to package it otherwise).
3. `git mv tools/repo/keyring-package packages/flint-archive-keyring`
   and commit. From then on every image contains it, and it's published
   with the other packages, so a future key change reaches sticks as an
   ordinary update. (It depends on nothing, so `config/packages/45-flint.list`
   needs no addition.)
