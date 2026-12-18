#!/usr/bin/python3
"""Which setup screen is on (package flint-firstboot, setup_flow.py;
first-boot-handover.md §6, org.flint.Setup1.xml): every combination of what the
engine can say leads to a screen, also right after a crash or a power cut, and
nothing can get stuck."""
import itertools
import os
import re
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, "/usr/lib/flint")
import setup_flow as flow
import setup_steps as steps

SCREENS = "/usr/share/flint/setup-ui"
PHASES = ("factory", "locale-set", "preparing", "proof-pending", "proof-failed", "proof-ok",
          "factory-slot-removed", "reencrypting", "reencrypted", "grown", "configured", "finalized",
          "done", "damaged")
JOBS = ("", "locale", "keyboard", "check", "retry", "passphrase", "secure", "finish")
problems = []


def expect(what, got, wanted):
    if got != wanted:
        problems.append(f"{what}: {got!r}, not {wanted!r}")


def engine(phase, **more):
    return {"Phase": phase, "Job": "", "NeedsPassphrase": False, "PersonalGiven": False, "Error": "",
            "TailState": "blank", "LastProgress": ("", -1.0, -1), "Locale": "en_US.UTF-8", "Keyboard": "us:",
            **more}


# --- Every combination has a screen, and every screen has a file -----------------------
with open(f"{SCREENS}/Main.qml", encoding="utf-8") as f:
    files = dict(re.findall(r'"([a-z-]+)": "(Page\w+\.qml)"', f.read()))
for page, name in files.items():
    if not os.path.isfile(f"{SCREENS}/{name}"):
        problems.append(f"{name} is missing")
seen = {flow.page_for(None, flow.Ui())}
for phase, job, needs, given, error, tail, locale, keyboard in itertools.product(
        PHASES, JOBS, (False, True), (False, True), ("", "secure"), ("blank", "counterfeit"),
        ("", "en_US.UTF-8"), ("", "us:")):
    p = engine(phase, Job=job, NeedsPassphrase=needs, PersonalGiven=given, Error=error, TailState=tail,
               Locale=locale, Keyboard=keyboard)
    for step, about, password, retype, fake in itertools.product(
            ("", "nonsense", *flow.EARLY), ("", *flow.ABOUT), (False, True), (False, True), (False, True)):
        ui = flow.Ui(step, about, password, retype, fake)
        page = flow.page_for(p, ui)
        seen.add(page)
        if flow.can_go_back(page, p, ui):
            ui.step, ui.about, ui.retype = flow.back_from(page, p, ui)
            ui.has_password = ui.has_password and page != "check"
            if flow.page_for(p, ui) == page:
                problems.append(f"Back does nothing on {page} in phase {phase} ({step}, {about})")
        name, percent, seconds = flow.securing_text(p)
        if not name or not -1 <= percent <= 100:
            problems.append(f"no words for securing in phase {phase}")
    if len(problems) > 20:
        break
expect("screens that can be shown and the files for them", sorted(seen), sorted(files))

# --- The right one ------------------------------------------------------------------------
for what, p, ui, wanted in (
        ("a fresh stick", engine("factory", Locale="", Keyboard=""), {}, "language"),
        ("the language is chosen", engine("locale-set", Keyboard=""), {}, "keyboard"),
        ("the keyboard is chosen, then a power cut", engine("locale-set"), {}, "password"),
        ("the keyboard was just changed", engine("locale-set"), {"step": "try-keyboard"}, "try-keyboard"),
        ("the password is chosen", engine("locale-set"), {"step": "check", "has_password": True}, "check"),
        ("the screens crashed after that", engine("locale-set"), {"step": "check"}, "password"),
        ("preparing", engine("preparing", Job="check"), {}, "getting-ready"),
        ("a power cut while preparing", engine("preparing"), {}, "password"),
        ("the password didn't work", engine("proof-failed"), {}, "proof-failed"),
        ("choosing another one", engine("proof-failed"), {"retype": True}, "password"),
        ("that check was started", engine("proof-failed", Job="retry"), {}, "getting-ready"),
        ("the check is over", engine("proof-ok", Job="secure"), {}, "name"),
        ("the questions are answered", engine("reencrypting", Job="secure", PersonalGiven=True), {}, "waiting"),
        ("a power cut while securing", engine("reencrypting", Job="secure"), {}, "name"),
        ("the password has expired", engine("reencrypting", NeedsPassphrase=True), {}, "passphrase"),
        ("securing failed", engine("reencrypting", Error="secure", PersonalGiven=True), {}, "trouble"),
        ("secured, no answers yet", engine("grown"), {}, "name"),
        ("secured", engine("grown", PersonalGiven=True), {}, "all-set"),
        ("a fake stick", engine("grown", PersonalGiven=True, TailState="counterfeit"), {}, "fake-stick"),
        ("a fake stick, read", engine("grown", PersonalGiven=True, TailState="counterfeit"),
         {"fake_seen": True}, "all-set"),
        ("finishing", engine("grown", Job="finish", PersonalGiven=True), {}, "finishing"),
        ("the account is made", engine("configured", Job="finish"), {}, "finishing"),
        ("that failed", engine("configured"), {}, "finish-failed"),
        ("damaged", engine("damaged", NeedsPassphrase=True), {}, "damaged"),
        ("no engine", None, {}, "connecting")):
    expect(what, flow.page_for(p, flow.Ui(**ui)), wanted)
for phase in ("preparing", "proof-pending", "proof-ok"):
    if flow.can_go_back("password", engine(phase), flow.Ui()):
        problems.append(f"in phase {phase} the keyboard can't be changed any more, but there is a Back button")

# --- Progress and names ---------------------------------------------------------------------
for stage, fraction, seconds, wanted in (
        ("securing", -1.0, -1, ("securing", -1, -1)), ("securing", 0.436, 500, ("securing", 43, 500)),
        ("securing", 1.0, 0, ("securing", 99, 0)), ("securing-end", -1.0, -1, ("securing-end", -1, -1)),
        ("removing-key", -1.0, -1, ("starting", -1, -1))):
    expect(f"progress {stage} {fraction}", flow.securing_text(
        engine("reencrypting", Job="secure", LastProgress=(stage, fraction, seconds))), wanted)


def taken(name):
    return steps.check_personal({"full_name": "x", "user_name": name, "timezone": "Etc/UTC", "look": "dark"}) != ""


personal = {"full_name": "Ann", "user_name": flow.user_name("Ann", taken), "timezone": "Etc/UTC", "look": "dark"}
expect("no start-up choice from older screens", steps.check_personal(personal), "")
for choice in ("obsidian", "afterglow", "unknown", "obsidian\n", "", True):
    expect(f"start-up choice {choice!r}", steps.check_personal({**personal, "startup_look": choice}),
           "" if choice in ("obsidian", "afterglow") else "startup_look")


for full, wanted in (("Zoë Müller", "zoe"), ("O'Brien", "obrien"), ("Łukasz", "lukasz"), ("Иван", "person"),
                     ("李", "person"), ("Anna-Lena K.", "anna"), ("123 Bob", "bob"), ("", "person")):
    expect(f"the folder of {full!r}", flow.user_name(full, taken), wanted)
# "If Windows starts instead": the key for the PC's start menu (decision D9).
for (maker, model, chassis), wanted in {
        ("Acer", "Predator PO5-655 ", "3"): ("key", "F12"),             # the PC of trial 1
        ("Dell Inc.", "XPS 13", "10"): ("key", "F12"),
        ("HP", "HP Laptop 15", "10"): ("key", "Esc, and then F9,"),
        ("Hewlett-Packard", "", "3"): ("key", "Esc, and then F9,"),
        ("LENOVO", "20XW ThinkPad X1", "10"): ("key", "Enter, and then F12,"),
        ("LENOVO", "82 IdeaPad 5", "10"): ("key", "F12"),
        ("ASUSTeK COMPUTER INC.", "ROG Strix", "10"): ("key", "Esc"),
        ("ASUSTeK COMPUTER INC.", "PRIME B550", "3"): ("key", "F8"),
        ("Micro-Star International Co., Ltd.", "MS-7C91", "3"): ("key", "F11"),
        ("Gigabyte Technology Co., Ltd.", "B650", "3"): ("key", "F12"),
        ("Microsoft Corporation", "Surface Pro 9", "9"): ("surface", ""),
        ("Microsoft Corporation", "Virtual Machine", "3"): ("other", ""),
        ("Apple Inc.", "MacBookPro14,1", "9"): ("mac", ""),
        ("QEMU", "", "1"): ("other", ""), ("", "", ""): ("other", "")}.items():
    expect(f"the start menu of {maker!r} {model!r}", flow.start_menu(maker, model, chassis), wanted)
if taken(flow.user_name("Root Daemon", taken)):
    problems.append("the folder's name for 'Root Daemon' is one of Flint's own")

for problem in problems:
    print("PROBLEM:", problem)
if problems:
    print("; ".join(problems)[:400])
    sys.exit(1)
print(f"{len(files)} setup screens, and the right one in every state setup can be in")
