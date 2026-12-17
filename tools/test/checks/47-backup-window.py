#!/usr/bin/python3
# smoke-timeout: 120
"""The words of the Back up Flint window (package flint-backup), without a stick
and without the service: the real window, off screen, with made-up answers.

  - folders that a backup left out are named as the person sees them in Home
  - Cancel in the password window leads back to the page they were on, with
    nothing said; any other refusal is shown
  - a stick to be rescued isn't called too small (a stick to back up to is)
  - nothing is called missing before Flint has looked; a stick that is open in
    Files can be chosen; a rescue that has no room offers to open the files
  - the progress page warns about shutting down and about the unlocked screen"""
import importlib.machinery
import importlib.util
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

sys.dont_write_bytecode = True
os.environ.update(QT_QPA_PLATFORM="offscreen", HOME="/home/robin")
loader = importlib.machinery.SourceFileLoader("flint_backup_window", "/usr/bin/flint-backup")
ui = importlib.util.module_from_spec(importlib.util.spec_from_loader("flint_backup_window", loader))
loader.exec_module(ui)
loader = importlib.machinery.SourceFileLoader("flint_backupd", "/usr/lib/flint/flint-backupd")
service = importlib.util.module_from_spec(importlib.util.spec_from_loader("flint_backupd", loader))
loader.exec_module(service)
problems = []


class Disk:
    """A 13 GB Flint stick, as flint_sticks.Disk shows it."""
    seq, title, size, layout = "7", "Test stick (13 GB)", 13 * 10**9, True


service.fb.locked_part = lambda disk: "0" * 8
service.fb.Pair.load = lambda ident: None
STICK = service.Service.describe(Disk, None, 20 * 10**9)
STATE = {"sticks": [STICK], "problem": None, "job": None, "here": None, "looked": True, "needed": 20 * 10**9,
         "files": "", "status": {"spares": [{"uuid": "0", "name": "Test spare", "last_ok": "", "proven": ""}]}}


class Window(ui.Window):
    answer = None                       # (error code, words) for the next question

    def ask(self, method, *args, then=None, failed=None):
        if self.answer:
            failed(*self.answer)

    def words(self):
        return "\n".join(label.text() for label in self.currentWidget().findChildren(ui.QLabel))


def note(text):
    print(f"PROBLEM: {text}", flush=True)
    problems.append(text)


app = ui.QApplication([])
window = Window()
window.state = STATE

window.backup_done({"left_out": ["robin/Projects", "ann/Projects"], "covers": "", "switched_off": True, "first": False,
                    "slow": 0})
shown = [line for line in window.words().splitlines() if line.startswith("•")]
if shown != ["• Projects", "• ann/Projects"]:
    note(f"the folders left out are shown as {shown}")

# Audit G4: files this stick couldn't read are named, and it isn't a plain success.
window.backup_done({"left_out": [], "covers": "", "switched_off": True, "first": False, "slow": 0,
                    "unreadable": {"gone": ["robin/Thesis.odt", "/usr/lib/x.so"], "older": ["robin/Photo.jpg"]}})
for words in ("without some files", "• Thesis.odt", "• Photo.jpg", "• /usr/lib/x.so", "may not start"):
    if words not in window.words():
        note(f"a backup without some files doesn't say: {words}")
if "everything that was saved" in window.words():
    note("a backup without some files says \"everything\"")

# Audit G8: what Flint can't read is never called empty.
for things, want, never in (
        ([["", ui.UNKNOWN, 8e9]], "can't read what is on this stick", "contains"),
        ([["PHOTOS", "FAT", 8e9], ["", ui.UNKNOWN, 8e9]], "can't read everything", "empty"),
        ([["PHOTOS", "FAT", 8e9]], "PHOTOS", "can't read")):
    words = window.whats_on_it({"kind": "files", "contents": things, "made": "", "here_made": ""})
    if want not in words or never in words:
        note(f"a stick with {things}: {words!r}")
if ui.UNKNOWN != service.fb.UNKNOWN:
    note("the window and the service have different words for what can't be read")

# Audit G7: before the spare's files are replaced, Flint asks, and offers to open
# them first; earlier backups on it can be opened too.
window.stick, started = STICK, []
start_job, window.start_job = window.start_job, lambda method, *args, **kw: started.append(method)
facts = {"plan": "update", "kind": "spare", "password": False, "title": "Test stick", "made": "2026-12-08T13:05:00Z",
         "token": "t", "contents": [], "used": [], "here_made": ""}
window.inspected(facts)
buttons = {b.text(): b for b in window.currentWidget().findChildren(ui.QPushButton)}
if started or not {"Cancel", "Open its files", "Update my backup"} <= set(buttons):
    note(f"an update of the spare began without a question: {started}, {list(buttons)}")
else:
    buttons["Open its files"].click()
    if started != ["OpenFiles"]:
        note(f"\"Open its files\" does {started}")
    started.clear()
    window.inspected(facts)
    {b.text(): b for b in window.currentWidget().findChildren(ui.QPushButton)}["Update my backup"].click()
    if started != ["Start"]:
        note(f"\"Update my backup\" does {started}")
started.clear()
window.open_spare, window.waiting = True, None
spare = dict(STICK, kind="spare", readable=True)
window.got_state(ui.json.dumps(dict(STATE, sticks=[spare])))
if started != ["OpenFiles"] or window.open_spare:
    note(f"the notice's \"Open its files\" does {started}")
window.start_job = start_job
opened, ui.run_quietly = [], lambda *command: opened.append(command[-1])
window.files_open({"folder": "/a", "earlier": [{"made": "2026-12-07T13:05:00Z", "folder": "/b"}]})
for b in window.currentWidget().findChildren(ui.QPushButton):
    if b.text().startswith("Open the files from"):
        b.click()
if opened != ["/a", "/b"]:
    note(f"the folders of the spare's earlier backups: {opened}")

# The direct search route uses the same read-only OpenFiles operation. Exercise
# the window and its worker threads with two dates and an existing file in Home.
import flint_restore as restore


def until(ready):
    end = time.monotonic() + 6
    while not ready() and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    assert ready(), "the restore window didn't finish in time"


with tempfile.TemporaryDirectory() as work:
    home, recent, old = (Path(work, name) for name in ("home", "recent", "old"))
    for folder, content in ((home, "my work now"), (recent, "recent work"), (old, "first draft")):
        folder.mkdir()
        (folder / "Essay.txt").write_text(content)
        # Same size and date do not establish that these drafts are identical.
        os.utime(folder / "Essay.txt", (1796000000, 1796000000))
    files = {"folder": str(recent), "earlier": [{"made": "2026-12-07T13:05:00Z", "folder": str(old)}]}
    window.state = dict(STATE, sticks=[spare])
    window.home()
    window.currentWidget().sticks.setCurrentRow(0)
    sources = restore.sources_from_open
    with patch.dict(os.environ, HOME=str(home)), \
            patch.object(restore, "sources_from_open", lambda f, m: sources(f, m, tops=[work])), \
            patch.object(window, "start_job", side_effect=lambda method, *a, **kw: kw["then"](files)):
        window.currentWidget().restore_button.click()
        dialog = window.findChild(restore.RestoreDialog)
        assert dialog and dialog.isModal() and opened == ["/a", "/b"]
        dialog.query.setText("essay")
        dialog.search_button.click()
        until(lambda: dialog.results.count() == 1 and len(dialog.found[0].versions) == 2)
        dialog.results.setCurrentRow(0)
        dialog.versions.setCurrentRow(1)
        until(lambda: dialog.preview_text.toPlainText() == "first draft")
        dialog.restore_button.click()
        until(lambda: dialog.restored is not None)
        assert (home / "Essay.txt").read_text() == "my work now"
        assert Path(dialog.restored.path).read_text() == "first draft"
        assert Path(dialog.restored.path).parent == home
        dialog.close()
        app.processEvents()

for status, want in ((STATE["status"], "don't have a backup"),
                     ({"spares": [{"uuid": "0", "name": "Blue", "last_ok": "2026-12-08T13:05:00Z"}]}, "Blue")):
    window.state = dict(STATE, status=status)       # audit G1
    window.backup_failed("failed", "It failed.")
    if want not in window.words():
        note(f"after a failed backup, with {status}: {window.words()!r}")
window.state, window.waiting = STATE, None

window.show_spares()
page = window.currentWidget()
for answer, stays in (("Cancelled", ""), True), (("NotAllowed", "Flint couldn't ask."), False):
    window.answer = answer
    window.start_job("Forget", "0", then=lambda _: None, page=ui.WaitPage(window, "One moment…"))
    here = window.currentWidget() is page
    if here != stays or (stays and not page.isEnabled()) or (not stays and answer[1] not in window.words()):
        note(f"after {answer[0]} the window shows: {window.words()!r}")
window.answer = None

window.show_rescue()
if window.currentWidget().sticks.item(0).text() != f"{Disk.title}\nA Flint stick.":
    note(f"the stick to be rescued: {window.currentWidget().sticks.item(0).text()!r}")
window.home()
if "Too small" not in window.currentWidget().sticks.item(0).text():
    note(f"the same stick to back up to: {window.currentWidget().sticks.item(0).text()!r}")

window.state = dict(STATE, sticks=[], looked=False)
window.home()
if "Looking" not in window.currentWidget().sticks.item(0).text():
    note(f"before Flint has looked: {window.currentWidget().sticks.item(0).text()!r}")
window.state = dict(STATE, sticks=[])
window.home()
if "No other USB stick" not in window.currentWidget().sticks.item(0).text():
    note(f"without a stick: {window.currentWidget().sticks.item(0).text()!r}")
Disk.layout, Disk.size = False, 64 * 10**9
window.state = dict(STATE, sticks=[service.Service.describe(Disk, ("mounted", "Open in Files."), 20 * 10**9)])
window.home()
window.currentWidget().sticks.setCurrentRow(0)
if not window.currentWidget().go_button.isEnabled() or "Files" not in window.currentWidget().sticks.item(0).text():
    note(f"a stick that is open in Files: {window.currentWidget().sticks.item(0).text()!r}")
Disk.layout = True
window.state = dict(STATE, sticks=[service.Service.describe(Disk, ("mounted", "Open in Files."), 20 * 10**9)])
window.show_rescue()
window.currentWidget().sticks.setCurrentRow(0)
if not window.currentWidget().go_button.isEnabled():
    note("a Flint stick that is open in Files can't be checked")
window.answer = ("no-room", "60 GB of files are only on that stick.")
window.rescue("CopyFiles", STICK)
if "Open its files" not in [b.text() for b in window.currentWidget().findChildren(ui.QPushButton)]:
    note("a rescue without room leads nowhere")
window.answer = None
window.show_page(ui.ProgressPage(window, "backup"))
for words in ("Don't shut down", "Windows+L"):
    if words not in window.words():
        note(f"the progress page doesn't say: {words}")
for stage in ("waiting-apps", "tidying", "unreadable"):
    if stage not in ui.STAGES:
        note(f"the window has no words for {stage}")

if problems:
    print(f"the backup window: {problems[0]}"[:300])
    sys.exit(1)
print("the backup window: left-out folders as in Home, Cancel goes back quietly, no backup words in the rescue list")
