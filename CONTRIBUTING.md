# Helping with Flint

Thank you for taking a look. Flint is a personal project, so answers can take a while.

## The most useful thing: try it on a PC

Flint has been tried on very few real PCs. Write a stick, start it, and
[say how it went](https://github.com/Subterfugus/flint/issues/new/choose), also when
everything worked. The model of the PC matters most.

## Reporting a problem

Say what you did, what you expected and what happened. A photo of the screen helps, above
all when the PC doesn't start. Issues are public: leave out names, passwords, recovery
keys and serial numbers, and read a hardware report before you attach it.

A security problem doesn't belong in a public issue: see [SECURITY.md](SECURITY.md).

## Changing the code

For anything bigger than a small fix, open an issue first, so that we agree on the idea
before you spend time on it.

- [SPEC.md](SPEC.md) says what Flint is, and [docs/decisions.md](docs/decisions.md) why.
- [docs/building.md](docs/building.md) explains building and testing. Run the quick tests
  before you open a pull request.
- What people read on the screen is in plain words, and nothing may need a terminal.
- Flint never writes to the PC's own drives or firmware settings.

By sending a change you agree that it is published under
[GPL-3.0-or-later](LICENSE), like the rest of Flint's code.
