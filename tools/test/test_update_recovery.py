"""Local regressions for updates and Undo. No Linux system, disk image or root required.

Run with python -B tools/test/test_update_recovery.py. On Windows the shell is
Git for Windows, never the system bash.exe launcher. All paths are in scratch
folders, and the system commands used by Flint are stand-ins.
"""
import importlib.util
import importlib.machinery
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import MagicMock, Mock, call, patch

ROOT = Path(__file__).resolve().parents[2]
UPDATES = ROOT / "packages/flint-updates/root/usr/lib/flint"
BOOT = ROOT / "packages/flint-boot/root/usr/lib/flint"
NEW = "update-20261214-120000"
OLD = "update-20261212-090000"
BASH = (Path(shutil.which("git")).parents[1] / "bin/bash.exe" if os.name == "nt"
        else Path(shutil.which("bash")))


class Restart(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("undo_restart", UPDATES / "undo_restart.py")
        self.m = m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        # Activate org.kde.Shutdown, look up the bus owner and pid, request restart.
        m.subprocess = Mock()
        m.subprocess.check_output.side_effect = ["u 1", 's ":1.45"', "u 2345", ""]
        m.subprocess.run.return_value.returncode = 0
        m.os = Mock()
        m.os.pidfd_open.return_value = 99
        m.socket = MagicMock()
        self.listener = m.socket.socket.return_value.__enter__.return_value
        self.conn = MagicMock()
        self.listener.accept.return_value = (self.conn, None)
        self.conn.getsockopt.return_value = struct.pack("3i", 5432, 1000, 1000)
        m.child_of = Mock(return_value=True)
        m.select = Mock()

    def restart(self, *events):
        self.m.select.select.side_effect = [([e], [], []) for e in events]
        result = self.m.restart("ann", 1000, NEW, "trigger", "action")
        self.m.os.close.assert_called_once_with(99)
        return result

    def test_cancel_at_save_prompt_leaves_next_start_alone(self):
        self.assertEqual(self.restart(99), 0)
        self.assertEqual(self.m.subprocess.check_output.call_args.args[0][-4:],
                         [":1.45", "/Shutdown", "org.kde.Shutdown", "logoutAndReboot"])
        self.m.subprocess.run.assert_not_called()
        self.m.os.unlink.assert_not_called()

    def test_wait_for_this_sessions_hook(self):
        self.m.child_of.side_effect = [False, True]
        self.assertEqual(self.restart(self.listener, self.listener), 0)
        self.listener.bind.assert_called_once_with("\0flint-undo-2345")
        self.assertEqual(self.m.child_of.call_args_list, [call(5432, 2345)] * 2)
        # The request is on the stick before the next start can use the copy.
        self.assertEqual(self.m.subprocess.run.call_args_list, [
            call(["/bin/sh", "-c", self.m.REQUEST, "sh", NEW]),
            call(["/usr/lib/flint/boot-once", "flint-undo", NEW])])
        self.assertEqual(self.m.os.unlink.call_args_list, [call("trigger"), call("action")])

    def test_changed_snapshot_at_logout_is_refused(self):
        self.m.subprocess.run.return_value.returncode = 3
        self.assertEqual(self.restart(self.listener), 3)
        self.assertEqual(self.m.subprocess.run.call_args, call(["/bin/sh", "-c", self.m.REFUSED]))
        self.assertIn("notice U-23", self.m.REFUSED)
        self.m.os.unlink.assert_not_called()

    def test_missing_boot_helper_takes_the_request_back(self):
        self.m.subprocess.run.side_effect = [Mock(returncode=0), OSError(), Mock(returncode=0)]
        self.assertEqual(self.restart(self.listener), 3)
        self.assertEqual(self.m.subprocess.run.call_args, call(["/bin/sh", "-c", self.m.REFUSED]))

    def test_failed_undo_is_reported_once_even_after_todays_notice(self):
        path = ROOT / "packages/flint-system/root/usr/lib/flint/flint-health"
        loader = importlib.machinery.SourceFileLoader("health", str(path))
        health = importlib.util.module_from_spec(importlib.util.spec_from_loader("health", loader))
        with patch.dict("sys.modules", {"fcntl": Mock()}):
            loader.exec_module(health)
        facts = dict(now=1797249600, session="first", pc="pc", free=10 * 2**30,
                     backup_tool=True, updates=[dict(id="U-23", created="today")])
        state = dict(normal_day=health.datetime.date.fromtimestamp(facts["now"]).isoformat(),
                     shown={}, snooze={}, told={}, days=[])
        self.assertEqual([i for i, _ in health.decide(facts, state)], ["U-23"])
        facts["session"] = "second"
        self.assertEqual(health.decide(facts, state), [])

    def test_failed_restart_request_never_forces_a_reboot(self):
        self.m.subprocess.check_output.side_effect = ["u 1", 's ":1.45"', "u 2345", OSError()]
        with self.assertRaises(OSError):
            self.restart()
        self.m.subprocess.run.assert_not_called()
        self.m.os.unlink.assert_not_called()

    def test_shutdown_hook_waits_for_the_result(self):
        hook = ROOT / "packages/flint-updates/root" / self.m.HOOK.lstrip("/")
        with patch("socket.socket") as sock, patch("os.getppid", return_value=2345):
            # AF_UNIX may be absent from Windows Python.
            channel = sock.return_value.__enter__.return_value
            channel.getsockopt.return_value = struct.pack("3i", 3456, 0, 0)
            with patch("socket.AF_UNIX", 1, create=True), patch("socket.SO_PEERCRED", 17, create=True):
                exec(compile(hook.read_bytes(), str(hook), "exec"), {})
        channel.connect.assert_called_once_with("\0flint-undo-2345")
        channel.recv.assert_called_once_with(1)


class Shell(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.work = Path(scratch.name)
        (self.work / "bin").mkdir()

    def write(self, path, text):
        f = self.work / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8", newline="\n")

    def stub(self, name, text):
        self.write("bin/" + name, "#!/bin/sh\n" + text + "\n")
        (self.work / "bin" / name).chmod(0o755)

    def shell(self, program, *args, code=0, bash=False):
        self.write("test.sh", program)
        run = 'export PATH="$PWD/bin:/usr/bin:/bin"; exec ' + ("bash" if bash else "dash") + ' test.sh "$@"'
        env = dict(os.environ)
        for k in ("BASH_ENV", "ENV", "CDPATH"):
            env.pop(k, None)
        p = subprocess.run([str(BASH), "--noprofile", "--norc", "-c", run, "test", *args],
                           cwd=self.work, env=env, capture_output=True, text=True, timeout=20)
        self.assertEqual(p.returncode, code, p.stdout + p.stderr)
        return p.stdout


class BootMenu(Shell):
    def setUp(self):
        super().setUp()
        self.program = (BOOT / "boot-once").read_text(encoding="utf-8").replace(
            "/usr/lib/flint/", "./").replace("/boot/grub", "grub").replace(
            "/var/lib/flint/", "state/").replace("/etc/", "etc/")
        self.write("boot-lib.sh", "in_chroot() { return 1; }\nboot_is_there() { :; }\ntake_boot_lock() { :; }\n")
        self.write("undo-copies", "#!/bin/sh\necho " + NEW + " kernel date\n")
        (self.work / "undo-copies").chmod(0o755)
        self.stub("grub-reboot", 'echo "next_entry=$1" > grub/grubenv')
        self.stub("grub-editenv", 'cat "$1"')
        self.stub("sync", ":")
        self.stub("update-grub", 'test "$FLINT_STRICT" = 1 && cp replacement grub/grub.cfg')
        self.menu = "menuentry 'Undo' --class gnu-linux --id flint-undo {\n\tlinux\t/vmlinuz ro flint.undo=%s quiet\n}\n"
        self.write("grub/grub.cfg", self.menu % OLD)

    def test_preview_refreshes_without_arming(self):
        self.write("replacement", self.menu % NEW)
        self.shell(self.program, "flint-undo", NEW, "--check")
        self.assertFalse((self.work / "grub/grubenv").exists())
        self.shell(self.program, "flint-undo", NEW)
        self.assertEqual((self.work / "grub/grubenv").read_text().strip(), "next_entry=flint-undo")

    def test_refuse_a_different_copy_or_failed_refresh(self):
        self.shell(self.program, "flint-undo", OLD, code=3)
        self.shell(self.program, "flint-undo", NEW, code=3)
        self.assertFalse((self.work / "grub/grubenv").exists())

    def test_stale_menu_cannot_be_passed_by_another_entry(self):
        self.write("replacement", self.menu % OLD + self.menu.replace("flint-undo", "other") % NEW)
        self.shell(self.program, "flint-undo", NEW, code=3)
        self.assertFalse((self.work / "grub/grubenv").exists())

    def test_duplicate_options_are_refused(self):
        self.write("replacement", self.menu % (NEW + " flint.undo=" + OLD))
        self.shell(self.program, "flint-undo", code=3)
        self.assertFalse((self.work / "grub/grubenv").exists())

    def test_other_start_choices_still_work(self):
        self.write("grub/grub.cfg", "menuentry 'Test' --id flint-check {\n}\n")
        self.shell(self.program, "flint-check")
        self.assertIn("flint-check", (self.work / "grub/grubenv").read_text())


class Finish(Shell):
    def finish(self, boot, repair, code):
        source = (UPDATES / "update-finish").read_text(encoding="utf-8")
        body = source[source.index("wrap_up()"):source.index("# In a process of its own")]
        self.stub("sync", ":")
        self.stub("apt-get", "echo cleaned > cleaned")
        self.stub("install-bootloader", 'echo "$*" > options; exit ' + str(boot))
        self.stub("update-repair", "echo called > repair; rm -f marker; exit " + str(repair))
        self.shell("""
set -u
state=ready SERVICE_RESULT=success MARKER=marker UPD=. RESULTS=result
RUN=. PREPARED=prepared COPY=copy REARM=rearm ONLINE=online done_file=done
touch copy prepared rearm result
time_note() { :; }
progress_stage() { :; }
results_bad() { return 1; }
dpkg_clean() { :; }
test_point() { :; }
fast_off() { :; }
notice_clear() { :; }
boot_fingerprint() { :; }
say() { :; }
""" + body.replace("/usr/lib/flint/", "") + "\nwrap_up\n", code=code)
        self.assertIn("--check", (self.work / "options").read_text())

    def test_failed_repair_preserves_downloads_and_marker(self):
        self.finish(1, 1, 1)
        for name in ("marker", "repair", "copy", "prepared"):
            self.assertTrue((self.work / name).exists(), name)
        for name in ("done", "cleaned", "result"):
            self.assertFalse((self.work / name).exists(), name)

    def test_repaired_boot_files_allow_success(self):
        self.finish(1, 0, 0)
        for name in ("done", "repair", "cleaned"):
            self.assertTrue((self.work / name).exists(), name)
        self.assertFalse((self.work / "marker").exists())

    def test_healthy_boot_files_skip_repair(self):
        self.finish(0, 1, 0)
        self.assertTrue((self.work / "done").exists())
        self.assertFalse((self.work / "repair").exists())


class FileCheck(Shell):
    def setUp(self):
        super().setUp()
        self.source = (UPDATES / "update-from-file").read_text(encoding="utf-8")

    def check(self, root=4 * 2**30, boot=200 * 2**20, code=0, size="1024"):
        source = self.source
        cleanup = source[source.index('STAGE=""'):source.index("# stop TEXT")]
        body = source[source.index("# ---- 2. The package source"):source.index("# ---- 4. Everything")]
        body = body.replace("/var/tmp", "tmp").replace("/var/lib/apt/lists", "lists")
        body = body.replace("/etc/apt/", "etc/apt/").replace("/usr/lib/flint/undo-copies", "undo-copies")
        for name in ("input/repo/new", "input/flint-local.pref", "repo/old",
                     "repo.new/other", "lists/index", "tmp/keep"):
            self.write(name, "unchanged")
        self.write("input/flint-local.sources", "URIs: copy:/var/lib/flint/repo\n")
        self.stub("df", 'echo "$BOOT"')
        self.stub("undo-copies", "touch tidied")
        self.stub("apt-cache", 'echo "$*" >> calls; echo "Installed-Size: $SIZE"')
        self.stub("apt-get", """
echo "$*" >> calls
case " $* " in
    *" update "*) cat tmp/from-file.*/only/flint-local.sources >> sources
                  for file in tmp/from-file.*/lists/index; do echo private > "$file"; done ;;
    *" -s "*) echo "Inst flint-test [1] (2 Flint:trixie [all])" ;;
    *" --print-uris "*) echo "'$(ls -d tmp/from-file.*/repo | sed 's/^/copy:/')/a.deb' a.deb 10" ;;
esac""")
        out = self.shell("""
set -u
CHECK=yes RUN=run REPO=repo SOURCE=flint-local.sources PREF=flint-local.pref DIR=input LOG=log
GiB=1073741824 MiB=1048576
export SPACE=$1 BOOT=$2 SIZE=$3
debian=(); wanted=(flint-test=2); settings=()
value() { echo no; }
free_bytes() { echo "$SPACE"; }
tell() { echo "$*"; }
stop() { put_back; echo "$*"; exit 1; }
mkdir -p etc/apt/sources.list.d etc/apt/preferences.d
""" + cleanup + body, str(root), str(boot), size, code=code, bash=True)
        for name in ("repo/old", "repo.new/other", "lists/index"):
            self.assertEqual((self.work / name).read_text(), "unchanged")
        self.assertFalse((self.work / "tidied").exists())
        self.assertFalse(list((self.work / "tmp").glob("from-file.*")))
        self.assertIn("URIs: copy:tmp/from-file.", (self.work / "sources").read_text())
        for line in (self.work / "calls").read_text().splitlines():
            self.assertIn("Dir::State::lists=tmp/from-file.", line)
        return out

    def test_preview_leaves_live_source_and_package_lists_alone(self):
        self.assertIn("checks passed", self.check())

    def test_preview_rejects_full_startup_area(self):
        self.assertIn("start-up area", self.check(boot=200 * 2**20 - 1, code=1))

    def test_preview_counts_packages_without_deleting_undo_copies(self):
        self.assertIn("too full", self.check(root=3 * 2**30 + 2**20 - 1, code=1))

    def test_preview_requires_package_sizes(self):
        self.assertIn("room the packages need", self.check(size="", code=1))

    def test_preview_requires_free_space_measurement(self):
        self.assertIn("room is left", self.check(root="unknown", code=1))

    def test_bad_startup_files_trigger_rollback(self):
        body = self.source[self.source.index("FLINT_STRICT=1 update-grub"):self.source.index("# ---- Done")]
        self.stub("update-grub", ":")
        self.stub("install-bootloader", 'echo "$*" > options; exit 1')
        out = self.shell('go_back() { echo "$1"; exit 5; }\n' + body.replace("/usr/lib/flint/", ""),
                         code=5, bash=True)
        self.assertIn("--check", (self.work / "options").read_text())
        self.assertIn("start-up files", out)

    def test_rollback_uses_file_helper_even_before_boot_package_is_updated(self):
        start = self.source.index("go_back()")
        body = self.source[start:self.source.index('rm -rf "${BOOT_BEFORE:?}"', start)]
        self.write("input/boot-once", 'echo "$*" > choice\n')
        self.write("log", "failed")
        out = self.shell("""
set -u
DIR=input MARKER=marker LOG=log KEPT_LOG=kept
copy=$1
boot_back() { :; }
tell() { echo "$*"; }
put_back() { touch restored; }
sync() { :; }
""" + body + '\ngo_back failed\n', NEW, code=1, bash=True)
        self.assertEqual((self.work / "choice").read_text().strip(), "flint-undo " + NEW)
        self.assertTrue((self.work / "restored").exists())
        self.assertIn("goes back", out)


class UndoCopies(Shell):
    def setUp(self):
        super().setUp()
        self.program = (UPDATES / "undo-copies").read_text(encoding="utf-8").replace(
            "/usr/lib/flint/updates-lib.sh", "./lib").replace("/.snapshots", "snapshots").replace(
            "/usr/local/share/applications", "applications").replace("/usr/share/flint", "assets").replace(
            "/proc/cmdline", "cmdline").replace("/boot/", "boot/")
        lib = (UPDATES / "updates-lib.sh").read_text(encoding="utf-8")
        self.write("lib", r"""
COPIES=snapshots/updates PENDING_COPY=pending RUN=run UNDONE=undone GiB=1073741824
boot_is_there() { return 1; }
start_pending() { [ -s pending ]; }
write_file() { printf '%s\n' "$2" > "$1"; }
say() { :; }
test_point() { :; }
""" + lib[lib.index("copy_time()"):lib.index("# ---- Packages")])
        self.write("cmdline", "")
        self.write("assets/org.flint.undo.desktop", "Undo")
        self.stub("mountpoint", ":")
        self.stub("sync", ":")
        self.stub("btrfs", 'case "$2" in snapshot) mkdir "$5";; delete) rmdir "$5";; sync) :;; *) exit 1;; esac')
        self.stub("date", """case "$1" in
    +%s) echo 1797249600 ;;
    -u) if [ "$2" = "-d" ]; then /usr/bin/date "$@"; else echo 2026-12-14T12:00:00Z; fi ;;
    *) /usr/bin/date "$@" ;;
esac""")
        self.copies = self.work / "snapshots/updates"

    def test_new_copy_wins_after_clock_is_set_back(self):
        future = "update-20991231-000000"
        (self.copies / future).mkdir(parents=True)
        self.write(f"snapshots/updates/{future}.info", "kernel=old\ncreated=2099-12-31T00:00:00Z\n")
        new = self.shell(self.program, "create").strip()
        self.assertLess(new, future)
        self.assertEqual(self.shell(self.program, "newest").split()[0], new)

    def test_same_second_creations_keep_newest_and_protected_copy(self):
        first, middle, last = [self.shell(self.program, "create").strip() for _ in range(3)]
        self.assertEqual(len({first, middle, last}), 3)
        self.assertEqual(self.shell(self.program, "newest").split()[0], last)
        self.assertEqual(self.shell(self.program, "protected").strip(), first)
        self.shell(self.program, "surplus")
        self.assertEqual({p.name for p in self.copies.iterdir() if p.is_dir()}, {first, last})


class Lib(Shell):
    """The real updates-lib.sh, with its folders in the scratch folder:
    SYSTEM is the system that runs (its /), COPIES the undo copies."""
    SYSTEM = "sys"
    COPIES = "snapshots/updates"

    def setUp(self):
        super().setUp()
        lib = (UPDATES / "updates-lib.sh").read_text(encoding="utf-8")
        for old, new in (("UPD=/var/lib/flint/updates", f"UPD={self.SYSTEM}/var/lib/flint/updates"),
                         ("RUN=/run/flint", "RUN=run"),
                         ("TRIGGER=/system-update", f"TRIGGER={self.SYSTEM}/system-update"),
                         ("/var/lib/PackageKit/", f"{self.SYSTEM}/var/lib/PackageKit/"),
                         ("FAST_CONF=/etc/apt/", f"FAST_CONF={self.SYSTEM}/etc/apt/"),
                         ("COPIES=/.snapshots/updates", f"COPIES={self.COPIES}"),
                         ("PATH=/usr/lib/flint/dpkg-path:/usr/sbin:/usr/bin:/sbin:/bin", 'PATH="$PWD/bin:/usr/bin:/bin"'),
                         (". /usr/lib/flint/boot-lib.sh", ". ./boot-lib.sh")):
            self.assertIn(old, lib)
            lib = lib.replace(old, new)
        self.write("lib", lib)
        self.write("boot-lib.sh", "boot_is_there() { :; }\n")
        for name in ("sync", "sleep", "plymouth", "systemctl"):
            self.stub(name, 'echo "' + name + ' $*" >> calls')
        self.upd = self.work / self.SYSTEM / "var/lib/flint/updates"

    def program(self, name, *more):
        text = (UPDATES / name).read_text(encoding="utf-8").replace(
            "/usr/lib/flint/updates-lib.sh", "./lib")
        for old, new in more:
            self.assertIn(old, text)
            text = text.replace(old, new)
        return text

    def notices(self):
        return sorted(p.stem for p in (self.upd / "notices").glob("*.json"))


class UndoOutcome(Lib):
    """Finding 6 of docs/first-use-review.md: an Undo that didn't happen at the
    start is explained after it (U-23), and one that did never is."""
    def outcome(self):
        self.shell(self.program("undo-outcome"))

    def note(self, name, text):
        self.write(f"{self.SYSTEM}/var/lib/flint/updates/{name}", text + "\n")

    def test_request_without_the_undo_tells_once(self):
        self.note("undo-requested", NEW)
        self.outcome()
        self.assertEqual(self.notices(), ["U-23"])
        self.assertFalse((self.upd / "undo-requested").exists())
        (self.upd / "notices/U-23.json").unlink()
        self.outcome()
        self.assertEqual(self.notices(), [])

    def test_failure_noted_in_the_initramfs(self):
        self.note("undo-failed", NEW)
        self.outcome()
        self.assertEqual(self.notices(), ["U-23"])
        self.assertFalse((self.upd / "undo-failed").exists())

    def test_both_notes_make_one_notice(self):
        self.note("undo-requested", NEW)
        self.note("undo-failed", NEW)
        self.outcome()
        self.assertEqual(self.notices(), ["U-23"])
        self.assertEqual(sorted(p.name for p in self.upd.iterdir()), ["notices"])

    def test_already_done_is_no_alarm(self):
        # The power went right after the swap: this system is that copy.
        self.note("undo-requested", NEW)
        self.note("undone", NEW)
        self.outcome()
        self.assertEqual(self.notices(), [])
        self.assertFalse((self.upd / "undo-requested").exists())
        self.assertTrue((self.upd / "undone").exists())
        # after-undo has finished: the copy is marked as used.
        (self.upd / "undone").unlink()
        self.note("undo-failed", NEW)
        self.write(f"{self.COPIES}/{NEW}.used", "")
        self.outcome()
        self.assertEqual(self.notices(), [])

    def test_unfinished_older_undo_doesnt_hide_a_failure(self):
        self.note("undone", OLD)
        self.note("undo-requested", NEW)
        self.outcome()
        self.assertEqual(self.notices(), ["U-23"])

    def test_nothing_asked_for(self):
        self.outcome()
        self.assertFalse(self.upd.exists())

    def test_after_undo_only_checks_when_nothing_was_undone(self):
        self.write("undo-outcome", self.program("undo-outcome"))
        self.note("undo-requested", NEW)
        self.shell(self.program("after-undo", ("/usr/lib/flint/undo-outcome", "dash ./undo-outcome")))
        self.assertEqual(self.notices(), ["U-23"])
        self.assertNotIn("plymouth", (self.work / "calls").read_text())

    def test_start_menu_request_and_refusal_scripts(self):
        spec = importlib.util.spec_from_file_location("undo_restart", UPDATES / "undo_restart.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        lib = m.LIB.replace("/usr/lib/flint/updates-lib.sh", "./lib")
        self.shell(m.REQUEST.replace(m.LIB, lib), NEW)
        self.assertEqual((self.upd / "undo-requested").read_text().strip(), NEW)
        self.shell(m.REFUSED.replace(m.LIB, lib))
        self.assertFalse((self.upd / "undo-requested").exists())
        self.assertEqual(self.notices(), ["U-23"])

    def test_unit_runs_for_every_note(self):
        unit = (UPDATES.parents[1] / "lib/systemd/system/flint-after-undo.service").read_text(encoding="utf-8")
        for name in ("undone", "undo-requested", "undo-failed"):
            self.assertIn(f"ConditionPathExists=|/var/lib/flint/updates/{name}\n", unit)
        self.assertIn("UNDO_REQUEST=$UPD/undo-requested", (UPDATES / "updates-lib.sh").read_text(encoding="utf-8"))
        self.assertIn("UNDO_FAILED=$UPD/undo-failed", (UPDATES / "updates-lib.sh").read_text(encoding="utf-8"))


class UndoAtStart(Lib):
    """The initramfs step with the real flint-undo-swap on a made-up stick
    (btrfs and exch are stand-ins), then the next start's undo-outcome."""
    SYSTEM = "top/@"
    COPIES = "top/@snapshots/updates"

    def setUp(self):
        super().setUp()
        start = (UPDATES.parents[1] / "lib/dracut/modules.d/91flint-undo/flint-undo-start.sh").read_text(encoding="utf-8")
        for old, new in (("/proc/cmdline", "cmdline"), ('"/dev/mapper/luks-', '"dev/mapper/luks-'),
                         ('"/dev/disk/by-uuid/', '"dev/disk/by-uuid/'), ('[ -b "$d" ]', '[ -e "$d" ]'),
                         ("top=/run/flint-top", "top=top"), ("/usr/lib/flint/flint-undo-swap", "dash ./swap")):
            self.assertIn(old, start)
            start = start.replace(old, new)
        self.start = start
        self.write("swap", (UPDATES / "flint-undo-swap").read_text(encoding="utf-8"))
        self.write("cmdline", f"BOOT_IMAGE=/vmlinuz root=UUID=abcd ro rd.luks.uuid=luks-1234 flint.undo={NEW} quiet\n")
        self.write("dev/mapper/luks-1234", "")
        for name in ("mount", "umount"):
            self.stub(name, ":")
        self.stub("btrfs", """case "$1 $2" in
    "subvolume snapshot") [ ! -e fail-snapshot ] && cp -a "$3" "$4" ;;
    "subvolume delete") rm -rf "$3" ;;
    "filesystem sync") : ;;
    *) exit 1 ;;
esac""")
        self.stub("exch", 'mv "$1" "$1.x" && mv "$2" "$1" && mv "$1.x" "$2"')
        self.write("top/@/etc/passwd", "ann\n")
        self.write("top/@/version", "updated\n")
        self.write("top/@/var/lib/flint/updates/notices/.keep", "")

    def copy(self):
        self.write(f"{self.COPIES}/{NEW}/version", "before\n")
        self.write(f"{self.COPIES}/{NEW}/etc/passwd", "old\n")
        self.write(f"{self.COPIES}/{NEW}.info", "kernel=6.12\n")

    def undo(self, code=0):
        self.shell(self.start, code=code)
        self.shell(self.program("undo-outcome"))
        return (self.work / "top/@/version").read_text().strip()

    def test_missing_copy_starts_as_it_was_and_tells(self):
        self.write("top/@/var/lib/flint/updates/undo-requested", NEW + "\n")
        self.assertEqual(self.undo(), "updated")
        self.assertEqual(self.notices(), ["U-23"])
        self.assertEqual(sorted(p.name for p in self.upd.iterdir()), ["notices"])

    def test_missing_copy_from_the_start_up_menu_tells_too(self):
        self.assertEqual(self.undo(), "updated")
        self.assertEqual(self.notices(), ["U-23"])

    def test_failed_swap_starts_as_it_was_and_tells(self):
        self.copy()
        self.write("fail-snapshot", "")
        self.assertEqual(self.undo(code=1), "updated")
        self.assertEqual(self.notices(), ["U-23"])
        self.assertFalse((self.work / "top/@.undo").exists())
        self.assertFalse((self.work / self.COPIES / "undo-started").exists())

    def test_undo_then_the_same_entry_again_is_never_an_alarm(self):
        self.copy()
        self.write("top/@/var/lib/flint/updates/undo-requested", NEW + "\n")
        self.assertEqual(self.undo(), "before")
        self.assertEqual((self.work / "top/@/etc/passwd").read_text(), "ann\n")
        self.assertEqual((self.upd / "undone").read_text().strip(), NEW)
        self.assertFalse((self.upd / "undo-requested").exists())
        self.assertTrue((self.work / self.COPIES / f"{NEW}.used").exists())
        self.assertEqual(self.notices(), [])
        # Chosen once more from the start-up menu: already used.
        self.assertEqual(self.undo(), "before")
        self.assertEqual(self.notices(), [])
        self.assertFalse((self.upd / "undo-failed").exists())

    def test_power_cut_after_the_swap_then_the_entry_again(self):
        self.copy()
        self.assertEqual(self.undo(), "before")
        # As if the power went before .used was written and the undone system put away.
        (self.work / self.COPIES / f"{NEW}.used").unlink()
        self.write("top/@/marker", "the copy in place\n")
        self.assertEqual(self.undo(), "before")
        self.assertTrue((self.work / "top/@/marker").exists(), "it went back a second time")
        self.assertFalse((self.work / self.COPIES / "undo-started").exists())
        self.assertEqual(self.notices(), [])


class ShutDownChoice(Lib):
    """The review's open question: "Install Updates and Shut Down", then the
    power goes at the password box. The next start is somebody's start for
    work, which must not switch off afterwards. The start right after the
    choice still does, also when the updates have to wait."""
    def run_start(self, action, tries=None, battery="80 discharging", after=None):
        pk = self.work / self.SYSTEM / "var/lib/PackageKit"
        self.write(f"{self.SYSTEM}/var/lib/PackageKit/prepared-update", "[update]\nprepared_ids=a;2;all;x\n")
        if action:
            self.write(f"{self.SYSTEM}/var/lib/PackageKit/offline-update-action", action)
        if after:
            self.write(f"{self.SYSTEM}/var/lib/flint/updates/after", after + "\n")
        if tries is not None:
            self.write("boot/grub/grubenv", f"# GRUB Environment Block\nflint_tries={tries}\n")
        self.write("etc/flint/test-battery", battery + "\n")
        self.stub("own-disk", ":")
        self.stub("grub-editenv", 'test "$2" = list && cat "$1"')
        source = self.program("update-preflight", ("/boot/grub/grubenv", "boot/grub/grubenv"),
                              ("/etc/flint/test-battery", "etc/flint/test-battery"),
                              ("/var/lib/flint/handover/active", "handover-active"),
                              ("/usr/lib/flint/own-disk", "own-disk"))
        low = int(battery.split()[0]) < 30
        source = source[:source.index("# ---- 5.")] + "exit 0\n"
        self.shell(source, code=75 if low else 0)
        self.assertFalse((pk / "offline-update-action").exists())
        chosen = (self.upd / "after").read_text().strip()
        self.shell(self.program("update-finish"))
        calls = (self.work / "calls").read_text()
        return chosen, [w for w in ("poweroff.target", "soft-reboot.target", "reboot.target")
                        if f"start {w}" in calls]

    def test_start_right_after_the_choice_switches_off(self):
        self.assertEqual(self.run_start("power-off", tries=1), ("power-off", ["poweroff.target"]))

    def test_postponed_right_after_the_choice_still_switches_off(self):
        self.assertEqual(self.run_start("power-off", tries=1, battery="20 discharging"),
                         ("power-off", ["poweroff.target"]))
        self.assertEqual(self.notices(), ["U-4"])

    def test_start_for_work_after_a_cut_password_box_goes_on(self):
        self.assertEqual(self.run_start("power-off", tries=2)[0], "reboot")

    def test_low_battery_start_for_work_after_a_cut_does_not_switch_off(self):
        self.assertEqual(self.run_start("power-off", tries=2, battery="20 discharging"),
                         ("reboot", ["soft-reboot.target"]))

    def test_saved_choice_from_a_cut_start_counts_the_same(self):
        self.assertEqual(self.run_start(None, tries=3, after="power-off")[0], "reboot")

    def test_without_a_count_the_choice_stands(self):
        self.assertEqual(self.run_start("power-off")[0], "power-off")
        self.assertEqual(ShutDownChoice.run_start(self, "power-off", tries="")[0], "power-off")

    def test_restart_choice_is_unchanged(self):
        self.assertEqual(self.run_start("reboot", tries=4)[0], "reboot")


class PreparedAfterAppUpdate(unittest.TestCase):
    """Keep unrelated downloads and their dates while a maker's app updates."""
    def setUp(self):
        path = UPDATES / "app-updates"
        loader = importlib.machinery.SourceFileLoader("app_updates", str(path))
        au = importlib.util.module_from_spec(importlib.util.spec_from_loader("app_updates", loader))
        loader.exec_module(au)
        au.log = lambda text: None
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.au, self.work = au, Path(scratch.name)

    @unittest.skipUnless(os.name == "posix" and shutil.which("apt-config"), "needs Debian's apt-config")
    def test_only_this_jobs_packagekit_hook_is_left_out_while_prepared(self):
        au, work = self.au, self.work
        prepared = work / "prepared-update"
        au.PREPARED_LISTS = [str(prepared)]
        parts = work / "parts"
        parts.mkdir()
        au.APT_PARTS = str(parts)
        (parts / "20packagekit").write_text('DPkg::Post-Invoke { "notify-packagekit"; };\n'
                                            'APT::Update::Post-Invoke-Success { "notify-packagekit"; };\n')
        (parts / "80flint-updates").write_text('DPkg::Post-Invoke { "repair-notes"; };\n')
        base = work / "base.conf"
        base.write_text(f'Dir::Etc::Parts "{parts}/";\nFlint::Source "test";\n')
        env = dict(os.environ, APT_CONFIG=str(base))

        def options():
            return subprocess.check_output(["apt-config", "dump"], env=env, text=True)
        with au.keep_prepared(env):
            self.assertIn("notify-packagekit", options())
        prepared.touch()
        with self.assertRaises(InterruptedError):
            with au.keep_prepared(env):
                private = Path(env["APT_CONFIG"])
                active = options()
                self.assertNotIn("notify-packagekit", active)
                self.assertIn("repair-notes", active)
                self.assertIn('Flint::Source "test"', active)
                raise InterruptedError()
        self.assertFalse(private.exists())
        self.assertEqual(env["APT_CONFIG"], str(base))
        self.assertIn("notify-packagekit", options())

    def test_only_the_installed_app_leaves_the_lists(self):
        au, work = self.au, self.work
        both, only = work / "pk-list", work / "flint-copy"
        both.write_text("[update]\nprepared_ids=brave-origin;1.2;amd64;x,linux-image-amd64;6.12.60;amd64;x,"
                        "libc6;2.41-12;amd64;x\n", encoding="utf-8")
        only.write_text("[update]\nprepared_ids=brave-origin;1.2;amd64;x\n", encoding="utf-8")
        os.utime(both, (1_700_000_000, 1_700_000_000))
        au.PREPARED_LISTS = (str(both), str(only))
        installed = {"brave-origin:amd64": "ii |1.2", "linux-image-amd64:amd64": "ii |6.12.57",
                     "libc6:amd64": "ii |2.41-11"}

        def run(args, **kwargs):
            if args[0] == "dpkg-query":
                return Mock(stdout=installed[args[-1]])
            have, want = args[2], args[4]
            return Mock(returncode=0 if [int(x) for x in re.split(r"\D+", have)] >=
                        [int(x) for x in re.split(r"\D+", want)] else 1)
        with patch.object(au.subprocess, "run", side_effect=run):
            au.trim_prepared({})
        self.assertEqual(both.read_text(encoding="utf-8"),
                         "[update]\nprepared_ids=linux-image-amd64;6.12.60;amd64;x,libc6;2.41-12;amd64;x\n")
        self.assertEqual(both.stat().st_mtime, 1_700_000_000)
        self.assertFalse(only.exists())


if __name__ == "__main__":
    unittest.main()
