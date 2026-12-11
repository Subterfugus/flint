# tools/repo: Flint's apt repository

Turns the packages built by `packages/build-debs.sh` (`out/debs/`) into a
signed apt repository (`out/repo/`) that can be uploaded to GitHub Pages, so
sticks get Flint's improvements through the Update button.

**Nothing here uploads anything or makes keys.** The design, the reasons and
the owner's step-by-step procedure are in
[`docs/design/flint-apt-repo.md`](../../docs/design/flint-apt-repo.md).

| Path | What |
|---|---|
| `build-repo.sh` | builds and signs `out/repo/`; `--dry-run` checks everything without a key and leaves the result in `out/repo-dry-run/` |
| `keys/` | the **public** signing key, once it exists (`keys/README.md`) |
| `keyring-package/` | the `flint-archive-keyring` package, ready but not active: key, address and "flint-* only" rule for sticks (`keyring-package/README.md`) |

Quick check, at any time (in WSL, from the Flint folder):

```sh
bash packages/build-debs.sh
tools/repo/build-repo.sh --dry-run
```

It lists, per package, whether it is new, updated, unchanged or refused, and
why. It needs `apt-utils` (for `apt-ftparchive`) besides the usual tools:
`sudo apt install apt-utils`.
