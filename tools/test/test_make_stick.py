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
import errno
import fcntl
import hashlib
import http.server
import importlib.machinery
import importlib.util
import io
import json
import mmap
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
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
        self.api_answer = None  # (status, headers): the API answers that instead
        self.no_range = set()   # names whose file host ignores Range and sends it all (200)
        self.requests = []
        self.answers = []       # (path, status) of every file the file host sent
        server = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_):
                pass

            def do_GET(self):
                server.requests.append((self.path, self.headers.get("Range"), self.headers.get("User-Agent")))
                if self.path == "/api/latest":
                    if server.api_answer:
                        status, headers = server.api_answer
                        self.send_response(status)
                        for key, value in headers.items():
                            self.send_header(key, value)
                        self.send_header("Content-Length", "2")
                        self.end_headers()
                        self.wfile.write(b"no")
                        return None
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
                if wanted and name in server.no_range:
                    wanted = None       # (a server that doesn't do Range: all of it, from byte 0)
                if wanted:
                    start = int(re.fullmatch(r"bytes=(\d+)-", wanted).group(1))
                server.answers.append((name, 206 if wanted else 200))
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

def direct_io_works():
    """Can files here be opened with O_DIRECT (as the real Target opens a stick)?
    ext4 and btrfs can; tmpfs only since Linux 6.6."""
    with tempfile.NamedTemporaryFile() as f:
        f.write(bytes(4096))
        f.flush()
        try:
            os.close(os.open(f.name, os.O_RDONLY | os.O_DIRECT))
            return True
        except OSError:
            return False


DIRECT = direct_io_works()


class FileStick(msk.Target if TOOLS else object):
    """The real Target (its opening, writing straight to the "stick", flushing and
    reading back), on a plain file: only what needs a real disk (its number from
    the kernel, flint_sticks' checks) is played here."""
    if TOOLS and not DIRECT:
        WRITE, READ = msk.Target.WRITE & ~os.O_DIRECT, msk.Target.READ & ~os.O_DIRECT

    def __init__(self, path, size, sector=512):
        with open(path, "wb") as f:
            f.write(FILL * size)
        super().__init__(types.SimpleNamespace(name="filestick", path=path, size=size, sector=sector,
                                               sys="/nonexistent/filestick"))
        self.path = path
        self.writes = []            # every write Flint tried, even one refused
        self.swap_after = None      # bytes written, after which "another stick" is there
        self.swapped = False
        self.swapped_at = None
        self.lies = False           # gives back other data than was written
        self.wrap = None            # a fake stick: really holds only this much, and goes round
        self.on_write = None        # called with (offset, data) before each write

    def contents(self):
        with open(self.path, "rb") as f:
            return f.read()

    def check(self):
        self.quick()

    def ours(self, fd):
        pass                        # (a file has no number from the kernel)

    def quick(self):
        if self.swapped:
            raise fs.Problem("gone", msk.GONE)

    def write(self, offset, data):
        self.writes.append((offset, len(data)))     # (recorded before anything is checked)
        if self.on_write:
            self.on_write(offset, data)
        self.quick()
        if self.wrap:
            view = memoryview(data)
            while len(view):
                at = offset % self.wrap
                n = min(len(view), self.wrap - at)
                super().write(at, view[:n])
                offset, view = offset + n, view[n:]
        else:
            super().write(offset, data)
        if self.swap_after is not None and sum(n for _, n in self.writes) >= self.swap_after and not self.swapped:
            self.swapped, self.swapped_at = True, len(self.writes)

    def read_into(self, offset, buf, length):
        if self.wrap:
            offset %= self.wrap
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

    def make(self, stick, raw=None, signature=None, release=None, job=None, before=None):
        """The window's download and the service's writing, joined by a pipe as on
        a stick. Returns (what make() returned or raised, what the download raised).
        before(): called in the download's thread before its first byte."""
        release = release or fr.find_release()
        r, w = os.pipe()
        result = {}

        def download():
            try:
                if before:
                    before()
                fr.Download(release, fr.writer(w)).run()
            except BaseException as e:      # noqa: B036 (reported to the test)
                result["download"] = e
            finally:
                os.close(w)
        thread = threading.Thread(target=download)
        thread.start()
        try:
            out = msk.make(job or fs.Job(), stick, release.manifest.raw if raw is None else raw,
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

    def two_keys(self, first, second):
        """Places.signers with two keys, as config/release-signers has during a change
        of keys: the old one first, the current one last."""
        lines = []
        for key in (first, second):
            with open(key + ".pub", encoding="ascii") as f:
                lines.append("flint-release namespaces=\"flint-image\" " + " ".join(f.read().split()[:2]))
        path = os.path.join(self.work, "two-signers")
        with open(path, "w", encoding="ascii") as f:
            f.write("# old key\n" + lines[0] + "\n# current key\n" + lines[1] + "\n")
        return mock.patch.object(fr.Places, "signers", path)

    def test_signed_by_either_of_two_keys_is_written(self):
        # The current key signs the new release, and the old key's release stays genuine.
        for first, second in ((self.key, self.other), (self.other, self.key)):
            with self.two_keys(first, second):
                self.assertEqual(fr.find_release().manifest.version, VERSION)
                stick = self.stick()
                out, download = self.make(stick)
                self.assertIsNone(download)
                self.assertEqual(out["version"], VERSION, (first, second))
                self.assertEqual(stick.contents()[:len(self.release.image)], self.release.image)

    def test_unknown_key_says_to_update_first(self):
        # A release signed with a key this stick doesn't have yet: firm, but it says
        # what helps when the stick is only behind (the release key can change).
        other = Release(self.mkdir("newkey"), self.other)
        self.serve(other)
        with self.assertRaises(fr.Refused) as e:
            fr.find_release()
        self.assertEqual(e.exception.code, "not-genuine")
        for words in ("won't use it", "Nothing was written", "install Flint's updates", "don't use it"):
            self.assertIn(words, str(e.exception))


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
        with mock.patch.object(msk.Writer, "wipe", autospec=True, side_effect=msk.Writer.wipe) as wipe:
            out, _ = self.make(stick)
        self.assertEqual(getattr(out, "code", None), "gone")
        self.assertEqual(out.left, "unusable")
        # Not one write even tried after the swap, and no wipe: it may be another stick now.
        wipe.assert_not_called()
        self.assertIsNotNone(stick.swapped_at)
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
        self.assertEqual(out.left, "wiped")

    def test_fake_stick_that_goes_round_is_caught(self):
        """A fake stick that holds 12 MiB but says 16: the random block written
        behind the image lands inside it and is written over. The image itself
        reads back fine; the block doesn't (review, minor 7)."""
        stick = self.stick()
        stick.wrap = 12 * MiB
        out, _ = self.make(stick)
        self.assertEqual(getattr(out, "code", None), "bad-stick")
        self.assertEqual(stick.contents()[:msk.HEAD], bytes(msk.HEAD), "the fake stick's start wasn't wiped")

    def test_zstd_that_cannot_run_is_not_a_damaged_download(self):
        with mock.patch.object(msk.Paths, "zstd", ["sh", "-c", "echo 'setpriv: setresuid failed' >&2; exit 127"]):
            stick = self.stick()
            out, _ = self.make(stick)
        self.assertEqual(getattr(out, "code", None), "unpack-failed")
        self.assertEqual(out.left, "wiped")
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
            with self.assertRaises(fs.Cancelled) as e:
                msk.make(job, stick, release.manifest.raw, release.signature, r)
        finally:
            os.close(r)
            thread.join(30)
        self.assertWiped(stick, len(self.release.image))
        self.assertEqual(e.exception.left, "wiped")


class Sleep(Base):
    """A stick swapped while the PC sleeps must never be written to (review S1, S2)."""

    def test_sleep_while_waiting_for_the_download_stops_before_any_write(self):
        job = fs.Job()

        def sleep():
            job.before_sleep()
            time.sleep(0.3)
            job.after_wake()
            time.sleep(1.2)         # (the stick's side has looked at least once meanwhile)
        stick = self.stick()
        out, _ = self.make(stick, job=job, before=sleep)
        self.assertEqual(getattr(out, "code", None), "slept")
        self.assertEqual(out.left, "untouched")
        self.assertUntouched(stick)

    def test_sleep_nobody_announced_is_noticed_too(self):
        clock = [0.0]
        with mock.patch.object(fs.Job, "sleep_seconds", staticmethod(lambda: clock[0])):
            job = fs.Job()

            def sleep():
                clock[0] = 45.0     # (CLOCK_BOOTTIME moved on, CLOCK_MONOTONIC didn't)
                time.sleep(1.2)
            stick = self.stick()
            out, _ = self.make(stick, job=job, before=sleep)
        self.assertEqual(getattr(out, "code", None), "slept")
        self.assertUntouched(stick)

    def test_sleep_while_a_backup_goes_first(self):
        clock, answers = [0.0], ["backup"] * 3

        def busy():
            if answers:
                answers.pop()
                clock[0] = 30.0
                return "backup"
            return ""
        with mock.patch.object(fs.Job, "sleep_seconds", staticmethod(lambda: clock[0])), \
                mock.patch.object(msk, "busy", busy):
            job = fs.Job()
            stick = self.stick()
            out, _ = self.make(stick, job=job)
        self.assertEqual(getattr(out, "code", None), "slept")
        self.assertUntouched(stick)

    def sleep_while_writing(self, swap):
        """Sleep once 400 kB of the download went through: the same stick, or
        (swap) one whose random block isn't Flint's."""
        job, stick, release = fs.Job(), self.stick(), fr.find_release()
        r, w = os.pipe()
        sent, seen = [], {}

        def write(block):
            sent.append(len(block))
            if sum(sent) > 400_000 and "writes" not in seen:
                job.before_sleep()
                self.assertIsInstance(job.watch, msk.Marker)
                if swap:
                    with open(stick.path, "r+b") as f:
                        f.seek(job.watch.at)
                        f.write(os.urandom(4096))
                job.after_wake()
                seen["writes"] = len(stick.writes)
            fr.writer(w)(block)

        def download():
            with contextlib.suppress(BaseException):
                fr.Download(release, write).run()
            os.close(w)
        thread = threading.Thread(target=download)
        thread.start()
        try:
            try:
                out = msk.make(job, stick, release.manifest.raw, release.signature, r)
            except Exception as e:      # noqa: BLE001
                out = e
        finally:
            os.close(r)
            thread.join(30)
        return out, stick, seen["writes"]

    def test_sleep_while_writing_the_same_stick_goes_on(self):
        out, stick, _ = self.sleep_while_writing(swap=False)
        self.assertEqual(out["version"], VERSION)
        self.assertEqual(stick.contents()[:len(self.release.image)], self.release.image)

    def test_sleep_while_writing_another_stick_gets_nothing_more(self):
        with mock.patch.object(msk.Writer, "wipe", autospec=True, side_effect=msk.Writer.wipe) as wipe:
            out, stick, writes = self.sleep_while_writing(swap=True)
        self.assertEqual(getattr(out, "code", None), "slept")
        self.assertEqual(out.left, "unusable")
        self.assertEqual(len(stick.writes), writes, "something was written after waking")
        wipe.assert_not_called()

    def test_a_write_unfinished_at_sleep_means_no_trust_after_it(self):
        stick = self.stick()
        stick.open()
        self.addCleanup(stick.close)
        marker = msk.Marker(stick, stick.size - msk.HEAD)
        stick.write(marker.at, marker.value)
        self.assertTrue(marker.same())
        marker.freeze(sure=True)
        self.assertTrue(marker.thaw())
        marker.freeze(sure=False)      # (a write didn't end within before_sleep's time)
        self.assertFalse(marker.same(), "the block still matches, but Flint can't vouch for the stick")
        began = time.monotonic()
        self.assertFalse(marker.thaw())
        self.assertLess(time.monotonic() - began, 5)

    def test_no_room_for_the_block_means_a_sleep_stops_it(self):
        stick = self.stick()
        marker = msk.Marker(stick, None)
        self.assertFalse(marker.same())


class Ending(Base):
    """What the stick is like when it ends, and that the window is told so (minor 5)."""

    def test_cancel_once_everything_was_checked_is_too_late(self):
        stick, job, answers = self.stick(), fs.Job(), []

        def write(offset, data):
            # The random block behind the image being zeroed: the last write of all.
            if offset == stick.size - msk.HEAD and data == bytes(4096):
                answers.append(job.cancel())
        stick.on_write = write
        out, _ = self.make(stick, job=job)
        self.assertEqual(answers, [False], "Cancel was taken after the stick was checked")
        self.assertEqual(out["version"], VERSION)
        self.assertEqual(stick.contents()[:len(self.release.image)], self.release.image)

    def test_unplugged_while_checking_leaves_a_whole_but_unchecked_stick(self):
        stick, real = self.stick(), FileStick.read_into

        def read_into(this, offset, buf, length):
            if offset >= 2 * MiB:
                this.swapped = True
            return real(this, offset, buf, length)
        with mock.patch.object(FileStick, "read_into", read_into), \
                mock.patch.object(msk.Writer, "wipe", autospec=True, side_effect=msk.Writer.wipe) as wipe:
            out, _ = self.make(stick)
        self.assertEqual(getattr(out, "code", None), "gone")
        self.assertEqual(out.left, "unchecked")
        wipe.assert_not_called()

    def test_stick_taken_by_another_program_just_before(self):
        """O_EXCL fails: nothing was written, and it says so (minor 1)."""
        real, stick = os.open, self.stick()

        def opening(path, flags, *args, **kwargs):
            if path == stick.path and flags & os.O_WRONLY:
                raise OSError(errno.EBUSY, "busy")
            return real(path, flags, *args, **kwargs)
        with mock.patch("os.open", opening):
            out, _ = self.make(stick)
        self.assertEqual(getattr(out, "code", None), "in-use")
        self.assertEqual(out.left, "untouched")
        self.assertUntouched(stick)

    def test_nothing_is_left_open_when_opening_fails_halfway(self):
        stick, calls = self.stick(), []

        def ours(fd):
            calls.append(fd)
            if len(calls) == 2:
                raise OSError(errno.EIO, "the reading end failed")
        stick.ours = ours
        before = len(os.listdir("/proc/self/fd"))
        out, _ = self.make(stick)
        self.assertEqual(getattr(out, "code", None), "write-failed")
        self.assertEqual(out.left, "untouched")
        self.assertIsNone(stick.fd)
        self.assertIsNone(stick.reader)
        self.assertEqual(len(os.listdir("/proc/self/fd")), before)
        self.assertUntouched(stick)

    def test_drive_with_4096_byte_sectors_is_refused(self):
        stick = FileStick(os.path.join(self.work, "stick.img"), 16 * MiB, sector=4096)
        out, _ = self.make(stick)
        self.assertEqual(getattr(out, "code", None), "sectors")
        self.assertIn("can't hold Flint", str(out))
        self.assertUntouched(stick)


class TheRealTarget(Base):
    """msk.Target itself, on a plain file where a stick can't be had."""

    def target(self, size=4 * MiB):
        path = os.path.join(self.work, "plain.img")
        with open(path, "wb") as f:
            f.write(FILL * size)
        sysdir = os.path.join(self.work, "sys")
        os.makedirs(sysdir, exist_ok=True)
        with open(os.path.join(sysdir, "diskseq"), "w", encoding="ascii") as f:
            f.write("7\n")
        disk = types.SimpleNamespace(name="plain", path=path, size=size, sector=512, sys=sysdir, seq="7",
                                     check=lambda free=True: None)
        t = msk.Target(disk)
        t.ours = lambda fd: None    # (a file has no number from the kernel)
        if not DIRECT:
            t.WRITE, t.READ = msk.Target.WRITE & ~os.O_DIRECT, msk.Target.READ & ~os.O_DIRECT
        self.addCleanup(t.close)
        return t, path

    def test_writes_and_reads_go_straight_to_the_stick(self):
        self.assertTrue(msk.Target.WRITE & os.O_DIRECT and msk.Target.READ & os.O_DIRECT)
        self.assertTrue(msk.Target.WRITE & os.O_EXCL)
        if not DIRECT:
            self.skipTest("this file system can't open files with O_DIRECT")
        t, _ = self.target()
        t.open()
        for fd in (t.fd, t.reader):
            self.assertTrue(fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_DIRECT)

    def test_write_takes_any_buffer_in_whole_sectors(self):
        t, path = self.target()
        t.open()
        data = os.urandom(3 * msk.BLOCK // 4 + 512) * 2      # (more than one bounce buffer, not aligned)
        t.write(512, data)
        t.flush()
        with open(path, "rb") as f:
            whole = f.read()
        self.assertEqual(whole[512:512 + len(data)], data)
        self.assertEqual(whole[:512], FILL * 512)
        with self.assertRaises(OSError) as e:
            t.write(0, b"x" * 1000)
        self.assertEqual(e.exception.errno, errno.EINVAL)
        buf = mmap.mmap(-1, 4096)
        self.addCleanup(buf.close)
        self.assertEqual(t.read_into(512, buf, 4096), 4096)
        self.assertEqual(bytes(buf), data[:4096])

    def test_quick_check_asks_only_the_disk_number(self):
        t, _ = self.target()
        t.quick()                   # (not opened yet: no file to ask)
        t.open()
        t.quick()
        self.assertTrue(t.still())
        with open(os.path.join(t.disk.sys, "diskseq"), "w", encoding="ascii") as f:
            f.write("8\n")
        with self.assertRaises(fs.Problem) as e:
            t.quick()
        self.assertEqual(e.exception.code, "gone")
        self.assertFalse(t.still())

    def test_close_lets_go_of_everything(self):
        t, _ = self.target()
        t.open()
        t.write(0, bytes(4096))
        t.close()
        self.assertIsNone(t.fd)
        self.assertIsNone(t.reader)
        self.assertIsNone(t.bounce)


class Network(Base):
    def test_server_that_ignores_range_still_gives_the_same_stick(self):
        name = self.release.parts[1][0]
        self.gh.cut[name] = 70_001
        self.gh.no_range.add(name)
        stick = self.stick()
        out, download = self.make(stick)
        self.assertIsNone(download)
        self.assertEqual(out["version"], VERSION)
        self.assertEqual(stick.contents()[:len(self.release.image)], self.release.image)
        asked = [rng for path, rng, _ in self.gh.requests if path.startswith(f"/blob/{name}")]
        self.assertIn("bytes=70001-", asked)
        self.assertEqual([status for n, status in self.gh.answers if n == name], [200, 200])

    def test_too_many_requests_is_not_a_connection_problem(self):
        for status, headers in ((403, {"X-RateLimit-Remaining": "0"}), (429, {"Retry-After": "60"}),
                                (403, {"Retry-After": "30"})):
            self.gh.api_answer = (status, headers)
            self.gh.requests.clear()
            with self.assertRaises(fr.Refused) as e:
                fr.find_release()
            self.assertEqual(e.exception.code, "limited", status)
            self.assertIn("Try again in an hour", str(e.exception))
            self.assertNotIn("internet connection", str(e.exception).replace("this internet connection", ""))
            self.assertEqual(len(self.gh.requests), 1, "asked again at once")
        self.gh.api_answer = (403, {})          # (a plain 403 is something else)
        with self.assertRaises(fr.Refused) as e:
            fr.find_release()
        self.assertEqual(e.exception.code, "offline")


# --- flint-make-stickd, without a system bus -------------------------------------------------------

def load_daemon():
    """flint-make-stickd, with stand-ins for dbus and GLib (none is needed for
    what is tested here, and dbus-python may be missing)."""
    class DBusException(Exception):
        def get_dbus_message(self):
            return str(self)

    dbus = types.ModuleType("dbus")
    dbus.DBusException = DBusException
    dbus.exceptions = types.SimpleNamespace(NameExistsException=type("NameExistsException", (Exception,), {}))
    dbus.String = lambda value, **_: value
    dbus.UInt32 = int
    dbus.Dictionary = lambda value, **_: dict(value)
    service = types.ModuleType("dbus.service")
    service.Object = object
    service.BusName = lambda *_, **__: None
    service.method = lambda *_, **__: (lambda f: f)
    dbus.service = service
    mainloop = types.ModuleType("dbus.mainloop")
    mainloop.glib = types.ModuleType("dbus.mainloop.glib")
    dbus.mainloop = mainloop
    gi = types.ModuleType("gi")
    gi.repository = types.ModuleType("gi.repository")
    gi.repository.GLib = types.SimpleNamespace(idle_add=lambda f, *a: f(*a), timeout_add_seconds=lambda *_: None)
    stubs = {"dbus": dbus, "dbus.service": service, "dbus.mainloop": mainloop,
             "dbus.mainloop.glib": mainloop.glib, "gi": gi, "gi.repository": gi.repository}
    path = os.path.join(LIB, "flint-make-stickd")
    with mock.patch.dict(sys.modules, stubs):
        loader = importlib.machinery.SourceFileLoader("flint_make_stickd", path)
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(module)
    return module


@unittest.skipUnless(TOOLS, "needs ssh-keygen and zstd")
class Daemon(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = load_daemon()

    def setUp(self):
        svc = object.__new__(self.d.Service)
        svc.secret, svc.sticks, svc.job, svc.thread, svc.looker = os.urandom(32), [], None, None, None
        svc.number, svc.about, svc.last_use, svc.sticks_at = 0, None, 0, 0
        svc.inhibit = svc.uninhibit = lambda *_: None
        svc.allowed = lambda sender: None
        self.svc = svc
        self.disk = self.fake_disk("7")

    @staticmethod
    def fake_disk(seq, model="SanDisk Ultra", sector=512):
        return types.SimpleNamespace(name=f"sd{seq}", seq=seq, model=model, size=32_000_000_000, sector=sector,
                                     title=model, identity=(f"sd{seq}", seq, "8:16", 32_000_000_000, "x", "usb"))

    def patched(self, disks, closed=None, by_seq=None):
        closed = [] if closed is None else closed
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock.patch.object(fs, "candidates", lambda: [(d, None) for d in disks]))
        stack.enter_context(mock.patch.object(msk, "volumes", lambda disk: ["BACKUP"]))
        stack.enter_context(mock.patch.object(fs, "close_in_files", closed.append))
        stack.enter_context(mock.patch.object(fs, "by_seq", by_seq or (lambda seq: next(d for d in disks
                                                                                       if d.seq == seq))))
        made = []
        stack.enter_context(mock.patch.object(msk, "make", lambda *a: made.append(a) or {"version": VERSION}))
        return made

    def token(self, disk=None, **kwargs):
        disk = disk or self.disk
        return self.svc.seal(disk, msk.describe(disk, ["BACKUP"]), **kwargs)

    def test_good_token_goes_on(self):
        made = self.patched([self.disk])
        self.assertEqual(self.svc.work(fs.Job(), "7", self.token(), b"", b"", 0), {"version": VERSION})
        self.assertEqual(len(made), 1)

    def test_token_runs_out(self):
        self.patched([self.disk])
        with self.assertRaises(fs.Problem) as e:
            self.svc.chosen("7", self.token(until=int(time.monotonic()) - 1))
        self.assertEqual(e.exception.code, "changed")
        self.svc.chosen("7", self.token(until=int(time.monotonic()) + 60))

    def test_token_from_before_a_sleep_is_refused(self):
        self.patched([self.disk])
        token = self.token(asleep=0)
        with mock.patch.object(fs.Job, "sleep_seconds", staticmethod(lambda: 1.5)):
            self.svc.chosen("7", token)         # (rounding, not a sleep)
        with mock.patch.object(fs.Job, "sleep_seconds", staticmethod(lambda: 40.0)):
            with self.assertRaises(fs.Problem) as e:
                self.svc.chosen("7", token)
        self.assertEqual(e.exception.code, "changed")
        self.assertIn("went to sleep", str(e.exception))

    def test_token_cannot_be_changed(self):
        self.patched([self.disk])
        until, asleep, mac = self.token().split(":")
        for token in (f"{int(until) + 600}:{asleep}:{mac}", f"{until}:{int(asleep) + 50}:{mac}", "0" * 64, "", "a:b:c"):
            with self.assertRaises(fs.Problem, msg=token):
                self.svc.chosen("7", token)
        other = self.fake_disk("7", model="Kingston DataTraveler")
        with self.assertRaises(fs.Problem):
            self.svc.chosen("7", self.token(disk=other))

    def test_a_wrong_token_closes_nothing_in_files(self):
        closed = []
        made = self.patched([self.disk], closed=closed)
        with self.assertRaises(fs.Problem) as e:
            self.svc.work(fs.Job(), "7", "0" * 64, b"", b"", 0)
        self.assertEqual(e.exception.code, "changed")
        self.assertEqual(closed, [], "a stale or wrong token still closed the stick in Files")
        self.assertEqual(made, [])
        self.svc.work(fs.Job(), "7", self.token(), b"", b"", 0)
        self.assertEqual(closed, ["7"])

    def test_still_open_in_files_says_so(self):
        def by_seq(seq):
            raise fs.Problem("mounted", "Open in Files. Flint closes it there first.")
        self.patched([self.disk], by_seq=by_seq)
        with self.assertRaises(fs.Problem) as e:
            self.svc.work(fs.Job(), "7", self.token(), b"", b"", 0)
        self.assertEqual(e.exception.code, "mounted")
        self.assertNotIn("Flint closes it there first", str(e.exception))
        self.assertIn("still open in Files", str(e.exception))

    def test_two_sticks_alike_stop_it(self):
        made = self.patched([self.disk, self.fake_disk("9")])
        with self.assertRaises(fs.Problem) as e:
            self.svc.work(fs.Job(), "7", self.token(), b"", b"", 0)
        self.assertEqual(e.exception.code, "alike")
        self.assertEqual(made, [])

    def test_list_marks_a_drive_with_4096_byte_sectors(self):
        self.patched([])
        items = self.svc.describe_all([(self.disk, None), (self.fake_disk("9", "Big Disk", sector=4096), None)])
        self.assertTrue(items[0]["usable"])
        self.assertFalse(items[1]["usable"])
        self.assertIn("can't hold Flint", items[1]["note"])

    def test_only_a_pipe_is_taken(self):
        r, w = os.pipe()
        self.addCleanup(os.close, r)
        self.addCleanup(os.close, w)
        self.assertTrue(self.d.pipe_ok(r))
        self.assertFalse(self.d.pipe_ok(w), "the writing end")
        with tempfile.TemporaryFile() as f:
            self.assertFalse(self.d.pipe_ok(f.fileno()))
        a, b = socket.socketpair()
        with a, b:
            self.assertFalse(self.d.pipe_ok(a.fileno()))
        self.assertFalse(self.d.pipe_ok(9999))

    def start(self, data_fd, running=False):
        """Start() as D-Bus calls it. -> (errors, polkit questions)"""
        errors, asked = [], []
        self.svc.running = lambda: running
        self.svc.ask_polkit = lambda *a, **k: asked.append((a, k))
        self.svc.Start("7", self.token(), b"m", b"s", types.SimpleNamespace(take=lambda: data_fd), ":1.5",
                       lambda n: None, errors.append)
        return errors, asked

    @staticmethod
    def is_open(fd):
        try:
            os.fstat(fd)
            return True
        except OSError:
            return False

    def test_start_refuses_what_isnt_a_pipe(self):
        f = tempfile.TemporaryFile()
        self.addCleanup(f.close)
        fd = os.dup(f.fileno())
        errors, asked = self.start(fd)
        self.assertEqual([e._dbus_error_name for e in errors], ["org.flint.MakeStick1.Error.Failed"])
        self.assertEqual(asked, [])
        self.assertFalse(self.is_open(fd))

    def test_start_while_busy(self):
        self.svc.sticks = [{"id": "7", "words": "x"}]
        r, w = os.pipe()
        self.addCleanup(os.close, w)
        errors, asked = self.start(r, running=True)
        self.assertEqual([e._dbus_error_name for e in errors], ["org.flint.MakeStick1.Error.Busy"])
        self.assertEqual(asked, [])
        self.assertFalse(self.is_open(r))

    def test_password_question_names_the_stick_in_the_services_own_words(self):
        self.svc.sticks = [{"id": "7", "words": "“<b>BACKUP</b>” – SanDisk Ultra, 32 GB USB stick"}]
        r, w = os.pipe()
        self.addCleanup(os.close, w)
        errors, asked = self.start(r)
        self.assertEqual(errors, [])
        (args, kwargs), = asked
        self.assertEqual(args[1], self.d.WRITE)
        self.assertEqual(kwargs["details"], {"stick": "“‹b›BACKUP‹/b›” – SanDisk Ultra, 32 GB USB stick"})
        os.close(r)
        with open(os.path.join(ROOT, "packages/flint-backup/root/usr/share/polkit-1/actions/"
                               "org.flint.make-stick.policy"), encoding="utf-8") as f:
            policy = f.read()
        self.assertRegex(policy, r"<message>[^<]*\$\(stick\)[^<]*</message>")

    def test_after_a_job_the_old_words_of_the_sticks_are_not_shown_or_asked_about(self):
        # (Seen in the VM, check 47-make-stick-window: right after a cancelled start
        # the window showed the wiped stick with the names its parts had before.)
        self.svc.sticks = [{"id": "7", "words": "“BACKUP” – SanDisk Ultra, 32 GB USB stick", "token": "t"}]
        self.svc.sticks_for, self.svc.sticks_at = [["sd7"], "", ["1"]], time.monotonic()
        self.svc.job_ended()
        self.svc.known, self.svc.looking, self.svc.busy, self.svc.sticks_problem = {":1.5"}, True, "", None
        self.svc.running = lambda: False
        state = json.loads(self.svc.GetState(":1.5"))
        self.assertEqual((state["sticks"], state["looked"]), ([], False))
        r, w = os.pipe()
        self.addCleanup(os.close, w)
        errors, asked = self.start(r)
        self.assertEqual([e._dbus_error_name for e in errors], ["org.flint.MakeStick1.Error.Changed"])
        self.assertEqual(asked, [])

    def test_start_for_a_stick_not_shown(self):
        r, w = os.pipe()
        self.addCleanup(os.close, w)
        errors, asked = self.start(r)
        self.assertEqual([e._dbus_error_name for e in errors], ["org.flint.MakeStick1.Error.Changed"])
        self.assertEqual(asked, [])
        self.assertFalse(self.is_open(r))

    def test_whatever_goes_wrong_the_window_hears_once_what_to_do(self):
        def work(*_):
            raise RuntimeError("a bug")
        self.svc.work = work
        self.enterContext(mock.patch.object(self.d, "log", lambda *_: None))
        self.svc.begin(":1.5", "7", "t", b"", b"", os.open(os.devnull, os.O_RDONLY))
        self.svc.thread.join(10)
        self.assertEqual(self.svc.about["error"], {"code": "failed", "text": "Something went wrong.", "left": None})


# --- The window, with a stand-in for Qt -------------------------------------------------------------

class _AnyClass(type):
    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Anything()


class _Anything(metaclass=_AnyClass):
    """Stands in for every Qt class and value: takes any call, has every
    attribute, and can be combined (Qt.A | Qt.B, size * 1.5)."""

    def __init__(self, *args, **kwargs):
        pass

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Anything()

    def __call__(self, *args, **kwargs):
        return _Anything()

    def __or__(self, other):
        return self

    __ror__ = __and__ = __rand__ = __mul__ = __rmul__ = __add__ = __radd__ = __or__

    def __invert__(self):
        return self

    def __bool__(self):
        return False

    def __iter__(self):
        return iter(())


class _QtModule(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return _Anything


def load_window():
    stubs = {"PySide6": types.ModuleType("PySide6")}
    for name in ("QtCore", "QtGui", "QtWidgets"):
        stubs[f"PySide6.{name}"] = _QtModule(f"PySide6.{name}")
    stubs["PySide6.QtCore"].Signal = lambda *_: _Anything()
    stubs["PySide6.QtCore"].QThread = type("QThread", (_Anything,), {})
    stubs["dbus"] = types.ModuleType("dbus")
    path = os.path.join(ROOT, "packages/flint-backup/root/usr/bin/flint-make-stick")
    with mock.patch.dict(sys.modules, stubs):
        loader = importlib.machinery.SourceFileLoader("flint_make_stick_window", path)
        module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(module)
    return module


@unittest.skipUnless(TOOLS, "needs ssh-keygen and zstd")
class Window(unittest.TestCase):
    """The window's words and its closing, as far as they go without a screen."""

    @classmethod
    def setUpClass(cls):
        cls.w = load_window()

    def setUp(self):
        self.pages = []
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock.patch.object(self.w, "MessagePage",
                                              lambda _win, headline, words, *_, **__: self.pages.append(words)))
        self.quits = []
        stack.enter_context(mock.patch.object(self.w, "QApplication",
                                              types.SimpleNamespace(quit=lambda: self.quits.append(True))))
        self.timers = []
        stack.enter_context(mock.patch.object(self.w, "QTimer", types.SimpleNamespace(
            singleShot=lambda ms, f: self.timers.append(f))))
        win = object.__new__(self.w.Window)
        win.waiting, win.downloader, win.leaving, win.timer, win.state = None, None, False, _Anything(), None
        win.show_page = lambda page: None
        win.home = lambda: self.pages.append("home")
        win.tell = lambda *_: None
        win.hide = lambda: None
        self.win = win

    def said(self, error):
        self.win.waiting = 3
        self.win.finished(None, error)
        return self.pages[-1]

    def test_a_whole_stick_is_not_called_unable_to_start(self):
        words = self.said({"code": "gone", "text": "The stick was unplugged or changed.", "left": "unchecked"})
        self.assertIn("All of the new Flint was written", words)
        self.assertNotIn("can't start a PC", words)

    def test_nothing_written_says_nothing_about_the_stick(self):
        words = self.said({"code": "slept", "text": "Nothing was written to it.", "left": "untouched"})
        self.assertNotIn("can't start a PC", words)
        self.assertNotIn("Format drive", words)

    def test_wiped_and_half_written(self):
        self.assertIn("erased the start of the stick again", self.said({"code": "damaged", "text": "x.",
                                                                       "left": "wiped"}))
        self.assertIn("can't start a PC", self.said({"code": "gone", "text": "x.", "left": "unusable"}))

    def test_something_went_wrong_names_format_drive_once(self):
        words = self.said({"code": "failed", "text": "Something went wrong.", "left": None})
        self.assertEqual(words.count("Format drive"), 1, words)
        self.assertIn("may not be usable", words)

    def test_cancel_goes_home_only_if_the_stick_is_as_asked(self):
        self.win.waiting = 3
        self.win.finished(None, {"code": "cancelled", "text": "", "left": "wiped"})
        self.assertEqual(self.pages, ["home"])
        words = self.said({"code": "cancelled", "text": "", "left": "unusable"})
        self.assertIn("can't start a PC", words)

    def test_after_the_job_the_sticks_before_it_are_not_shown(self):
        # (Seen in the VM, check 47-make-stick-window: right after Cancel, the first
        # page showed the wiped stick with the names its parts had before.)
        stick = {"id": "7", "words": "“BACKUP” – 32 GB USB stick", "token": "t"}
        self.win.state = {"sticks": [stick], "looked": True, "problem": None, "job": None, "busy": ""}
        self.win.waiting = 3
        self.win.finished(None, {"code": "cancelled", "text": "", "left": "wiped"})
        self.assertEqual(self.pages, ["home"])
        self.assertEqual((self.win.state["sticks"], self.win.state["looked"]), ([], False))

    def test_closing_while_the_password_is_asked_waits_for_the_question(self):
        busy = [object()]
        self.win.busy_threads = lambda: busy
        event = mock.Mock()
        self.win.closeEvent(event)
        event.ignore.assert_called_once()
        self.assertTrue(self.win.leaving)
        self.assertEqual(self.quits, [], "quit while a thread still runs (Qt aborts)")
        self.assertEqual(len(self.timers), 1)
        busy.clear()
        self.timers.pop()()
        self.assertEqual(self.quits, [True])

    def test_reopened_before_it_ended(self):
        self.win.busy_threads = lambda: [object()]
        self.win.closeEvent(mock.Mock())
        self.win.show = self.win.raise_ = self.win.activateWindow = lambda: None
        self.win.setWindowState = self.win.windowState = lambda *_: 0
        self.win.come_back()
        self.assertFalse(self.win.leaving)
        self.timers.pop()()
        self.assertEqual(self.quits, [])

    def test_list_keeps_the_choice_when_only_tokens_change(self):
        lst = object.__new__(self.w.StickList)
        items = []
        lst.shown, lst.chosen = None, lambda: None
        lst.clear = items.clear
        lst.addItem = items.append
        lst.item = lambda row: items[row]
        stick = {"id": "7", "words": "Empty – 32 GB USB stick", "usable": True, "alike": False, "note": "",
                 "small": False, "closable": False, "size": 32_000_000_000, "token": "a"}
        lst.fill([stick], True, None)
        first = list(items)
        lst.fill([dict(stick, token="b")], True, None)
        self.assertEqual(items, first, "the list was made anew for a new token")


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
