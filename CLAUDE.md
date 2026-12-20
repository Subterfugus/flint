# Flint

Before doing anything, read `info.md` (status, the owner's preferences, open
decisions, next steps), then `SPEC.md` (the design). At the end of each session,
update `info.md`: status table, checklists, session log.

## Rules for every session (cloud sessions included)

- **The repo is public, and so is `info.md`.** Commit nothing private: no
  names, email addresses, serial numbers, or details of the owner's devices
  or network.
- **Commit email.** GitHub refuses pushes that expose a private address.
  Before committing, set this repo's own git config:
  `git config user.email 221050939+Subterfugus@users.noreply.github.com`
  and `git config user.name Subterfugus`. Do the same in `flint-apt`.
- **Pushing needs no asking.** Push `main`, tags and `flint-apt` once the work
  is ready. Still the owner's call: publishing an image release, any
  announcement, and anything that costs money.
- **Keys and passwords.** Never commit a private key, a passphrase or a
  token, and never ask for one in chat. Only public keys belong in the repo
  (`tools/repo/keys/`, `config/release-signers`).
- **The owner now works in the cloud.** There is no WSL on the owner's PC any
  more (removed around 2026-12-19). See "WHERE THINGS STAND" in `info.md`
  for what that changed.
