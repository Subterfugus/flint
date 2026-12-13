#!/usr/bin/env python3
"""How long things may take, and how much room there must be: the numbers that make
a test run fail when Flint is too slow to use. In one place, for the checks on
the build PC (import limits) and in the VM (`python3 limits.py NAME`).

They are what a person puts up with, not what today's build reaches; change one
only together with a reason. They hold on the slow test stick
(tools/stick-speed.py, flash-cheap), with the programs not yet in memory, so a
run on a fast stick must never come near them. The card for real PCs
(tools/release/real-pc-card.html) asks for the same things with the same limits:
keep the two in step."""
import sys

LIMITS = {
    # From the Enter after the password until the desktop can be used. A
    # Windows PC with a hard disk took about that long.
    "password_to_desktop_s": 120,
    # From power-on (the stick's start-up menu) until Flint asks for the password.
    "start_to_prompt_s": 60,
    # From the click until the window is there.
    "brave_window_s": 15,
    "app_store_window_s": 20,
    "files_window_s": 10,
    "settings_window_s": 15,
    "any_window_s": 30,
    # A web page from this PC, from the click on the link until it is drawn.
    "page_drawn_s": 10,
    # Something must show on the screen that a click was noticed.
    "sign_of_life_s": 2,
    # The longest time one saved piece of 4 KiB may take (the slow stick itself
    # stops for 2 s now and then). While it waits, windows that save freeze.
    "longest_save_s": 8,
    # First desktop (decision D1): the share of the stick that can be used, how
    # soon, and how much the stick may be busy in the first 15 minutes. Nothing
    # may read or write the whole stick unasked; the makers' apps are about 3 GB.
    "usable_share": 0.85,
    "usable_after_s": 120,
    "first_quarter_hour_read_gb": 12,
    "first_quarter_hour_written_gb": 8,
    # Setup: making the whole stick usable ("growing"), the look at whether the
    # stick is a fake, and everything from the password to the first desktop.
    "setup_growing_s": 60,
    "setup_stick_test_s": 60,
    "setup_total_min": 45,
    # The start-up file every start reads before it can ask for the password.
    "start_file_mb": 110,
}


def over(name, value):
    """"" when `value` is within the limit, else what to say about it."""
    limit = LIMITS[name]
    if value <= limit:
        return ""
    words, _, unit = name.rpartition("_")
    unit = {"s": " s", "gb": " GB", "mb": " MB", "min": " minutes"}.get(unit, "")
    return f"{words.replace('_', ' ')}: {value:.0f}{unit}, the limit is {limit}{unit}"


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in LIMITS:
        sys.exit(f"usage: limits.py NAME   ({', '.join(LIMITS)})")
    print(LIMITS[sys.argv[1]])
