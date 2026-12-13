#!/usr/bin/python3
# =============================================================================
#  tools/test/lib/apps_repo.py: a local source of the makers' apps for the
#  smoke test's VMs, made from the build's own package cache (out/cache/apt).
#
#  No Flint image contains Brave, Signal, Element or Proton's apps: each
#  stick installs them from their makers the first time it is online
#  (/usr/lib/flint/first-apps, docs/decisions.md O8). Every smoke VM is such
#  a first start, and must not download 600 MB from six servers each time.
#  So smoke.py serves the build's copies (the build downloaded them while
#  proving they install, hooks/bootstrap/vendor-apps.sh) from the build PC,
#  and tells the VM through QEMU (tools/run-vm.sh --apps-repo). A DEV image
#  then installs from here instead of from the makers; a release image never
#  does. The real servers are tried by the stage-2 check 70-first-apps-real.
#
#  Which files: the makers' packages, by the names flint-vendors.pref lets
#  each maker's source supply ("Pin-Priority: 500" records), every version
#  in the cache (apt takes the newest).
#
#  As a program, by hand:  apps_repo.py [--cache DIR] [--port N]
#  serves until Ctrl+C; the VM reaches it at http://10.0.2.2:N/.
# =============================================================================
import argparse
import fnmatch
import functools
import glob
import hashlib
import http.server
import os
import re
import subprocess
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
FLINT_DIR = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
PREF = os.path.join(FLINT_DIR, "config", "apt", "flint-vendors.pref")


def maker_patterns(pref=PREF):
    """Package name patterns each maker's source may supply (priority 500)."""
    patterns = []
    with open(pref, encoding="utf-8") as f:
        for stanza in re.split(r"\n\s*\n", f.read()):
            fields = dict(line.split(":", 1) for line in stanza.splitlines()
                          if ":" in line and not line.startswith("#"))
            if fields.get("Pin-Priority", "").strip() == "500":
                patterns += fields.get("Package", "").split()
    return patterns


def sha(path, algorithm):
    h = hashlib.new(algorithm)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def make(cache, out):
    """Fill OUT with the makers' .debs from CACHE and apt's index. Returns
    the number of packages; 0 if the cache has none (no build yet)."""
    patterns = maker_patterns()
    os.makedirs(out, exist_ok=True)
    for old in glob.glob(os.path.join(out, "*")):
        os.remove(old)              # (links and the index only)
    stanzas = []
    for deb in sorted(glob.glob(os.path.join(cache, "*.deb"))):
        name = os.path.basename(deb).split("_", 1)[0]
        if not any(fnmatch.fnmatchcase(name, p) for p in patterns):
            continue
        target = os.path.join(out, os.path.basename(deb))
        # A link, not a copy (600 MB); the web server follows it.
        os.symlink(os.path.abspath(deb), target)
        control = subprocess.run(["dpkg-deb", "--field", target], check=True,
                                 capture_output=True, text=True).stdout.rstrip("\n")
        stanzas.append(f"{control}\nFilename: ./{os.path.basename(deb)}\n"
                       f"Size: {os.path.getsize(target)}\nSHA256: {sha(target, 'sha256')}\n")
    packages = os.path.join(out, "Packages")
    with open(packages, "w", encoding="utf-8") as f:
        f.write("\n".join(stanzas))
    with open(os.path.join(out, "Release"), "w", encoding="utf-8") as f:
        f.write("Origin: flint-test-apps\nLabel: The makers' apps from the build cache (tests only)\n"
                f"SHA256:\n {sha(packages, 'sha256')} {os.path.getsize(packages)} Packages\n")
    return len(stanzas)


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def serve(directory, port=0):
    """Serve DIRECTORY on 127.0.0.1 (QEMU's user network shows the build PC to
    the VM as 10.0.2.2; nothing outside this PC can reach it). Returns
    (server, port); server.shutdown() stops it."""
    handler = functools.partial(QuietHandler, directory=directory)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_address[1]


def main():
    parser = argparse.ArgumentParser(description="serve the makers' apps from the build cache to test VMs")
    parser.add_argument("--cache", default=os.path.join(FLINT_DIR, "out", "cache", "apt"))
    parser.add_argument("--out", default=os.path.join(FLINT_DIR, "out", "test", "apps-repo"))
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    n = make(args.cache, args.out)
    if not n:
        raise SystemExit(f"no makers' packages in {args.cache}: build an image first")
    server, port = serve(args.out, args.port)
    print(f"{n} packages; start VMs with: FLINT_APPS_REPO=http://10.0.2.2:{port}/ tools/run-vm.sh ...")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
