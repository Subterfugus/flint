#!/usr/bin/python3
# smoke-timeout: 120
"""The words of the Back up Flint window (package flint-backup), without a stick
and without the service: the real window, off screen, with made-up answers.

  - folders that a backup left out are named as the person sees them in Home
  - Cancel in the password window leads back to the page they were on, with
    nothing said; any other refusal is shown
  - a stick to be rescued isn't called too small (a stick to back up to is)"""
import importlib.machinery
import importlib.util
import os
import sys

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

if problems:
    print(f"the backup window: {problems[0]}"[:300])
    sys.exit(1)
print("the backup window: left-out folders as in Home, Cancel goes back quietly, no backup words in the rescue list")
