# Flint's public signing key

`flint-archive-keyring.pgp` (not here yet) will be the **public** half of the
key that signs Flint's apt repository: safe to publish, and committed so that

- `tools/repo/build-repo.sh` can check every signature it makes with exactly
  the key the sticks trust, and
- the `flint-archive-keyring` package (`tools/repo/keyring-package/`) can
  copy it onto sticks.

The **secret** half never comes into this repository, GitHub, or any cloud
folder (including OneDrive). How it is made, kept and backed up:
`docs/design/flint-apt-repo.md`, "The signing key".

During a key change this one file holds both keys (old and new), one after
the other: `gpg --export OLD NEW > flint-archive-keyring.pgp`.
