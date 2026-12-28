"""Color themes. Each one becomes the same set of tokens, so every screen works with every theme.

"Developer's choice" is written out in full. The others start from a few colors of the themes that ship with
Visual Studio Code (MIT License, Microsoft Corporation), and the in-between shades are worked out from those.
"""

DEFAULT = "developer"

DEVELOPER = dict(
    # Two colors: black, and a grey scale. Emphasis is a lighter grey, never pure white.
    bg="#000000",            # window background
    raised="#121212",        # inputs, panels
    hover="#1b1b1b",         # hover / selected surfaces
    line="#242424",          # borders, dividers
    line2="#2e2e2e",         # stronger borders
    select="#2e2e2e",        # chosen segment, selected text, pressed buttons
    bar="#353535",           # chart bars
    faint="#575757",         # disabled, placeholders
    muted="#828282",         # secondary text
    text="#b4b4b4",          # body text
    strong="#e2e2e2",        # emphasis
    accent="#e2e2e2",        # main button, ticks, today's bar
    accent_hover="#cfcfcf",
    accent_press="#bdbdbd",
    on_accent="#000000",     # text and icons on the accent
)

# key: (name, background, raised, border, text, accent)
EDITOR_THEMES = {
    "dark-2026": ("Dark 2026", "#121314", "#191a1b", "#2a2b2c", "#bfbfbf", "#297aa0"),
    "dark-modern": ("Dark Modern", "#1f1f1f", "#313131", "#3c3c3c", "#cccccc", "#0078d4"),
    "dark-plus": ("Dark+", "#1e1e1e", "#252526", "#3c3c3c", "#d4d4d4", "#007acc"),
    "monokai": ("Monokai", "#272822", "#34352f", "#414339", "#f8f8f2", "#a6e22e"),
    "monokai-dimmed": ("Monokai Dimmed", "#1e1e1e", "#272727", "#404040", "#c5c8c6", "#3655b5"),
    "solarized-dark": ("Solarized Dark", "#002b36", "#003847", "#0a4a59", "#93a1a1", "#2aa198"),
    "abyss": ("Abyss", "#000c18", "#0b1a2e", "#2b2b4a", "#6688cc", "#596f99"),
    "kimbie-dark": ("Kimbie Dark", "#221a0f", "#362712", "#51412c", "#d3af86", "#a57a4c"),
    "tomorrow-night-blue": ("Tomorrow Night Blue", "#002451", "#00306b", "#1d4a86", "#ffffff", "#bbdaff"),
    "red": ("Red", "#390000", "#580000", "#7a1414", "#f8f8f8", "#cc3333"),
    "contrast-dark": ("Dark High Contrast", "#000000", "#000000", "#6fc3df", "#ffffff", "#f38518"),
    "light-2026": ("Light 2026", "#ffffff", "#fafafd", "#e2e2e5", "#202020", "#0069cc"),
    "light-modern": ("Light Modern", "#ffffff", "#f8f8f8", "#e5e5e5", "#3b3b3b", "#005fb8"),
    "light-plus": ("Light+", "#ffffff", "#f3f3f3", "#d4d4d4", "#000000", "#007acc"),
    "quiet-light": ("Quiet Light", "#f5f5f5", "#ededf5", "#d8d8e0", "#333333", "#705697"),
    "solarized-light": ("Solarized Light", "#fdf6e3", "#eee8d5", "#ddd6c1", "#586e75", "#b58900"),
    "contrast-light": ("Light High Contrast", "#ffffff", "#ffffff", "#0f4a85", "#292929", "#0f4a85"),
}


def rgb(h):
    return [int(h[i:i + 2], 16) for i in (1, 3, 5)]


def mix(a, b, t):
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(rgb(a), rgb(b)))


def luminance(h):
    parts = [c / 255 for c in rgb(h)]
    parts = [c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4 for c in parts]
    return .2126 * parts[0] + .7152 * parts[1] + .0722 * parts[2]


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + .05) / (lo + .05)


def is_dark(colors):
    return luminance(colors["bg"]) < .18


def readable(color, surfaces, ratio):
    """Push a color towards white or black until it stands out enough from every surface."""
    pole = "#ffffff" if luminance(surfaces[0]) < .18 else "#000000"
    t, out = 0.0, color
    while t < 1 and min(contrast(out, s) for s in surfaces) < ratio:
        t += .05
        out = mix(color, pole, min(t, 1))
    return out


def build(bg, raised, line, fg, accent):
    hover = mix(raised, fg, .10)
    select = mix(raised, fg, .20)
    surfaces = (bg, raised, hover)
    accent = readable(accent, (bg,), 3)
    on_accent = max(("#ffffff", "#000000"), key=lambda c: contrast(c, accent))
    if contrast("#ffffff", accent) >= 4:  # white reads better than black on mid blues
        on_accent = "#ffffff"
    return dict(bg=bg, raised=raised, hover=hover, line=line, line2=mix(line, fg, .15), select=select,
                bar=mix(bg, fg, .30),
                faint=readable(mix(bg, fg, .45), (bg,), 2.6), muted=readable(mix(bg, fg, .68), surfaces, 4.5),
                text=readable(mix(bg, fg, .88), surfaces, 5.5), strong=readable(fg, (*surfaces, select), 5.5),
                accent=accent, accent_hover=mix(accent, on_accent, .12), accent_press=mix(accent, on_accent, .22),
                on_accent=on_accent)


NAMES = {DEFAULT: "Developer's choice", **{k: v[0] for k, v in EDITOR_THEMES.items()}}
THEMES = {DEFAULT: DEVELOPER, **{k: build(*v[1:]) for k, v in EDITOR_THEMES.items()}}
