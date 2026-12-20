# Flint's public signing key

`flint-archive-keyring.pgp` is the **public** half of the key that signs
Flint's own updates: the online source (`https://subterfugus.github.io/flint-apt/`)
and update files (`flint-update-*.run.sig`). It is safe to publish. Made on
2026-12-20 on a GitHub Actions runner, by the one-time workflow
`.github/workflows/make-signing-key.yml`: ed25519, sign-only, no expiry, user
ID "Flint archive signing key", fingerprint

    D557 0559 CF3B 61AC C5E0  6F11 5662 C3D3 6B79 8002

It is used in three places, all from this one file:

- `packages/flint-archive-keyring` puts it on sticks
  (`/usr/share/keyrings/flint-archive-keyring.pgp`), trusted for Flint's
  source only (`Signed-By:` in `flint.sources`);
- `tools/repo/build-repo.sh` and `tools/release/make-update.sh --sign` check
  every signature they make with it, exactly as a stick will;
- `tools/repo/check-repo.sh` checks the published source with it and nothing
  else.

Check the file against the fingerprint above (on any Linux with GnuPG):

    gpg --show-keys --with-fingerprint tools/repo/keys/flint-archive-keyring.pgp

## Where the secret half lives

Not in this repository. The **secret** half, protected by a long random
passphrase, is in two places only:

- **GitHub Actions secrets** of this repository: `FLINT_SIGNING_KEY` (the
  passphrase-protected secret key, armored) and `FLINT_SIGNING_PASSPHRASE`
  (its passphrase). Only a workflow of this repository can use them; nobody
  can read them back out of GitHub.
- **The owner's password manager**: the same secret key file, its revocation
  certificate, the passphrase and the fingerprint, in one entry.

`make-signing-key.yml` refuses to run again now that this file holds the new
key, so no push can make another key by mistake.

## The old key (lost)

Until 2026-12-20 this file held the key made on 2026-12-13, fingerprint
`4F23 6062 7DA8 8D0D 2B55  D8EF C2FB 6C56 F1D9 9F81`. Its secret half was
in GnuPG in WSL on the owner's PC and was deleted with that WSL, with no
backup (lost, not stolen). Nobody can sign with it any more, so it was
dropped from this file, and the "overlap" change below was impossible this
once. Sticks that trust only the old key can't learn the new one by
themselves. Each needs one manual step: the command in the main
`README.md` ("Flint's update key changed"), printed by
`tools/repo/trust-new-key.sh`, which carries the new public key, checks its
SHA-256 and puts it at `/usr/share/keyrings/flint-archive-keyring.pgp`; the
next `flint-archive-keyring` update then writes the same file. (A fresh
image, or an unsigned update file started with `--without-signature`, would
also do, but are far heavier.) Design, section 5, "Key lost, no backup".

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
