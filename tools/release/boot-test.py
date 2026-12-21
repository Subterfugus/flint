#!/usr/bin/env python3
"""tools/release/boot-test.py: starts a RELEASE image in a virtual PC and looks
whether it comes up in first setup, by the screen alone (a release image has no
test agent). For .github/workflows/release.yml, which walks the whole way
through setup in one kind of PC with tools/test/release-check.py, and checks the
other kinds with this.

    tools/release/boot-test.py --image out/flint-<version>.img --mode bios \\
        [--reference out/test/release-<time>/01-language.png] [--results DIR]

It starts the image as a 64 GB USB stick (tools/run-vm.sh, no network apps),
and then:
  1. the screen changes from the firmware's (something started);
  2. a picture stands still within 15 minutes, and it isn't a text console;
  3. with --reference: it looks like that picture (setup's first screen as the
     walk saw it in another kind of PC): at most 10 % of the screen differs;
  4. Enter leads on: the screen changes and stands still again (setup answers
     the keyboard: language -> country).
The pictures go to --results (default out/test/boot-<mode>-<time>/), with
summary.txt. Exit status 0 if everything passed, 1 if not.

    tools/release/boot-test.py --show PICTURE.png...

prints each picture small, as text (base64 of a small PNG between two marks), so
that a log can carry it; and as a rough drawing in characters."""
import argparse
import base64
import datetime
import importlib.util
import os
import struct
import subprocess
import sys
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
FLINT_DIR = os.path.abspath(os.path.join(HERE, "..", ".."))
COLS, ROWS = 64, 36


# --- Pictures -----------------------------------------------------------------------------

def read_png(path):
    """(width, height, rgb bytes) of an 8-bit RGB or RGBA PNG, as QEMU writes them."""
    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path} is not a PNG")
    at, chunks, head = 8, [], None
    while at < len(data):
        length, kind = struct.unpack(">I4s", data[at:at + 8])
        body = data[at + 8:at + 8 + length]
        if kind == b"IHDR":
            head = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            chunks.append(body)
        at += 12 + length
    width, height, depth, colour, _, _, interlace = head
    if depth != 8 or colour not in (2, 6) or interlace:
        raise ValueError(f"{path}: only 8-bit RGB(A) PNGs without interlacing")
    channels = 3 if colour == 2 else 4
    raw = zlib.decompress(b"".join(chunks))
    stride = width * channels
    out, prev, at = bytearray(), bytearray(stride), 0
    for _ in range(height):
        kind, line = raw[at], bytearray(raw[at + 1:at + 1 + stride])
        at += 1 + stride
        for i in range(stride):
            a = line[i - channels] if i >= channels else 0
            b = prev[i]
            c = prev[i - channels] if i >= channels else 0
            if kind == 1:
                line[i] = (line[i] + a) & 255
            elif kind == 2:
                line[i] = (line[i] + b) & 255
            elif kind == 3:
                line[i] = (line[i] + (a + b) // 2) & 255
            elif kind == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        prev = line
        if channels == 4:
            line = bytearray(v for j, v in enumerate(line) if j % 4 != 3)
        out += line
    return width, height, bytes(out)


def read_ppm(path):
    with open(path, "rb") as f:
        _, width, height, _ = (f.readline() + f.readline() + f.readline()).split()
        return int(width), int(height), f.read()


def grid(picture):
    """The screen as rough gray values, COLS by ROWS (as release-check.py's look())."""
    width, height, data = picture
    cells = []
    for y in range(ROWS):
        for x in range(COLS):
            total = count = 0
            for dy in (0.2, 0.5, 0.8):
                for dx in (0.2, 0.5, 0.8):
                    at = (int((y + dy) * height / ROWS) * width + int((x + dx) * width / COLS)) * 3
                    total += data[at] + data[at + 1] + data[at + 2]
                    count += 3
            cells.append(total // count)
    return cells


def differing(a, b):
    """How many of the places look different (release-check.py's measure)."""
    return sum(abs(x - y) > 12 for x, y in zip(a, b))


def drawing(cells):
    shades = " .:-=+*#%@"
    return "\n".join("    |" + "".join(shades[min(9, v * 10 // 256)] for v in cells[r * COLS:(r + 1) * COLS]) + "|"
                     for r in range(ROWS))


def small_png(picture, width=480):
    """A smaller copy (nearest pixel), as PNG bytes."""
    w, h, data = picture
    height = max(1, h * width // w)
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        sy = y * h // height
        for x in range(width):
            at = (sy * w + x * w // width) * 3
            rows += data[at:at + 3]

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(rows), 9)) + chunk(b"IEND", b""))


def show(paths):
    for path in paths:
        picture = read_png(path)
        print(f"==== picture {os.path.basename(path)} ({picture[0]}x{picture[1]})")
        print(drawing(grid(picture)))
        print(f"---- begin {os.path.basename(path)} (small PNG, base64)")
        text = base64.b64encode(small_png(picture)).decode()
        for i in range(0, len(text), 120):
            print(text[i:i + 120])
        print(f"---- end {os.path.basename(path)}")


# --- The virtual PC ------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(prog="tools/release/boot-test.py", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--image")
    parser.add_argument("--mode", default="bios", choices=("uefi-sb", "uefi", "bios"))
    parser.add_argument("--reference", help="setup's first screen, as a PNG from another kind of PC")
    parser.add_argument("--results")
    parser.add_argument("--stick-size", default="64", metavar="GB")
    parser.add_argument("--show", nargs="+", metavar="PNG", help="print these pictures for a log, and stop")
    args = parser.parse_args()
    if args.show:
        show(args.show)
        return 0
    if not args.image or "-DEV-" in os.path.basename(args.image):
        parser.error("--image: a release image (out/flint-<version>.img)")
    image = os.path.abspath(args.image)
    results = os.path.abspath(args.results or os.path.join(
        FLINT_DIR, "out", "test", f"boot-{args.mode}-{datetime.datetime.now():%Y%m%d-%H%M%S}"))
    os.makedirs(results, exist_ok=True)
    spec = importlib.util.spec_from_file_location("vmctl", os.path.join(FLINT_DIR, "tools", "vm-ctl.py"))
    vmctl = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vmctl)
    mode = args.mode
    rows = []
    pictures = []

    def say(text):
        print(f"[{datetime.datetime.now():%H:%M:%S}] {text}", flush=True)

    def row(name, good, text):
        rows.append((name, "PASS" if good else "FAIL", text))
        say(f"{rows[-1][1]}  {name}: {text}")
        return good

    def look():
        path = os.path.join(results, "now.ppm")
        try:
            vmctl.qmp(mode, "screendump", {"filename": path, "format": "ppm"})
            return grid(read_ppm(path))
        except (vmctl.VMError, OSError, ValueError, IndexError):
            return None
        finally:
            if os.path.exists(path):
                os.unlink(path)

    def picture(name):
        path = os.path.join(results, f"{len(pictures) + 1:02d}-{name}.png")
        vmctl.qmp(mode, "screendump", {"filename": path, "format": "png"})
        pictures.append(path)
        return path

    def change(before, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            now = look()
            if now is not None and (before is None or differing(before, now) >= 12):
                return now
            time.sleep(0.5)
        return None

    def still(quiet, seconds):
        end, before, since = time.monotonic() + seconds, look(), time.monotonic()
        while time.monotonic() < end:
            time.sleep(1)
            now = look()
            if now is None or before is None or differing(before, now) >= 12:
                before, since = now, time.monotonic()
            elif time.monotonic() - since >= quiet:
                return now
        return None

    say(f"{os.path.basename(image)} in {mode}; pictures in {results}")
    started = time.monotonic()
    done = subprocess.run([os.path.join(FLINT_DIR, "tools", "run-vm.sh"), mode, "--headless", "--image", image,
                           "--stick-size", args.stick_size, "--apps-repo", "off", "--stick", "off"],
                          capture_output=True, text=True, check=False)
    if done.returncode != 0:
        row("the virtual PC starts", False, (done.stderr or done.stdout).strip()[-300:])
    else:
        try:
            first = look()
            if not row("something starts", change(first, 180) is not None, "the screen changed from the firmware's"):
                raise vmctl.VMError("nothing on the screen")
            screen = still(15, 900)
            if not row("a picture stands still", screen is not None,
                       f"after {time.monotonic() - started:.0f} s" if screen else "not within 15 minutes"):
                raise vmctl.VMError("no still picture")
            path = picture("first-screen")
            dark = sum(v < 8 for v in screen) > len(screen) // 2
            row("it isn't a text console", not dark, "mostly black: start-up messages?" if dark else "a drawn screen")
            if args.reference:
                if os.path.exists(args.reference):
                    other = differing(screen, grid(read_png(args.reference)))
                    row("it looks like setup's first screen", other <= len(screen) // 10,
                        f"{other} of {len(screen)} places differ from {os.path.basename(args.reference)}")
                else:
                    row("it looks like setup's first screen", False, f"no picture {args.reference} to compare with")
            else:
                print("(no --reference: not compared with setup's first screen)")
            print(drawing(screen))
            vmctl.qmp(mode, "send-key", {"keys": [{"type": "qcode", "data": "ret"}], "hold-time": 80})
            moved = change(screen, 60)
            settled = still(6, 120) if moved else None
            row("Enter leads on to the next screen", settled is not None,
                "the screen changed and stood still again" if settled else "nothing happened within a minute")
            picture("after-enter")
            if settled:
                print(drawing(settled))
        except (vmctl.VMError, OSError, ValueError) as e:
            try:
                picture("stopped")
            except (vmctl.VMError, OSError):
                pass
            row("the whole way", False, f"{type(e).__name__}: {e}")
        finally:
            try:
                vmctl.qmp(mode, "quit")
            except vmctl.VMError:
                pass
            time.sleep(2)
            for name in (f"{mode}.qcow2", f"{mode}.base", f"{mode}-vars.fd"):
                path = os.path.join(FLINT_DIR, "out", "vm", name)
                if os.path.exists(path):
                    os.unlink(path)
    failed = any(r[1] == "FAIL" for r in rows)
    width = max(len(r[0]) for r in rows) + 2
    text = (f"Flint boot test of {os.path.basename(image)} ({mode}): {datetime.datetime.now():%Y-%m-%d %H:%M}\n\n"
            + "".join(f"{n:{width}}{r}  {t}\n" for n, r, t in rows)
            + f"\nOVERALL: {'FAILED' if failed else 'PASSED'}\n")
    with open(os.path.join(results, "summary.txt"), "w", encoding="utf-8") as f:
        f.write(text)
    print("\n" + text)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
