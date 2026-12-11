#!/usr/bin/env python3
"""Draws all of Flint's pictures from scratch: wallpapers, the boot splash
images and the theme preview pictures. Nothing is downloaded or copied from
anywhere; every pixel is computed here, so the artwork is Flint's own.

Usage:   python3 tools/art/make-art.py          (needs numpy and Pillow)
         python3 tools/art/make-art.py plymouth (only the boot splash pictures)
Output:  writes straight into packages/flint-theme/root/..., which is where
         the theme package picks them up. The results are committed to git,
         so building the image does NOT need to run this; run it only after
         changing the artwork.

The pictures are random-looking but repeatable: the random generator always
starts from the same seed, so running this twice gives identical files.

Wallpaper idea ("Strata"): layers of stone seen side-on, like the bands in a
piece of flint, with one glowing ember edge where a spark has just been
struck, and the sparks flying off it. Dark and light versions share the
same shapes, so switching between light and dark feels like the same place
at a different time of day.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from palette import DARK, LIGHT, MARK_TOP, MARK_BOTTOM, rgb  # noqa: E402

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
THEME_ROOT = os.path.join(REPO, "packages", "flint-theme", "root")
WALLPAPER_DIR = os.path.join(THEME_ROOT, "usr/share/wallpapers/Flint")
PLYMOUTH_DIR = os.path.join(THEME_ROOT, "usr/share/plymouth/themes/flint")
LNF_DIR = os.path.join(THEME_ROOT, "usr/share/plasma/look-and-feel")
SDDM_DIR = os.path.join(THEME_ROOT, "usr/share/sddm/themes/flint")
GRUB_DIR = os.path.join(THEME_ROOT, "usr/share/grub/themes/flint")

W, H = 3840, 2160   # 4K UHD. Plasma scales/crops it for other screens.

# Outline of the boot password box (the same #8a7f77 the research asks for
# around SDDM's password field, which W1.5 owns).
ENTRY_OUTLINE = "#8a7f77"


def f(c):
    """'#rrggbb' -> numpy float colour 0..1."""
    return np.array(rgb(c), dtype=np.float32) / 255.0


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


# =============================================================================
#  Wallpaper
# =============================================================================
# Each stone layer's top edge is a gentle wave across the screen:
#   v(u) = centre + slope*(u - 0.5) + two sine waves
# u = 0..1 left to right, v = 0..1 top to bottom.
LAYERS = [
    # centre, slope, (amp, freq, phase), (amp, freq, phase)
    (0.43, -0.26, (0.030, 0.85, 0.30), (0.010, 2.10, 1.00)),
    (0.53, -0.22, (0.036, 0.70, 1.25), (0.009, 2.45, 0.20)),   # <- ember edge
    (0.63, -0.17, (0.030, 0.62, 2.10), (0.010, 1.90, 2.60)),
    (0.72, -0.12, (0.026, 0.55, 3.00), (0.008, 2.70, 0.90)),
    (0.81, -0.08, (0.022, 0.50, 4.10), (0.008, 2.20, 1.70)),
    (0.90, -0.05, (0.018, 0.45, 5.00), (0.006, 3.10, 2.40)),
]
EMBER_LAYER = 1
STRIKE_U = 0.665          # where along the ember edge the spark is struck


def layer_curve(i, u):
    c, s, (a1, f1, p1), (a2, f2, p2) = LAYERS[i]
    return (c + s * (u - 0.5)
            + a1 * np.sin(2 * math.pi * f1 * u + p1)
            + a2 * np.sin(2 * math.pi * f2 * u + p2))


def wallpaper(variant):
    dark = variant == "dark"
    rng = np.random.default_rng(20261210)        # same seed for both variants
    u = (np.arange(W, dtype=np.float32) + 0.5) / W
    v = (np.arange(H, dtype=np.float32) + 0.5) / H
    U, V = np.meshgrid(u, v)

    if dark:
        sky_top, sky_low = f("#151312"), f("#26221f")
        tones = ["#312c29", "#282421", "#211e1c", "#1b1917", "#161413", "#121110"]
        ember, hot = f("#ff6a2e"), f("#ffd9b4")
    else:
        sky_top, sky_low = f("#f6f3f0"), f("#ece6e1")
        tones = ["#e6e0db", "#dcd4ce", "#d0c7c0", "#c3b9b1", "#b5aaa2", "#a79b92"]
        ember, hot = f("#e0501c"), f("#ffb68a")
    tones = [f(t) for t in tones]

    # Sky: vertical gradient, a touch warmer/lighter towards the strike point.
    t = smoothstep(0.0, 0.75, V)[..., None]
    img = sky_top * (1 - t) + sky_low * t

    su = STRIKE_U
    sv = float(layer_curve(EMBER_LAYER, np.array([su]))[0])
    aspect = W / H
    dist = np.sqrt(((U - su) * aspect) ** 2 + (V - sv) ** 2)

    # Stone layers, back to front (top to bottom on screen).
    for i, tone in enumerate(tones):
        edge = layer_curve(i, u)[None, :]            # shape (1, W)
        dv = V - edge                                # >0 below the edge
        # Depth: the layer behind gets slightly darker just above this edge,
        # so the layers read as stacked.
        occl = np.exp(-np.clip(-dv, 0, None) / (0.035 if dark else 0.018)) * (dv < 0)
        img *= (1 - (0.24 if dark else 0.07) * occl)[..., None]
        # The layer itself: soft 1.5 px edge, slightly lighter along its top
        # (light catching the edge), darker towards the bottom of the screen.
        cover = smoothstep(-0.7 / H, 0.7 / H, dv)[..., None]
        rim = np.exp(-np.clip(dv, 0, None) / 0.006) * (dv >= 0)
        shade = 1 - (0.18 if dark else 0.08) * smoothstep(0, 0.45, np.clip(dv, 0, None))
        body = tone * shade[..., None] + (0.05 if dark else 0.03) * rim[..., None]
        img = img * (1 - cover) + body * cover

    # Warm ambient glow around the strike point.
    glow = np.exp(-(dist / 0.42) ** 2)
    if dark:
        img += ember * (0.11 * glow)[..., None]
    else:
        img = img * (1 - 0.07 * glow[..., None]) + ember * (0.07 * glow)[..., None]

    # The glowing ember edge: brightest at the strike point, fading out
    # along the edge in both directions.
    edge = layer_curve(EMBER_LAYER, u)[None, :]
    cosang = 1 / np.sqrt(1 + (np.gradient(layer_curve(EMBER_LAYER, u) * H)) ** 2)
    dpx = np.abs(V - edge) * H * cosang[None, :]     # distance in pixels
    along = np.exp(-((u - su) / 0.20) ** 2)[None, :] + 0.12 * np.exp(-((u - su) / 0.55) ** 2)[None, :]
    line = along * (np.exp(-(dpx / 1.6) ** 2)
                    + 0.30 * np.exp(-(dpx / 10.0) ** 2)
                    + 0.10 * np.exp(-dpx / 70.0))

    # Sparks: short streaks flying off the strike point along curved paths.
    sparks = np.zeros((H, W), dtype=np.float32)
    x0, y0 = su * W, sv * H
    for _ in range(190):
        ang = math.radians(rng.normal(-62, 34))     # mostly up and to the right
        speed = rng.gamma(2.0, 260.0)               # pixels per time unit
        t1 = rng.uniform(0.15, 1.0)
        g = 900.0                                   # gravity, pulls them down
        vx, vy = speed * math.cos(ang), speed * math.sin(ang)

        def pos(tt):
            return x0 + vx * tt, y0 + vy * tt + 0.5 * g * tt * tt
        streak = rng.uniform(0.02, 0.07)
        xa, ya = pos(max(t1 - streak, 0))
        xb, yb = pos(t1)
        radius = rng.uniform(0.9, 2.4)
        bright = math.exp(-t1 * 1.6) * rng.uniform(0.6, 1.4)
        _streak(sparks, xa, ya, xb, yb, radius, bright)
    # A few big, soft, out-of-focus sparks for depth.
    for _ in range(14):
        ang = math.radians(rng.normal(-70, 45))
        r = rng.gamma(2.0, 260.0)
        cx, cy = x0 + r * math.cos(ang), y0 + r * math.sin(ang) * 0.8
        _blob(sparks, cx, cy, rng.uniform(6, 22), rng.uniform(0.04, 0.12))

    light = line + sparks
    if dark:
        # Additive light: ember colour, turning white-hot where it is strongest.
        heat = np.clip(light, 0, 1.5)
        col = ember[None, None, :] * (1 - np.exp(-1.6 * heat))[..., None]
        col += hot[None, None, :] * np.clip(heat - 0.55, 0, 1)[..., None] * 0.9
        img = img + col
    else:
        # On a light background light can't be added; paint the colour on.
        a = np.clip(1 - np.exp(-1.8 * light), 0, 1)[..., None]
        core = np.clip(light - 0.8, 0, 1)[..., None] * 0.5
        img = img * (1 - a) + ember * a
        img = img * (1 - core) + hot * core

    # Fine grain: hides gradient banding and gives a slight stone texture.
    grain = rng.normal(0, 1.0, size=(H, W)).astype(np.float32) / 255.0
    img = img + (grain * (1.3 if dark else 1.0))[..., None]
    return np.clip(img * 255 + 0.5, 0, 255).astype(np.uint8)


def _streak(buf, xa, ya, xb, yb, radius, bright):
    pad = int(radius * 4) + 2
    x_lo, x_hi = int(min(xa, xb)) - pad, int(max(xa, xb)) + pad
    y_lo, y_hi = int(min(ya, yb)) - pad, int(max(ya, yb)) + pad
    x_lo, y_lo = max(x_lo, 0), max(y_lo, 0)
    x_hi, y_hi = min(x_hi, W), min(y_hi, H)
    if x_lo >= x_hi or y_lo >= y_hi:
        return
    ys, xs = np.mgrid[y_lo:y_hi, x_lo:x_hi].astype(np.float32) + 0.5
    dx, dy = xb - xa, yb - ya
    l2 = dx * dx + dy * dy + 1e-6
    t = np.clip(((xs - xa) * dx + (ys - ya) * dy) / l2, 0, 1)
    d = np.hypot(xs - (xa + t * dx), ys - (ya + t * dy))
    # The head (t=1) is brighter than the tail.
    buf[y_lo:y_hi, x_lo:x_hi] += bright * (0.25 + 0.75 * t) * np.exp(-(d / radius) ** 2)


def _blob(buf, cx, cy, r, bright):
    pad = int(r * 3)
    x_lo, x_hi = max(int(cx) - pad, 0), min(int(cx) + pad, W)
    y_lo, y_hi = max(int(cy) - pad, 0), min(int(cy) + pad, H)
    if x_lo >= x_hi or y_lo >= y_hi:
        return
    ys, xs = np.mgrid[y_lo:y_hi, x_lo:x_hi].astype(np.float32) + 0.5
    d = np.hypot(xs - cx, ys - cy)
    buf[y_lo:y_hi, x_lo:x_hi] += bright * smoothstep(r, r * 0.6, d)


# =============================================================================
#  The Flint mark (same drawing as assets/icon.svg), as a bitmap
# =============================================================================
def mark(size):
    s = 4                                   # draw 4x bigger, then shrink: smooth edges
    n = size * s
    k = n / 64.0
    # Ember gradient tile.
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    t = ((xx + yy) / (2 * n))[..., None]
    grad = (f(MARK_TOP) * (1 - t) + f(MARK_BOTTOM) * t) * 255
    tile = Image.fromarray(np.dstack([grad, np.full((n, n), 255.0)]).astype(np.uint8), "RGBA")
    mask = Image.new("L", (n, n), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, n - 1, n - 1], radius=14 * k, fill=255)
    out = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    out.paste(tile, (0, 0), mask)
    d = ImageDraw.Draw(out)
    for x, y, w, h in [(22, 17, 6.5, 30), (22, 17, 20, 6.5), (22, 29.5, 16, 6)]:
        d.rounded_rectangle([x * k, y * k, (x + w) * k - 1, (y + h) * k - 1],
                            radius=1.2 * k, fill=(255, 255, 255, 255))
    return out.resize((size, size), Image.LANCZOS)


# =============================================================================
#  Boot splash (Plymouth) images
# =============================================================================
def spinner_frames(size=44, frames=36):
    """A ring with an ember 'comet' running round it."""
    s = 4
    n = size * s
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32) + 0.5
    cx = cy = n / 2
    r = np.hypot(xx - cx, yy - cy)
    theta = np.arctan2(yy - cy, xx - cx)            # -pi..pi
    radius, width = n * 0.40, n * 0.085
    ring = smoothstep(width / 2 + s, width / 2 - s, np.abs(r - radius))
    out = []
    ember = np.array(rgb(DARK["accent"]), dtype=np.float32)
    track = np.array(rgb(DARK["text"]), dtype=np.float32)
    for i in range(frames):
        head = 2 * math.pi * i / frames
        behind = np.mod(head - theta, 2 * math.pi)  # 0 at the head, grows backwards
        tail = np.clip(1 - behind / (math.pi * 1.1), 0, 1) ** 1.6
        a_comet = ring * tail
        a_track = ring * 0.10
        a = a_comet + a_track * (1 - a_comet)
        col = (ember * a_comet[..., None] + track * (a_track * (1 - a_comet))[..., None]) \
            / np.maximum(a, 1e-6)[..., None]
        rgba = np.dstack([col, a * 255]).clip(0, 255).astype(np.uint8)
        out.append(Image.fromarray(rgba, "RGBA").resize((size, size), Image.LANCZOS))
    return out


def rounded_box(w, h, radius, fill, border=None, border_w=1, scale=4):
    img = Image.new("RGBA", (w * scale, h * scale), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if border:
        d.rounded_rectangle([0, 0, w * scale - 1, h * scale - 1], radius * scale, fill=border)
        b = border_w * scale
        d.rounded_rectangle([b, b, w * scale - 1 - b, h * scale - 1 - b],
                            radius * scale - b, fill=fill)
    else:
        d.rounded_rectangle([0, 0, w * scale - 1, h * scale - 1], radius * scale, fill=fill)
    return img.resize((w, h), Image.LANCZOS)


def lock_icon(size=24, colour=DARK["text"]):
    s = 8
    n = size * s
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = rgb(colour) + (255,)
    # shackle
    d.arc([n * 0.27, n * 0.08, n * 0.73, n * 0.62], 180, 360, fill=c, width=int(n * 0.10))
    d.line([n * 0.32, n * 0.35, n * 0.32, n * 0.48], fill=c, width=int(n * 0.10))
    d.line([n * 0.68, n * 0.35, n * 0.68, n * 0.48], fill=c, width=int(n * 0.10))
    # body
    d.rounded_rectangle([n * 0.18, n * 0.44, n * 0.82, n * 0.94], n * 0.09, fill=c)
    # keyhole
    d.ellipse([n * 0.45, n * 0.59, n * 0.55, n * 0.69], fill=(0, 0, 0, 0))
    d.rectangle([n * 0.475, n * 0.66, n * 0.525, n * 0.80], fill=(0, 0, 0, 0))
    return img.resize((size, size), Image.LANCZOS)


def capslock_icon(size=24, colour=DARK["neutral"]):
    s = 8
    n = size * s
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = rgb(colour) + (255,)
    # An upward arrow (the Caps Lock symbol) with a bar under it.
    d.polygon([(n * 0.5, n * 0.08), (n * 0.88, n * 0.50), (n * 0.66, n * 0.50),
               (n * 0.66, n * 0.70), (n * 0.34, n * 0.70), (n * 0.34, n * 0.50),
               (n * 0.12, n * 0.50)], fill=c)
    d.rectangle([n * 0.34, n * 0.80, n * 0.66, n * 0.92], fill=c)
    return img.resize((size, size), Image.LANCZOS)


def make_plymouth():
    os.makedirs(PLYMOUTH_DIR, exist_ok=True)
    for old in os.listdir(PLYMOUTH_DIR):
        if old.endswith(".png"):
            os.remove(os.path.join(PLYMOUTH_DIR, old))
    mark(104).save(os.path.join(PLYMOUTH_DIR, "watermark.png"))
    for i, fr in enumerate(spinner_frames(), start=1):
        fr.save(os.path.join(PLYMOUTH_DIR, f"throbber-{i:04d}.png"))
    # The password box: a rounded field, a little lighter than the background,
    # with a 2 px outline light enough to find on any screen. ENTRY_OUTLINE is
    # 4.8:1 against the splash background and 3.7:1 against the field (WCAG
    # asks 3:1 for the edge of a control; the field alone is only 1.3:1,
    # docs/research/languages-and-accessibility.md).
    rounded_box(320, 44, 10, rgb(DARK["button"]) + (255,),
                border=rgb(ENTRY_OUTLINE) + (255,), border_w=2).save(os.path.join(PLYMOUTH_DIR, "entry.png"))
    b = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
    ImageDraw.Draw(b).ellipse([2, 2, 37, 37], fill=rgb(DARK["text"]) + (255,))
    b.resize((10, 10), Image.LANCZOS).save(os.path.join(PLYMOUTH_DIR, "bullet.png"))
    lock_icon().save(os.path.join(PLYMOUTH_DIR, "lock.png"))
    capslock_icon().save(os.path.join(PLYMOUTH_DIR, "capslock.png"))


# =============================================================================
#  Boot menu (GRUB) images
# =============================================================================
def make_grub():
    """The highlight behind the selected menu entry, cut into 9 pieces (GRUB
    stretches the edges and middle to fit), plus the Flint mark."""
    os.makedirs(GRUB_DIR, exist_ok=True)
    r = 10                                   # corner radius, px
    size = 2 * r + 1
    box = rounded_box(size, size, r, rgb(DARK["accent"]) + (255,))
    pieces = {"nw": (0, 0, r, r), "n": (r, 0, r + 1, r), "ne": (r + 1, 0, size, r),
              "w": (0, r, r, r + 1), "c": (r, r, r + 1, r + 1), "e": (r + 1, r, size, r + 1),
              "sw": (0, r + 1, r, size), "s": (r, r + 1, r + 1, size), "se": (r + 1, r + 1, size, size)}
    for name, b in pieces.items():
        box.crop(b).save(os.path.join(GRUB_DIR, f"select_{name}.png"))
    mark(88).save(os.path.join(GRUB_DIR, "mark.png"))
    # Text screen background: plain charcoal pieces.
    for name in pieces:
        Image.new("RGB", (4, 4), rgb(DARK["deep"])).save(
            os.path.join(GRUB_DIR, f"terminal_box_{name}.png"))
    # Background behind GRUB's own text after an entry is chosen ("Loading
    # Linux ..."), when the theme is gone: charcoal, not black, so the screen
    # doesn't flash black between the menu and the boot splash.
    Image.new("RGB", (4, 4), rgb(DARK["deep"])).save(os.path.join(GRUB_DIR, "background.png"))


# =============================================================================
#  Previews (thumbnails shown in System Settings)
# =============================================================================
def preview(wall, variant, size):
    """A miniature Flint desktop: wallpaper, a window and the taskbar."""
    pal = DARK if variant == "dark" else LIGHT
    w, h = size
    img = Image.fromarray(wall).resize((w, h), Image.LANCZOS).convert("RGBA")
    over = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(over)
    bar = int(h * 0.075)
    d.rectangle([0, h - bar, w, h], fill=rgb(pal["window"]) + (240,))
    # centred taskbar: start tile + 5 app dots
    ic = int(bar * 0.6)
    n_icons = 6
    gap = int(ic * 0.55)
    total = n_icons * ic + (n_icons - 1) * gap
    x = (w - total) // 2
    y = h - bar + (bar - ic) // 2
    m = mark(ic * 4).resize((ic, ic), Image.LANCZOS)
    over.alpha_composite(m, (x, y))
    for i in range(1, n_icons):
        xi = x + i * (ic + gap)
        d.rounded_rectangle([xi, y, xi + ic, y + ic], ic * 0.25, fill=rgb(pal["raised"]) + (255,))
    # a window
    wx0, wy0, wx1, wy1 = int(w * 0.18), int(h * 0.16), int(w * 0.70), int(h * 0.74)
    d.rounded_rectangle([wx0, wy0, wx1, wy1], int(h * 0.018), fill=rgb(pal["window"]) + (255,),
                        outline=rgb(pal["border"]) + (255,))
    tb = int(h * 0.06)
    d.rounded_rectangle([wx0, wy0, wx1, wy0 + tb], int(h * 0.018), fill=rgb(pal["header"]) + (255,))
    d.rectangle([wx0, wy0 + tb // 2, wx1, wy0 + tb], fill=rgb(pal["header"]) + (255,))
    side = int((wx1 - wx0) * 0.26)
    d.rectangle([wx0 + side, wy0 + tb, wx1 - 1, wy1 - 1], fill=rgb(pal["base"]) + (255,))
    # a few "rows", one selected in the accent colour
    rh = int(h * 0.04)
    for r in range(5):
        ry = wy0 + tb + int(h * 0.02) + r * int(rh * 1.3)
        colour = pal["accent"] if r == 1 else pal["raised"]
        d.rounded_rectangle([wx0 + int(h * 0.02), ry, wx0 + side - int(h * 0.02), ry + rh],
                            rh * 0.3, fill=rgb(colour) + (255,))
    # window buttons on the right
    for k in range(3):
        cx = wx1 - int(h * 0.03) - k * int(h * 0.045)
        cy = wy0 + tb // 2
        rr = int(h * 0.011)
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=rgb(pal["text_dim"]) + (255,))
    img.alpha_composite(over)
    return img.convert("RGB")


def main():
    if sys.argv[1:] == ["plymouth"]:   # only the boot splash pictures
        make_plymouth()
        print("done")
        return
    walls = {}
    for variant, sub in (("light", "images"), ("dark", "images_dark")):
        print(f"wallpaper: {variant} ...", flush=True)
        arr = wallpaper(variant)
        walls[variant] = arr
        out = os.path.join(WALLPAPER_DIR, "contents", sub)
        os.makedirs(out, exist_ok=True)
        Image.fromarray(arr).save(os.path.join(out, f"{W}x{H}.jpg"),
                                  quality=93, subsampling=0, optimize=True)
    # Wallpaper thumbnail (System Settings shows the light one; Plasma picks
    # the right one automatically for display).
    Image.fromarray(walls["dark"]).resize((480, 270), Image.LANCZOS).save(
        os.path.join(WALLPAPER_DIR, "contents", "screenshot.png"))

    print("plymouth ...", flush=True)
    make_plymouth()
    print("grub ...", flush=True)
    make_grub()

    print("previews ...", flush=True)
    for variant in ("dark", "light"):
        d = os.path.join(LNF_DIR, f"org.flint.{variant}.desktop", "contents", "previews")
        os.makedirs(d, exist_ok=True)
        preview(walls[variant], variant, (640, 360)).save(os.path.join(d, "preview.png"))
        preview(walls[variant], variant, (1920, 1080)).save(
            os.path.join(d, "fullscreenpreview.jpg"), quality=90)
    os.makedirs(SDDM_DIR, exist_ok=True)
    preview(walls["dark"], "dark", (640, 360)).save(os.path.join(SDDM_DIR, "preview.png"))

    print("done")


if __name__ == "__main__":
    main()
