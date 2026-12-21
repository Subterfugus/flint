#!/usr/bin/env python3
"""tools/release/release-notes.py: writes the text of a release page, for the
draft that .github/workflows/release.yml makes. Plain words, in the tone of the
first release's page.

    tools/release/release-notes.py --release out/release/flint-<version> \\
        --since image-<older version> [--old-bom OLD.bom.tsv] \\
        [--walk out/test/release-<time>/summary.txt] [--boot SUMMARY.txt...] \\
        [--run-url URL] [--real-pc "TEXT"] [--old-sig OLD.manifest.sig] [--strict] > notes.md

It reads:
  - the release folder (manifest and bill of materials);
  - tools/release/whats-new.md, the hand-written "what changed" (its "since:"
    line must name --since; with --strict, a different one stops it);
  - the old release's bill of materials, for the list of Flint's packages that
    changed, and the new kernel;
  - the summaries of the tests in virtual PCs (tools/test/release-check.py,
    tools/release/boot-test.py), to say honestly how the image was tested;
  - the update key in tools/repo/keys/, whose fingerprint the page names;
  - the signature of the old release's list (--old-sig) and config/release-signers:
    if the old release was signed by another key than the current one (the last
    line, which signs this release), the page says that the release key changed,
    with both fingerprints.
--real-pc: only when the owner has started this very image on a real PC: what
was done there, in a sentence. Without it the page says it hasn't been."""
import argparse
import base64
import csv
import hashlib
import os
import re
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FLINT_DIR = os.path.abspath(os.path.join(HERE, "..", ".."))
REPO = "https://github.com/Subterfugus/flint"
MONTHS = "January February March April May June July August September October November December".split()


def manifest(folder):
    stem = os.path.basename(folder.rstrip("/"))
    values = {}
    with open(os.path.join(folder, f"{stem}.manifest"), encoding="utf-8") as f:
        for line in f:
            name, _, value = line.rstrip("\n").partition("=")
            values.setdefault(name, []).append(value)
    return stem, values


def packages(bom):
    """name -> version of every package in a bill of materials."""
    found = {}
    if bom and os.path.exists(bom):
        with open(bom, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t"):
                if row.get("kind") == "package":
                    found[row["name"]] = row["version"]
    return found


def summary_rows(path):
    """(name, PASS|FAIL, text) rows and the overall line of a test's summary.txt."""
    rows, overall = [], "MISSING"
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            for line in f:
                m = re.match(r"^(.*?)\s{2,}(PASS|FAIL)  (.*)$", line.rstrip("\n"))
                if m:
                    rows.append(m.groups())
                m = re.match(r"^OVERALL: (\w+)", line)
                if m:
                    overall = m.group(1)
    return rows, overall


def fingerprint(keyring):
    out = subprocess.run(["gpg", "--batch", "--show-keys", "--with-colons", keyring], check=True,
                         capture_output=True, text=True).stdout
    fprs = [line.split(":")[9] for line in out.splitlines() if line.startswith("fpr:")]
    if len(fprs) < 1:
        sys.exit(f"release-notes: no key in {keyring}")
    hexes = fprs[0]
    groups = [hexes[i:i + 4] for i in range(0, 40, 4)]
    return " ".join(groups[:5]) + "  " + " ".join(groups[5:])


def release_fingerprint(blob):
    """Two rows of eight groups, as the checkers and README.md show a release key."""
    h = hashlib.sha256(blob).hexdigest().upper()
    groups = [h[i:i + 4] for i in range(0, 64, 4)]
    return " ".join(groups[:8]), " ".join(groups[8:])


def current_release_key(signers):
    """The public key blob of the current release key: the last key line."""
    keys = []
    with open(signers, encoding="ascii") as f:
        for line in f:
            m = re.match(r"^flint-release\s.*\bssh-rsa\s+([A-Za-z0-9+/=]+)", line)
            if m:
                keys.append(base64.b64decode(m.group(1)))
    if not keys:
        sys.exit(f"release-notes: no release key in {signers}")
    return keys[-1]


def signing_key(sig_path):
    """The public key blob inside an SSH signature (PROTOCOL.sshsig): who signed it."""
    with open(sig_path, encoding="ascii") as f:
        text = f.read()
    m = re.search(r"-----BEGIN SSH SIGNATURE-----(.*)-----END SSH SIGNATURE-----", text, re.S)
    if not m:
        sys.exit(f"release-notes: {sig_path} is not an SSH signature")
    blob = base64.b64decode("".join(m.group(1).split()))
    if blob[:6] != b"SSHSIG" or len(blob) < 14:
        sys.exit(f"release-notes: {sig_path} is not an SSH signature")
    n = struct.unpack(">I", blob[10:14])[0]
    return blob[14:14 + n]


def main():
    p = argparse.ArgumentParser(prog="tools/release/release-notes.py", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--release", required=True)
    p.add_argument("--since", required=True, help="the newest public release's tag")
    p.add_argument("--old-bom")
    p.add_argument("--whats-new", default=os.path.join(HERE, "whats-new.md"))
    p.add_argument("--walk")
    p.add_argument("--boot", nargs="*", default=[])
    p.add_argument("--run-url", default="")
    p.add_argument("--real-pc", default="")
    p.add_argument("--keyring", default=os.path.join(FLINT_DIR, "tools", "repo", "keys", "flint-archive-keyring.pgp"))
    p.add_argument("--old-sig", help="the old release's flint-<version>.manifest.sig")
    p.add_argument("--signers", default=os.path.join(FLINT_DIR, "config", "release-signers"))
    p.add_argument("--strict", action="store_true", help="stop if whats-new.md was written for another release")
    p.add_argument("--title-file", help="also write the page's title (Flint YYYY-MM-DD) into this file")
    a = p.parse_args()

    stem, m = manifest(a.release)
    version = m["version"][0]
    commit = m["git"][0]
    parts = len(m.get("part", []))
    date = f"{int(version[6:8])} {MONTHS[int(version[4:6]) - 1]} {version[:4]}"
    title_date = f"{version[:4]}-{version[4:6]}-{version[6:8]}"

    with open(a.whats_new, encoding="utf-8") as f:
        text = re.sub(r"<!--.*?-->", "", f.read(), flags=re.S).strip()
    since = re.match(r"^since:\s*(\S+)\s*\n", text)
    if not since:
        sys.exit("release-notes: tools/release/whats-new.md has no 'since:' line")
    news = text[since.end():].strip()
    if since.group(1) != a.since:
        message = (f"tools/release/whats-new.md describes the changes since {since.group(1)}, but the newest "
                   f"public release is {a.since}. Rewrite it for this release (and its 'since:' line).")
        if a.strict:
            sys.exit("release-notes: " + message)
        print(f"release-notes: NOTE: {message}", file=sys.stderr)

    new, old = packages(os.path.join(a.release, f"{stem}.bom.tsv")), packages(a.old_bom)
    flint_changes = []
    for name in sorted(n for n in new if n.startswith("flint-") or n in (
            "plymouth", "libplymouth5", "plymouth-label", "plymouth-themes")):
        if name not in old:
            flint_changes.append(f"`{name}` {new[name]} (new)")
        elif old[name] != new[name]:
            flint_changes.append(f"`{name}` {new[name]}")
    debian_changed = sum(1 for n in new if n in old and old[n] != new[n]
                         and not n.startswith("flint-") and "plymouth" not in n)
    kernel = new.get("linux-image-amd64", "")

    walk, walk_overall = summary_rows(a.walk)
    boots = [(path, *summary_rows(path)) for path in a.boot]
    tested_ok = walk_overall == "PASSED" and all(o == "PASSED" for _, _, o in boots)

    def first_setup_minutes():
        for name, _, value in walk:
            if name.startswith("setup, from the password on"):
                return value.split(" (")[0]
        return ""

    out = []
    out.append(f"A new image of Flint, {date}: a whole computer on an encrypted USB stick. Start a PC from the "
               "stick and use your own desktop, apps and files. The PC's own disk isn't touched.")
    out.append("")
    if a.real_pc:
        tried = f"This image was also started on a real PC: {a.real_pc}"
    else:
        tried = ("This image has been tested in virtual PCs in the cloud only; it hasn't been started on a "
                 "real PC yet.")
    out.append("> **This is an early release of a young personal project.** Flint has been tried on very few "
               f"real PCs. {tried} Keep a copy of anything important somewhere else, and please "
               f"[report problems]({REPO}/issues).")
    out.append("")
    if a.old_sig:
        new_key, old_key = current_release_key(a.signers), signing_key(a.old_sig)
        if new_key != old_key:
            new_fpr, old_fpr = release_fingerprint(new_key), release_fingerprint(old_key)
            old_date = a.since.removeprefix("image-")
            if re.fullmatch(r"\d{8}-\d{6}", old_date):
                old_date = f"{int(old_date[6:8])} {MONTHS[int(old_date[4:6]) - 1]} {old_date[:4]}"
            out.append(f"**Flint's release key changed.** This release is signed with a new key, `{new_fpr[0]}  "
                       f"{new_fpr[1]}`. The release of {old_date} was signed with the old one, `{old_fpr[0]}  "
                       f"{old_fpr[1]}`, which was lost (not stolen) with the owner's old build machine. A checker "
                       "kept from an older release knows only the old key and will say that this release is not "
                       "genuine: for this one change, use the checker that comes with this release, and compare "
                       "the fingerprint it shows with "
                       f"[Flint's front page]({REPO}#flints-release-key-changed-december-2026).")
            out.append("")
    out.append("## What's new")
    out.append("")
    out.append(news)
    if flint_changes or debian_changed:
        out.append("")
        detail = []
        if flint_changes:
            detail.append("Flint's own packages: " + ", ".join(flint_changes) + ".")
        if debian_changed:
            detail.append(f"{debian_changed} of Debian's packages are newer"
                          + (f"; the kernel is {kernel}." if kernel else "."))
        out.append(f"<details><summary>Changed packages since {a.since.removeprefix('image-')}</summary>\n\n"
                   + " ".join(detail) + f" Every program is listed in `{stem}.bom.tsv`.\n\n</details>")
    out.append("")
    out.append("## How this image was tested")
    out.append("")
    built = f"It was built on GitHub's machines from commit [{commit}]({REPO}/commit/{commit})"
    if a.run_url:
        built += f" ([the build and its log]({a.run_url}))"
    out.append(built + ", with Flint's release checks: what was decided is in the image, no test account "
               "or test helper is in it, and Flint's packages in it are exactly the ones Flint's update "
               "source serves.")
    out.append("")
    if walk:
        minutes = first_setup_minutes()
        out.append("- **In a virtual PC with UEFI and Secure Boot**, a test went through first setup the way a "
                   "person does, by keyboard: language, password, securing the stick"
                   + (f" ({minutes})" if minutes else "")
                   + ", then the desktop, the Start menu, Files, Settings and the App Store, then a restart "
                   "with the password. "
                   + ("Everything passed." if walk_overall == "PASSED" else f"Result: {walk_overall.lower()}."))
    for path, rows, overall in boots:
        mode = "old-style BIOS" if "bios" in path else "UEFI" if "-uefi-" in path or path.endswith("uefi") else "another kind of PC"
        out.append(f"- **In a virtual PC with {mode}**, the image started and showed setup's first screen, "
                   "and setup answered the keyboard. "
                   + ("Passed." if overall == "PASSED" else f"Result: {overall.lower()}."))
    if not walk and not boots:
        out.append("- It was **not** started in a virtual PC.")
    out.append("- A virtual PC has one screen, no graphics card and a fast \"stick\": it can't show everything a "
               "real PC and a real flash drive do.")
    if not tested_ok:
        out.append("")
        out.append("**Not every test passed: this draft must not be published as it is.**")
    out.append("")
    out.append("## Updates")
    out.append("")
    out.append(f"This image already trusts Flint's update key `{fingerprint(a.keyring)}`, so it needs no one-time "
               "command: Flint's own updates arrive with the other system updates. (Only sticks made from the "
               "image of 16 December 2026 need the command in "
               f"[the README]({REPO}#flints-update-key-changed-december-2026).)")
    out.append("")
    out.append("## You need")
    out.append("")
    out.append("- A USB stick of **32 GB or more**; a USB 3 stick of 64 to 128 GB from a known brand is best. "
               "**Everything on it is erased.**")
    out.append("- A 64-bit PC, roughly from the last ten years. Macs with Apple's own chips, ARM laptops and "
               "Chromebooks don't work.")
    out.append("- About 10 GB of free space on the PC you make the stick on.")
    out.append("")
    out.append("## Make a stick")
    out.append("")
    count = {2: "two", 3: "three", 4: "four"}.get(parts, str(parts))
    out.append("1. Download **every file below** into one empty folder. You don't need the two \"Source code\" files.")
    out.append("2. Double-click **Check.Flint.image.cmd**. If Windows says it \"protected your PC\", click **More "
               f"info**, then **Run anyway**. It checks the download, joins the {count} parts into one file and "
               "ends with a green line. *Mac or Linux:* open a terminal in the folder and run "
               "`bash check-flint-image.sh`.")
    out.append(f"3. Compare the fingerprint it shows with the one on [Flint's front page]({REPO}#is-my-download-genuine).")
    out.append("4. Install [Raspberry Pi Imager](https://www.raspberrypi.com/software/) and unplug every other USB "
               f"drive. Choose **Use custom** and `{stem}.img.zst`, choose your stick, and answer **No** to "
               "customisation. Let it write and verify.")
    out.append("5. If Windows asks to format the disk, click **Cancel**.")
    out.append("")
    out.append("## Start it")
    out.append("")
    out.append(f"Follow [How to start Flint on a PC]({REPO}/blob/main/docs/how-to-start-flint.md). If the PC uses "
               "BitLocker, have its recovery key ready first.")
    out.append("")
    out.append("The first start opens Flint's setup, where you choose your password. **If you forget it, your "
               "files are gone,** unless you made the optional recovery key. Brave, Signal, Element and Proton's "
               "apps aren't in the download: the stick fetches them from their makers the first time it's online.")
    out.append("")
    out.append("## Licence and source code")
    out.append("")
    out.append("Flint's own code is GPL-3.0-or-later and is the source of this tag. Everything else in the image "
               f"comes from Debian under its own licence. `{stem}.bom.tsv` lists every program with its version, "
               "its licence and where Debian keeps its exact source code. Plymouth, the start-up screen, is "
               "Debian's with three fixes and Flint's password prompt; `tools/build-plymouth.sh` has them. If you "
               "can't get some part of the source there, open an issue and it will be provided. Flint comes with "
               "no warranty.")
    print("\n".join(out))
    if a.title_file:
        with open(a.title_file, "w", encoding="utf-8") as f:
            f.write(f"Flint {title_date}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
