# Flint's own packages

Everything Flint adds on top of Debian is shipped as small Debian packages
named `flint-*`. The image build installs them with apt like any other package.
Once they're published in a Flint apt repository, a newer version reaches
sticks already in use through the normal **Update** button, with no need to
rebuild or rewrite the stick.

| Package | What it is | Depends on |
|---|---|---|
| `flint-theme` | How Flint looks: Flint Dark/Light colour schemes and global themes, wallpapers, boot splash (Plymouth, incl. the disk password prompt), sign-in screen (SDDM), boot menu (GRUB), terminal colours, the Flint mark, default fonts, and Flint Dark as the default look | Plasma, Breeze, Plymouth, SDDM, Noto fonts |
| `flint-desktop` | How Flint behaves: the Windows 11 style taskbar and Start menu with the pinned apps (list: `root/usr/share/flint/pinned-apps`), Windows keyboard shortcuts, window buttons, Alt+Tab style, friendlier app names (App Store, Files, Settings, Task Manager) | `flint-theme`, Plasma |

They are split because they change at different rates. `flint-desktop` is tiny
and will change often (a different pinned app, a new shortcut). `flint-theme`
carries the wallpapers (a few MB), and when its boot splash changes it has to
rebuild the initramfs. Later milestones add `flint-welcome` (setup wizard),
`flint-backup` and `flint-unplugd` in the same way.

## Layout of a package

```
packages/flint-NAME/
  control      name, base version, dependencies, description (Debian format;
               lines starting with # are comments and get stripped)
  root/        the files, exactly where they go on the system
               (root/usr/bin/foo is installed as /usr/bin/foo)
  postinst     optional scripts dpkg runs after install/upgrade (postrm after
  postrm       removal, also preinst/prerm). Plain sh.
  triggers     optional: paths that make dpkg re-run postinst ("triggered")
               when another package changes them
  prepare.sh   optional: runs on the staging copy before packing, for files
               that are generated or copied from elsewhere in the repo
  sources      optional: those other repo paths, one per line, so that
               changing them also gives the package a new version
```

Files under `usr/bin`, `usr/sbin`, `usr/lib/flint` and
`etc/xdg/plasma-workspace/env` are made executable; everything else is
readable by all. Files in `/etc` are *not* marked as user-editable config
files: the package owns them and replaces them on every update. That's on
purpose, because they are defaults (KDE reads `/etc/xdg` only for settings a
user hasn't changed, and users' own changes live in their home folder).

## Building

`build.sh` does this automatically during the image build (step 2). By hand:

```sh
bash packages/build-debs.sh            # -> out/debs/flint-*_VERSION_all.deb
```

It needs only `dpkg-deb` and `git`, which every Debian/Ubuntu system has.

### Version numbers

`BASE+gitN.gHASH`, for example `1.0+git7.g3f2a1bc`:

- `BASE` is the `Version:` in `control`. Raise it by hand only for big changes.
- `N` counts the git commits that changed that package's directory, so every
  commit that touches a package gives it a higher version and apt treats it
  as an update. Commits that don't touch it leave its version alone, so it
  isn't downloaded again for nothing.
- Uncommitted changes add `.dirtyTIMESTAMP`, which sorts above the last commit
  and below the next one. Never publish a dirty build.

## Adding a package

1. `mkdir -p packages/flint-NAME/root` and put the files in `root/`.
2. Write `control` (copy one of the existing ones). List every package it
   needs in `Depends:`, and add those to `config/packages/45-flint.list` too:
   the image build installs Flint's packages without downloading anything.
3. That's it: `build-debs.sh` picks up every `packages/flint-*/` directory.

## Publishing (later)

Not done yet. When it is, it slots in without changing the packages:

1. A `flint-archive-keyring` package (built here like the others) installs
   Flint's public signing key and `/etc/apt/sources.list.d/flint.sources`
   pointing at the Flint repository.
2. A small publish script takes `out/debs/*.deb` from a clean build of `main`,
   adds them to a signed apt repository (e.g. with `reprepro`) and uploads it
   to static web hosting.
3. Sticks then see new `flint-*` versions in Discover like any Debian update.
