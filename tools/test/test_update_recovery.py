"""Local regressions for updates and Undo. No Linux system, disk image or root required.

Run with python -B tools/test/test_update_recovery.py. On Windows the shell is
Git for Windows, never the system bash.exe launcher. All paths are in scratch
folders, and the system commands used by Flint are stand-ins.
"""
import importlib.util
import importlib.machinery
import os
from pathlib import Path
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
        self.m.subprocess.run.assert_called_once_with(["/usr/lib/flint/boot-once", "flint-undo", NEW])
        self.assertEqual(self.m.os.unlink.call_args_list, [call("trigger"), call("action")])

    def test_changed_snapshot_at_logout_is_refused(self):
        self.m.subprocess.run.return_value.returncode = 3
        self.assertEqual(self.restart(self.listener), 3)
        self.assertIn("notice U-23", self.m.subprocess.run.call_args.args[0][-1])
        self.m.os.unlink.assert_not_called()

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


if __name__ == "__main__":
    unittest.main()
