"""Flint: the newest public Flint release, checked, and downloaded as one stream.

Used by Make a Flint stick (docs/decisions.md N11):
  * the window (/usr/bin/flint-make-stick) finds the release on GitHub, checks its
    signed list ("manifest") to show what it is, and downloads its parts;
  * the part that runs as root (flint-make-stickd, flint_make_stick.py) checks the
    signed list again itself, with its own copy of Flint's release key, before it
    writes anything. It never downloads: it only reads what the window hands it
    through a pipe, and compares every byte with the signed list.

The rules, the same as tools/check-flint-image.sh and "Check Flint image.cmd":
  * the list must be signed by a key in /usr/share/flint/release-signers (made from
    config/release-signers when the package is built): `ssh-keygen -Y verify`,
    identity flint-release, namespace flint-image;
  * only channel=release; every name in it exactly as tools/release/common.sh writes
    it; nothing is downloaded that the signed list doesn't name;
  * never an older release than the newest one this stick has already seen checked,
    or than the image this stick itself was made from (equal is fine).

Downloads go only to github.com and the two hosts GitHub sends release files to,
always over HTTPS, with every redirect checked. Nothing about the person or the
stick is sent: no account, no cookie, a plain User-Agent. A dropped connection
goes on from the exact byte it reached (an HTTP Range request), a few times, with
pauses in between.

Everything a test needs to change is in Places and Net, set in the test's own
process; nothing here reads the environment, and the root helper takes no paths,
addresses or keys from its caller.
"""
import contextlib
import hashlib
import http.client
import json
import os
import re
import ssl
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

KiB, MiB = 1 << 10, 1 << 20


class Places:
    """Files, in one object so that tests can use scratch copies."""
    signers = "/usr/share/flint/release-signers"     # (flint-backup, from config/release-signers)
    build_info = "/etc/flint/build-info"             # FLINT_BUILD: the image this stick was made from
    seen = "/var/lib/flint/make-stick/newest-release"  # written by root only (flint_make_stick.remember)
    ssh_keygen = "/usr/bin/ssh-keygen"


class Net:
    """Where releases come from. Tests point these at a server of their own."""
    api = "https://api.github.com/repos/Subterfugus/flint/releases/latest"
    # A release file's address, as GitHub's API gives it: this, the release's tag,
    # "/", and the file's name.
    assets = re.compile(r"https://github\.com/Subterfugus/flint/releases/download/[A-Za-z0-9._-]{1,100}/")
    # (scheme, host) of every address that may be opened, redirects included.
    hosts = frozenset({("https", "api.github.com"), ("https", "github.com"),
                       ("https", "objects.githubusercontent.com"),
                       ("https", "release-assets.githubusercontent.com")})
    agent = "Flint"
    timeout = 30                    # seconds without a byte before a connection counts as dropped
    waits = (3, 10, 20, 30, 60, 60, 60)   # pauses before each new try after a dropped connection
    sleep = staticmethod(time.sleep)
    context = None                  # ssl context; None: the system's certificates


IDENTITY, NAMESPACE = "flint-release", "flint-image"
VERSION = re.compile(r"[0-9]{8}-[0-9]{6}")
SHA = re.compile(r"[0-9a-f]{64}")
MANIFEST_NAME = re.compile(r"flint-([0-9]{8}-[0-9]{6})\.manifest")
LIST_LIMIT, SIG_LIMIT, API_LIMIT = 64 * KiB, 16 * KiB, 4 * MiB


class Refused(Exception):
    """Something the person is told about. `code` names the kind of problem."""

    def __init__(self, code, text):
        super().__init__(text)
        self.code = code


class Stopped(Exception):
    """The download was stopped (Cancel, or the stick's side stopped reading)."""


class Limited(OSError):
    """GitHub turns this connection away for now: too many requests (HTTP 403 with
    its rate-limit headers, or 429). Asking again at once doesn't help."""


LIMITED = ("GitHub, where the Flint downloads are, has had too many requests from this internet connection and "
           "turns it away for now. Nothing was written. Try again in an hour.")


NOT_GENUINE = ("What Flint downloaded is not a genuine Flint release, so Flint won't use it. Nothing was written. "
               "Try again later.")
# The signature itself doesn't check out with the keys this stick has. Flint's
# release key can change (it did in December 2026), and a stick learns a new one
# with Flint's updates, so a stick that is behind says this about a genuine release.
NOT_SIGNED = ("The newest Flint isn't signed with a key this copy of Flint knows, so Flint won't use it. Nothing "
              "was written. Flint's release key can change, and this copy may not know the new one yet: install "
              "Flint's updates, then try again. If it still says this after the updates, don't use it.")


# --- The signed list ------------------------------------------------------------------------

class Manifest:
    """A release's list, as tools/release/common.sh (make_release) writes it."""

    def __init__(self, raw):
        self.raw = bytes(raw)
        if len(self.raw) > LIST_LIMIT:
            raise Refused("not-genuine", NOT_GENUINE)
        try:
            text = self.raw.decode("ascii")
        except UnicodeDecodeError:
            raise Refused("not-genuine", NOT_GENUINE) from None
        lines = text.split("\n")
        if lines and lines[-1] == "":
            lines.pop()
        if not lines or lines[0] != "flint-image-manifest 1":
            raise Refused("not-genuine", NOT_GENUINE)
        values, self.parts = {}, []
        for line in lines[1:]:
            name, sep, value = line.partition("=")
            if not sep or not re.fullmatch(r"[a-z0-9_]{1,40}", name) or not value.isprintable():
                raise Refused("not-genuine", NOT_GENUINE)
            if name == "part":
                self.parts.append(value)
            elif name in values:
                raise Refused("not-genuine", NOT_GENUINE)     # (two different answers to one question)
            else:
                values[name] = value
        self.values = values
        self.channel = values.get("channel", "")
        self.version = values.get("version", "")
        self.file = values.get("file", "")
        if self.channel != "release":
            raise Refused("not-release", "What Flint found online is a test version of Flint, not a release. "
                          "Flint only writes releases. Nothing was written.")
        if not VERSION.fullmatch(self.version) or self.file != f"flint-{self.version}.img.zst":
            raise Refused("not-genuine", NOT_GENUINE)
        try:
            self.zst_bytes, self.img_bytes = int(values["zst_bytes"]), int(values["img_bytes"])
            self.zst_sha256, self.img_sha256 = values["zst_sha256"], values["img_sha256"]
        except (KeyError, ValueError):
            raise Refused("not-genuine", NOT_GENUINE) from None
        if (not SHA.fullmatch(self.zst_sha256) or not SHA.fullmatch(self.img_sha256)
                or not 0 < self.zst_bytes < 1 << 40 or not 0 < self.img_bytes < 1 << 42
                or self.img_bytes % 512 or values["zst_bytes"] != str(self.zst_bytes)
                or values["img_bytes"] != str(self.img_bytes)):
            raise Refused("not-genuine", NOT_GENUINE)
        parts = []
        for number, line in enumerate(self.parts, 1):
            fields = line.split(" ")
            if (len(fields) != 3 or fields[0] != f"{self.file}.{number:03d}"
                    or not re.fullmatch(r"[1-9][0-9]{0,11}", fields[1]) or not SHA.fullmatch(fields[2])):
                raise Refused("not-genuine", NOT_GENUINE)
            parts.append((fields[0], int(fields[1]), fields[2]))
        if not parts or sum(p[1] for p in parts) != self.zst_bytes:
            raise Refused("not-genuine", NOT_GENUINE)
        self.parts = parts

    @property
    def name(self):
        return f"flint-{self.version}.manifest"

    def names(self):
        """Every file this release may consist of: nothing else is ever downloaded."""
        return [p[0] for p in self.parts]


def signature_good(raw, signature):
    """Is `raw` signed by one of Flint's release keys? Uses only the keys in
    Places.signers, never anything the caller sent along."""
    try:
        with open(Places.signers, encoding="ascii") as f:
            keys = [line for line in f.read().splitlines() if line.startswith(IDENTITY + " ")]
    except (OSError, UnicodeDecodeError):
        keys = []
    if not keys:
        raise Refused("no-key", "This copy of Flint doesn't know Flint's release key, so it can't check a "
                      "download. An update of Flint brings it.")
    if not signature or len(signature) > SIG_LIMIT:
        return False
    with tempfile.TemporaryDirectory(prefix="flint-release-") as work:
        os.chmod(work, 0o700)
        sig = os.path.join(work, "manifest.sig")
        with open(sig, "wb") as f:
            f.write(bytes(signature))
        try:
            done = subprocess.run([Places.ssh_keygen, "-Y", "verify", "-f", Places.signers, "-I", IDENTITY,
                                   "-n", NAMESPACE, "-s", sig], input=bytes(raw), capture_output=True,
                                  timeout=60, env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C.UTF-8"})
        except (OSError, subprocess.SubprocessError):
            raise Refused("no-key", "Flint can't check downloads right now: its signature checker is missing. "
                          "Restart Flint and try again.") from None
    return done.returncode == 0


def checked(raw, signature):
    """The release list, if it is genuine and a release. Raises Refused if not.
    The signature is checked before anything in the list is believed."""
    if not signature_good(raw, signature):
        raise Refused("not-genuine", NOT_SIGNED)
    return Manifest(raw)


# --- Never back to an older release ------------------------------------------------------------

def read_version(path, key=None):
    """A version (20261216-020946) from a file, or "". key: a NAME=value file."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read(64 * KiB)
    except OSError:
        return ""
    if key is None:
        value = text.strip()
    else:
        found = re.findall(rf"^{key}=[\"']?([^\"'\n]*)", text, re.M)
        value = found[-1].strip() if found else ""
    return value if VERSION.fullmatch(value) else ""


def newest_seen():
    return read_version(Places.seen)


def made_from():
    """The image this stick was made from (build.sh's FLINT_BUILD), or ""."""
    return read_version(Places.build_info, "FLINT_BUILD")


def day(version):
    """20261216-020946 -> 16 December 2026."""
    months = ("January February March April May June July August September October November December").split()
    try:
        return f"{int(version[6:8])} {months[int(version[4:6]) - 1]} {version[:4]}"
    except (ValueError, IndexError):
        return version


def too_old(version):
    """Why this release must not be written (it is older than one already known),
    or "". The same version is fine."""
    seen, own = newest_seen(), made_from()
    if seen and version < seen:
        return (f"The newest Flint online is from {day(version)}, but this stick has already seen a newer one, from "
                f"{day(seen)}. An older one could have known problems, so Flint won't write it. Nothing was written. "
                "Try again later.")
    if own and version < own:
        # (Also a test stick, built after the newest release was published.)
        return (f"The newest Flint online is from {day(version)}, but this stick itself was made from a newer Flint, "
                f"from {day(own)}. Flint never writes an older Flint than its own, so it can make a stick only once "
                "a Flint at least as new as this one is published. Nothing was written.")
    return ""


# --- Opening addresses ---------------------------------------------------------------------------

def allowed(url):
    """May this address be opened? Only the hosts in Net.hosts, only by their scheme."""
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    if parts.username is not None or parts.password is not None or not parts.netloc:
        return False
    return (parts.scheme, parts.netloc.lower()) in Net.hosts


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """Redirects are followed by open_url itself, each one checked first."""

    def redirect_request(self, *_args, **_kwargs):
        return None


def _opener():
    context = Net.context or ssl.create_default_context()
    return urllib.request.build_opener(_NoRedirects, urllib.request.HTTPSHandler(context=context))


FATAL_HTTP = {400, 401, 404, 405, 410, 451}


def open_url(url, start=0, size=None, accept=None):
    """Open an address (following at most 5 checked redirects) from byte `start`.
    Returns the response, positioned at `start`. Raises Refused for an address
    that isn't allowed or a file that isn't there, OSError for what may work on a
    new try."""
    opener = _opener()
    for _ in range(6):
        if not allowed(url):
            raise Refused("bad-address", "Flint was sent to a place it doesn't download from, so it stopped. "
                          "Nothing was written from there. Try again later.")
        request = urllib.request.Request(url, headers={"User-Agent": Net.agent, "Accept-Encoding": "identity"})
        if accept:
            request.add_header("Accept", accept)
        if start:
            request.add_header("Range", f"bytes={start}-")
        try:
            response = opener.open(request, timeout=Net.timeout)
        except urllib.error.HTTPError as e:
            location = e.headers.get("Location") if e.code in (301, 302, 303, 307, 308) else None
            e.close()
            if location:
                url = urllib.parse.urljoin(url, location)
                continue
            if e.code in FATAL_HTTP:
                raise Refused("missing", "A file of the newest Flint isn't there to download. Try again later.") \
                    from None
            if e.code == 429 or e.code == 403 and (e.headers.get("X-RateLimit-Remaining") == "0"
                                                    or e.headers.get("Retry-After")):
                raise Limited(f"HTTP {e.code}: too many requests") from None
            raise OSError(f"HTTP {e.code}") from None
        return _positioned(response, start, size)
    raise Refused("bad-address", "Flint was sent from place to place and gave up. Try again later.")


def _positioned(response, start, size):
    status = response.status
    if status == 206:
        m = re.fullmatch(r"bytes ([0-9]+)-([0-9]+)/([0-9]+|\*)", (response.headers.get("Content-Range") or "").strip())
        if not m or int(m.group(1)) != start or (size is not None and m.group(3) != str(size)):
            response.close()
            raise OSError("the server sent another piece than the one asked for")
        return response
    if status != 200:
        response.close()
        raise OSError(f"HTTP {status}")
    length = response.headers.get("Content-Length")
    if size is not None and length is not None and length != str(size):
        response.close()
        raise OSError("the server sent a file of another size")
    left = start                    # (a server that ignores Range: skip what we have)
    while left:
        block = response.read(min(left, MiB))
        if not block:
            response.close()
            raise OSError("the connection was closed")
        left -= len(block)
    return response


def fetch(url, limit, accept=None):
    """A small file, at most `limit` bytes, with a few tries."""
    for attempt in range(len(Net.waits) + 1):
        try:
            with contextlib.closing(open_url(url, accept=accept)) as response:
                data = response.read(limit + 1)
            if len(data) > limit:
                raise Refused("not-genuine", NOT_GENUINE)
            return data
        except Limited:
            raise Refused("limited", LIMITED) from None
        except (OSError, http.client.HTTPException) as e:
            if attempt >= 2:        # (small files: don't keep the person waiting for minutes)
                raise Refused("offline", "Flint couldn't reach its download page. Check the internet connection "
                              "and try again.") from e
            Net.sleep(Net.waits[attempt])
    raise AssertionError("not reached")


# --- Finding the newest release -------------------------------------------------------------------

class Release:
    def __init__(self, manifest, signature, urls):
        self.manifest, self.signature, self.urls = manifest, signature, urls

    @property
    def version(self):
        return self.manifest.version


def asset_url(asset, name):
    """A release file's address, only if it is exactly what GitHub gives for this
    repository's releases."""
    url = asset.get("browser_download_url") if isinstance(asset, dict) else None
    if not isinstance(url, str):
        return None
    m = Net.assets.match(url)
    if not m or url[m.end():] != name or not allowed(url):
        return None
    return url


def find_release():
    """The newest release, its list checked. Raises Refused."""
    try:
        data = json.loads(fetch(Net.api, API_LIMIT, accept="application/vnd.github+json").decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise Refused("offline", "Flint couldn't read its download page. Try again later.") from None
    assets = {}
    for asset in (data.get("assets") if isinstance(data, dict) else None) or []:
        if isinstance(asset, dict) and isinstance(asset.get("name"), str):
            assets[asset["name"]] = asset
    lists = [n for n in assets if MANIFEST_NAME.fullmatch(n)]
    if len(lists) != 1:
        raise Refused("no-release", "Flint couldn't find a release to download. Try again later.")
    name = lists[0]
    urls = {name: asset_url(assets[name], name), name + ".sig": asset_url(assets.get(name + ".sig"), name + ".sig")}
    if None in urls.values():
        raise Refused("no-release", "Flint couldn't find a complete release to download. Try again later.")
    raw = fetch(urls[name], LIST_LIMIT)
    signature = fetch(urls[name + ".sig"], SIG_LIMIT)
    manifest = checked(raw, signature)
    if manifest.name != name:
        raise Refused("not-genuine", NOT_GENUINE)
    for part, size, _ in manifest.parts:
        asset = assets.get(part)
        url = asset_url(asset, part)
        if url is None or asset.get("size") != size:
            raise Refused("no-release", "Flint couldn't find a complete release to download. Try again later.")
        urls[part] = url
    return Release(manifest, signature, urls)


# --- Downloading the parts, as one stream ---------------------------------------------------------------

def writer(fd):
    """write() for Download: everything into a pipe (the other end is the stick's side)."""
    def write(block):
        view = memoryview(block)
        while len(view):
            view = view[os.write(fd, view):]
    return write


class Download:
    """Downloads the parts the signed list names, in order, and hands every byte
    to write(). A dropped connection goes on from the exact byte it reached.

    write(bytes) may raise anything to stop the download (the stick's side has
    stopped). stopped() is asked often; True ends it with Stopped. waiting(s) is
    told when a new try comes in s seconds (0: going on again)."""

    def __init__(self, release, write, stopped=lambda: False, waiting=lambda seconds: None):
        self.release, self.write, self.stopped, self.waiting = release, write, stopped, waiting
        self.done = 0

    def run(self):
        for name, size, _ in self.release.manifest.parts:
            self.part(self.release.urls[name], size)

    def part(self, url, size):
        got, tries = 0, 0
        while got < size:
            if self.stopped():
                raise Stopped()
            try:
                with contextlib.closing(open_url(url, start=got, size=size)) as response:
                    while got < size:
                        if self.stopped():
                            raise Stopped()
                        block = response.read(min(MiB, size - got))
                        if not block:
                            raise OSError("the connection was closed")
                        self.hand_on(block)
                        got += len(block)
                        if tries:
                            tries = 0
                            self.waiting(0)
            except (OSError, http.client.HTTPException) as e:
                if tries >= len(Net.waits):
                    raise Refused("gave-up", "The download stopped and didn't come back, so Flint stopped. Check "
                                  "the internet connection and try again.") from e
                self.pause(Net.waits[tries])
                tries += 1

    def hand_on(self, block):
        try:
            self.write(block)
        except Exception as e:      # (not a network problem: never retried)
            raise Stopped() from e
        self.done += len(block)

    def pause(self, seconds):
        self.waiting(seconds)
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if self.stopped():
                raise Stopped()
            Net.sleep(min(0.5, max(0, end - time.monotonic())))


# --- The connection, as NetworkManager sees it ------------------------------------------------------------

NM_CONNECTIVITY = {1: "offline", 2: "portal", 3: "limited", 4: "online"}
NM_CONNECTED_SITE = 60
NM_METERED = (1, 3)      # yes, and "probably" (a phone's hotspot)


def network_from_nm(props):
    """NetworkManager's properties (a dict, or None if it couldn't be asked) ->
    {"state": online|portal|limited|offline|unknown, "metered": bool}. (The same
    reading as flint-welcome's welcome_ready.py.)"""
    if not isinstance(props, dict):
        return {"state": "unknown", "metered": False}
    try:
        connectivity = int(props.get("Connectivity", 0))
        nm_state = int(props.get("State", 0))
        metered = int(props.get("Metered", 0)) in NM_METERED
    except (TypeError, ValueError):
        return {"state": "unknown", "metered": False}
    state = NM_CONNECTIVITY.get(connectivity)
    if state is None:
        state = "online" if nm_state >= NM_CONNECTED_SITE else "offline" if nm_state else "unknown"
    return {"state": state, "metered": metered and state != "offline"}


def gb(n):
    """4455583854 -> "4.5 GB" (as sizes are printed on sticks)."""
    value = n / 1e9
    return f"{value:.0f} GB" if value >= 10 else f"{value:.1f} GB" if value >= 1 else f"{max(1, round(n / 1e6))} MB"

