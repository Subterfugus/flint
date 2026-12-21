# Getting Flint onto a stick: writer, verification, hosting, sticks (milestone 7 design)

> **Status (2026-12-12): the release tools are built and their own test passes**
> (`tools/release/test-tools.sh`, UC-3: all 43 cases, the Windows checker included;
> task W4.2:
> `tools/export-image.sh`, `tools/sign-release.sh`, `tools/release/`,
> `Check Flint image.cmd`, `check-flint-image.sh`, the printed card and
> `docs/how-to-start-flint.md`). The release key and the first public release exist
> since 2026-12-16 (image `20261216-020946`). It answers
> SPEC.md "Flint USB Creator", the last "Open questions" item, and the audit items
> `4-unbuilt-design.md` L1 and M6, `security-sol.md` D7, and `1-encryption-boot.md`
> M3 and L1. Facts about outside tools were checked on the web on 2026-12-10 (see
> [Sources](#sources)). Anything marked **needs a test** was not confirmed.
>
> **Reconciled 2026-12-11.** Where this document and `docs/decisions.md`
> differ, `decisions.md` wins; the edits below are already applied in the text.
> This document **owns**: the writer (Raspberry Pi Imager), release signing
> and the Windows checker, the release manifest, hosting advice, stick
> buying advice and the "How to start Flint on a PC" guide. Changes made in
> reconciliation:
>
> 1. Decisions 2–5 involved publishing, keys or money and went to the owner
>    (decisions O3, O4, O5). The owner answered them on 2026-12-11; the text
>    below follows the answers.
> 2. **First-boot steps (§7)** are owned by `first-boot-handover.md`:
>    - the counterfeit check runs at the grow step and does not stop setup
>      (decisions B9);
>    - nothing wipes the rest of the stick (decisions B8, changed 2026-12-12),
>      so the fill file isn't needed;
>    - the state file is `/var/lib/flint/handover/state` (reconciled).
> 3. **Decision 7 (per-stick identity)** is narrowed for v1 to new GPT GUIDs
>    and lookup by PARTUUID (decisions B10), extended by HO-17 (W0.3): the
>    LUKS and `/boot` IDs also change, in phase A, as §7 step 2 describes
>    (`first-boot-handover.md` A3 step 3a; the ESP serial is not needed once
>    fstab uses PARTUUID).
>    Any rewrite of start-up code uses `install-bootloader --self --force`.
> 4. **Build switch:** `FLINT_DEV` (built by the build-safety work) replaces
>    `FLINT_CHANNEL`. Release images are `flint-<YYYYMMDD>-<HHMMSS>.img.zst` (as
>    built in `build.sh`); dev images
>    are `flint-DEV-…` (decisions N5).
> 5. **Image size:** root partition = system + 256 MiB, `/boot` 2 GiB, about
>    8.7 GB in total (decisions D6, B7), replacing "used + 1.5 GiB".
> 6. "Repair start-up files" is not in v1 (decisions N6).
> 7. Test IDs `Tn` are now `UC-n`.

---

## Decisions for the owner

Each one is a single choice. My recommendation comes first.

1. **Which program writes the stick?** Use **Raspberry Pi Imager**, unchanged. It's
   free, signed, runs on Windows and Mac, reads `.img.zst` directly, checks the stick
   after writing and hides the PC's own disks. Drop the plan to rebrand Fedora Media
   Writer for now. *(Recommended. Alternative: keep the rebrand as milestone 7.)*
2. **Should the image be public?** *(Answered by the owner: yes, on GitHub.)*
   O8 is answered (2026-12-12): no image contains the makers' apps (§4).
3. **Where does the image live?** *(Answered by the owner: GitHub.)* On the
   repository's release page, in parts of at most 1.9 GiB, because a release file
   must be under 2 GiB and the image is about 5 GB compressed; plus the build PC
   (§4).
4. **Sign each release?** **Yes.** One small "signing key" lives on your PC,
   protected by a passphrase kept in Proton Pass (the owner's answer: no USB or
   paper copies). A one-click checker then confirms that a file is a real Flint
   release and not a test build or a damaged download.
5. **What stick to buy?** *(Answered by the owner, 2026-12-11: ordinary USB
   flash drives are the target.)* A **branded USB 3.2 flash drive of 64–128 GB**,
   ideally a model task W5.2 has qualified; 32 GB is the minimum. Portable SSDs
   work too but aren't needed (§5).
6. **Erase what was on a reused stick?** **Yes, always, at first boot**, in the
   background after setup. It costs one full write of the stick, roughly 10–40
   minutes, while you can already use Flint. *(Recommended.)*
7. **Give every stick its own identity?** **Yes, at first boot**, so two Flint sticks
   never get confused when both are plugged in. *(Recommended. It adds a few seconds
   to setup.)*
8. **Keep the `.img.zst` format?** **Yes.** Raspberry Pi Imager, Rufus and USBImager
   all read it. Switching to `.img.xz` would help only the two tools we aren't
   recommending. *(Recommended.)*

---

## 1. The options compared

What matters for one person writing their own sticks: (a) it reads our file, (b) it
checks the stick after writing, (c) it can't easily wipe the PC's own disk, (d) it
opens without scary warnings, and (e) we don't have to maintain anything.

| Option | Windows / Mac | Reads `.img.zst` directly? | Checks after writing? | Protects internal disks? | Opens without warnings? | Licence | Our maintenance | Pick file → pick stick → Write? |
|---|---|---|---|---|---|---|---|---|
| **Raspberry Pi Imager** (as-is) | Yes / Yes | **Yes**, documented: `.img`, `.zip`, `.gz`, `.xz`, `.zst` [S1]. Multi-frame `.zst` since 2.0.11 [S2] | **Yes**: "checks that the image on your storage device matches the original" [S1] | **Yes**: "Exclude system drives" hides the drives the computer uses [S1] | Yes, signed by Raspberry Pi Ltd (**needs a test** on the owner's PC) | Apache-2.0 [S3] | None | Close. Its screens are built around Raspberry Pi boards: pick any device, "Use custom", skip customisation. Telemetry is on by default and can be switched off [S1] |
| **balenaEtcher** (as-is) | Yes / Yes | **Not documented.** A balena staff reply said zstd was "not in the immediate plans" [S4], and the README lists no formats [S5]. Would need `.img`, `.zip` or `.xz` (**needs a test**) | **Yes**: "ensures every byte of data was written correctly" [S5] | **Yes**: system drives labelled and unselectable, hard drives hidden by default [S6] | Yes (signed releases) | Apache-2.0 [S5] | None, but the image format would have to change or be decompressed first | Closest UI. Analytics were removed in v2.1.2 [S5]. Users report "validation failed" errors [S7] |
| **Rufus**, DD mode (as-is) | Yes / **No** (Windows-only by design [S8]) | **Yes** since 4.7 (2025-04-09): "zstd compression support for disk images" [S9] | **No** read-back verification found in the changelog or FAQ [S9][S8] | Yes: designed for removable drives, and USB hard drives are listed only on request [S8] | Yes (signed) | GPL-3.0 | None | Close, on Windows only. No verification breaks D7/L1 |
| **USBImager** (as-is) | Yes / Yes | **Yes**: reads `.gz`, `.bz2`, `.xz`, `.zst` on the fly [S10] | Yes, optional: "verify writing by comparing the disk to the image" [S10] | Partly: "avoids overwriting of the system disk" [S10] | **Likely no:** signing isn't mentioned, so expect SmartScreen and Gatekeeper prompts (**needs a test**) | MIT [S10] | None | Very close, tiny app, but bare UI and warnings |
| **Fedora Media Writer**, unmodified, custom image | Yes / Yes | **Not confirmed.** It depends on xz-libs [S11]. No source confirms `.zst` | Yes for its own images: "reads it back in full to verify" [S11]. Whether that applies to custom raw images **needs a test** | Not stated [S11] | Fedora-built, signing not stated [S11] | GPL-2.0 [S11] | None, but probably a format change | Close |
| **Fork/rebrand Fedora Media Writer** (the current SPEC plan) | Yes / Yes (we build both) | Whatever we add (Qt, C++) | Yes (inherited) | We'd add it | **No, unless we pay:** Windows signing via Azure Artifact Signing costs $9.99/month [S12]. Without it, SmartScreen says "Windows protected your PC". macOS needs an Apple Developer ID and notarization, otherwise Sequoia blocks it until the user clicks **Open Anyway** in Privacy & Security [S13] | GPL-2.0: source must accompany any binaries we give to others. Nothing extra for personal use | **High:** two platforms' Qt builds, signing, macOS changes every year | Best possible, at high cost |
| **Tiny custom tool** (e.g. a Go or Rust app) | We build both | Yes | Yes | We'd have to get raw-disk enumeration right on two OSes, which is the dangerous part | Same signing costs as a fork | Ours | **High**, and the riskiest code to own | Best possible |
| **Ventoy** | Yes (Windows installer) / No | It boots ISO files from a data partition. Raw images need the "vDisk" plugin: a fixed-size image, `vtoyboot.sh` run **inside** the installed system, a `.vtoy` suffix, and a re-run after every kernel update [S14] | n/a | n/a | n/a | GPL-3.0 | n/a | **Doesn't fit.** Flint must *be* the whole stick (LUKS root, grow-to-fill, Secure Boot via Debian's shim, kernel updates through apt). A Flint file inside a Ventoy stick gives up all of that |

**Why the Fedora Media Writer rebrand no longer makes sense for v1.** Its value was
"writes raw images safely on Windows and Mac". Raspberry Pi Imager does that today:
it reads our exact format, verifies, hides system drives and is already signed. A
rebrand would cost a paid signing setup on both platforms and a Qt build we'd have
to keep alive, just to show a Flint logo to one user. Raspberry Pi Imager can't
check *who made* an image (D7), but that check is a small separate script
([section 3](#3-verification-is-this-really-my-flint-image)), not a reason to fork
a writer.

**What would justify a custom creator later** (any one of these):

- Flint goes to people other than the owner who can't follow a 10-step guide, or
  who only have a Mac.
- Images start travelling through hosts you don't control, so signature checking
  has to be impossible to skip (D7).
- You want the probe for fake sticks, the whole-device wipe and the per-stick
  identity done **at write time**, before Flint ever boots.
- Raspberry Pi Imager drops `.zst` or custom images, or starts customising them.

If that happens, **fork Raspberry Pi Imager** (Apache-2.0, already does `.zst`,
SHA-256 checks and system-drive filtering) rather than Fedora Media Writer, and
budget for Windows signing ($9.99/month [S12]) and an Apple developer membership.
Apple's fee is commonly quoted as US$99/year; that figure is **not verified here**.
Check developer.apple.com.

Considered and not recommended: writing from WSL2 by passing the stick through with
`usbipd-win`. It would let one Linux script do everything (probe, wipe, write,
verify, new identity), but it's a command-line attach/detach dance, its speed is
unknown, and I didn't research it.

---

## 2. Recommended path: make a stick today (Windows 11)

Until the helper scripts in [section 6](#6-what-must-change-in-buildsh-and-the-tools)
exist, the manual equivalents are given in brackets.

**One-time setup**

1. Install **Raspberry Pi Imager** from `raspberrypi.com/software` (Windows
   installer). Open it, go to **App Options**, and turn off telemetry [S1].
2. Install **ValiDrive** from GRC (free, Windows). It checks whether a stick really
   holds what its label says [S15].
3. Optional: install **CrystalDiskMark** to measure a stick's small-write speed
   (see [section 5](#5-which-stick-to-buy)).

**Each time you make a stick**

1. **Get the image onto Windows.** *From the release page:* download every file
   listed under the release into one folder, `Documents\Flint images`; the
   image comes as numbered parts (`.001`, `.002`, …), which step 2 joins.
   *From your own build:* after `sudo ./build.sh` and
   `tools/sign-release.sh` in Ubuntu (WSL), type this in File Explorer's address
   bar: `\\wsl.localhost\Ubuntu\home\<your-linux-name>\flint\out`. Copy the three
   files `flint-<version>.img.zst`, `flint-<version>.manifest` and
   `flint-<version>.manifest.sig` to `Documents\Flint images`.
   *(Today, before signing exists: copy the `.img.zst` and its `.sha256`.)*
2. **Check the image.** Double-click `Check Flint image` in `Documents\Flint images`
   (the script from section 3). If the image came in parts, it checks each part,
   joins them into one `flint-<version>.img.zst` and offers to delete the parts
   (§4). It must say **"Good: signed Flint release <version>"**. If it says
   anything else, don't use the file. If you have the checker from an earlier release,
   use that one. Check that the date it shows is the newest release's, and compare its
   fingerprint with the one on Flint's front page or your printed card.
   *(Today: open PowerShell and run
   `Get-FileHash "$HOME\Documents\Flint images\flint-<date>.img.zst"`,
   then `Get-Content "$HOME\Documents\Flint images\flint-<date>.img.zst.sha256"`.
   The two long hex strings must match.)*
3. **Check the stick, if it's new.** Plug it in and run ValiDrive on it. Continue
   only if it reports the full size as good. Otherwise return the stick.
4. **Unplug every other USB drive**, so the Flint stick is the only one Imager shows.
5. **Write.** In Raspberry Pi Imager:
   - **Device:** pick any entry or skip; it only filters the OS list.
   - **OS:** scroll to **Use custom** and choose `flint-<version>.img.zst`.
   - **Storage:** pick the stick. Check that its name and size match the stick in
     your hand.
   - **Customisation:** choose **No** or **Skip**. Flint has its own setup.
   - **Write:** confirm that the stick will be erased, then say **Yes** to Windows'
     permission prompt.
   - Wait for **Writing** and then **Verifying** to finish. About 5 minutes on
     a good USB 3 flash drive, 10–15 minutes on a cheap one.

   *(Exact button names in Imager 2.x **need a test**. Record them in the M6 dry run.)*
6. **When Windows says "You need to format the disk in drive X:", click Cancel.**
   Windows doesn't understand Flint's partitions. Formatting would destroy the
   stick you just made.
7. Remove the stick and label it ("Flint, not set up").

**Fallbacks.** Rufus 4.7 or newer reads `.img.zst` but doesn't verify the write
[S9]. balenaEtcher verifies but may need the image decompressed to `.img` first
(**needs a test**). **On a Mac:** the same Imager steps. Check the image in
Terminal with `check-flint-image.sh`, which comes with the release and uses only
`shasum` and `ssh-keygen`, both built into macOS.

---

## 3. Verification: is this really my Flint image?

The `.sha256` that `build.sh` writes today only proves the file wasn't damaged. It
can't tell a real release from a test build or from a file someone replaced
together with its checksum (D7). The fix is a small **signed manifest**.

**What gets signed.** Not the 5 GB image itself, but a short text file next to it,
the **manifest** (`tools/release/common.sh` writes it). Release names follow what
`build.sh` produces, `flint-YYYYMMDD-HHMMSS`:

```
flint-image-manifest 1
file=flint-20261210-140300.img.zst
channel=release              # or: dev  (a test build: can't be signed; the checkers refuse it)
version=20261210-140300
git=89e300e
shim_ca=2011+2023            # see "Secure Boot" in section 7
built=2026-12-10T14:03:00Z
part=flint-20261210-140300.img.zst.001 1992294400 <64 hex>   # one line per part (§4)
part=flint-20261210-140300.img.zst.002 1992294400 <64 hex>
part=flint-20261210-140300.img.zst.003 1015411200 <64 hex>
zst_bytes=5000000000
zst_sha256=<64 hex>
img_bytes=11811160064        # decompressed size = smallest stick it fits on
img_sha256=<64 hex>
bom=flint-20261210-140300.bom.tsv <bytes> <64 hex>          # the bill of materials (N8)
```

**How it's signed.** With an OpenSSH signature (`ssh-keygen -Y sign`) [S16], in the
namespace `flint-image` so it can never be confused with other uses of the same
tool. **The key is RSA, 4096 bits, not Ed25519.** Windows' own `ssh-keygen` is an
optional part that many PCs don't have, and Windows PowerShell 5.1, which every
Windows 10 and 11 PC has, can't check an Ed25519 signature; it can check an RSA one
with built-in tools. So the Windows checker verifies the signature itself, in
PowerShell, and nobody has to install anything.

```sh
# owner, once: Actions > "Make the release key (once)" (.github/workflows/make-release-key.yml)
#   makes the RSA 4096 key on a GitHub machine, locked with a passphrase; then
tools/release/new-release-key.sh '<line>'   # its public half into config/release-signers
# (tools/sign-release.sh --new-key does the same on a Linux PC, for a fork or a test)

# per release:
tools/sign-release.sh                 # checks every file against the manifest, then
                                      # ssh-keygen -Y sign -n flint-image -> flint-<v>.manifest.sig

# anyone with OpenSSH (Mac, Linux), to check by hand:
ssh-keygen -Y verify -f release-signers -I flint-release -n flint-image \
    -s flint-<v>.manifest.sig < flint-<v>.manifest
```

`sign-release.sh` refuses to run as root, and without a key it says in plain words
what is missing and what to do.

**Who holds the key.** Only the owner (decision O3). **Changed 2026-12-21:** the
first key lived in the WSL home folder on the owner's PC and was lost with it
(not stolen). The new key is kept, passphrase-protected, as the flint
repository's GitHub Actions secret `FLINT_RELEASE_KEY` (passphrase
`FLINT_RELEASE_PASSPHRASE`) and in the owner's password manager, like the update
key. No USB or paper copies. It
is **never** read by `build.sh`, which runs as root and executes third-party
package scripts (`security-sol.md` H1). That's why signing is a separate script
run without `sudo` (in the release workflow: a job of its own, on another
machine). If the key is lost, a new one is made with the workflow and added after
the old line in `config/release-signers` (the last line is the current key; the
old one keeps vouching for what it signed); a checker kept from an older release
then refuses releases signed with the new key, which README.md explains. Keep
this key separate from the apt-repository key (D8).

**How a non-technical person checks it.** `Check Flint image.cmd` sits next to the
images. It uses only what Windows 10 and 11 ship: Windows PowerShell 5.1 (it stays
within what PowerShell allows on locked-down PCs, "constrained language mode"),
`certutil` for the checksums and `copy /b` to join the parts. Double-clicking it:

1. checks the manifest's RSA signature against Flint's public key, which
   `export-image.sh` writes into the script;
2. checks each part's size and checksum, and names any part that is missing or
   damaged;
3. joins the parts, checks the whole file, and offers to delete the parts;
4. ends with one green line, **"Good: signed Flint release <version>"**, or one red
   line saying what's wrong: not signed by Flint's key, a part damaged or missing,
   or "this is a TEST build";
5. after a good check, shows the release date ("check that this is the newest
   release") and the fingerprint of the key that signed it ("compare this fingerprint
   with the one on Flint's front page or your printed card"). The fingerprint is the
   SHA-256 of the public key, in 16 groups of four.

**What this can't do** (security review, finding 7). The checker and its public key
come from the same page as the image. Someone who can change that page can replace all
of them, and a changed checker can show any date and any fingerprint it likes. So:

- A checker kept from an earlier release is worth more than a new one. The guide, the
  card, the README and Help say so.
- The fingerprint is in places that don't come with the download: the repository's
  front page (filled in by `sign-release.sh --new-key`) and the card printed from an
  earlier release (filled in by `export-image.sh`). It catches a page that was copied
  with another key and a checker that wasn't changed with care, not more.
- An old release is signed too. Only the date tells, so the checkers show it.

`check-flint-image.sh` does the same on a Mac or Linux PC. **Least sure (never
run):** the hand-written RSA check in PowerShell, above all its use of large
numbers on locked-down PCs; joining files over 4 GB in folders with unusual names.

**Windows SmartScreen.** A `.cmd` file downloaded from the internet may make
Windows show **"Windows protected your PC"** the first time. Click **More info**,
then **Run anyway**. The guide and the release page say so.

**After writing.** Raspberry Pi Imager reads the stick back and compares it with
the image [S1], which covers "the stick holds exactly the signed bytes". The
manifest's `img_sha256` is what a future custom creator would compare against.
Flint itself can't re-check the stick at first boot, because the factory boot has
already written to it.

---

## 4. Hosting: public downloads in parts

**Facts.** A GitHub release file must be under 2 GiB, though the number of files
and the total size are unlimited [S20]. A Flint `.img.zst` is about 5 GB
(estimate): the image is about 8.7 GB, and its encrypted root, most of it,
doesn't compress. A stronger compressor (`xz`, higher `zstd` levels) can only
shrink the unencrypted `/boot` and EFI parts, so it can't bring the file under
2 GiB. Raspberry Pi Imager can't write a split file.

**Design (the owner's answer O4, decision N9).**

- **Where:** the release page of the public Flint GitHub repository. The owner
  publishes; agents never do. Dev images (`flint-DEV-…`) are never published.
  An image holds none of the makers' apps (O8, answered 2026-12-12): each
  stick installs them from their makers the first time it is online.
- **Parts.** `tools/export-image.sh` cuts the `.img.zst` into parts of at most
  1.9 GiB (`split -b 1900M -d -a 3 --numeric-suffixes=1`):
  `flint-<version>.img.zst.001`, `.002`, `.003`. Each release page holds the
  parts, `flint-<version>.manifest`, `.manifest.sig`, the bill of materials
  (N8) and `Check Flint image.cmd`.
- **Manifest.** Section 3's manifest gains one line per part
  (`part=<name> <bytes> <sha256>`) before the whole-file lines, so every part
  is covered by the signature.
- **Joining, on Windows.** `Check Flint image.cmd`, double-clicked in the
  download folder:
  1. checks the manifest's signature;
  2. checks each part's size and SHA-256, and names any bad part ("Part 2 is
     damaged: download `flint-….img.zst.002` again"), so only that part is
     fetched again;
  3. joins the parts with `copy /b flint-<v>.img.zst.001 + … flint-<v>.img.zst`;
  4. checks the joined file against the manifest and prints the green line;
  5. asks "Delete the downloaded parts? (Y/N)".
  It needs about 10 GB free: the parts and the joined file side by side.
  *(Needs a test on Windows 11: `copy /b` on files over 4 GB, and timing.)*
- **The build PC copy.** `out/` in WSL keeps the latest images, and
  `tools/export-image.sh` still copies a release to `Documents\Flint images`
  for writing sticks at home. It keeps **two** releases there: the one just copied,
  however old it is, and the newest complete one of the others.
- **Not GitHub LFS** (quotas and bandwidth billing).

**Is a public image safe?** Yes for the stick's security: every copy shares the
factory key, and the design already treats it as public (`first-boot-handover.md`
§9); an unused image holds nothing personal. What a public image changes is
licensing: it passes on copies of Debian's GPL programs. It no longer passes on
Brave Origin, Signal, Element or the Proton apps: the owner answered O8 in
`decisions.md` on 2026-12-12, and each stick installs them from their makers the
first time it is online.

---

## 5. Which stick to buy

**The target is an ordinary USB flash drive** (the owner, 2026-12-11: "the
whole point of this is that it's an os that works from a flash drive"). Flint
must work well enough on the kind of stick people already own or can buy
anywhere. Portable SSDs and "SSD-type" sticks still work, and work faster, but
they are an option, not the answer, and Flint's design and tests assume an
ordinary stick.

**What ordinary flash drives are like** (W0.3's sources, `tools/exp/handover/RESULTS.md`
item 2):

| Stick | Sustained write | 4 KiB random write |
|---|---|---|
| Good USB 3 stick (Samsung BAR Plus 128 GB class) | about 60 MB/s | about 1–2 MB/s |
| Cheap USB 3 stick (SanDisk Ultra, Kingston Exodia class) | 12–20 MB/s, with pauses of seconds during long writes | 0.1–0.6 MB/s (20–150 small writes a second) |
| Any stick in a USB 2 port | 5–10 MB/s | lower still |

Three things follow for the design:
- **Small writes are the bottleneck, not the speed on the box.** Every
  `fsync` (a browser saving its profile, apt installing a package) waits for
  the stick. Flint keeps writes few (Brave's cache in memory, names-only file
  search, a capped log, zram instead of swap on the stick; decision G7) and
  measures responsiveness on the `flash-cheap` profile, not on a fast disk.
- **Long jobs take minutes, not seconds.** Setup's securing (22–28 min on a
  cheap stick), a first backup (about 10 minutes for 7 GB on a cheap stick),
  a big update: each shows honest progress and survives a pull.
- **Wear.** A flash drive's controller does little wear levelling compared
  with an SSD, and cheap ones give no endurance figure. Flint avoids needless
  rewrites (the reasons above) and makes the spare stick easy (Back up Flint),
  because a stick can simply wear out. Discard (TRIM) usually doesn't reach an
  ordinary stick's flash, so it doesn't help there (decision R21).

| | Minimum (it works, slowly) | Recommended |
|---|---|---|
| Capacity | 32 GB | 64–128 GB |
| Interface | USB 3.0 (5 Gbit/s), used in a USB 3 port | USB 3.2, USB-A (or USB-C with an adapter you keep on it) |
| Sustained write (CrystalDiskMark "SEQ1M Q1T1" write, after the first few GB) | ≥ 10 MB/s | ≥ 40 MB/s |
| 4K random write (CrystalDiskMark "RND4K Q1T1" write) | ≥ 0.1 MB/s | ≥ 1 MB/s |
| Kind | A USB 3 flash drive from a major brand, bought from the brand's own store or a big retailer | The same, picked from a model W5.2 has qualified |

**Recommended, best first:**

1. **A branded USB 3.2 flash drive of 64–128 GB** from a model that task W5.2
   has qualified (full capacity, sustained writes, 50 pulls, flush honoured).
   First candidate: Samsung BAR Plus 128 GB (about 66 MB/s sustained writes in
   an independent test). Metal sticks get hot during long writes and slow down;
   W5.2 measures that.
2. **Any branded USB 3 flash drive of 32 GB or more.** Flint works on it;
   setup and big updates take longer (the times in `first-boot-handover.md`
   §6), and the desktop is slower when an app saves a lot at once.
3. **Optional, faster:** an SSD-type flash drive or a small portable SSD. Not
   needed, not assumed.
4. **Not recommended:** generic, unbranded or "2 TB for $20" sticks (often fake,
   see below), and any stick used in a USB 2 port (black inside), which makes
   everything about three times slower.

Before trusting a new stick, run ValiDrive (fake capacity) and, optionally,
CrystalDiskMark (speed).

### Fake-capacity and failing sticks

A fake "64 GB" stick that really holds 16 GB silently wraps writes past 16 GB onto
the start of the stick. After Flint grows to fill the stick, that destroys the
LUKS header and with it everything (`4-unbuilt-design.md` M6).

- **Before writing (owner, Windows):** **ValiDrive** spot-checks the whole claimed
  capacity with random data [S15]. Rufus's "bad blocks" check is for physical
  defects; its author says it's not a fake-drive test [S26]. On a Mac or in Linux:
  `f3probe` (fast) or `f3write` + `f3read` (thorough) [S27].
- **At first boot (Flint, read-only), before growing:** read one 4 KiB block at
  every GiB boundary of the not-yet-used area, and refuse to grow if any of them
  matches the stick's own GPT header, LUKS header or btrfs superblock. A match means
  writes wrap. Then show: "This stick reports X GB but appears to hold less. Your
  data would not be safe on it. Please use another stick." (M6.)
- **During the old-data clearing ([section 7](#7-first-boot-changes)):** write in
  1 GiB chunks and re-read the LUKS header checksum and the primary GPT after each
  chunk. On any change, stop at once and show the same message. This limits the
  damage from a fake that passed the read-only check.
- **Failing (not fake) sticks:** a full write-and-verify (`f3write`/`f3read`) on a
  new stick is the only thorough test, and it's optional because it's slow. Inside
  Flint, the health monitoring and monthly scrub in `4-unbuilt-design.md` H2 are
  what catch a stick that starts failing later.

---

## 6. What must change in `build.sh` and the tools

1. **Release channel and naming.** Add `FLINT_CHANNEL=dev|release` (default `dev`).
   Name dev images `flint-dev-<date>.img.zst` and releases
   `flint-<YYYY.MM.DD>.img.zst`. A `release` build must fail if the dev user or dev
   autologin (`hooks/50-dev-user.sh`, `zz-flint-dev-autologin.conf`) is present.
   Write `/etc/flint/image-info` into the image (channel, version, git commit, and
   the build's LUKS/boot/ESP/btrfs UUIDs) so first boot knows which IDs are the
   shared factory ones.
2. **Manifest.** In step 5, after `zstd`, write `out/<name>.manifest` (format in
   section 3) with the sizes and SHA-256 of both the `.img` and the `.img.zst`. Keep
   the `.sha256` file for tools that expect one.
3. **Keep zstd settings decompressor-friendly.** Keep `zstd -T0 -9` and compress
   from the file, not from a pipe, so the frame records its content size, which
   Imager uses (**needs a test**). **Don't** add `--long` or `--ultra -20+`: larger
   windows can make other decompressors refuse the file.
4. **Shrink the image** to used space plus about 1.5 GiB instead of a fixed 11 GiB
   (`4-unbuilt-design.md` C1 item 7). That makes writing and verifying faster, and
   the first-boot re-encryption shorter. Keep the partition 4 end aligned to 4 KiB
   (`--align-end`, already done).
5. **Secure Boot certificate check.** Microsoft's 2011 UEFI CA expired in June 2026,
   and some new PCs trust only the 2023 CA [S28][S29]. Debian's trixie shim-signed
   now includes a shim signed with both [S30]. After `grub-install`, `build.sh` must
   check that `EFI/BOOT/BOOTX64.EFI` carries a signature chaining to *Microsoft UEFI
   CA 2023* (e.g. `sbverify --list`, or `osslsigncode verify`). If not, fail a
   `release` build and record `shim_ca` in the manifest.
6. **Packages for first boot:** add `f3` (or our own probe), `gdisk`, `mtools`
   (`mlabel`), `cloud-guest-utils` (`growpart`) and `btrfs-progs` (already in) to
   the package lists.
7. **`tools/sign-release.sh`** (no `sudo`; refuses to run as root): checks the
   manifest's hashes against the files, then runs `ssh-keygen -Y sign -n
   flint-image` with the owner's RSA 4096 key; `--new-key` makes that key.
   **`config/release-signers`** holds the public key (a placeholder until the owner
   makes the key, W4.3).
8. **`tools/export-image.sh`:** first opens the image read-only and refuses one that
   isn't a clean, unused first-setup image; then makes the release folder (the
   parts, the manifest, the bill of materials from `tools/release/bom.py`, both
   checkers with the public key filled in, the printed card). `--to-windows` copies
   a signed release to Documents (or next to it if OneDrive has taken Documents
   over) and keeps two releases (that one and the newest of the others). It warns if the image holds a
   program not from Debian or Flint (since O8 there should be none); `bom.py`
   also lists what a stick fetches by itself when first online, from whom.
9. **`tools/windows/Check Flint image.cmd`** (section 3), with the public key
   embedded, and a matching `check-flint-image.sh` for Mac and Linux;
   `tools/release/test-tools.sh` tests both (UC-3).
10. **`docs/how-to-start-flint.md`** and the printed card
    (`tools/release/flint-card.html`): the user instructions in section 8.
    `how-to-start-flint.md` is now the text people read; section 8 is the first
    draft it came from.

---

## 7. First-boot changes

**Reconciled:** superseded by `first-boot-handover.md` (see the note at the top
of this document); kept for the reasoning and as the fallback for test HO-17.

These slot into the C1 "secure first, then set up the user" redesign in
`4-unbuilt-design.md`. Each is a resumable, idempotent step recorded in
`/var/lib/flint/handover/state` (reconciled).

1. **Check the stick (read-only, factory boot, before the wizard):** compare the
   real device size with the image size from `/etc/flint/image-info`. Run the
   wrap-around check from section 5. On failure, show a full-screen "This stick
   isn't trustworthy" page and stop. No user data has been written at this point.
2. **Give this stick its own identity (at "Securing your stick", before the
   user's keyslot is added):** while the stick still holds no user data, replace
   every ID shared with other sticks from the same image (`1-encryption-boot.md`
   L1):
   - LUKS UUID (`cryptsetup luksUUID --uuid`);
   - `/boot` ext4 UUID (`tune2fs -U`, with `/boot` unmounted);
   - ESP volume serial (`mlabel -N`, with the ESP unmounted);
   - GPT disk and partition GUIDs (`sgdisk -G`);
   - then regenerate `fstab` (prefer `PARTUUID=` for `/boot` and `/boot/efi`),
     `/etc/default/grub.d/20-flint-root.cfg`, `grub.cfg`, the EFI stub
     (`grub-install --removable --no-nvram`) and the BIOS core image
     (`grub-install --target=i386-pc` on **the disk that holds the running
     `/boot`**, resolved by device number, never by name; `4-unbuilt-design.md`
     H6).

   Leave the btrfs fsid alone: it's only visible after unlocking. The C2 test
   reboot then proves the new IDs boot. If power fails mid-step, the worst case
   is "write the stick again", because no user data exists yet.
3. **Grow** (`4-unbuilt-design.md` M6, unchanged): after re-encryption, move the
   backup GPT to the end and resize partition 4, then the LUKS mapping, then btrfs.
4. **Clear the stick's old contents (background, after setup, at low I/O
   priority):** the writers copy only the image. Everything past it still holds
   the stick's previous files in plain text (`1-encryption-boot.md` M3).
   - If the stick supports discard (`lsblk -D` shows a non-zero DISC-GRAN, and a
     sample of discarded blocks reads back as zeros), discard the new area **before**
     step 3 grows into it. That's fast, but ordinary flash drives rarely
     support it, so the overwrite below is the usual path.
   - Otherwise, after step 3, fill the free space with one uncompressed,
     no-copy-on-write file (`chattr +C` on an empty file, `btrfs property set
     compression none`) through dm-crypt, so the old plaintext is overwritten
     with ciphertext. Use 1 GiB chunks with the integrity checks from section 5,
     `fsync` each chunk, then delete the file. Resume from the last chunk after a
     reboot.
   - Show it in the tray: "Finishing setup: clearing old data from this stick
     (42 %)". The wizard's password page also says: "Anything that was on this
     stick before is being erased."
5. **Never plug two not-yet-set-up Flint sticks in together.** Say so in the user
   instructions. Step 2 removes this limit once setup is done.

---

## 8. First draft: "How to start Flint on a PC"

> **How to start Flint on a PC**
>
> **Before you start**
> - Plug Flint **straight into the computer**, not into a hub, dock or keyboard. A
>   blue or "SS" port is faster.
> - Flint never reads or changes the computer's own disk. Nothing you do in Flint
>   affects Windows.
>
> **Way 1: from Windows (easiest)**
> 1. Plug in Flint.
> 2. Hold **Shift** and click **Start → Power → Restart**. Keep holding Shift
>    until a blue screen appears.
> 3. Click **Use a device**, then pick the Flint stick (it may be called "UEFI:"
>    plus the stick's brand name).
>
> If you don't see "Use a device", use Way 2.
>
> **Way 2: the boot menu key**
> 1. Plug in Flint. Then **restart** the computer. Use Restart, not Shut down:
>    Windows' "fast startup" can make the computer skip the boot menu after a
>    Shut down.
> 2. As soon as the screen goes dark, tap the boot menu key over and over:
>
> | Brand | Key to tap |
> |---|---|
> | Dell | F12 |
> | HP | Esc, then F9 |
> | Lenovo (most) | F12, or the small "Novo" pinhole button; ThinkPad: Enter, then F12 |
> | Acer | F12 (some models need "F12 Boot Menu" switched on in setup first) |
> | ASUS | Esc on laptops, F8 on desktops |
> | MSI | F11 |
> | Gigabyte | F12 |
> | Microsoft Surface | Hold Volume Down while pressing Power (not checked in sources; confirm in M6) |
>
> 3. Choose the entry with **"UEFI"** and your stick's name.
>
> **What you'll see**
> - **The first time:** Flint starts by itself and opens the setup. Follow it, and
>   **don't unplug the stick** while it says "Securing your stick". Plug in the
>   charger if you're on a laptop.
> - **Every time after:** the Flint logo appears and asks for your password.
>
> **If something goes wrong**
> - **"Secure Boot violation" or a red security message:** start Flint on another
>   computer and install updates, or start from your spare stick. Only on your
>   own PC, and only with its BitLocker recovery key at hand (see below), turn
>   Secure Boot off for one start and back on afterwards.
> - **The Flint logo appears, then the screen goes black:** restart, and in the
>   menu that appears for a few seconds choose **"Flint with basic graphics"**.
> - **The keyboard does nothing at the password box** (some tablets and
>   Surface covers): plug in a USB keyboard.
> - **The computer starts Windows instead:** you missed the key. Restart and try
>   again, or use Way 1.
> - **The stick isn't in the list:** try another port, ideally on the computer's
>   back or side.
>
> **About BitLocker (Windows' disk lock)**
> - Starting Flint **once, from the boot menu**, normally doesn't bother BitLocker.
> - **Changing settings** in the computer's setup screen (switching off Secure Boot,
>   changing the permanent boot order) can make Windows ask for its **BitLocker
>   recovery key** next time. Before changing any setup setting, make sure you have
>   that key. For a personal Microsoft account it's at
>   `aka.ms/myrecoverykey`. On a work computer, ask IT first.
>
> **When you're done:** shut down from Flint's Start menu, then take the stick out
> and start the computer normally. Pulling the stick out while Flint runs is for
> emergencies: Flint clears the computer's memory and switches off, but your last
> half-minute of work can be lost.

The brand keys vary by model and year, so treat this table as a first draft for the
M6 hardware tests [S31][S32]. The "Use a device" route comes from Windows' Advanced
startup [S33]. BitLocker binds to Secure Boot state (PCR 7). Microsoft documents
that boot-configuration and firmware changes can trigger recovery, and recommends
suspending BitLocker before such changes [S34]. That a one-time boot-menu start
does **not** trigger recovery is inference: **needs a test** on a BitLocker laptop
in M6. Intel Macs with a T2 chip block external boot by default; supporting them is
outside the current goals, so check in M6 before saying anything to users.

---

## 9. Replacement text for SPEC.md

**"Decisions at a glance"**, replace two rows:

```markdown
| Distribution | Raspberry Pi Imager (unmodified) writes the signed `flint-<version>.img.zst` on Windows or Mac; see [Making a Flint stick](#making-a-flint-stick). A Flint-branded creator only if the triggers in `docs/design/usb-creator-and-distribution.md` occur |
| Min stick | 32 GB USB 3 flash drive. Recommended: 64–128 GB branded USB 3.2 flash drive from a qualified model (sustained write ≥ 40 MB/s, 4K random write ≥ 1 MB/s) |
```

**"First boot and encryption handover"**: add these points to whatever the C1
redesign produces (the exact numbering depends on that rewrite):

```markdown
- **Check the stick** (factory boot, before the wizard, read-only): real size vs
  image size, and a wrap-around probe at every GiB of the unused area. A fake or
  wrapping stick gets a full-screen "this stick isn't trustworthy" page and setup
  stops.
- **Own identity** (start of "Securing your stick", before the user's keyslot):
  new LUKS UUID, `/boot` UUID, ESP serial and GPT GUIDs; regenerate fstab
  (PARTUUID for `/boot` and `/boot/efi`), the kernel command line, grub.cfg, the
  removable EFI stub and the BIOS core on the stick's own disk. The test reboot
  proves them.
- **Clear old contents** (after the grow, background, low priority, resumable):
  image writers copy only the image, so the rest of a reused stick still holds its
  old files. If the stick supports discard, discard the new area before the grow;
  otherwise fill free space once through dm-crypt with an uncompressed NOCOW file,
  in 1 GiB chunks, checking the LUKS header and GPT after each chunk, then delete
  it. Tray: "Clearing old data from this stick (n %)".
```

And in the grow step, replace "The new space never held factory-key data, so it
doesn't need re-encrypting." with:

```markdown
The new space never held factory-key data, so it doesn't need re-encrypting, but
it may hold the stick's previous contents in plain text, so it is cleared (see
"Clear old contents").
```

**"Flint USB Creator (last milestone)"**: replace the whole section with:

```markdown
## Making a Flint stick

Flint is written to a stick with **Raspberry Pi Imager**, unmodified (Windows and
Mac; Apache-2.0). It reads `flint-<version>.img.zst` directly, verifies the stick
after writing, and hides the computer's own disks. Step-by-step instructions are in
`docs/design/usb-creator-and-distribution.md` (section 2). Fallbacks: Rufus ≥ 4.7
(Windows, no verification) or balenaEtcher (verifies; may need the image
decompressed).

- **Releases are signed.** Next to each image is `flint-<version>.manifest`
  (channel, version, commit, sizes and SHA-256 of the `.img`, the `.img.zst` and
  each part) and `.manifest.sig`, an OpenSSH signature (`ssh-keygen -Y`, namespace
  `flint-image`) made with an RSA 4096 key. The public key is
  `config/release-signers`; the private key stays with the owner, outside the root
  build. `Check Flint image.cmd` (Windows, built-in PowerShell only) and
  `check-flint-image.sh` (Mac/Linux) check the signature and hashes with no extra
  software and refuse test builds. Windows SmartScreen may say "Windows protected
  your PC" for the downloaded checker: More info, then Run anyway.
- **Images are published on GitHub** (owner's answer O4), as parts of at most
  1.9 GiB that `Check Flint image.cmd` checks and joins; they hold none of the
  makers' apps (O8). Dev images are never published.
- **Sticks:** see "Min stick" above. New sticks are checked for fake capacity
  (ValiDrive on Windows, f3 elsewhere) before writing; Flint checks again,
  read-only, at first boot.
- **Later:** a Flint-branded creator (most likely a fork of Raspberry Pi Imager)
  only if Flint goes to other people, images travel through untrusted hosts, or
  probing, wiping and new IDs must happen at write time.
```

**"Build system"**: replace step 4 with steps 4 and 5:

```markdown
4. The output is compressed to `out/flint-<version>.img.zst` (`zstd -T0 -9`, no
   long-window modes) and described by `out/flint-<version>.manifest`.
   `FLINT_CHANNEL=release` builds refuse dev-only users and autologin, and check
   that the removable shim is signed for Microsoft UEFI CA 2023. The image is
   sized to its contents plus about 1.5 GiB.
5. `tools/sign-release.sh` (as the owner, never root) signs the manifest;
   `tools/export-image.sh` copies the release and the checker to Windows.
```

**"Milestones"**, item 7:

```markdown
7. **Making sticks:** signed manifests, checker scripts, export script, user
   instructions ("How to start Flint on a PC"), stick recommendations. No custom
   writer app.
```

**"Open questions"**: replace the last bullet with:

```markdown
- Raspberry Pi Imager 2.x with a non-Pi image: exact button names, that
  customisation stays off, and that it refuses sticks smaller than the image
  (dry run in M6).
- Whether a one-time boot-menu start of Flint ever triggers BitLocker recovery
  (test on a BitLocker laptop in M6).
```

**"Repo layout"**: add:

```
config/release-signers   # public key that signs releases (OpenSSH allowed_signers)
tools/sign-release.sh    # signs out/*.manifest (run as you, not root)
tools/export-image.sh    # copies a signed release to Documents\Flint images
tools/windows/           # "Check Flint image.cmd"
docs/how-to-start-flint.md
docs/design/             # design notes such as usb-creator-and-distribution.md
```

---

## 10. Tests this design depends on

| # | Test | Where |
|---|---|---|
| UC-1 | Raspberry Pi Imager (current 2.x, Windows 11) writes and verifies a Flint `.img.zst`; record the screens; confirm no customisation files are added | owner's PC |
| UC-2 | Imager refuses a stick smaller than `img_bytes` | owner's PC |
| UC-3 | `Check Flint image.cmd`: good, tampered-file and dev-build cases; no hang | owner's PC |
| UC-4 | balenaEtcher with `.img.zst` (does it read it?) | optional |
| UC-5 | Per-stick identity step, then boot under UEFI+SB, UEFI and BIOS in `tools/run-vm.sh`; two written sticks attached at once | VM |
| UC-6 | Wrap-around check on a simulated fake (a dm-linear device that maps a "64 GB" disk onto 16 GB, which wraps) | VM |
| UC-7 | Old-data clearing: write a marker pattern past the image, run first boot, confirm no marker survives | VM + one real stick |
| UC-8 | `sbverify` sees the Microsoft UEFI CA 2023 signature on the shipped shim | build |
| UC-9 | Boot-menu start on a BitLocker laptop, then Windows boots without asking for the recovery key | M6 |

---

## Sources

- [S1] Raspberry Pi Imager documentation: https://www.raspberrypi.com/documentation/computers/imager.html
- [S2] Imager 2.0.11 coverage (multi-frame `.zst`, verification): https://linuxiac.com/raspberry-pi-imager-2-0-11-brings-safer-image-writing-better-customization/ and https://pbxscience.com/raspberry-pi-imager-version-2-0-11-released-adds-custom-format-support-for-first-time-boot-from-rpi-preseed/
- [S3] rpi-imager repository (licence: Apache, `license.txt`): https://github.com/raspberrypi/rpi-imager
- [S4] balena forum, "ZSTD compression algorithm": https://forums.balena.io/t/zstd-compression-algorithm/255421
- [S5] balenaEtcher repository and releases (Apache-2.0, validation, analytics removed in v2.1.2, latest v2.1.12): https://github.com/balena-io/etcher and https://github.com/balena-io/etcher/releases
- [S6] balena forum on system and hidden drives: https://forums.balena.io/t/how-do-i-select-my-main-hard-drive-as-a-target-in-etcher-it-shows-as-system-drive-and-source-drive-if-that-helps/367547 and https://forums.balena.io/t/microsd-not-showing-as-option-for-drive/280227
- [S7] balena forum, validation failures: https://forums.balena.io/c/etcher/32
- [S8] Rufus FAQ: https://github.com/pbatard/rufus/wiki/FAQ
- [S9] Rufus ChangeLog (4.7: zstd for disk images; latest 4.16, 2026-11-17): https://github.com/pbatard/rufus/blob/master/ChangeLog.txt
- [S10] USBImager: https://bztsrc.gitlab.io/usbimager/ and https://gitlab.com/bztsrc/usbimager
- [S11] Fedora Media Writer repository (GPL-2.0, read-back verify, xz-libs): https://github.com/FedoraQt/MediaWriter
- [S12] Azure Artifact Signing (formerly Trusted Signing) pricing: https://azure.microsoft.com/en-us/pricing/details/artifact-signing/
- [S13] Apple, Gatekeeper changes in macOS Sequoia: https://developer.apple.com/news/?id=saqachfa ; MacRumors: https://www.macrumors.com/2024/08/06/macos-sequoia-gatekeeper-security-change/
- [S14] Ventoy vDisk/vtoyboot plugin: https://www.ventoy.net/en/plugin_vtoyboot.html
- [S15] ValiDrive (GRC): https://www.grc.com/validrive/ui-details.htm ; Tom's Hardware: https://www.tomshardware.com/news/new-freeware-detects-fake-usb-drives-with-inflated-capacity
- [S16] `ssh-keygen(1)` (`-Y sign`, `-Y verify`): https://man.openbsd.org/ssh-keygen
- [S17] Microsoft, OpenSSH for Windows (Windows 10 1809 and later): https://learn.microsoft.com/windows-server/administration/OpenSSH/openssh-server-configuration
- [S18] minisign README (Windows install via Scoop/Chocolatey): https://raw.githubusercontent.com/jedisct1/minisign/master/README.md
- [S19] Report of `ssh-keygen -Y verify` hanging from PowerShell: https://discuss.grapheneos.org/d/27266-ssh-keygen-never-completes
- [S20] GitHub Docs, About releases (each file under 2 GiB): https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases
- [S21] Cloudflare R2 pricing and limits: https://developers.cloudflare.com/r2/pricing/ and https://developers.cloudflare.com/r2/platform/limits/
- [S22] usb-bench, fio results for portable Linux boot drives: https://github.com/zseagate/usb-bench
- [S23] Jeff Geerling, fastest USB storage options: https://www.jeffgeerling.com/blog/2020/fastest-usb-storage-options-raspberry-pi/
- [S24] TRIM over USB/UASP (`provisioning_mode=unmap`): https://www.jeffgeerling.com/blog/2020/enabling-trim-on-external-ssd-on-raspberry-pi/ and https://kb.plugable.com/en_US/trim-an-ssd-in-linux
- [S25] Tom's Hardware, best flash drives 2026: https://www.tomshardware.com/best-picks/best-flash-drives
- [S26] Rufus issue on bad-block check vs fake drives: https://github.com/pbatard/rufus/issues/2464
- [S27] f3 documentation: https://fight-flash-fraud.readthedocs.io/en/stable/introduction.html ; `f3probe(1)`: https://dyn.manpages.debian.org/trixie/f3/f3probe.1.en.html
- [S28] Red Hat, expiration of Secure Boot signing certificates 2026: https://www.redhat.com/en/blog/expiration-secure-boot-signing-certificates-2026
- [S29] Debian wiki, SecureBoot/CAChanges: https://wiki.debian.org/SecureBoot/CAChanges
- [S30] Debian shim-signed 1.51+deb13u1 changelog (dual-signed shim incl. 2023 CA): https://tracker.debian.org/media/packages/s/shim-signed/changelog-1.511deb13u1
- [S31] UW–Madison KB, boot menu and BIOS keys: https://kb.wisc.edu/58779
- [S32] Tom's Hardware, BIOS keys by manufacturer: https://www.tomshardware.com/reviews/bios-keys-to-access-your-firmware,5732.html
- [S33] Booting from USB via Advanced startup "Use a device": https://pureinfotech.com/boot-pc-from-usb-windows-11/ ; https://www.tomshardware.com/software/windows/when-and-why-to-use-windows-advanced-startup
- [S34] Microsoft, BitLocker recovery known issues (PCR 7/11, suspend before changes): https://learn.microsoft.com/en-us/troubleshoot/windows-client/windows-security/bitlocker-recovery-known-issues

---

## Changed after the gap analysis (2026-12-11)

Decisions M6 (extended), N7, N8. Task W4.2 owns all of it.

1. **The guide and card name four different symptoms with different steps:**
   the stick isn't in the boot menu (port, hub, "USB boot" setting); "Security
   Violation" (update elsewhere or use the spare; Secure Boot off only as the
   last resort, with the BitLocker warning); the PC opens Windows instead
   (missed the key, or use Windows' "Use a device"); the screen goes black
   after the Flint logo (basic graphics). Plus the USB-keyboard tip.
2. **Before the first start on any PC:** "If the PC uses BitLocker, have its
   recovery key on another device (phone, paper). Use the one-time boot menu;
   never change the PC's permanent start-up order." (Verified: Microsoft lists
   boot-order changes on TPM 1.2 PCs and Secure Boot changes as recovery
   triggers, [recovery overview](https://learn.microsoft.com/en-us/windows/security/operating-system-security/data-protection/bitlocker/recovery-overview).)
3. **Trust and loss, on the card (off the stick):** "Use Flint on computers you
   trust. If someone may have tampered with your stick, don't type your
   password into it: start from your spare. If you lose your stick: remove it
   from Signal's linked devices on your phone, sign out of other sessions in
   Proton's settings, and make a new spare from your remaining one."
4. **Which PCs:** Apple silicon Macs, ARM Windows laptops, Chromebooks with
   stock firmware and 32-bit-UEFI tablets **cannot** start Flint; Intel Macs
   without T2 are model-dependent (hold ⌥ at start); T2 Macs are unsupported.
   A list of PCs actually tested (from task W5.1) goes in
   `docs/hardware-tested.md` and the guide links to it instead of promising
   "most PCs".
5. **Bill of materials (N8).** `tools/export-image.sh` writes
   `flint-<version>.bom.tsv` next to the manifest: every installed package with
   version, origin (Debian, Brave, Signal, Element, Proton, Flathub, Flint) and
   licence field from its copyright file, and the manifest lists its SHA-256.
   It is published with each image and is the basis of the source offer (O8).
6. **New test UC-10:** the guide and card are tried by someone new to Linux on
   their own PC, without help: start, unlock, join Wi-Fi, print a page, make a
   video call, restore a file from the spare the next day (task W5.4).
