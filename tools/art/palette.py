"""Flint's colour palette: the single place the colours are written down.

tools/art/make-art.py (pictures) and tools/art/check-contrast.py (readability
check) both read it. The KDE colour schemes in
packages/flint-theme/root/usr/share/color-schemes/ use the same hex values;
check-contrast.py reads those files directly, so a typo there gets caught too.

The idea: warm charcoal neutrals (a grey with a little brown in it, like
flint stone) and one ember accent (orange-red, like a spark). The accent is a
shade lighter in dark mode and a shade deeper in light mode, so it stays
readable on both backgrounds (Windows 11 does the same with its accent colour).
"""

# --- Dark variant --------------------------------------------------------------
DARK = {
    "base":       "#1a1816",  # lists, text fields, file views (darkest surface)
    "window":     "#211e1c",  # window background
    "header":     "#272320",  # title bars and toolbars
    "button":     "#2e2a27",  # buttons
    "raised":     "#35302c",  # hovered / alternate surfaces
    "border":     "#48413c",  # lines and outlines
    "deep":       "#141210",  # boot splash, OSDs, login screen scrim
    "text":       "#efe8e3",  # normal text
    "text_dim":   "#a69c94",  # secondary text
    "accent":     "#f26b3a",  # ember: selections, focus, sliders
    "on_accent":  "#1a1210",  # text on top of the accent
    "accent_hi":  "#ff8a5c",  # links, hover glow
    "positive":   "#6cc58a",
    "neutral":    "#f0b445",
    "negative":   "#f2685e",
}

# --- Light variant -------------------------------------------------------------
LIGHT = {
    "base":       "#fbfaf9",
    "window":     "#f2efec",
    "header":     "#e9e4e0",
    "button":     "#f8f6f4",
    "raised":     "#e3ddd8",
    "border":     "#c9c0b9",
    "deep":       "#1a1816",
    "text":       "#221e1b",
    "text_dim":   "#675e57",
    "accent":     "#c2410c",
    "on_accent":  "#ffffff",
    "accent_hi":  "#a8380a",
    "positive":   "#1f6e3c",
    "neutral":    "#875000",
    "negative":   "#b32a24",
}

# --- High contrast -------------------------------------------------------------
# For people who need it ("Flint High Contrast"): white on black, and every
# text colour at least 7:1 on the surface it sits on (WCAG "AAA").
HIGH_CONTRAST = {
    "base":       "#000000",
    "window":     "#000000",
    "header":     "#1a1a1a",
    "button":     "#2d2d2d",  # light enough to see the button's shape
    "raised":     "#1f1f1f",
    "border":     "#ffffff",
    "deep":       "#000000",
    "text":       "#ffffff",
    "text_dim":   "#e6e0dc",
    "accent":     "#ffa66b",
    "on_accent":  "#000000",
    "accent_hi":  "#ffc19a",
    "positive":   "#8ff0b0",
    "neutral":    "#ffdb70",
    "negative":   "#ffc0ba",
}

# The Flint mark (assets/icon.svg): an ember tile with a white "F".
MARK_TOP = "#ff8550"
MARK_BOTTOM = "#d9441a"


def rgb(hex_colour):
    """'#rrggbb' -> (r, g, b) as 0-255 ints."""
    h = hex_colour.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
