"""Flint: "Get a file back" (docs/first-use-review.md, feature 2).

A window of the person's own, opened from Back up Flint while a spare's files are
open. It looks for a file by name in every backup the spare keeps (the newest
one and the earlier states of Home), shows the versions it finds, previews one,
and puts a COPY of it next to the file in Home. It never replaces a file.

It needs no new root service: flint-backupd's OpenFiles has already mounted the
backups read-only (flint_rescue.OpenFiles) at

  /run/flint/other-stick                    the newest backup
  /run/flint/other-stick-DATE-N             each earlier state of Home

and the window passes OpenFiles' result here. Everything runs as the person, so
the kernel decides what they may read: a folder they can't open is skipped and
counted.

The stick may have been prepared by anyone, so everything on it is a stranger's
data (as in flint_rescue.py):
  - only regular files are listed; symbolic links are never listed or followed,
    and a search doesn't go into another filesystem mounted inside a backup;
  - files are opened one folder at a time with O_NOFOLLOW, from a folder that
    was checked to be one of OpenFiles' own;
  - the copy is written in Home the same way, under a hidden temporary name,
    and only then given a free name with link() or renameat2(RENAME_NOREPLACE).

The search and the copying have no Qt in them (tools/test/test_file_restore.py
runs them on scratch folders). The window is at the end.
"""
import datetime
import errno
import os
import re
import secrets
import stat
import subprocess
import threading
import time
import unicodedata
import urllib.parse
from dataclasses import dataclass, field

ROOTS = re.compile(r"/run/flint/other-stick(-[0-9A-Za-z_.:+-]{1,64})?(/[^/]+)?")
MAX_RESULTS = 300               # files (names) a search shows
MAX_DEPTH = 64
TEXT_PREVIEW = 64 * 1024        # what a text preview reads
IMAGE_PREVIEW = 40 * 1000 ** 2  # the largest picture a preview opens
ROOM = 32 * 1024 ** 2           # left free in Home after a copy
CHUNK = 1024 * 1024
NAME_MAX = 255                  # bytes
DOUBLE = (".tar.gz", ".tar.xz", ".tar.bz2", ".tar.zst")
DIR = os.O_RDONLY | os.O_DIRECTORY | os.O_CLOEXEC | getattr(os, "O_NOFOLLOW", 0)


class RestoreError(Exception):
    """Something to tell the person, in their words."""


class Cancelled(Exception):
    pass


# --- Where the backups are ----------------------------------------------------------------------

@dataclass(frozen=True)
class Source:
    """One backup: Home as it was then."""
    made: str           # when that backup was made (ISO), "" if not known
    root: str           # the person's own folder in it
    newest: bool = False

    @property
    def label(self):
        if self.newest:
            return "Newest backup" + (f" ({day(self.made)}, {clock(self.made)})" if when(self.made) else "")
        return f"Backup of {day(self.made)}, {clock(self.made)}" if when(self.made) else "An earlier backup"


def allowed_root(path, tops=None):
    """The folder's real path, if it is one OpenFiles shows; else None.
    tops: other allowed folders (the tests use scratch folders)."""
    try:
        real = os.path.realpath(path, strict=True)
    except (OSError, ValueError, TypeError):
        return None
    if not os.path.isdir(real):
        return None
    if tops is None:
        return real if ROOTS.fullmatch(real) else None
    for top in tops:
        top = os.path.realpath(top)
        if real == top or real.startswith(top + os.sep):
            return real
    return None


def own_folder(folder, user=None):
    """The person's Home inside a backup. OpenFiles gives the account's folder
    when the stick has one; with several, the one with this account's name."""
    user = user or _user()
    if user and os.path.basename(folder) != user:
        mine = os.path.join(folder, user)
        if os.path.isdir(mine) and not os.path.islink(mine):
            return mine
    return folder


def sources_from_open(result, latest_made=None, tops=None, user=None):
    """The backups in OpenFiles' result ({"folder", "made"?, "earlier": [{"made",
    "folder"}]}), newest first. Folders that aren't OpenFiles' own are left out."""
    found, seen = [], set()
    result = result or {}
    items = [(str(result.get("made") or latest_made or ""), result.get("folder"), True)]
    items += [(str(e.get("made") or ""), e.get("folder"), False) for e in result.get("earlier") or []
              if isinstance(e, dict)]
    for made, folder, newest in items:
        real = allowed_root(folder, tops) if isinstance(folder, str) and folder else None
        if real is None:
            continue
        real = allowed_root(own_folder(real, user), tops)
        if real is None or real in seen:
            continue
        seen.add(real)
        found.append(Source(made if when(made) else "", real, newest))
    newest = [s for s in found if s.newest]
    return newest + sorted((s for s in found if not s.newest), key=lambda s: when(s.made) or _EPOCH, reverse=True)


# --- Words ----------------------------------------------------------------------------------------

_EPOCH = datetime.datetime(1970, 1, 1, tzinfo=datetime.timezone.utc)


def _user():
    try:
        import pwd
        return pwd.getpwuid(os.getuid()).pw_name
    except (ImportError, KeyError, AttributeError):
        return os.environ.get("USER", "")


def when(value):
    try:
        t = datetime.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (t if t.tzinfo else t.replace(tzinfo=datetime.timezone.utc)).astimezone()


def day(value, today=None):
    t = value if isinstance(value, datetime.datetime) else when(value)
    if t is None:
        return "an unknown day"
    year = f" {t.year}" if t.year != (today or datetime.date.today()).year else ""
    return f"{t:%A} {t.day} {t:%B}{year}"


def clock(value):
    t = value if isinstance(value, datetime.datetime) else when(value)
    return f"{t:%H:%M}" if t else ""


def saved(mtime_ns, today=None):
    t = datetime.datetime.fromtimestamp(mtime_ns / 1e9).astimezone()
    return f"{day(t, today)} at {t:%H:%M}"


def size(n):
    if n < 1000:
        return "1 KB" if n else "empty"
    for unit, step in (("KB", 1e3), ("MB", 1e6), ("GB", 1e9)):
        if n < step * 1000 or unit == "GB":
            v = n / step
            return f"{v:.0f} {unit}" if v >= 10 else f"{v:.1f} {unit}"
    return ""


def shown(name):
    """A file name as text that can always be shown (names needn't be UTF-8)."""
    return name.encode("utf-8", "surrogateescape").decode("utf-8", "replace")


def where(rel):
    folder = os.path.dirname(rel)
    return "In Home" if not folder else "In " + shown(folder)


def _plain(words):
    """For matching: no case, no accents."""
    if words.isascii():
        return words.lower()
    words = unicodedata.normalize("NFKD", shown(words).casefold())
    return "".join(c for c in words if not unicodedata.combining(c))


# --- Finding a file -------------------------------------------------------------------------------

@dataclass
class Version:
    rel: str
    size: int
    mtime_ns: int
    mode: int
    sources: list = field(default_factory=list)     # the backups that have it, newest first

    @property
    def source(self):
        return self.sources[0]


@dataclass
class Found:
    rel: str                        # path in Home, e.g. "Documents/essay.odt"
    versions: list = field(default_factory=list)    # different versions, newest backup first
    now: object = None              # the file in Home now (stat), None if not there
    now_kind: str = "missing"       # "missing", "file", or "other" (a folder or a link there)

    @property
    def name(self):
        return os.path.basename(self.rel)

    def state(self, version):
        """"same", "changed" or "gone": the version against the file in Home now."""
        if self.now_kind != "file":
            return "gone"
        same = self.now.st_size == version.size and self.now.st_mtime_ns == version.mtime_ns
        return "same" if same else "changed"

    def summary(self):
        if self.now_kind == "missing":
            return "Not in Home any more"
        if self.now_kind == "other":
            return "Something else has this name in Home now"
        if self.versions and self.state(self.versions[0]) == "same":
            return "Size and date match" if len(self.versions) == 1 else "Older versions in earlier backups"
        return "Changed since the backup"


@dataclass
class Report:
    found: list
    more: bool = False              # stopped at MAX_RESULTS names
    unreadable: int = 0             # folders the person can't open
    done: int = 0                   # backups looked through


def matches(query):
    """A test for names: every word of the query in the name, as a part of it."""
    words = _plain(query).split()
    if not words:
        return None
    return lambda name: all(w in _plain(name) for w in words)


def search(sources, query, home=None, cancel=None, partial=None, hidden=False, limit=MAX_RESULTS):
    """Looks for files whose name has every word of the query, in each backup.
    partial(report) is called after each backup, newest first."""
    test = matches(query)
    if test is None:
        return Report([])
    home = home or os.path.expanduser("~")
    by_rel, report = {}, Report([])
    for source in sources:
        _walk(source, test, by_rel, report, cancel, hidden, limit)
        report.done += 1
        report.found = _finish(by_rel, home, cancel)
        if partial:
            # (A copy: the search goes on changing its own.)
            partial(Report(list(report.found), report.more, report.unreadable, report.done))
    return report


def _walk(source, test, by_rel, report, cancel, hidden, limit):
    try:
        top_dev = os.lstat(source.root).st_dev
    except OSError:
        report.unreadable += 1
        return
    stack = [("", 0)]
    while stack:
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        rel_dir, depth = stack.pop()
        path = os.path.join(source.root, rel_dir) if rel_dir else source.root
        try:
            with os.scandir(path) as it:
                entries = list(it)
        except OSError:
            report.unreadable += 1
            continue
        for entry in entries:
            name = entry.name
            if not hidden and name.startswith("."):
                continue
            rel = os.path.join(rel_dir, name) if rel_dir else name
            try:
                if entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if depth < MAX_DEPTH and entry.stat(follow_symlinks=False).st_dev == top_dev:
                        stack.append((rel, depth + 1))
                    continue
                if not entry.is_file(follow_symlinks=False) or not test(name):
                    continue
                st = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            if not stat.S_ISREG(st.st_mode):
                continue
            if rel not in by_rel:
                if len(by_rel) >= limit:
                    report.more = True
                    continue
                by_rel[rel] = []
            by_rel[rel].append((source, st))


def _finish(by_rel, home, cancel):
    found = []
    for rel, seen in by_rel.items():
        if cancel is not None and cancel.is_set():
            raise Cancelled()
        f = Found(rel)
        for source, st in seen:         # (in the order of the backups: newest first)
            candidate = Version(rel, st.st_size, st.st_mtime_ns, st.st_mode, [source])
            same = next((v for v in f.versions if same_copy(v, candidate)), None)
            if same:
                same.sources.append(source)
            else:
                f.versions.append(candidate)
        f.now = now_in_home(home, rel)
        f.now_kind = "missing" if f.now is None else "file" if stat.S_ISREG(f.now.st_mode) else "other"
        found.append(f)
    order = {"missing": 0, "other": 1, "file": 2}
    # Gone from Home first (most likely what's wanted), then by name.
    found.sort(key=lambda f: (order[f.now_kind], _plain(f.name), f.rel))
    return found


def same_copy(version, candidate):
    # Two different drafts can have exactly the same size and modification time.
    # Group only proven matches. For larger files keep both dates selectable
    # without reading the whole file from a slow stick just to list the results.
    if (version.size != candidate.size or version.mtime_ns != candidate.mtime_ns
            or version.mode != candidate.mode or version.size > 4096):
        return False
    try:
        first = read_head(version, version.size + 1)
        return len(first) == version.size and first == read_head(candidate, version.size + 1)
    except (RestoreError, OSError):
        return False


# --- Opening files without following links ---------------------------------------------------------

def _parts(rel):
    if not isinstance(rel, str) or not rel or rel.startswith("/") or "\0" in rel:
        raise RestoreError("Flint can't use that file's name.")
    parts = rel.split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise RestoreError("Flint can't use that file's name.")
    return parts


def _open_dir(top, parts, create=False):
    """A folder below top, one level at a time and never through a link. With
    create, missing folders are made (only for the person's private use)."""
    fd = os.open(top, DIR)
    try:
        for part in parts:
            try:
                new = os.open(part, DIR, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    raise
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
                new = os.open(part, DIR, dir_fd=fd)
            os.close(fd)
            fd = new
        return fd
    except BaseException:
        os.close(fd)
        raise


def now_in_home(home, rel):
    """The file in Home at that place now (lstat), or None."""
    try:
        parts = _parts(rel)
        fd = _open_dir(home, parts[:-1])
    except (OSError, RestoreError):
        return None
    try:
        return os.stat(parts[-1], dir_fd=fd, follow_symlinks=False)
    except OSError:
        return None
    finally:
        os.close(fd)


def open_version(version, source=None):
    """The file of that version, opened for reading: (fd, stat)."""
    source = source or version.source
    parts = _parts(version.rel)
    try:
        folder = _open_dir(source.root, parts[:-1])
    except OSError as e:
        raise RestoreError(_why(e, "Flint can't open that file in the backup.")) from e
    try:
        fd = os.open(parts[-1], os.O_RDONLY | os.O_CLOEXEC | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0),
                     dir_fd=folder)
    except OSError as e:
        raise RestoreError(_why(e, "Flint can't open that file in the backup.")) from e
    finally:
        os.close(folder)
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode):
        os.close(fd)
        raise RestoreError("That isn't an ordinary file, so Flint doesn't open it.")
    return fd, st


def read_head(version, limit=TEXT_PREVIEW):
    fd, _st = open_version(version)
    try:
        data = b""
        while len(data) < limit:
            got = os.read(fd, limit - len(data))
            if not got:
                break
            data += got
        return data
    finally:
        os.close(fd)


def path_of(version):
    """Where that version is, for an app to open it (the backup is read-only)."""
    return os.path.join(version.source.root, version.rel)


def _why(e, default):
    if isinstance(e, PermissionError):
        return "You aren't allowed to open that file. It may belong to another account."
    if e.errno in (errno.ELOOP, errno.ENOTDIR):
        return "That file is behind a link, so Flint doesn't open it."
    if isinstance(e, FileNotFoundError):
        return "That file isn't there any more. Was the stick unplugged?"
    if e.errno == errno.EIO:
        return "That file can't be read from the stick. The stick may be damaged."
    return default


# --- Putting a copy in Home -------------------------------------------------------------------------

def copy_name(name, made, attempt=1):
    """"essay.odt" -> "essay (backup 14 December 2026).odt", " 2" and on if taken."""
    t = when(made)
    tag = f"backup {t.day} {t:%B %Y}" if t else "from a backup"
    if attempt > 1:
        tag += f" {attempt}"
    low = name.lower()
    ext = next((name[-len(d):] for d in DOUBLE if low.endswith(d) and len(name) > len(d)), None)
    if ext is None:
        stem, ext = os.path.splitext(name)
    else:
        stem = name[:-len(ext)]
    if len(ext.encode("utf-8", "surrogateescape")) > 32:
        stem, ext = name, ""
    room = NAME_MAX - len(f" ({tag}){ext}".encode("utf-8", "surrogateescape"))
    raw = stem.encode("utf-8", "surrogateescape")
    if len(raw) > room:
        odd = any("\udc80" <= c <= "\udcff" for c in stem)       # (a name that isn't UTF-8 stays as it is)
        stem = raw[:max(1, room)].decode("utf-8", "surrogateescape" if odd else "ignore") or "file"
    return f"{stem} ({tag}){ext}"


@dataclass
class Restored:
    path: str           # the new file
    folder: str         # the folder it is in
    name: str
    elsewhere: bool     # not in the file's own folder (see restore_copy())


def restore_copy(version, home=None, cancel=None, progress=None):
    """Copies that version into Home, next to where the file was, under a new
    name. If that folder can't be used (it is a link, or not a folder), the copy
    goes to "Restored files" in Home. Never replaces anything."""
    home = home or os.path.expanduser("~")
    parts = _parts(version.rel)
    src, st = open_version(version)
    try:
        try:
            folder, rel_folder, elsewhere = _open_dir(home, parts[:-1], create=True), parts[:-1], False
        except OSError as e:
            if e.errno not in (errno.ELOOP, errno.ENOTDIR, errno.EEXIST, errno.EACCES, errno.EPERM, errno.EROFS):
                raise RestoreError(_why(e, "Flint can't put the file there.")) from e
            try:
                folder, rel_folder, elsewhere = _open_dir(home, ["Restored files"], create=True), ["Restored files"], True
            except OSError as e2:
                raise RestoreError("Flint can't put the file in your Home folder.") from e2
        try:
            name = _copy(src, st, folder, parts[-1], version, cancel, progress)
        finally:
            os.close(folder)
    finally:
        os.close(src)
    there = os.path.join(home, *rel_folder)
    return Restored(os.path.join(there, name), there, name, elsewhere)


def _move_new(folder, temp, new):
    """Filesystems without hard links. The name check and move must be one
    operation, even if another app saves a file here at the same moment."""
    import ctypes
    libc = ctypes.CDLL(None, use_errno=True)
    if not hasattr(libc, "renameat2"):
        raise OSError(errno.ENOSYS, os.strerror(errno.ENOSYS))
    if libc.renameat2(folder, os.fsencode(temp), folder, os.fsencode(new), 1) != 0:  # RENAME_NOREPLACE
        number = ctypes.get_errno()
        raise OSError(number, os.strerror(number), new)


def _copy(src, st, folder, name, version, cancel, progress):
    try:
        free = os.fstatvfs(folder)
        if free.f_bavail * free.f_frsize < st.st_size + ROOM:
            raise RestoreError(f"There isn't enough room on this stick for this file ({size(st.st_size)}). Make some "
                               "room, then try again.")
    except OSError:
        pass
    temp = None
    try:
        name_now = f".{secrets.token_hex(6)}.flint-restore"
        out = os.open(name_now, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC | getattr(os, "O_NOFOLLOW", 0),
                      0o600, dir_fd=folder)
        temp = name_now
        try:
            done, last = 0, 0.0
            while True:
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                chunk = os.read(src, CHUNK)
                if not chunk:
                    break
                view = memoryview(chunk)
                while view:
                    view = view[os.write(out, view):]
                done += len(chunk)
                if progress and time.monotonic() - last > 0.2:
                    last = time.monotonic()
                    progress(done, st.st_size)
            if done != st.st_size:
                raise RestoreError("The whole file couldn't be read. The copy wasn't saved.")
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            os.fchmod(out, stat.S_IMODE(st.st_mode) & 0o777 | 0o600)
            os.utime(out, ns=(st.st_atime_ns, st.st_mtime_ns))
            os.fsync(out)
        finally:
            os.close(out)
        for attempt in range(1, 1000):
            new = copy_name(name, version.source.made, attempt)
            try:
                os.link(temp, new, src_dir_fd=folder, dst_dir_fd=folder, follow_symlinks=False)
            except FileExistsError:
                continue
            except OSError as e:
                if e.errno not in (errno.EPERM, errno.EOPNOTSUPP, errno.ENOSYS, errno.EXDEV, errno.EMLINK):
                    raise
                try:
                    _move_new(folder, temp, new)
                except FileExistsError:
                    continue
                temp = None
            break
        else:
            raise RestoreError("Flint couldn't find a free name for the copy.")
        with _quiet():
            os.fsync(folder)
        return new
    except OSError as e:
        if e.errno in (errno.ENOSPC, errno.EDQUOT):
            raise RestoreError("There isn't enough room on this stick for this file. Make some room, then try "
                               "again.") from e
        if e.errno == errno.EIO:
            raise RestoreError("That file can't be read from the stick. The stick may be damaged.") from e
        raise RestoreError(_why(e, "Flint couldn't put the copy in Home.")) from e
    finally:
        if temp:
            with _quiet():
                os.unlink(temp, dir_fd=folder)


class _quiet:
    def __enter__(self):
        return self

    def __exit__(self, kind, value, tb):
        return kind is not None and issubclass(kind, OSError)


def run_quietly(*command):
    try:
        subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        pass


def show_in_folder(path):
    """Opens the folder in Files with the new file chosen; just the folder if Files
    can't be asked that."""
    def ask():
        url = "file://" + urllib.parse.quote(os.fsencode(path))
        try:
            done = subprocess.run(
                ["dbus-send", "--session", "--print-reply", "--dest=org.freedesktop.FileManager1",
                 "/org/freedesktop/FileManager1", "org.freedesktop.FileManager1.ShowItems", f"array:string:{url}",
                 "string:"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
            if done.returncode == 0:
                return
        except (OSError, subprocess.SubprocessError):
            pass
        run_quietly("xdg-open", os.path.dirname(path))
    threading.Thread(target=ask, daemon=True).start()


# --- The window ---------------------------------------------------------------------------------------

try:
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSize, Qt, QThread, QTimer, Signal
    from PySide6.QtGui import QIcon, QImageReader, QPixmap
    from PySide6.QtWidgets import (
        QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QProgressBar,
        QPushButton, QSplitter, QStackedWidget, QVBoxLayout, QWidget)
    try:
        from PySide6.QtCore import QMimeDatabase
    except ImportError:
        QMimeDatabase = None
    QT = True
except ImportError:                     # (the tests run the part above without Qt)
    QT = False
    QThread = QDialog = object

    def Signal(*_):
        return None


def announce(widget, words):
    """Says it to a screen reader, where Qt can (6.8 and later)."""
    if not QT:
        return
    try:
        from PySide6.QtGui import QAccessible, QAccessibleAnnouncementEvent
        QAccessible.updateAccessibility(QAccessibleAnnouncementEvent(widget, words))
    except (ImportError, AttributeError, TypeError, RuntimeError):
        pass


_RUNNING = set()        # (threads have no parent: closing the window mustn't destroy one that runs)


class Work(QThread):
    """One piece of work off the window's thread. work(cancel, partial) -> result."""
    done = Signal(object)
    partial = Signal(object)
    failed = Signal(str)

    def __init__(self, parent, work):
        super().__init__(parent)
        self.work, self.cancel = work, threading.Event()

    def run(self):
        try:
            self.done.emit(self.work(self.cancel, self.partial.emit))
        except Cancelled:
            pass
        except RestoreError as e:
            self.failed.emit(str(e))
        except Exception:               # (never leaves the window waiting)
            self.failed.emit("That didn't work. Was the stick unplugged?")


def _preview(version, cancel, _partial):
    """What to show of that version: ("text", str), ("image", QImage) or ("none", words)."""
    head = read_head(version, TEXT_PREVIEW)
    if not head:
        return "none", "This file is empty."
    kind = ""
    if QMimeDatabase is not None:
        mime = QMimeDatabase().mimeTypeForFileNameAndData(shown(version.rel), QByteArray(head))
        kind = "text" if mime.inherits("text/plain") else "image" if mime.name().startswith("image/") else ""
    if kind == "image":
        if version.size > IMAGE_PREVIEW:
            return "none", "This picture is too big to show here. Open it to look at it."
        fd, _st = open_version(version)
        try:
            data = bytearray()
            while len(data) <= IMAGE_PREVIEW:
                if cancel.is_set():
                    raise Cancelled()
                chunk = os.read(fd, CHUNK)
                if not chunk:
                    break
                data += chunk
        finally:
            os.close(fd)
        buffer = QBuffer()
        buffer.setData(QByteArray(bytes(data)))
        buffer.open(QIODevice.OpenModeFlag.ReadOnly)
        reader = QImageReader(buffer)
        reader.setAutoTransform(True)
        full = reader.size()
        if full.isValid() and (full.width() > 640 or full.height() > 480):
            reader.setScaledSize(full.scaled(QSize(640, 480), Qt.AspectRatioMode.KeepAspectRatio))
        image = reader.read()
        if image.isNull():
            return "none", "Flint can't show this picture here. Open it to look at it."
        return "image", image
    if kind == "text" or (head and b"\0" not in head[:4096] and _mostly_text(head)):
        words = head.decode("utf-8", "replace")
        if version.size > len(head):
            words += "\n\n[…] (Only the beginning is shown here.)"
        return "text", words
    return "none", "Flint can't show this kind of file here. Open it to look at it."


def _mostly_text(data):
    try:
        data.decode("utf-8")
        return True
    except UnicodeDecodeError as e:
        return e.start > len(data) - 4         # (cut off in the middle of a letter)


def _label(words="", rich=False):
    label = QLabel(words)
    label.setWordWrap(True)
    label.setTextFormat(Qt.TextFormat.RichText if rich else Qt.TextFormat.PlainText)
    label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByKeyboard
                                  | Qt.TextInteractionFlag.TextSelectableByMouse)
    return label


def _button(words, action):
    b = QPushButton(words)
    b.setAutoDefault(False)
    b.clicked.connect(lambda: action())
    return b


class RestoreDialog(QDialog):
    """Get a file back: search, preview, Restore a copy."""

    def __init__(self, sources, home=None, parent=None):
        super().__init__(parent)
        self.sources, self.home = list(sources), home or os.path.expanduser("~")
        self.found, self.searching, self.looking, self.copying = [], None, None, None
        self.restored = None
        self.setWindowTitle("Get a file back")
        self.setWindowIcon(QIcon.fromTheme("document-revert"))
        self.resize(760, 700)

        dates = [s.label for s in self.sources]
        intro = _label(
            "Type part of the file's name. Flint looks for it in the backups on your spare stick and shows each "
            "version it finds. \"Restore a copy\" puts that version next to your file in Home, under a new name: "
            "nothing you have now is replaced.")
        self.dates = _label("Backups on this stick: " + "; ".join(dates) + "." if dates else
                            "Flint can't find any backups on this stick.")
        undo = _label("Looking for a file you deleted or changed? This is the place. \"Undo the last update\" in Start is "
                      "something else: it puts Flint itself back as it was before an update, and doesn't bring "
                      "back files.")
        self.query = QLineEdit()
        self.query.setPlaceholderText("For example: essay")
        self.query.setAccessibleName("Name of the file")
        self.query.setClearButtonEnabled(True)
        ask = QLabel("&Look for:")
        ask.setBuddy(self.query)
        self.search_button = _button("&Search", self.search)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.search)
        # (Searching by itself from two letters on; Enter searches for one.)
        self.query.textChanged.connect(lambda t: self.timer.start() if len(t.strip()) != 1 else self.timer.stop())
        self.query.returnPressed.connect(self.search)
        self.status = _label("")
        self.status.setAccessibleName("What Flint found")

        self.results = QListWidget()
        self.results.setAccessibleName("Files found")
        self.results.setWordWrap(True)
        self.results.currentRowChanged.connect(self.chose_file)
        self.versions = QListWidget()
        self.versions.setAccessibleName("Versions of the chosen file")
        self.versions.setWordWrap(True)
        self.versions.currentRowChanged.connect(self.chose_version)
        self.versions.itemActivated.connect(lambda _: self.restore())

        self.preview = QStackedWidget()
        self.preview_words = _label("Choose a version to see it here.")
        self.preview_words.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_text = QPlainTextEdit()
        self.preview_text.setReadOnly(True)
        self.preview_text.setAccessibleName("What the version says")
        self.preview_image = QLabel()
        self.preview_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_image.setAccessibleName("The picture in this version")
        for w in (self.preview_words, self.preview_text, self.preview_image):
            self.preview.addWidget(w)

        self.open_button = _button("&Open this version", self.open_version)
        self.open_button.setToolTip("Opens it from the backup. Changes to it can't be saved there: restore a copy to "
                                    "work on it.")
        self.restore_button = _button("&Restore a copy", self.restore)
        self.show_button = _button("S&how it in Files", self.show_it)
        self.show_button.setVisible(False)
        self.progress = QProgressBar()
        self.progress.setVisible(False)
        self.progress.setAccessibleName("Copying")
        close = _button("Close", self.close)

        split = QSplitter(Qt.Orientation.Vertical)
        split.setChildrenCollapsible(False)
        files = QWidget()
        box = QVBoxLayout(files)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.results)
        detail = QWidget()
        box = QVBoxLayout(detail)
        box.setContentsMargins(0, 0, 0, 0)
        versions_label = QLabel("&Versions:")
        versions_label.setBuddy(self.versions)
        box.addWidget(versions_label)
        box.addWidget(self.versions, 1)
        box.addWidget(self.preview, 2)
        split.addWidget(files)
        split.addWidget(detail)
        split.setSizes([200, 400])

        layout = QVBoxLayout(self)
        for w in (intro, self.dates, undo):
            layout.addWidget(w)
        line = QHBoxLayout()
        line.addWidget(ask)
        line.addWidget(self.query, 1)
        line.addWidget(self.search_button)
        layout.addLayout(line)
        layout.addWidget(self.status)
        layout.addWidget(split, 1)
        layout.addWidget(self.progress)
        line = QHBoxLayout()
        line.addWidget(self.show_button)
        line.addStretch(1)
        for w in (self.open_button, self.restore_button, close):
            line.addWidget(w)
        layout.addLayout(line)
        self.setTabOrder(self.query, self.search_button)
        self.setTabOrder(self.search_button, self.results)
        self.setTabOrder(self.results, self.versions)
        self.setTabOrder(self.versions, self.preview_text)
        self.setTabOrder(self.preview_text, self.open_button)
        self.setTabOrder(self.open_button, self.restore_button)
        self.query.setFocus()
        self.query.setEnabled(bool(self.sources))
        self.search_button.setEnabled(bool(self.sources))
        self.chose_file(-1)

    # Work off the window's thread

    def start(self, work, done, failed, partial=None, slot="searching"):
        """Its answers count only while it is still the window's job of that kind."""
        job = Work(None, work)

        def mine(handler):
            return lambda value: handler(value) if getattr(self, slot, None) is job else None
        job.done.connect(mine(done))
        job.failed.connect(mine(failed))
        if partial:
            job.partial.connect(mine(partial))
        _RUNNING.add(job)
        job.finished.connect(lambda: (_RUNNING.discard(job), job.deleteLater()))
        setattr(self, slot, job)
        job.start()
        return job

    @staticmethod
    def stop(job):
        if job is not None:
            try:
                job.cancel.set()
                return job
            except RuntimeError:            # (already gone)
                pass
        return None

    # Searching

    def search(self):
        self.timer.stop()
        query = self.query.text().strip()
        self.stop(self.searching)
        self.searching = None
        if not query:
            self.set_found(Report([]), "")
            return
        if not matches(query):
            return
        self.say(f"Looking in {len(self.sources)} backup{'s' if len(self.sources) != 1 else ''}…")
        sources, home = self.sources, self.home
        self.start(lambda cancel, partial: search(sources, query, home, cancel, partial),
                   done=lambda r: self.set_found(r, query, last=True), failed=self.say,
                   partial=lambda r: self.set_found(r, query), slot="searching")

    def set_found(self, report, query, last=False):
        keep = self.current_file()
        keep = keep.rel if keep else None
        self.found = report.found
        self.results.blockSignals(True)
        self.results.clear()
        row = -1
        for i, f in enumerate(self.found):
            item = QListWidgetItem(f"{shown(f.name)}\n{where(f.rel)} · {f.summary()} · "
                                   f"{len(f.versions)} version{'s' if len(f.versions) != 1 else ''}")
            item.setToolTip(shown(f.rel))
            self.results.addItem(item)
            if f.rel == keep:
                row = i
        self.results.blockSignals(False)
        if row >= 0:
            self.results.setCurrentRow(row)
        else:
            self.chose_file(-1)
        if not query:
            self.say("")
            return
        n = len(self.found)
        words = (f"Found {n}{' or more' if report.more else ''} file{'s' if n != 1 else ''} named like "
                 f"\"{query}\"." if n else f"No file named like \"{query}\" in the backups.")
        if report.more:
            words += " Type more of the name to see fewer."
        if report.unreadable:
            words += (f" {report.unreadable} folder{'s' if report.unreadable != 1 else ''} couldn't be opened (other "
                      "accounts' files, or damaged ones).")
        if not last:
            words += f" Still looking ({report.done} of {len(self.sources)} backups)…"
        elif n:
            words += " Choose one to see its versions."
        self.say(words, announce_it=last)

    def say(self, words, announce_it=True):
        self.status.setText(words)
        if announce_it and words:
            announce(self.status, words)

    # Choosing

    def current_file(self):
        row = self.results.currentRow()
        return self.found[row] if 0 <= row < len(self.found) else None

    def current_version(self):
        f, row = self.current_file(), self.versions.currentRow()
        return f.versions[row] if f and 0 <= row < len(f.versions) else None

    def chose_file(self, _row):
        f, before = self.current_file(), self.current_version()
        keep = before.source.root if before else None
        self.versions.blockSignals(True)
        self.versions.clear()
        for v in f.versions if f else []:
            state = {"same": "Size and date match your file now.", "changed": "Different from your file now.",
                     "gone": "Not in Home now."}[f.state(v)]
            also = ""
            if len(v.sources) > 1:
                also = f" Also in {len(v.sources) - 1} older backup{'s' if len(v.sources) > 2 else ''}."
            item = QListWidgetItem(f"{v.source.label}: saved {saved(v.mtime_ns)}, {size(v.size)}. {state}{also}")
            self.versions.addItem(item)
        self.versions.blockSignals(False)
        if f and f.versions:
            # (The same version stays chosen while more backups are looked through.)
            self.versions.setCurrentRow(next((i for i, v in enumerate(f.versions) if v.source.root == keep), 0))
        else:
            self.chose_version(-1)

    def enable(self):
        v = self.current_version()
        self.open_button.setEnabled(v is not None)
        self.restore_button.setEnabled(v is not None and self.copying is None)

    def chose_version(self, _row):
        v = self.current_version()
        self.enable()
        self.stop(self.looking)
        self.looking = None
        self.preview_text.clear()
        self.preview_image.clear()
        if v is None:
            self.show_words("Choose a file and one of its versions to see it here.")
            return
        self.show_words("One moment…")
        self.start(lambda cancel, partial: _preview(v, cancel, partial), done=self.show_preview,
                   failed=self.show_words, slot="looking")

    def show_words(self, words):
        self.preview_words.setText(words)
        self.preview.setCurrentWidget(self.preview_words)

    def show_preview(self, what):
        kind, value = what
        if kind == "text":
            self.preview_text.setPlainText(value)
            self.preview.setCurrentWidget(self.preview_text)
        elif kind == "image":
            self.preview_image.setPixmap(QPixmap.fromImage(value))
            self.preview.setCurrentWidget(self.preview_image)
        else:
            self.show_words(value)

    # Doing

    def open_version(self):
        v = self.current_version()
        if v is None:
            return
        try:
            fd, _st = open_version(v)       # (checks it: no link on the way, an ordinary file)
            os.close(fd)
        except RestoreError as e:
            self.say(str(e))
            return
        run_quietly("xdg-open", path_of(v))

    def restore(self):
        v = self.current_version()
        if v is None or self.copying is not None:
            return
        f = self.current_file()
        home = self.home
        self.restore_button.setEnabled(False)
        self.show_button.setVisible(False)
        self.progress.setRange(0, 0)
        self.progress.setVisible(v.size > 20 * 1000 ** 2)
        self.say(f"Copying \"{shown(f.name)}\"…")

        def work(cancel, partial):
            return restore_copy(v, home, cancel, lambda done, whole: partial((done, whole)))

        def going(step):
            done, whole = step
            if whole:
                self.progress.setRange(0, 1000)
                self.progress.setValue(int(done * 1000 / whole))

        self.start(work, done=self.restored_it, failed=self.not_restored, partial=going, slot="copying")

    def restored_it(self, result):
        self.copying = None
        self.progress.setVisible(False)
        self.restored = result
        place = "Home" if result.folder == self.home else shown(os.path.relpath(result.folder, self.home))
        words = f"Restored. The copy is \"{shown(result.name)}\" in {place}."
        if result.elsewhere:
            words += " (Its own folder couldn't be used, so it is in \"Restored files\".)"
        self.say(words)
        self.show_button.setVisible(True)
        self.show_button.setFocus()
        self.refresh_current()
        self.enable()

    def not_restored(self, words):
        self.copying = None
        self.progress.setVisible(False)
        self.say(words)
        self.enable()

    def refresh_current(self):
        """What is in Home at the file's place, again."""
        f = self.current_file()
        if f:
            f.now = now_in_home(self.home, f.rel)
            f.now_kind = "missing" if f.now is None else "file" if stat.S_ISREG(f.now.st_mode) else "other"

    def show_it(self):
        if self.restored:
            show_in_folder(self.restored.path)

    # Closing: nothing may still have a file of the stick open, or it can't be closed.

    def done(self, code):
        jobs = [j for j in (self.stop(self.searching), self.stop(self.looking), self.stop(self.copying)) if j]
        self.searching = self.looking = self.copying = None
        # A stopped job lets go of the stick's file at once, unless the stick hangs.
        for job in jobs:
            try:
                job.wait(10_000)
            except RuntimeError:
                pass
        super().done(code)
