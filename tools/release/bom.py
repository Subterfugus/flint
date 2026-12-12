#!/usr/bin/python3
"""The bill of materials of a Flint system: every program in it, its version,
where it came from and its licence (decision N8).

    tools/release/bom.py ROOT [--commit HASH] > flint-<version>.bom.tsv

ROOT is the folder the system is in (a mounted image). Only files are read;
nothing in ROOT is run. The result is a table, one program per line, columns
separated by tabs, with a line of titles. Third-party programs (from anyone but
Debian and Flint) come first; since decision O8 there should be none in the
image. Then what a stick fetches by itself the first time it is online
(/usr/share/flint/first-apps: Brave, Signal, Element, Proton's apps), from whom
and from where: those are not in the image, and are marked so in "kind". A
summary goes to the screen (stderr).

Where a package came from isn't recorded on an installed system. It follows from
the rules apt itself obeyed (/etc/apt/preferences.d/flint-vendors.pref): each
maker's source may supply only the packages named there, and everything else can
only come from Debian.
"""
import argparse
import fnmatch
import glob
import os
import re
import sys
import urllib.parse

COLUMNS = ("name", "kind", "version", "architecture", "from", "third_party", "where",
           "area", "licence", "source_name", "source_version", "source_code",
           "built_using", "homepage", "maintainer")
# The makers, by the address (or name) of their package source.
MAKERS = {
    "brave-browser-apt-release.s3.brave.com": "Brave",
    "updates.signal.org": "Signal",
    "packages.element.io": "Element",
    "repo.protonvpn.com": "Proton",
    "flint-proton-apps": "Proton",
}
# Proton Mail and Proton Pass are loose downloads (flint-apps' proton-apps-update).
LOOSE = {"flint-proton-apps": "https://proton.me/download/"}
# A package by one of these makers must never be counted as Debian's.
# Matched against the package's Maintainer field. Proton is matched by name only:
# many Debian maintainers have their own @proton.me or @protonmail.com address.
MAKER_WORDS = re.compile(r"^\s*(brave software|signal messenger|element\b|new vector|proton (ag|technologies)\b)"
                         r"|@(brave\.com|signal\.org|element\.io|vector\.im)>", re.I)
COMMON = re.compile(r"/usr/share/common-licenses/([A-Za-z0-9.+-]*[A-Za-z0-9+])")


def inside(root, path):
    """PATH of the system as a path here, with its links followed inside ROOT."""
    here = root
    todo = [p for p in path.split("/") if p]
    for _ in range(400):
        if not todo:
            return here
        part = todo.pop(0)
        if part == "..":
            here = root if here == root else os.path.dirname(here)
            continue
        step = os.path.join(here, part)
        if os.path.islink(step):
            target = os.readlink(step)
            if target.startswith("/"):
                here = root
            todo = [p for p in target.split("/") if p and p != "."] + todo
        else:
            here = step
    return here


def text_of(root, path):
    try:
        with open(inside(root, path), encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def records(text):
    """The records of a Debian control file, as dictionaries with small-letter names."""
    text = re.sub(r"(?m)^#.*\n?", "", text)
    for block in re.split(r"\n\s*\n", text):
        rec, name = {}, None
        for line in block.split("\n"):
            if line[:1] in (" ", "\t"):
                if name:
                    rec[name] += " " + line.strip()
            elif ":" in line:
                name, value = line.split(":", 1)
                name = name.strip().lower()
                rec[name] = value.strip()
        if rec:
            yield rec


def maker_rules(root):
    """[(name pattern, maker, address)] from apt's own rules."""
    addresses = {}
    for path in sorted(glob.glob(glob.escape(root) + "/etc/apt/sources.list.d/*.sources")):
        for rec in records(text_of(root, path[len(root):])):
            for uri in rec.get("uris", "").split():
                addresses[urllib.parse.urlsplit(uri).hostname or uri] = uri
    rules = []
    for rec in records(text_of(root, "/etc/apt/preferences.d/flint-vendors.pref")):
        pin = re.match(r'(?:origin\s+"?([^"\s]+)"?|release\s+o=(\S+))', rec.get("pin", ""))
        if not pin or int(rec.get("pin-priority", "0")) <= 0:
            continue
        source = pin[1] or pin[2]
        for pattern in rec.get("package", "").split():
            rules.append((pattern, MAKERS.get(source, source),
                          LOOSE.get(source) or addresses.get(source, source)))
    return rules


def licence(root, package, field):
    """The licence names in the package's copyright file."""
    if field:                       # some makers state it in the package itself
        return field
    text = text_of(root, f"/usr/share/doc/{package}/copyright")
    if not text:
        return "not stated in the package"
    if re.search(r"^Format:", text[:3000], re.M):
        names = []
        for name in re.findall(r"^License:[ \t]*(\S.*)$", text, re.M):
            name = " ".join(name.split())
            if name not in names:
                names.append(name)
        if names:
            return "; ".join(names)
    named = sorted(set(COMMON.findall(text)))
    if named:
        return "; ".join(named) + " (named in its copyright file)"
    return "see its copyright file"


def debian_source(name, version):
    quoted = urllib.parse.quote(version, safe="")
    return f"https://snapshot.debian.org/package/{name}/{quoted}/"


def packages(root, commit):
    rules = maker_rules(root)
    if not rules:
        sys.exit("bom.py: there is no /etc/apt/preferences.d/flint-vendors.pref in this system, "
                 "so it isn't known where its programs came from")
    for rec in records(text_of(root, "/var/lib/dpkg/status")):
        if not rec.get("status", "").endswith(" installed"):
            continue
        name, version = rec["package"], rec.get("version", "")
        source = re.match(r"(\S+)(?:\s+\((.+)\))?$", rec.get("source") or name)
        src_name, src_version = source[1], source[2] or version
        section = rec.get("section", "")
        who = rec.get("maintainer", "")
        row = {"name": name, "kind": "package", "version": version,
               "architecture": rec.get("architecture", ""),
               "source_name": src_name, "source_version": src_version,
               "built_using": ", ".join(filter(None, (rec.get("built-using"),
                                                      rec.get("static-built-using")))),
               "homepage": rec.get("homepage", ""), "maintainer": who}
        rule = next((r for r in rules if fnmatch.fnmatchcase(name, r[0])), None)
        if rule:
            row.update({"from": rule[1], "where": rule[2], "third_party": "yes"})
        elif name.startswith("flint-") and who.startswith("Flint "):
            row.update({"from": "Flint", "third_party": "no",
                        "where": "Flint's source code" + (f", commit {commit}" if commit else "")})
        elif MAKER_WORDS.search(who):
            row.update({"from": "UNKNOWN", "where": "", "third_party": "yes"})
        else:
            row.update({"from": "Debian", "where": "https://deb.debian.org/debian",
                        "third_party": "no", "source_code": debian_source(src_name, src_version),
                        "area": section.split("/")[0] if "/" in section else "main"})
        row["licence"] = licence(root, name, rec.get("license"))
        yield row


def fetched(root, rules):
    """What the stick installs by itself the first time it is online (decision
    O8): not in the image; each maker's own packages, from the maker."""
    for line in text_of(root, "/usr/share/flint/first-apps").splitlines():
        fields = [f.strip() for f in line.split("#", 1)[0].split("|")]
        if len(fields) != 3 or not fields[2]:
            continue
        app = fields[0]
        for name in fields[2].split():
            rule = next((r for r in rules if fnmatch.fnmatchcase(name, r[0])), None)
            row = {"name": name, "kind": f"fetched when first online, for {app} (not in the image)"}
            if rule:
                row.update({"from": rule[1], "where": rule[2], "third_party": "yes",
                            "licence": "the maker's own; not in the image"})
            else:
                row.update({"from": "Debian", "where": "https://deb.debian.org/debian",
                            "third_party": "no", "licence": "see the package in Debian"})
            yield row


def flatpaks(root):
    """Programs and their building blocks from Flathub (or another Flatpak source)."""
    for kind in ("app", "runtime"):
        for deploy in sorted(glob.glob(f"{glob.escape(root)}/var/lib/flatpak/{kind}/*/*/*/active/deploy")):
            name, arch, branch = deploy.split("/")[-5:-2]
            with open(deploy, "rb") as fh:             # starts with the source's name
                origin = fh.read(200).split(b"\0")[0].decode("ascii", "replace")
            share = glob.escape(os.path.dirname(deploy) + "/files/share")
            about = ""
            for path in glob.glob(share + "/metainfo/*.xml") + glob.glob(share + "/appdata/*.xml"):
                with open(path, encoding="utf-8", errors="replace") as fh:
                    about += fh.read()
            stated = re.search(r"<project_license>([^<]+)<", about)
            version = re.search(r"<release[^>]*\sversion=\"([^\"]+)\"", about)
            yield {"name": name, "kind": "flatpak " + kind, "architecture": arch,
                   "version": version[1] if version else branch,
                   "from": {"flathub": "Flathub"}.get(origin, origin), "third_party": "yes",
                   "where": f"https://flathub.org/apps/{name}" if origin == "flathub" else origin,
                   "licence": stated[1].strip() if stated else "not stated in the package"}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", maxsplit=1)[0])
    ap.add_argument("root")
    ap.add_argument("--commit", default="", help="the Flint commit the system was built from")
    opts = ap.parse_args()
    root = os.path.realpath(opts.root)
    rows = list(packages(root, opts.commit)) + list(flatpaks(root))
    if not any(r["name"] == "base-files" for r in rows):
        sys.exit(f"bom.py: {root} doesn't hold a complete Debian system")
    later = list(fetched(root, maker_rules(root)))
    rank = {"yes": 0, "no": 1}
    rows.sort(key=lambda r: (rank[r["third_party"]], r["from"] == "Debian", r["from"],
                             r["name"], r["architecture"]))
    rows += later
    print("\t".join(COLUMNS))
    for row in rows:
        print("\t".join(re.sub(r"[\t\r\n]+", " ", str(row.get(c, ""))) for c in COLUMNS))

    inside_image = rows[:len(rows) - len(later)]
    others = [r for r in inside_image if r["third_party"] == "yes"]
    print(f"{len(inside_image)} programs and building blocks, {len(others)} of them not from "
          "Debian or Flint:", file=sys.stderr)
    for r in others:
        print(f"  {r['from']:<8} {r['name']} {r['version']}   (licence: {r['licence'][:60]})",
              file=sys.stderr)
    print("Fetched by the stick itself the first time it is online (not in the image):",
          file=sys.stderr)
    for r in later:
        if r["third_party"] == "yes":
            print(f"  {r['from']:<8} {r['name']:<28} {r['where']}", file=sys.stderr)
    unknown = [r["name"] for r in rows if r["from"] == "UNKNOWN"]
    if unknown:
        sys.exit("bom.py: it isn't clear where these came from: " + " ".join(unknown)
                 + "\n  Add them to config/apt/flint-vendors.pref, or fix MAKER_WORDS here.")


if __name__ == "__main__":
    main()
