<a href="https://github.com/Subterfugus/flint/releases/latest"><img src="docs/images/banner.jpg" alt="Flint: your whole computer on an encrypted USB stick"></a>

<p align="center">
  <a href="https://github.com/Subterfugus/flint/releases/latest"><img src="https://img.shields.io/github/v/release/Subterfugus/flint?display_name=release&label=release&color=d9441a" alt="Newest release"></a>
  <a href="https://www.debian.org/releases/trixie/"><img src="https://img.shields.io/badge/based_on-Debian_13-d9441a" alt="Based on Debian 13"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licence-GPL--3.0--or--later-d9441a" alt="Licence: GPL-3.0-or-later"></a>
</p>

<p align="center">
  <a href="https://github.com/Subterfugus/flint/releases/latest"><b>Download</b></a> ·
  <a href="docs/how-to-start-flint.md"><b>Start a PC from it</b></a> ·
  <a href="https://github.com/Subterfugus/flint/issues"><b>Report a problem</b></a>
</p>

Plug the stick into a PC, start from it and type your password. You're at your own
desktop, with your files, apps and settings as you left them. When you're done, shut down
and take the stick with you. The PC starts Windows again as if nothing had happened.

> [!WARNING]
> **Flint is young.** The first release came out on 16 December 2026, and Flint has been
> tried on very few real PCs. Keep a copy of anything important somewhere else, and read
> the [release notes](https://github.com/Subterfugus/flint/releases/latest) before you
> rely on it.

## A look inside

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/images/welcome.png" alt="The desktop with the Welcome window, which offers Wi-Fi, a recovery key, a backup stick and help"><br><b>Welcome.</b> The first steps, in plain words.</td>
    <td width="50%" valign="top"><img src="docs/images/app-store.png" alt="The App Store with suggested apps"><br><b>App Store.</b> Apps and updates in one place.</td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/images/setup.png" alt="First setup asks for a dark or light look while it secures the stick"><br><b>Setup.</b> Six short steps, while Flint encrypts the stick.</td>
    <td valign="top"><img src="docs/images/back-up.png" alt="The Back up Flint window with a spare stick selected"><br><b>Back up Flint.</b> Makes a spare stick that starts by itself.</td>
  </tr>
</table>

## What you get

- **A normal desktop.** There's a taskbar, a Start menu and the shortcuts you know. You
  never need a terminal.
- **One password.** It unlocks the stick, signs you in and approves changes. Someone who
  finds the stick can't read your files.
- **The PC is left alone.** Its own drives are hidden and read-only, so Windows stays as
  it was.
- **Everything stays.** Unlike most systems that run from a USB stick, Flint keeps every
  app you install and every setting you change.
- **A way back.** You can undo the last update, or start from your spare stick if you lose
  the main one.
- **Quiet privacy.** Flint sends no reports about you, and Wi-Fi networks see a made-up
  address instead of the PC's real one.
- **Apps to start with.** LibreOffice, a photo viewer, a PDF reader and media players are
  included. Brave, Signal, Element and Proton's apps are downloaded from their makers the
  first time you're online.
- **Your language.** There are about 95 to choose from. The setup screens are in English.

## Get Flint

You need a **USB stick of 32 GB or more** and a PC to make it on, with about 10 GB of
free space. A USB 3 stick of 64 to 128 GB from a known brand works best.
**Everything on the stick is erased.**

1. **Download** every file of the [newest release](https://github.com/Subterfugus/flint/releases/latest)
   into one empty folder (not the two "Source code" files).
2. **Check it.** Double-click `Check.Flint.image.cmd`. If Windows says it "protected your
   PC", click **More info**, then **Run anyway**. It joins the parts into one file and ends
   with a green line. On a Mac or Linux PC, run `bash check-flint-image.sh` in that folder.
3. **Write it** with [Raspberry Pi Imager](https://www.raspberrypi.com/software/): choose
   **Use custom**, the `.img.zst` file and your stick, and say **No** to customisation. If
   Windows then wants to format the disk, click **Cancel**.
4. **Start from it.** On most PCs you tap F12, Esc or F9 right after switching on.
   [How to start Flint on a PC](docs/how-to-start-flint.md) has the key for each maker, and
   help if the stick doesn't start.

Someone who already has Flint can make a new, blank Flint stick for you without a PC of
their own: **Start > Make a Flint stick** downloads, checks and writes the newest release.

> [!IMPORTANT]
> If the PC uses BitLocker, have its recovery key ready before you start. For a personal
> Microsoft account it's at [aka.ms/myrecoverykey](https://aka.ms/myrecoverykey).

### Will it run on my PC?

Probably, if it's a 64-bit PC from about the last ten years. Secure Boot can stay on.

Flint can't start on Macs with Apple's own chips, Intel Macs from 2018 to 2020, Windows
laptops with ARM chips, or Chromebooks with their original software. Fingerprint readers
don't work. [Tell us how it went](https://github.com/Subterfugus/flint/issues/new/choose) on
yours, whether it worked or not.

## Is my download genuine?

The checker shows the release date and a fingerprint at the end. Check that this is the
newest release, and compare the fingerprint with this one:

<!-- release-fingerprint -->
```
52D1 FF21 5271 58AE E763 191D 5607 A4BF
BF20 D524 7F75 3AF7 12F2 2FDE 1ED0 DFAE
```
<!-- /release-fingerprint -->

<!-- release-key-advice -->
If you still have the checker from an earlier release, use that one rather than the
new one: whoever changed a download could also have changed the checker next to it.
<!-- /release-key-advice -->

<!-- release-key-change -->
## Flint's release key was lost (December 2026)

In December 2026 the key that signs Flint's releases was lost together with the
owner's old build machine. It was lost, not stolen: nobody else has a copy. The release
of 16 December 2026 was signed with it and is still genuine; its checker and the
fingerprint above are right for it.

The next release will be signed with a new key. Once that key exists, this page will
show its fingerprint and say what changes for you.
<!-- /release-key-change -->

## Flint's update key changed (December 2026)

On 20 December 2026 the key that signs Flint's own updates was lost, and a new one
replaced it. Nothing was stolen, and nothing on your stick is at risk. But a stick made
before then knows only the old key, so it can no longer check Flint's own updates and
stops getting them. Debian's and the apps' updates carry on as normal.

**Who needs to do this:** anyone with a Flint stick made from the release of
16 December 2026 (or from an earlier test version). Sticks made from a later release
already know the new key. Do it once on each such stick.

**What to do:** start Flint from the stick and connect to the internet. Open **Konsole**
(open the Start menu and type `Konsole`). Copy the line below **from this page on
github.com** and paste it into Konsole with **Ctrl+Shift+V**. Press **Enter**, and type your
password when asked (nothing shows while you type).

```
k=$(mktemp) && echo 'mDMEaygl5RYJKwYBBAHaRw8BAQdA9NfAHI7RuK03E0EJLsQUIpmvhV6DU+ujxx0WmTMqcsi0GUZsaW50IGFyY2hpdmUgc2lnbmluZyBrZXmIkwQTFgoAOxYhBNVXBVnPO2GsxeBvEVZiw9NreYACBQJrKCXlAhsDBQsJCAcCAiICBhUKCQgLAgQWAgMBAh4HAheAAAoJEFZiw9NreYACJ70A/2bTqQyMtm2uo0Uk9OUwKFAfr821uB5ncW7ooK0T/kQpAQDKZaGMkzVJQ8U4a25y9Ztbti+xWV/PujPgFZtCYL0QDg==' | base64 -d > "$k" && echo 'a863d38e5edb418451771d2fa73c8c22bff09af25c3a73709a1f167e76daecdb  '"$k" | sha256sum -c --quiet && sudo install -m 0644 "$k" /usr/share/keyrings/flint-archive-keyring.pgp && rm -f "$k" && sudo rm -f /etc/apt/apt.conf.d/60flint-own-source-away && echo 'Done: this stick now trusts the new Flint update key. Checking for updates:' && sudo apt-get update
```

You should see `Done: this stick now trusts the new Flint update key.`, followed by the
usual list of update sources being checked. Flint's updates then arrive as before.

**What it does:** the line holds the new key's public half, which isn't secret. It
checks that the key arrived whole (if a character went missing while copying, it stops
and changes nothing), and puts it where Flint keeps its update key
(`/usr/share/keyrings/flint-archive-keyring.pgp`). Then it looks for updates. It changes
nothing else, and the next Flint update writes the same key there again. The new key's
fingerprint is `D557 0559 CF3B 61AC C5E0  6F11 5662 C3D3 6B79 8002`.

## What Flint can't do

- **Protect you on a PC you don't trust.** An infected or tampered PC can record your
  password as you type it.
- **Make you anonymous.** Use [Tails](https://tails.net) for that.
- **Bring back a forgotten password.** Without it your files are gone, unless you made
  the optional recovery key.
- **Save unsaved work when the stick is pulled out.** You can lose the last 30 seconds or
  more. Shut down first.

The [design document](SPEC.md#what-flint-promises-and-its-honest-limits) has the full list.

## How it works

Flint is a real Debian installation on the stick, not a live system.

| Part | What Flint uses |
|---|---|
| System | Debian 13 "trixie", with a newer kernel, graphics drivers and firmware from backports |
| Encryption | LUKS2 with Argon2id, for everything except the start-up files |
| Files | btrfs, with snapshots for undoing an update |
| Desktop | KDE Plasma 6 |
| Apps | Debian packages and Flathub |
| Start-up | Debian's signed start-up files, for UEFI (with or without Secure Boot) and older BIOS PCs |
| Updates | Debian's, the app makers' and [Flint's own signed ones](https://github.com/Subterfugus/flint-apt), installed at the next restart |

To read more:

- [SPEC.md](SPEC.md): what Flint is, and how each part works
- [Decisions](docs/decisions.md): every question that came up, and the answer
- [Build Flint yourself](docs/building.md)
- [All documents](docs/README.md)

## Help and contributing

Found a problem? [Open an issue](https://github.com/Subterfugus/flint/issues/new/choose). For a
security problem, please use the [private form](SECURITY.md) instead.
[CONTRIBUTING.md](CONTRIBUTING.md) says how to help. Flint is a personal project given away
as it is, so answers can take a while.

## Licence

Flint's own code is [GPL-3.0-or-later](LICENSE). The programs in an image keep their own
licences; each release lists them all. Flint isn't affiliated with Debian, KDE or the
makers of the apps it installs.

Created in [T3 Code](https://t3.codes).
