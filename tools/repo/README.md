# tools/repo: Flint's online update source

Turns the packages built by `packages/build-debs.sh` (`out/debs/`) into a
signed apt repository, the one sticks read at
`https://subterfugus.github.io/flint-apt/` (hosting repository
`Subterfugus/flint-apt`, GitHub Pages). Sticks learn it from the
`flint-archive-keyring` package and then get Flint's fixes with their other
updates.

**Nothing here uploads anything or makes keys.** Since 2026-12-20 the
publishing is done by the workflow `.github/workflows/publish.yml` in
`flint-apt`, which runs these tools on a GitHub machine (the owner presses
"Run workflow" there). The design, the reasons and the procedure are in
[`docs/design/flint-apt-repo.md`](../../docs/design/flint-apt-repo.md),
section 7.

| Path | What |
|---|---|
| `build-repo.sh` | builds and signs the repository into the hosting clone; `--dry-run` checks everything without a key; `--passphrase-file` signs without a window; read its header for the rest |
| `check-repo.sh` | looks at the repository (live, or a folder before pushing) as a stick does, with nothing but the public key |
| `test-build-repo.sh` | tries both on made-up packages with a throw-away key (no root, no internet, under a minute) |
| `test-build-debs.sh` | checks that `packages/build-debs.sh` gives the same package whichever later commit it is rebuilt from |
| `trust-new-key.sh` | prints the one-time command that makes a stick set up before 2026-12-20 trust the new key (it is in `README.md`) |
| `test-trust-new-key.sh` | tries that command on a made-up stick in a throw-away Debian 13 container (needs docker), and checks the READMEs carry it |
| `keys/` | the **public** signing key (`keys/README.md`: fingerprint, key change) |

**What Flint may supply** is one list: the first `Package:` line of
`packages/flint-archive-keyring/root/etc/apt/preferences.d/flint-archive.pref`
(`flint-*`, and the packages of Debian's that Flint builds itself: today the
four plymouth packages of `tools/build-plymouth.sh`). The sticks' pin,
`build-repo.sh` and the update file (`tools/release/make-update.sh`) all read
that line; anything else is refused everywhere.

Quick check, at any time (on Debian or Ubuntu, from the Flint folder):

```sh
bash packages/build-debs.sh
tools/repo/build-repo.sh --dry-run
tools/repo/test-build-repo.sh
tools/repo/test-build-debs.sh
```

It needs `apt-utils` (for `apt-ftparchive`) and `gnupg` besides the usual
tools: `sudo apt install apt-utils gnupg`.
