#!/usr/bin/env python3
"""Make a Flint stick (packages/flint-backup: flint_release.py, flint_make_stick.py)
must write exactly a genuine, signed, current Flint release, and nothing else, and
leave a stick that is clearly not a Flint stick whenever something goes wrong.

Needs no root, no stick, no D-Bus and no screen: a throw-away RSA key made here
with ssh-keygen signs a tiny release (a few MiB, zstd, cut into parts), a local
web server plays GitHub (its API, the redirect, the file host; it can cut a
connection, keep failing, send damaged bytes or redirect elsewhere), and a plain
file plays the stick. The real download, signature check, unpacking, writing,
wiping and read-back run on them.

    python3 -B -m unittest tools/test/test_make_stick.py
"""
import contextlib
import hashlib
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import types
import unittest
import zlib
from unittest import mock

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
LIB = os.path.join(ROOT, "packages/flint-backup/root/usr/lib/flint")
sys.path.insert(0, os.path.join(ROOT, "packages/flint-unlock/root/usr/lib/flint"))
sys.path.insert(0, LIB)

TOOLS = all(shutil.which(t) for t in ("ssh-keygen", "zstd"))
if TOOLS:
    import flint_luks as fl                 # noqa: E402
    import flint_make_stick as msk          # noqa: E402
    import flint_release as fr              # noqa: E402
    import flint_sticks as fs               # noqa: E402

MiB = 1 << 20
VERSION = "20270105-101500"
STEM = f"flint-{VERSION}"
FILL = b"\xaa"


def run(*args, data=None):
    return subprocess.run(args, input=data, capture_output=True, check=True)


# --- A release, made and signed here ---------------------------------------------------------------

class Release:
    def __init__(self, folder, key, version=VERSION, channel="release", image_size=6 * MiB, part_size=150_000,
                 corrupt_list=None):
        self.folder, self.version = folder, version
        stem = f"flint-{version}"
        rng = zlib.crc32(version.encode())
        # An image: a first MiB like a disk's start, then some noise and some zeros.
        chunks, n = [], 0
        while n < image_size:
            rng = (rng * 1103515245 + 12345) & 0x7FFFFFFF
            piece = (rng.to_bytes(4, "little") * 16384) if n % (3 * 65536) else os.urandom(65536)
            chunks.append(piece[:65536])
            n += 65536
        self.image = b"".join(chunks)[:image_size]
        img = os.path.join(folder, f"{stem}.img")
        with open(img, "wb") as f:
            f.write(self.image)
        run("zstd", "-q", "-3", "-f", img, "-o", img + ".zst")
        with open(img + ".zst", "rb") as f:
            self.zst = f.read()
        self.parts = []
        for i in range(0, len(self.zst), part_size):
            name = f"{stem}.img.zst.{len(self.parts) + 1:03d}"
            data = self.zst[i:i + part_size]
            with open(os.path.join(folder, name), "wb") as f:
                f.write(data)
            self.parts.append((name, data))
        lines = ["flint-image-manifest 1", f"file={stem}.img.zst", f"channel={channel}", f"version={version}",
                 "git=0000000", "built=2027-01-05T10:15:00Z"]
        lines += [f"part={name} {len(data)} {hashlib.sha256(data).hexdigest()}" for name, data in self.parts]
        lines += [f"zst_bytes={len(self.zst)}", f"zst_sha256={hashlib.sha256(self.zst).hexdigest()}",
                  f"img_bytes={len(self.image)}", f"img_sha256={hashlib.sha256(self.image).hexdigest()}",
                  f"bom={stem}.bom.tsv 10 {'0' * 64}"]
        text = "\n".join(lines) + "\n"
        if corrupt_list:
            text = corrupt_list(text)
        self.manifest = text.encode()
        self.name = f"{stem}.manifest"
        with open(os.path.join(folder, self.name), "wb") as f:
            f.write(self.manifest)
        self.sign(key)

    def sign(self, key):
        path = os.path.join(self.folder, self.name)
        with contextlib.suppress(FileNotFoundError):
            os.unlink(path + ".sig")
        run("ssh-keygen", "-q", "-Y", "sign", "-f", key, "-n", "flint-image", path)
        with open(path + ".sig", "rb") as f:
            self.signature = f.read()

    def files(self):
        found = {self.name: self.manifest, self.name + ".sig": self.signature, "check-flint-image.sh": b"#!/bin/sh\n"}
        found.update(dict(self.parts))
        return found


# --- GitHub, played by a local server --------------------------------------------------------------------

class GitHub:
    def __init__(self):
        self.files, self.extra_assets, self.urls = {}, [], {}
        self.cut = {}           # name -> byte after which the next answer is cut off (once)
        self.fail = {}          # name -> byte from which every answer fails
        self.corrupt = set()    # names whose bytes come out changed
        self.redirect = None    # where /download/ sends to, if not to our own file host
        self.requests = []
        server = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                pass

            def do_GET(self):
                server.requests.append((self.path, self.headers.get("Range"), self.headers.get("User-Agent")))
                if self.path == "/api/latest":
                    return self.send(200, json.dumps(server.api()).encode(), "application/json")
                m = re.fullmatch(r"/download/([^/]+)/([^/?]+)", self.path)
                if m:
                    where = server.redirect or f"{server.base}/blob/{m.group(2)}?token=1"
                    self.send_response(302)
                    self.send_header("Location", where)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return None
                m = re.fullmatch(r"/blob/([^/?]+)\?token=1", self.path)
                if not m or m.group(1) not in server.files:
                    return self.send(404, b"no")
                return self.blob(m.group(1))

            def send(self, code, body, kind="application/octet-stream"):
                self.send_response(code)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def blob(self, name):
                data = server.files[name]
                if name in server.corrupt:
                    data = data[:100] + bytes([data[100] ^ 1]) + data[101:]
                start = 0
                wanted = self.headers.get("Range")
                if wanted:
                    start = int(re.fullmatch(r"bytes=(\d+)-", wanted).group(1))
                if name in server.fail and start >= server.fail[name]:
                    return self.send(500, b"broken")
                body = data[start:]
                self.send_response(206 if wanted else 200)
                if wanted:
                    self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                stop = None
                if name in server.cut and start < server.cut[name]:
                    stop = server.cut.pop(name) - start
                elif name in server.fail:
                    stop = server.fail[name] - start
                if stop is not None:
                    self.wfile.write(body[:stop])
                    self.wfile.flush()
                    self.close_connection = True
                    with contextlib.suppress(OSError):
                        self.connection.shutdown(2)
                    return None
                self.wfile.write(body)
                return None

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.host = f"127.0.0.1:{self.httpd.server_address[1]}"
        self.base = f"http://{self.host}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def api(self):
        assets = [{"name": n, "size": len(d), "browser_download_url": self.urls.get(n, f"{self.base}/download/t1/{n}")}
                  for n, d in self.files.items()]
        return {"tag_name": "t1", "assets": assets + self.extra_assets}

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


# --- The stick, played by a file -----------------------------------------------------------------------

class FileStick(msk.Target if TOOLS else object):
    def __init__(self, path, size):
        with open(path, "wb") as f:
            f.write(FILL * size)
        self.path, self.size, self.sector = path, size, 512
        self.fd = self.reader = None
        self.disk = types.SimpleNamespace(name="filestick")
        self.writes = []
        self.swap_after = None      # bytes written, after which "another stick" is there
        self.swapped = False
        self.lies = False           # gives back other data than was written

    def contents(self):
        with open(self.path, "rb") as f:
            return f.read()

    def check(self):
        self.quick()

    def open(self):
        self.check()
        self.fd = os.open(self.path, os.O_WRONLY)
        self.reader = os.open(self.path, os.O_RDONLY)

    def quick(self):
        if self.swapped:
            raise fs.Problem("gone", "The stick was unplugged or changed. Nothing more was written to it.")

    def write(self, offset, data):
        self.quick()
        self.writes.append((offset, len(data)))
        super().write(offset, data)
        if self.swap_after is not None and sum(n for _, n in self.writes) >= self.swap_after and not self.swapped:
            self.swapped, self.swapped_at = True, len(self.writes)

    def flush(self):
        os.fsync(self.fd)

    def read_into(self, offset, buf, length):
        n = super().read_into(offset, buf, length)
        if self.lies and offset <= 3 * MiB < offset + n:
            buf[3 * MiB - offset] ^= 0x40
        return n

    def power_off(self):
        return False


@unittest.skipUnless(TOOLS, "needs ssh-keygen and zstd")
class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="flint-make-stick-test-")
        cls.key, cls.other = os.path.join(cls.tmp, "key"), os.path.join(cls.tmp, "other")
        for key in (cls.key, cls.other):
            run("ssh-keygen", "-q", "-t", "rsa", "-b", "2048", "-N", "", "-C", "test", "-f", key)
        with open(cls.key + ".pub", encoding="ascii") as f:
            public = " ".join(f.read().split()[:2])
        cls.signers = os.path.join(cls.tmp, "release-signers")
        with open(cls.signers, "w", encoding="ascii") as f:
            f.write(f"# test key\nflint-release namespaces=\"flint-image\" {public}\n")
        cls.release = Release(cls.mkdir("good"), cls.key)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @classmethod
    def mkdir(cls, name):
        path = tempfile.mkdtemp(prefix=name + "-", dir=cls.tmp)
        return path

    def setUp(self):
        self.gh = GitHub()
        self.addCleanup(self.gh.close)
        self.serve(self.release)
        self.work = self.mkdir("case")
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        for obj, name, value in (
                (fr.Places, "signers", self.signers), (fr.Places, "ssh_keygen", shutil.which("ssh-keygen")),
                (fr.Places, "seen", os.path.join(self.work, "state", "newest-release")),
                (fr.Places, "build_info", os.path.join(self.work, "build-info")),
                (fr.Net, "api", f"{self.gh.base}/api/latest"),
                (fr.Net, "assets", re.compile(re.escape(self.gh.base) + r"/download/[A-Za-z0-9._-]{1,100}/")),
                (fr.Net, "hosts", frozenset({("http", self.gh.host)})),
                (fr.Net, "waits", (0, 0, 0)), (fr.Net, "sleep", staticmethod(lambda s: None)),
                (fr.Net, "timeout", 5),
                (msk.Paths, "zstd", ["zstd", "-dcq"]), (msk.Paths, "first_byte", 20), (msk.Paths, "quiet_for", 20),
                (msk, "BLOCK", 256 * 1024), (msk, "busy", lambda: "")):
            stack.enter_context(mock.patch.object(obj, name, value))
        stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
        with open(fr.Places.build_info, "w", encoding="utf-8") as f:
            f.write("FLINT_DEV=0\nFLINT_BUILD=20261216-020946\n")

    def serve(self, release):
        self.gh.files = release.files()

    def stick(self, size=16 * MiB):
        return FileStick(os.path.join(self.work, "stick.img"), size)

    def make(self, stick, raw=None, signature=None, release=None):
        """The window's download and the service's writing, joined by a pipe as on
        a stick. Returns (what make() returned or raised, what the download raised)."""
        release = release or fr.find_release()
        r, w = os.pipe()
        result = {}

        def download():
            try:
                fr.Download(release, fr.writer(w)).run()
            except BaseException as e:      # noqa: B036 (reported to the test)
                result["download"] = e
            finally:
                os.close(w)
        thread = threading.Thread(target=download)
        thread.start()
        try:
            out = msk.make(fs.Job(), stick, release.manifest.raw if raw is None else raw,
                           release.signature if signature is None else signature, r)
        except Exception as e:              # noqa: BLE001
            out = e
        finally:
            os.close(r)
            thread.join(30)
        return out, result.get("download")

    def assertWiped(self, stick, image_bytes=None):
        data = stick.contents()
        self.assertEqual(data[:msk.HEAD], bytes(msk.HEAD), "the stick's start wasn't wiped")
        self.assertEqual(data[-msk.HEAD:], bytes(msk.HEAD), "the stick's end wasn't wiped")
        if image_bytes:
            self.assertEqual(data[image_bytes - msk.HEAD:image_bytes], bytes(msk.HEAD),
                             "the image's spare partition table wasn't wiped")

    def assertUntouched(self, stick):
        self.assertEqual(stick.writes, [])
        self.assertEqual(stick.contents(), FILL * stick.size)


class GoodRelease(Base):
    def test_good_release_end_to_end(self):
        stick = self.stick()
        out, download = self.make(stick)
        self.assertIsNone(download)
        self.assertEqual(out, {"version": VERSION, "switched_off": False})
        data = stick.contents()
        image = self.release.image
        self.assertEqual(data[:len(image)], image, "the stick doesn't hold the image")
        self.assertEqual(data[-msk.HEAD:], bytes(msk.HEAD), "the mark for sleep was left behind")
        self.assertEqual(data[len(image):-msk.HEAD], FILL * (stick.size - len(image) - msk.HEAD))
        # The image's start is written last, after every check passed.
        head = [i for i, (offset, n) in enumerate(stick.writes) if offset == 0 and n == msk.HEAD]
        self.assertEqual(len(head), 2, stick.writes[:3])
        self.assertTrue(all(offset >= msk.HEAD or offset == 0 for offset, _ in stick.writes))
        self.assertEqual(fr.newest_seen(), VERSION, "the release isn't remembered")
        # Only GitHub's addresses, only what the list names, a plain User-Agent.
        asked = [p for p, _, _ in self.gh.requests]
        self.assertNotIn("/download/t1/check-flint-image.sh", asked)
        self.assertTrue(all(agent == "Flint" for _, _, agent in self.gh.requests))

    def test_resume_after_a_cut_gives_the_same_stick(self):
        name, data = self.release.parts[1]
        self.gh.cut[name] = 70_001
        stick = self.stick()
        out, download = self.make(stick)
        self.assertIsNone(download)
        self.assertEqual(out["version"], VERSION)
        self.assertEqual(stick.contents()[:len(self.release.image)], self.release.image)
        ranges = [rng for path, rng, _ in self.gh.requests if path.startswith(f"/blob/{name}")]
        self.assertIn("bytes=70001-", ranges, "the download didn't go on from the exact byte it reached")

    def test_equal_version_is_fine(self):
        os.makedirs(os.path.dirname(fr.Places.seen))
        with open(fr.Places.seen, "w", encoding="utf-8") as f:
            f.write(VERSION + "\n")
        with open(fr.Places.build_info, "w", encoding="utf-8") as f:
            f.write(f"FLINT_BUILD={VERSION}\n")
        out, _ = self.make(self.stick())
        self.assertEqual(out["version"], VERSION)


class NotGenuine(Base):
    def test_tampered_list_is_refused(self):
        release = fr.find_release()
        raw = release.manifest.raw.replace(b"git=0000000", b"git=0000001")
        stick = self.stick()
        out, _ = self.make(stick, raw=raw, release=release)
        self.assertIsInstance(out, fs.Problem)
        self.assertEqual(out.code, "not-genuine")
        self.assertUntouched(stick)
        # And the window doesn't take it either.
        self.gh.files[self.release.name] = raw
        with self.assertRaises(fr.Refused) as e:
            fr.find_release()
        self.assertEqual(e.exception.code, "not-genuine")

    def test_signed_by_another_key_is_refused(self):
        other = Release(self.mkdir("other"), self.other)
        self.serve(other)
        with self.assertRaises(fr.Refused) as e:
            fr.find_release()
        self.assertEqual(e.exception.code, "not-genuine")
        self.serve(self.release)
        release = fr.find_release()
        stick = self.stick()
        out, _ = self.make(stick, raw=other.manifest, signature=other.signature, release=release)
        self.assertEqual(getattr(out, "code", None), "not-genuine")
        self.assertUntouched(stick)

    def test_test_build_is_refused(self):
        dev = Release(self.mkdir("dev"), self.key, channel="dev", version="20270106-000000")
        self.serve(dev)
        with self.assertRaises(fr.Refused) as e:
            fr.find_release()
        self.assertEqual(e.exception.code, "not-release")
        self.serve(self.release)
        stick = self.stick()
        out, _ = self.make(stick, raw=dev.manifest, signature=dev.signature)
        self.assertEqual(getattr(out, "code", None), "not-release")
        self.assertUntouched(stick)

    def test_no_key_no_check(self):
        with open(fr.Places.signers, "w", encoding="ascii") as f:
            f.write("# no key yet\n")
        try:
            with self.assertRaises(fr.Refused) as e:
                fr.find_release()
            self.assertEqual(e.exception.code, "no-key")
        finally:
            with open(fr.Places.signers, "w", encoding="ascii") as f, open(self.key + ".pub", encoding="ascii") as k:
                f.write("flint-release namespaces=\"flint-image\" " + " ".join(k.read().split()[:2]) + "\n")

    def test_names_with_unexpected_characters(self):
        def bad(text):
            return text.replace(f"part={STEM}.img.zst.002", f"part={STEM}.img.zst.002/../x")
        release = Release(self.mkdir("names"), self.key, corrupt_list=bad)
        with self.assertRaises(fr.Refused):
            fr.checked(release.manifest, release.signature)
        for change in ((f"file={STEM}.img.zst", f"file={STEM}.img.zst;rm"), ("version=", "version=x"),
                       ("img_bytes=", "img_bytes=1"), ("zst_bytes=", "zst_bytes=9")):
            r = Release(self.mkdir("names"), self.key, corrupt_list=lambda t, c=change: t.replace(*c, 1))
            with self.assertRaises(fr.Refused, msg=change):
                fr.checked(r.manifest, r.signature)

    def test_only_what_the_list_names_is_downloaded(self):
        # An asset that the signed list doesn't name is never asked for, even with a
        # name like a part's.
        extra = f"{STEM}.img.zst.{len(self.release.parts) + 1:03d}"
        self.gh.files[extra] = b"x" * 1000
        out, _ = self.make(self.stick())
        self.assertEqual(out["version"], VERSION)
        self.assertFalse([p for p, _, _ in self.gh.requests if extra in p])
        # A part missing from the release page: nothing is downloaded at all.
        del self.gh.files[extra]
        del self.gh.files[self.release.parts[0][0]]
        with self.assertRaises(fr.Refused) as e:
            fr.find_release()
        self.assertEqual(e.exception.code, "no-release")

    def test_address_of_another_repository_is_refused(self):
        name = self.release.parts[0][0]
        self.gh.urls[name] = f"{self.gh.base}/elsewhere/{name}"
        with self.assertRaises(fr.Refused) as e:
            fr.find_release()
        self.assertEqual(e.exception.code, "no-release")
        self.gh.urls[name] = f"{self.gh.base}/download/t1/{name}?x=1"
        with self.assertRaises(fr.Refused):
            fr.find_release()

    def test_redirect_to_another_host_or_plain_http_is_refused(self):
        release = fr.find_release()
        port = self.gh.host.split(":")[1]
        for where in (f"http://localhost:{port}/blob/x?token=1", "https://example.invalid/blob/x",
                      f"ftp://{self.gh.host}/blob/x"):
            self.gh.redirect = where
            self.gh.requests.clear()
            stick = self.stick()
            out, download = self.make(stick, release=release)
            self.assertIsInstance(download, fr.Refused, where)
            self.assertEqual(download.code, "bad-address")
            self.assertEqual(getattr(out, "code", None), "no-download", where)
            self.assertUntouched(stick)
            self.assertFalse([p for p, _, _ in self.gh.requests if p.startswith("/blob/")])
        self.assertFalse(fr.allowed("https://github.com/x"))       # (only what Net.hosts names)
        self.assertFalse(fr.allowed("http://user:pw@" + self.gh.host + "/"))


class Failures(Base):
    def test_damaged_part_stops_and_wipes(self):
        name = self.release.parts[2][0]
        self.gh.corrupt.add(name)
        stick = self.stick()
        out, download = self.make(stick)
        self.assertEqual(getattr(out, "code", None), "damaged")
        self.assertIsInstance(download, fr.Stopped)
        self.assertWiped(stick, len(self.release.image))
        # The image's start (with its partition tables) never reached the stick.
        self.assertFalse([w for w in stick.writes if w[0] == 0 and w[1] != msk.HEAD])

    def test_wrong_hash_in_the_list_stops_and_wipes(self):
        def wrong(text):
            return re.sub(r"^(part=\S+\.002 \d+ )[0-9a-f]{64}$", lambda m: m.group(1) + "f" * 64, text, flags=re.M)
        release = Release(self.mkdir("wrong"), self.key, corrupt_list=wrong, version="20270105-101501")
        self.serve(release)
        stick = self.stick()
        out, _ = self.make(stick)
        self.assertEqual(getattr(out, "code", None), "damaged")
        self.assertWiped(stick, len(release.image))

    def test_whole_download_or_image_not_as_listed_stops_and_wipes(self):
        """The parts are fine, but the whole download, or what it unpacks to, isn't
        what the list says: known only at the very end, after most was written."""
        changes = (lambda t: re.sub(r"^zst_sha256=.*$", "zst_sha256=" + "0" * 64, t, flags=re.M),
                   lambda t: re.sub(r"^img_sha256=.*$", "img_sha256=" + "0" * 64, t, flags=re.M),
                   lambda t: re.sub(r"^img_bytes=(\d+)$", lambda m: f"img_bytes={int(m.group(1)) + 512}", t,
                                    flags=re.M))
        for n, change in enumerate(changes):
            release = Release(self.mkdir("whole"), self.key, corrupt_list=change, version=f"20270105-10160{n}")
            self.serve(release)
            stick = self.stick()
            out, _ = self.make(stick)
            self.assertEqual(getattr(out, "code", None), "damaged", n)
            self.assertWiped(stick, int(re.search(rb"^img_bytes=(\d+)$", release.manifest, re.M).group(1)))
            self.assertEqual([w for w in stick.writes if w[0] == 0], [(0, msk.HEAD)] * 2, n)

    def test_server_keeps_failing_gives_up_and_wipes(self):
        name = self.release.parts[2][0]
        self.gh.fail[name] = 20_000
        stick = self.stick()
        out, download = self.make(stick)
        self.assertIsInstance(download, fr.Refused)
        self.assertEqual(download.code, "gave-up")
        self.assertEqual(getattr(out, "code", None), "short")
        self.assertWiped(stick, len(self.release.image))
        tries = [r for p, r, _ in self.gh.requests if p.startswith(f"/blob/{name}")]
        self.assertEqual(len(tries), len(fr.Net.waits) + 1, tries)

    def test_nothing_is_erased_before_the_download_begins(self):
        self.gh.fail[self.release.parts[0][0]] = 0
        stick = self.stick()
        out, download = self.make(stick)
        self.assertEqual(getattr(download, "code", None), "gave-up")
        self.assertEqual(getattr(out, "code", None), "no-download")
        self.assertUntouched(stick)

    def test_older_release_than_remembered_is_refused(self):
        os.makedirs(os.path.dirname(fr.Places.seen))
        with open(fr.Places.seen, "w", encoding="utf-8") as f:
            f.write("20270201-000000\n")
        self.assertIn("newer one", fr.too_old(VERSION))
        stick = self.stick()
        out, _ = self.make(stick)
        self.assertEqual(getattr(out, "code", None), "older")
        self.assertUntouched(stick)
        self.assertEqual(fr.newest_seen(), "20270201-000000")

    def test_older_release_than_this_stick_is_refused(self):
        with open(fr.Places.build_info, "w", encoding="utf-8") as f:
            f.write("FLINT_DEV=0\nFLINT_BUILD=20270301-000000\n")
        stick = self.stick()
        out, _ = self.make(stick)
        self.assertEqual(getattr(out, "code", None), "older")
        self.assertUntouched(stick)

    def test_newer_release_is_remembered_even_when_writing_fails(self):
        stick = self.stick(size=4 * MiB)
        out, _ = self.make(stick)
        self.assertEqual(getattr(out, "code", None), "too-small")
        self.assertEqual(fr.newest_seen(), VERSION)

    def test_stick_too_small(self):
        stick = self.stick(size=4 * MiB)
        out, _ = self.make(stick)
        self.assertEqual(out.code, "too-small")
        self.assertIn("6 MB just to be written", str(out))
        self.assertIn("at least 32 GB", str(out))
        self.assertUntouched(stick)

    def test_stick_swapped_right_before_a_write(self):
        stick = self.stick()
        stick.swap_after = 3 * msk.HEAD + 4096 + 2 * MiB    # (the first wipe and the mark: 3 MiB and 4 KiB)
        out, _ = self.make(stick)
        self.assertEqual(getattr(out, "code", None), "gone")
        # Not one write after the swap, not even the wipe: it may be another stick now.
        self.assertEqual(len(stick.writes), stick.swapped_at)
        data = stick.contents()
        image_bytes = len(self.release.image)
        end = max(offset + n for offset, n in stick.writes[4:])
        self.assertLess(end, image_bytes - msk.HEAD)
        self.assertEqual(data[end:image_bytes - msk.HEAD], FILL * (image_bytes - msk.HEAD - end))
        self.assertEqual(data[:msk.HEAD], bytes(msk.HEAD))  # (zeroed at the beginning, never the image's start)

    def test_read_back_catches_a_stick_that_lies(self):
        stick = self.stick()
        stick.lies = True
        out, _ = self.make(stick)
        self.assertEqual(getattr(out, "code", None), "bad-stick")
        self.assertWiped(stick, len(self.release.image))

    def test_cancel_wipes(self):
        stick = self.stick()
        job = fs.Job()
        release = fr.find_release()
        r, w = os.pipe()
        sent = []

        def write(block):
            sent.append(len(block))
            if sum(sent) > 300_000:
                job.cancel()
            fr.writer(w)(block)

        def download():
            with contextlib.suppress(BaseException):
                fr.Download(release, write).run()
            os.close(w)
        thread = threading.Thread(target=download)
        thread.start()
        try:
            with self.assertRaises(fs.Cancelled):
                msk.make(job, stick, release.manifest.raw, release.signature, r)
        finally:
            os.close(r)
            thread.join(30)
        self.assertWiped(stick, len(self.release.image))


@unittest.skipUnless(TOOLS, "needs ssh-keygen and zstd")
class Words(unittest.TestCase):
    def disk(self, name="sdb", model="SanDisk Ultra", size=32_000_000_000):
        return types.SimpleNamespace(name=name, model=model, size=size)

    def test_sticks_are_described_with_every_name(self):
        self.assertEqual(msk.describe(self.disk(), ["BACKUP", "", "PHOTOS"]),
                         "“BACKUP”, “PHOTOS” and a part without a name – SanDisk Ultra, 32 GB USB stick")
        self.assertEqual(msk.describe(self.disk("mmcblk0", "SD card", 64_000_000_000), []), "Empty – 64 GB SD card")
        alike = msk.describe(self.disk(), ["BACKUP"]) == msk.describe(self.disk("sdc"), ["BACKUP"])
        self.assertTrue(alike, "two sticks that look the same must be described the same")
        self.assertNotEqual(msk.describe(self.disk(), ["BACKUP"]),
                            msk.describe(self.disk("sdc", "Kingston DataTraveler"), ["BACKUP"]))

    def test_connection_as_networkmanager_says(self):
        self.assertEqual(fr.network_from_nm({"Connectivity": 2, "State": 70, "Metered": 0})["state"], "portal")
        self.assertTrue(fr.network_from_nm({"Connectivity": 4, "State": 70, "Metered": 3})["metered"])
        self.assertFalse(fr.network_from_nm({"Connectivity": 1, "State": 20, "Metered": 1})["metered"])
        self.assertEqual(fr.network_from_nm(None)["state"], "unknown")

    def test_root_side_takes_nothing_from_its_caller_or_the_environment(self):
        """Test hooks are objects set in the test's own process: the programs that
        run as root read no environment variable, and take no path, address or
        rule for the stick from the window."""
        for name in ("flint_make_stick.py", "flint-make-stickd", "flint_release.py"):
            with open(os.path.join(LIB, name), encoding="utf-8") as f:
                code = f.read()
            for word in ("os.environ", "getenv", "sys.argv"):
                self.assertNotIn(word, code, f"{name} reads {word}")
        with open(os.path.join(LIB, "flint-make-stickd"), encoding="utf-8") as f:
            code = f.read()
        signature = re.search(r'def Start\(self, ([^)]*)\)', code).group(1)
        self.assertEqual(signature, "ident, token, manifest, signature, data, sender, reply, error")
        self.assertNotIn("Paths.", code.replace("fs.Paths.work", ""))
        self.assertNotIn("Places.", code)

    def test_files_never_opens_a_new_stick(self):
        """The parts of a freshly written stick carry the names build.sh gives
        them; 91-flint-backup.rules must hide exactly those from Files, so
        nothing opens or mounts the new stick after it is written."""
        with open(os.path.join(ROOT, "build.sh"), encoding="utf-8") as f:
            build = f.read()
        made = set(re.findall(r'^mkfs\.vfat .*-n (\S+)', build, re.M))
        made |= set(re.findall(r'^mkfs\.ext4 .*-L (\S+)', build, re.M))
        made |= set(re.findall(r'--label (\S+) ', build))
        self.assertEqual(made, {"FLINT-EFI", "flint-boot", "flint-root"})
        with open(os.path.join(ROOT, "packages/flint-backup/root/usr/lib/udev/rules.d/91-flint-backup.rules"),
                  encoding="utf-8") as f:
            rules = f.read().replace("\\\n", " ")
        hidden = re.search(r'ENV\{ID_FS_LABEL\}=="([^"]+)", ENV\{UDISKS_IGNORE\}="1"', rules)
        self.assertIsNotNone(hidden, "91-flint-backup.rules no longer hides other Flint sticks from Files")
        self.assertEqual(set(hidden.group(1).split("|")), made)


if __name__ == "__main__":
    unittest.main()
