"""Draw the three cover illustrations and the home page contour field."""

import math as m
import random as r
from pathlib import Path

r.seed(801)


def svg(w, h):
    return (
        f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg">'
    )


def circle(x, y, r, color, opacity=1):
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{color}" opacity="{opacity}"/>'


def path(d, fill="none", stroke="none", width=1, opacity=1):
    return f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{width}" opacity="{opacity}"/>'


def gradient(id, a, b):
    return f'<linearGradient id="{id}" x2="0" y2="1"><stop stop-color="{a}"/><stop offset="1" stop-color="{b}"/></linearGradient>'


def save(name, out):
    Path(f"public/{name}.svg").write_text(out + "</svg>\n")


def noise(y, h):
    return (
        y
        + sum(
            m.sin((x + y * 0.07) * v + y) * h * amp
            for v, amp in [(0.016, 1), (0.03, 0.44), (0.073, 0.21), (0.18, 0.065), (0.59, 0.03)]
        )
        + r.uniform(-1, 1) * h * 0.12
    )


def bird(x, y, s):
    return (
        f'<g transform="translate({x} {y}) scale({s})">'
        + path("M-12 -3Q-3 -4 0 0Q5 -6 12 -5Q6 -4 0 3Q-5 -2 -12 -3", "#244642")
        + "</g>"
    )


def ridge(y, h, color, slope=0, tree=0, shore=255):
    global x
    d = "M-2 255"
    plants = ""
    for x in range(-2, 604, 3):
        t = noise(y, h) + slope * (x - 300)
        d += f"L{x} {t:.0f}"
        if tree and r.random() < 0.62:
            size = tree * r.uniform(0.34, 1)
            plants += f'<use href="#fir" transform="translate({x} {t + 8:.1f}) scale({size:.2f})" fill="{color}"/>'
    return path(d + "L605 255Z", color) + plants


for i, (a, b) in enumerate(
    [("#83bfbb", "#f9ebc4"), ("#dd8263", "#ffe3ad"), ("#393a72", "#e2b5c3")]
):
    s = (
        svg(600, 250)
        + gradient("sky", a, b)
        + """<defs><path id="fir" d="M0 -70l-6 22 3 -2 -8 18 5 -3 -9 19 6 -3 -10 19h38l-10 -19 6 3 -9 -19 5 3 -8 -18 3 2z"/></defs><rect width="600" height="250" fill="url(#sky)"/>"""
    )
    if i == 0:
        s += circle(390, 96, 44, "#fff6d6")
        for _ in range(8):
            x = r.randrange(20, 590)
            y = r.randrange(20, 115)
            s += path(f"M{x - 80} {y}q49 -3 75 -3t55 5z", "#fffadc", opacity=0.28)
        s += (
            ridge(107, 15, "#8fbbab", -0.03)
            + ridge(138, 18, "#60a29b", 0.07, 0.25)
            + ridge(167, 17, "#388582", -0.12, 0.52)
            + ridge(216, 12, "#165958", 0.17, 1.07)
        )
        s += ridge(256, 9, "#0c4545", -0.16, 1.25)
        for x, y in [(194, 65), (224, 81), (267, 55), (296, 77), (235, 43)]:
            s += bird(x, y, r.uniform(0.45, 0.86))
    if i == 1:
        s += (
            gradient("planet", "#fff1ce", "#f09257")
            + circle(367, 128, 104, "url(#planet)")
            + circle(163, 66, 23, "#fff3d6", 0.93)
        )
        for j in range(2):
            s += f'<ellipse cx="356" cy="110" rx="{244 + j * 10}" ry="{25 + j * 4}" fill="none" stroke="#fff4ce" stroke-width="{2 - j}" opacity=".66" transform="rotate(-16 355 90)"/>'
        s += circle(138, 151, 6, "#fffce6")
        s += (
            ridge(173, 20, "#d48250", 0.07)
            + ridge(211, 27, "#aa4f35", -0.19)
            + ridge(236, 23, "#6a332d", 0.14)
        )
    if i == 2:
        for _ in range(93):
            s += circle(r.randrange(0, 600), r.randrange(140), r.uniform(0.6, 2), "white", 0.7)
        s += circle(344, 91, 47, "#fff1e5") + circle(344, 91, 61, "#fbe6f8", 0.095)
        s += ridge(142, 15, "#947799", 0.03) + ridge(172, 18, "#655e90", -0.045, 0.23)
        s += path("M0 184H600V250H0Z", "#ab94b7")
        for j in range(95):
            x = r.gauss(344, 13) if j % 2 else r.randrange(599)
            s += path(
                f"M{x:.1f} {r.randrange(184, 250)}h{r.randint(3, 57)}", "none", "#f9d6cd", 1.4, 0.58
            )
        s += ridge(274, 11, "#353761", 0.34, 0.9) + ridge(290, 12, "#292d58", -0.36, 1.25)
    s += '<filter id="grain"><feTurbulence type="fractalNoise" baseFrequency=".69" numOctaves="2" stitchTiles="stitch"/></filter><rect width="600" height="250" opacity=".21" filter="url(#grain)"/>'
    save(f"cover-{i}", s)
s = svg(1440, 486)
for side in (0, 1):
    s += '<g transform="translate(1440) scale(-1 1)">' if side else "<g>"
    for i in range(47):
        a = i / 46
        v = 50 * side
        d = f"M-5 {138 + v + 202 * a:.1f} C{92 - 110 * a:.1f} {128 - v + 255 * a:.1f} {166 - 100 * a:.1f} {338 + 180 * a:.1f} {340 + 170 * a:.1f} {333 - 70 * a:.1f} S 680 270 810 360"
        s += path(d, "none", "#489786", 0.95, 0.30)
    for i in range(29):
        a = i / 28
        s += path(
            f"M-5 {282 - v + 128 * a:.1f} Q120 {188 + v + 200 * a:.1f} 280 {355 + 83 * a:.1f} T650 345",
            "none",
            "#71a99d",
            0.9,
            0.27,
        )
    s += "</g>"
save("contours", s)
