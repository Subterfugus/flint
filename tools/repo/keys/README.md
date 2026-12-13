# Flint's public signing key

`flint-archive-keyring.pgp` is the **public** half of the key that signs
Flint's own updates: the online source (`https://subterfugus.github.io/flint-apt/`)
and, from now on, update files (`flint-update-*.run.sig`). It is safe to
publish. Made on 2026-12-13: ed25519, no expiry, fingerprint

    4F23 6062 7DA8 8D0D 2B55  D8EF C2FB 6C56 F1D9 9F81

It is used in three places, all from this one file:

- `packages/flint-archive-keyring` puts it on sticks
  (`/usr/share/keyrings/flint-archive-keyring.pgp`), trusted for Flint's
  source only (`Signed-By:` in `flint.sources`);
- `tools/repo/build-repo.sh` and `tools/release/make-update.sh --sign` check
  every signature they make with it, exactly as a stick will;
- `tools/repo/check-repo.sh` checks the published source with it and nothing
  else.

Check the file against the fingerprint above (in WSL):

    gpg --show-keys --with-fingerprint tools/repo/keys/flint-archive-keyring.pgp

The **secret** half never comes into this repository, GitHub, or any cloud
folder (including OneDrive). It is in GnuPG in WSL on the owner's PC, with a
passphrase only the owner has. How it was made, kept and backed up:
`docs/design/flint-apt-repo.md`, section 1.

## Changing the key

Only by overlap (design, section 5), never by replacing this file alone:

1. Make the new key as in section 1 of the design.
2. Put both public keys in this file, old first:
   `gpg --export OLD NEW > tools/repo/keys/flint-archive-keyring.pgp`.
   Commit: that gives `flint-archive-keyring` a new version.
3. Publish with both keys signing: `build-repo.sh --key OLD --key NEW`.
   Every stick can check at least one signature, and every stick that updates
   learns the new key.
4. Keep both for as long as old sticks may be around (at least 18 months).
   Only then export the new key alone into this file, and sign with it alone.
