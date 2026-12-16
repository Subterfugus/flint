# Security

## Reporting a problem

Please don't open a public issue for a security problem. Use
[**Report a vulnerability**](https://github.com/Subterfugus/flint/security/advisories/new)
instead: only the maintainer can read it. Say which release you use, what an attacker could
do, and how to reproduce it.

Flint is a personal project, so there's no promised answer time and no reward.

## Which versions get fixes

The newest release. Sticks that are online get fixes as ordinary updates.

## What counts

What Flint promises, and what it doesn't, is in
[SPEC.md](SPEC.md#what-flint-promises-and-its-honest-limits). Two things are known limits
rather than faults: someone who secretly changes the stick's unencrypted start-up files, or
controls the PC, can capture the password; and Flint doesn't make anyone anonymous.

A problem in Debian, KDE or an app is best reported to its makers. Flint passes their fixes
on as updates.
