"""YouTube Short: "What If All Mosquitoes Disappeared?" - what-if #4 in the owner's favourite all-2D fortune-cookie style,
with the RETENTION UPGRADES the owner approved (2026-12-01):
  1. a new shot every ~1.5-2.5 s (hard cuts to new framings / mini-sets inside every scene, slow drift per shot)
  2. shock fact from frame 0 ("deadliest animal isn't a shark")
  3. open loops in the script ("but wait, that's not the whole story", "here's the twist")
  4. word-by-word captions on the spoken words, NO boxes (outlined text, the current word in gold)
  5. a quiet tense music bed under the voice (make_mosq_audio.py)
  6/7. short punchy lines, ending that loops back to the hook
Voice: vidIQ "Chris".

Grounding: malaria killed ~600,000 people in 2022-2023, mostly children under 5 (WHO World Malaria Report).
Mosquitoes are widely called the deadliest animal to humans. ~3,500 species; only a few hundred bite humans (and only
females). Larvae are prey for fish; adults for birds, bats, frogs. Arctic mosquito swarms change caribou movements;
migratory birds feed chicks on Arctic insects. Genetically modified / gene-drive mosquitoes are being field-tested
(e.g. Oxitec in Florida, 2021) to suppress disease-carrying species. Generic cartoon people, no logos.

Physics (solved + asserted, reused by audio/QC): the shark leaps on a ballistic arc and re-enters the water exactly at the
surface; mosquito larvae rise under buoyancy with drag and rest exactly at the water surface (never above it).

  python make_mosq.py stills 1.0,5.2  |  python make_mosq.py frames (PROCS=4)
"""
import json
import math
import os
import random
import re
import sys
from functools import lru_cache
from multiprocessing import Pool

import numpy as np
import skia
from PIL import Image

import style2d_engine as E
import toon as T
from style2d_engine import C, P, S, W, H, K, FPS, path, lerp, lerp2, clamp, ramp, snap, smooth, noise1
import make_free as F          # shared 2D props (counter, text); its timing is not used here

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(HERE, "..", "mosquito")
TIMES = json.load(open(os.path.join(D, "vo_final.wav.times.json")))
WORDS = json.load(open(os.path.join(D, "vo_final.wav.words.json")))
WLIST = json.load(open(os.path.join(D, "vo_final.wav.wordlist.json")))
LINES = json.load(open(os.path.join(D, "lines_final.json")))
ORDER = [l["key"] for l in LINES]
DUR = round(min(64.6, max(61.5, TIMES["cta"] + 3.4)), 3)
NF = int(round(DUR * FPS))
OUT_FR = os.path.join(D, "frames")
G_PX = 3600.0
PHYS = {}
OUT = T.OUT
counter, text = F.counter, F.text


def word_t(line, *cands, nth=1):
    nxt = ORDER.index(line) + 1
    t1 = TIMES[ORDER[nxt]] if nxt < len(ORDER) else 1e9
    for w in cands:
        hits = sorted(v for k, v in WORDS.items() if k.split("#")[0] == w and TIMES[line] - 0.3 <= v < t1 - 0.05)
        if len(hits) >= nth:
            return hits[nth - 1]
    raise KeyError(f"none of {cands} in line {line!r}")


def _cut(k):
    return TIMES[k] - 0.12


SCENES = [(k, 0.0 if k == "hook" else (TIMES["cta"] - 0.3 if k == "cta" else _cut(k))) for k in ORDER]
CUTS = [t for _, t in SCENES] + [DUR]


def scene_at(t):
    for i in range(len(SCENES)):
        if CUTS[i] <= t < CUTS[i + 1]:
            return i
    return len(SCENES) - 1


def span(name):
    i = [n for n, _ in SCENES].index(name)
    return CUTS[i], CUTS[i + 1]


def shot_of(t, starts):
    """Index of the current shot given absolute shot start times (first = scene start)."""
    k = 0
    for i, s in enumerate(starts):
        if t >= s:
            k = i
    return k


def shotcam(t, starts, frames):
    """Hard cut to each shot's framing, then a slow drift (+2.5 %/s zoom) - a new picture every 1.5-2.5 s."""
    k = shot_of(t, starts)
    z, cx, cy = frames[k]
    u = t - starts[k]
    return z * (1 + 0.025 * u), cx, cy + 6 * u


# =================================================================================== people
KID = dict(skin=(150, 100, 70), hair="kid", hair_col=(30, 20, 15), coat=(250, 200, 60), pants=(60, 90, 140), nose="small")
MOM = dict(skin=(140, 92, 64), hair="curly", hair_col=(30, 20, 15), coat=(70, 150, 120), pants=(80, 70, 90), nose="small")
SLEEPER = dict(skin=(238, 196, 160), hair="neat", hair_col=(70, 45, 30), coat=(120, 110, 200), pants=(50, 60, 90), nose="small")
SCIENTIST = dict(skin=(230, 188, 155), hair="neat", hair_col=(40, 30, 25), coat=(245, 245, 240), pants=(60, 60, 70), nose="small", glasses=True)


def layer_over(img, draw):
    s, c = E.surf()
    draw(c)
    return E.over(img, E.arr(s))


def char(img, look, x, y, s_, pose, t, shadow=0.0, rim=0.5, rim_col=(1.0, 0.7, 0.45), extra=None):
    ch = E.draw_person(look, x, y, s_, pose, t, extra)
    return E.light_char(ch, img, y, shadow=shadow, rim=rim, rim_col=rim_col)


# =================================================================================== props
def mosquito(c, x, y, s, t, ang=0.0, red=False, a=255):
    c.save(); c.translate(x, y); c.rotate(ang); c.scale(s, s)
    fl = math.sin(t * 90)
    wing = C(220, 235, 255, int(a * 0.6))
    for sx in (-1, 1):
        if s >= 2.0:      # close-up: fast wings read as a motion blur (a flapping wing at 30 fps strobes frame to frame)
            for ang_ in (-55, -30, -5):
                c.save(); c.scale(sx, 1); c.rotate(ang_)
                c.drawOval(skia.Rect(0, -60, 34, 0), P(C(220, 235, 255, int(a * 0.25))))
                c.restore()
            continue
        c.save(); c.scale(sx, 1); c.rotate(-30 + 25 * fl)
        c.drawOval(skia.Rect(0, -60, 34, 0), P(wing)); c.drawOval(skia.Rect(0, -60, 34, 0), S(C(30, 18, 14, a), 2))
        c.restore()
    for k in range(3):        # long thin legs
        for sx in (-1, 1):
            c.drawPath(path([(sx * 6, 6 + k * 8), (sx * (40 + k * 8), 20 + k * 10), (sx * (54 + k * 10), 70 + k * 6)], close=False),
                       S(C(30, 18, 14, a), 3))
    body = C(200, 40, 40, a) if red else C(70, 60, 55, a)
    c.drawOval(skia.Rect(-10, -8, 10, 70), P(body))
    for k in range(4):
        c.drawLine(-9, 20 + k * 12, 9, 20 + k * 12, S(C(240, 230, 210, int(a * 0.7)), 3))
    c.drawCircle(0, -14, 13, P(body))
    c.drawCircle(-5, -18, 5, P(C(255, 255, 255, a))); c.drawCircle(5, -18, 5, P(C(255, 255, 255, a)))
    c.drawCircle(-5, -18, 2.5, P(C(20, 20, 20, a))); c.drawCircle(5, -18, 2.5, P(C(20, 20, 20, a)))
    c.drawLine(0, -24, 0, -58, S(C(30, 18, 14, a), 3))          # proboscis
    c.restore()


def shark(c, x, y, s, rot):
    c.save(); c.translate(x, y); c.rotate(rot); c.scale(s, s)
    body = path([(-220, 0), (-120, -70), (60, -80), (200, -20), (230, 10), (180, 40), (-120, 50)])
    c.drawPath(body, P(Shader=T.lin((0, -80), (0, 50), [C(120, 140, 160), C(200, 215, 225)])))
    c.drawPath(path([(-20, -78), (40, -170), (60, -78)]), P(C(110, 130, 150)))
    c.drawPath(path([(-210, 0), (-300, -80), (-280, 0), (-300, 80)]), P(C(110, 130, 150)))
    c.drawPath(body, S(OUT, 6))
    c.drawPath(path([(120, 10), (210, 10), (200, 30), (130, 30)]), P(C(255, 255, 255)))
    for k in range(6):
        c.drawPath(path([(130 + k * 13, 10), (136 + k * 13, 24), (142 + k * 13, 10)]), P(C(255, 255, 255)))
    c.drawCircle(150, -30, 10, P(OUT))
    c.restore()


def big_x(c, x, y, r, u, col=(230, 40, 40)):
    if u <= 0:
        return
    e = clamp(u)
    c.drawLine(x - r, y - r, x - r + 2 * r * e, y - r + 2 * r * e, S(C(*col), 30))
    c.drawLine(x + r, y - r, x + r - 2 * r * e, y - r + 2 * r * e, S(C(*col), 30))


def fish(c, x, y, s, flip=1, mouth=0.0, col=(255, 150, 60)):
    c.save(); c.translate(x, y); c.scale(s * flip, s)
    c.drawOval(skia.Rect(-80, -45, 70, 45), P(C(*col)))
    c.drawPath(path([(60, 0), (120, -50), (120, 50)]), P(C(*col)))
    c.drawOval(skia.Rect(-80, -45, 70, 45), S(OUT, 5))
    c.drawCircle(-45, -12, 10, P(C(255, 255, 255))); c.drawCircle(-47, -12, 5, P(OUT))
    if mouth > 0:
        c.drawPath(path([(-82, 0), (-60, -16 * mouth), (-60, 16 * mouth)]), P(C(60, 30, 30)))
    c.restore()


def larva(c, x, y, s, t, k):
    c.save(); c.translate(x, y); c.rotate(15 * math.sin(t * 8 + k)); c.scale(s, s)
    c.drawRoundRect(skia.Rect(-6, -30, 6, 30), 6, 6, P(C(90, 80, 70)))
    c.drawCircle(0, -30, 9, P(C(70, 60, 55)))
    c.drawLine(0, 30, -8, 44, S(C(90, 80, 70), 3)); c.drawLine(0, 30, 8, 44, S(C(90, 80, 70), 3))
    c.restore()


def caribou(c, x, y, s, t, ph):
    c.save(); c.translate(x, y); c.scale(s, s)
    for k, lx in enumerate((-60, -40, 40, 60)):
        sw = 25 * math.sin(ph + k * math.pi / 2)
        c.drawLine(lx, -10, lx + sw, 80, S(C(90, 65, 45), 10))
    c.drawRoundRect(skia.Rect(-90, -70, 90, 0), 40, 40, P(C(150, 115, 80)))
    c.drawRoundRect(skia.Rect(-90, -70, 90, 0), 40, 40, S(OUT, 4))
    c.drawPath(path([(70, -50), (120, -110), (150, -100), (110, -40)]), P(C(150, 115, 80)))
    c.drawCircle(140, -110, 22, P(C(150, 115, 80)))
    for sx in (-1, 1):
        c.drawPath(path([(130, -128), (110 + 10 * sx, -190), (90 + 20 * sx, -170), (120 + 30 * sx, -230)], close=False), S(C(220, 200, 160), 6))
    c.restore()


def bird(c, x, y, s, flap):
    c.save(); c.translate(x, y); c.scale(s, s)
    c.drawOval(skia.Rect(-40, -24, 40, 24), P(C(80, 130, 200))); c.drawOval(skia.Rect(-40, -24, 40, 24), S(OUT, 4))
    c.drawPath(path([(-10, -10), (20, -10), (5, -10 - 50 * flap)]), P(C(60, 110, 180)))
    c.drawCircle(38, -14, 16, P(C(80, 130, 200))); c.drawPath(path([(52, -16), (72, -10), (52, -6)]), P(C(250, 190, 60)))
    c.drawCircle(42, -18, 4, P(OUT))
    c.restore()


def bat(c, x, y, s, flap):
    c.save(); c.translate(x, y); c.scale(s, s)
    wing = path([(0, 0), (-90, -40 * flap), (-60, 10), (-30, 0), (0, 20), (30, 0), (60, 10), (90, -40 * flap)])
    c.drawPath(wing, P(C(60, 50, 70))); c.drawPath(wing, S(OUT, 3))
    c.drawCircle(0, -4, 16, P(C(70, 60, 80))); c.drawCircle(-5, -8, 3, P(C(255, 230, 100))); c.drawCircle(5, -8, 3, P(C(255, 230, 100)))
    c.restore()


def frog(c, x, y, s, tongue):
    c.save(); c.translate(x, y); c.scale(s, s)
    c.drawOval(skia.Rect(-80, -60, 80, 30), P(C(90, 180, 90))); c.drawOval(skia.Rect(-80, -60, 80, 30), S(OUT, 4))
    for sx in (-1, 1):
        c.drawCircle(sx * 40, -66, 22, P(C(90, 180, 90))); c.drawCircle(sx * 40, -66, 22, S(OUT, 4))
        c.drawCircle(sx * 40, -66, 10, P(OUT))
    if tongue > 0:
        c.drawLine(0, -20, 0, -20 - 260 * tongue, S(C(230, 90, 110), 12))
    c.drawArc(skia.Rect(-40, -40, 40, 0), 20, 140, False, S(OUT, 4))
    c.restore()


def net(c, x0, y0, x1, y1):
    c.drawPath(path([(x0, y1), ((x0 + x1) / 2, y0), (x1, y1)]), P(C(255, 255, 255, 50)))
    for k in range(14):
        xx = x0 + (x1 - x0) * k / 13
        c.drawLine((x0 + x1) / 2, y0, xx, y1, S(C(255, 255, 255, 70), 2))


# =================================================================================== physics
WATER_Y = 1250.0              # the sea surface in the hook
SHARK_V = (900.0, -2100.0)    # px/s launch velocity


def shark_times():
    tl = word_t("hook", "shark") - 0.45           # launches so the apex lands on the word "shark"
    tf = 2 * -SHARK_V[1] / G_PX                   # time of flight back to the surface
    return tl, tl + tf


def shark_pos(t):
    tl, te = shark_times()
    u = clamp(t - tl, 0, te - tl)
    x = 160 + SHARK_V[0] * u
    y = WATER_Y + SHARK_V[1] * u + 0.5 * G_PX * u * u
    ang = math.degrees(math.atan2(SHARK_V[1] + G_PX * u, SHARK_V[0]))
    return x, y, ang, (tl <= t <= te)


POND_SURF = 760.0             # water surface in the pond shot (world y)
LARVA_VT, LARVA_TAU = 260.0, 0.25
LARVAE = [(260 + k * 95, 1500 + (k % 3) * 110) for k in range(7)]


def larva_y(k, t):
    """Buoyant rise with drag: v = VT (1 - e^(-u/tau)); stops exactly at the surface (they breathe there)."""
    t0 = word_t("but", "baby") + 0.05 * k
    x, y0 = LARVAE[k]
    u = max(0.0, t - t0)
    y = y0 - LARVA_VT * (u - LARVA_TAU * (1 - math.exp(-u / LARVA_TAU)))
    return max(y, POND_SURF + 30)


# =================================================================================== captions (no boxes)
def _cap_words():
    out = []
    for w in WLIST:
        txt = w["w"].strip()
        if txt.startswith(",") and out:                 # "600" ",000" -> "600,000"
            out[-1]["w"] += txt
            out[-1]["e"] = w["e"]
            continue
        out.append(dict(w=txt, s=w["s"], e=w["e"]))
    for w in out:
        w["w"] = re.sub(r"^3am", "3 A.M.", w["w"], flags=re.I).upper()
    return out


CAPW = _cap_words()


def _cap_groups():
    groups, cur = [], []
    for w in CAPW:
        cur.append(w)
        if len(cur) >= 3 or re.search(r"[.,?!:]$", w["w"]):
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    return groups


CAPG = _cap_groups()
CAP_Y = 1480.0


def caption_layer(t):
    if t >= span("cta")[0] - 0.05:
        return None
    g = None
    for i, grp in enumerate(CAPG):
        t0 = grp[0]["s"] - 0.04
        t1 = CAPG[i + 1][0]["s"] - 0.04 if i + 1 < len(CAPG) else grp[-1]["e"] + 0.4
        if t0 <= t < min(t1, grp[-1]["e"] + 0.9):
            g = (grp, t0)
            break
    if not g:
        return None
    grp, t0 = g
    s, c = E.surf(world=False)
    size = 96
    f = skia.Font(T.FB, size)
    words = [re.sub(r"[.,?!:]+$", "", w["w"]) for w in grp]
    widths = [f.measureText(w) for w in words]
    gap = 26
    tot = sum(widths) + gap * (len(words) - 1)
    sc_ = min(1.0, 960 / max(1, tot))
    pop = 1 + 0.12 * (1 - smooth(clamp((t - t0) / 0.12)))
    c.save(); c.translate(540, CAP_Y); c.scale(sc_ * pop, sc_ * pop)
    x = -tot / 2
    for w, wd, ww in zip(grp, widths, words):
        active = w["s"] - 0.03 <= t
        col = C(255, 215, 70) if active and t < w["e"] + 0.15 else (C(255, 255, 255) if active else C(255, 255, 255, 150))
        c.drawString(ww, x + 5, 7, f, P(C(0, 0, 0, 120)))
        c.drawString(ww, x, 0, f, S(C(25, 15, 12), 16))
        c.drawString(ww, x, 0, f, P(col))
        x += wd + gap
    c.restore()
    return E.arr(s)


# =================================================================================== 2D sets
@lru_cache(maxsize=None)
def bg_sea():
    s, c = E.surf()
    c.drawRect(skia.Rect(0, 0, W, H), P(Shader=T.lin((0, 0), (0, WATER_Y), [C(90, 170, 240), C(200, 235, 255)])))
    c.drawCircle(860, 760, 110, P(C(255, 240, 150)))
    c.drawRect(skia.Rect(0, WATER_Y, W, H), P(Shader=T.lin((0, WATER_Y), (0, H), [C(40, 140, 200), C(10, 60, 120)])))
    for k in range(8):
        c.drawLine(k * 160, WATER_Y + 40 + (k % 3) * 70, k * 160 + 90, WATER_Y + 40 + (k % 3) * 70, S(C(255, 255, 255, 90), 6))
    c.drawLine(0, WATER_Y, W, WATER_Y, S(OUT, 5))
    return E.arr(s)


@lru_cache(maxsize=None)
def bg_skin():
    s, c = E.surf()
    c.drawRect(skia.Rect(0, 0, W, H), P(Shader=T.rad(540, 1100, 1300, [C(255, 210, 180), C(200, 140, 110)])))
    r = random.Random(4)
    for _ in range(60):
        c.drawCircle(r.uniform(0, W), r.uniform(300, H), r.uniform(2, 5), P(C(180, 120, 95, 120)))
    return E.arr(s)


@lru_cache(maxsize=None)
def bg_town():
    s, c = E.surf()
    c.drawRect(skia.Rect(0, 0, W, H), P(Shader=T.lin((0, 0), (0, 1400), [C(250, 170, 110), C(255, 220, 170)])))
    for x, w_, h_ in ((-20, 220, 420), (190, 180, 560), (360, 240, 380), (590, 200, 620), (780, 170, 460), (940, 200, 520)):
        c.drawRect(skia.Rect(x, 1500 - h_, x + w_, 1500), P(C(200, 120, 90)))
        c.drawRect(skia.Rect(x, 1500 - h_, x + w_, 1500), S(OUT, 4))
        for j in range(int(h_ / 90)):
            for k in range(int(w_ / 70)):
                c.drawRect(skia.Rect(x + 18 + k * 70, 1530 - h_ + j * 90, x + 52 + k * 70, 1580 - h_ + j * 90), P(C(255, 230, 160)))
    c.drawRect(skia.Rect(0, 1500, W, H), P(C(120, 160, 90)))
    c.drawLine(0, 1500, W, 1500, S(OUT, 5))
    return E.arr(s)


@lru_cache(maxsize=None)
def bg_clinic(dawn=False):
    s, c = E.surf()
    top = (255, 200, 140) if dawn else (90, 130, 140)
    c.drawRect(skia.Rect(0, 0, W, H), P(Shader=T.lin((0, 0), (0, H), [C(*top), C(150, 190, 190)])))
    c.drawRect(skia.Rect(640, 620, 1000, 980), P(Shader=T.lin((0, 620), (0, 980), [C(255, 190, 120) if dawn else C(30, 40, 80), C(255, 230, 170) if dawn else C(60, 70, 120)])))
    if dawn:
        c.drawCircle(820, 960, 90, P(C(255, 230, 120)))
    c.drawRect(skia.Rect(640, 620, 1000, 980), S(C(240, 235, 225), 14))
    return E.arr(s)


@lru_cache(maxsize=None)
def bg_bedroom():
    s, c = E.surf()
    c.drawRect(skia.Rect(0, 0, W, H), P(Shader=T.lin((0, 0), (0, H), [C(40, 45, 95), C(70, 70, 130)])))
    c.drawRect(skia.Rect(620, 600, 1000, 1000), P(Shader=T.lin((0, 600), (0, 1000), [C(15, 20, 50), C(35, 40, 90)])))
    c.drawCircle(880, 720, 50, P(C(250, 240, 200)))
    c.drawRect(skia.Rect(620, 600, 1000, 1000), S(C(230, 225, 215), 14))
    return E.arr(s)


@lru_cache(maxsize=None)
def bg_pond():
    s, c = E.surf()
    c.drawRect(skia.Rect(0, 0, W, POND_SURF), P(Shader=T.lin((0, 0), (0, POND_SURF), [C(150, 210, 240), C(220, 240, 250)])))
    c.drawRect(skia.Rect(0, POND_SURF, W, H), P(Shader=T.lin((0, POND_SURF), (0, H), [C(60, 150, 140), C(20, 70, 80)])))
    for k in range(6):
        x = 80 + k * 190
        c.drawPath(path([(x, H), (x - 20, H - 420), (x + 30, H - 300), (x + 10, H)]), P(C(40, 120, 70)))
    c.drawLine(0, POND_SURF, W, POND_SURF, S(OUT, 5))
    return E.arr(s)


@lru_cache(maxsize=None)
def bg_dusk():
    s, c = E.surf()
    c.drawRect(skia.Rect(0, 0, W, H), P(Shader=T.lin((0, 0), (0, H), [C(60, 50, 110), C(240, 140, 100)])))
    c.drawRect(skia.Rect(0, 1600, W, H), P(C(60, 90, 60)))
    c.drawPath(path([(0, 1600), (300, 1520), (700, 1580), (1080, 1500), (1080, 1600)]), P(C(60, 90, 60)))
    c.drawLine(0, 1600, W, 1600, S(OUT, 5))
    return E.arr(s)


@lru_cache(maxsize=None)
def bg_tundra():
    s, c = E.surf()
    c.drawRect(skia.Rect(0, 0, W, H), P(Shader=T.lin((0, 0), (0, 1300), [C(150, 190, 230), C(235, 240, 245)])))
    c.drawPath(path([(-50, 1300), (200, 1150), (420, 1230), (700, 1120), (1130, 1240), (1130, 1400), (-50, 1400)]), P(C(200, 210, 220)))
    c.drawRect(skia.Rect(0, 1380, W, H), P(Shader=T.lin((0, 1380), (0, H), [C(150, 160, 100), C(110, 120, 70)])))
    c.drawLine(0, 1380, W, 1380, S(OUT, 5))
    return E.arr(s)


@lru_cache(maxsize=None)
def bg_lab():
    s, c = E.surf()
    c.drawRect(skia.Rect(0, 0, W, H), P(Shader=T.lin((0, 0), (0, H), [C(30, 62, 72), C(50, 95, 100)])))
    for k in range(9):
        c.drawLine(0, 560 + k * 110, W, 560 + k * 110, S(C(255, 255, 255, 18), 3))
    return E.arr(s)


@lru_cache(maxsize=None)
def bg_globe():
    s, c = E.surf()
    c.drawRect(skia.Rect(0, 0, W, H), P(Shader=T.rad(540, 1100, 1300, [C(40, 60, 120), C(10, 15, 40)])))
    r = random.Random(9)
    for _ in range(80):
        c.drawCircle(r.uniform(0, W), r.uniform(0, H), r.uniform(1.5, 3.5), P(C(255, 255, 240, r.randint(80, 220))))
    c.drawCircle(540, 1100, 360, P(Shader=T.lin((0, 740), (0, 1460), [C(70, 150, 230), C(30, 90, 180)])))
    for dx, dy, rx, ry in ((-120, -100, 140, 90), (120, 60, 110, 150), (-60, 180, 90, 60)):
        c.drawOval(skia.Rect(540 + dx - rx, 1100 + dy - ry, 540 + dx + rx, 1100 + dy + ry), P(C(90, 180, 100)))
    c.drawCircle(540, 1100, 360, S(OUT, 6))
    return E.arr(s)


# =================================================================================== scenes
def swarm(c, t, n, cx, cy, rx, ry, seed, s=0.6, vanish_t=None):
    r = random.Random(seed)
    for k in range(n):
        ph = r.uniform(0, 6.28)
        x = cx + rx * math.sin(t * r.uniform(0.6, 1.4) + ph)
        y = cy + ry * math.sin(t * r.uniform(0.8, 1.6) + ph * 2)
        if vanish_t is not None and t > vanish_t + 0.02 * k:
            u = t - vanish_t - 0.02 * k
            if u < 0.18:      # poof!
                c.drawCircle(x, y, 30 * u / 0.18 + 6, S(C(255, 255, 255, int(255 * (1 - u / 0.18))), 4))
            continue
        mosquito(c, x, y, s, t + k, ang=20 * math.sin(t * 3 + k))


def sc_hook(t, f):
    tthis = word_t("hook", "its", "this")
    twhat = word_t("hook", "so", "what")
    tv = word_t("hook", "vanished")
    starts = [0.0, tthis - 0.05, twhat - 0.05]
    k = shot_of(t, starts)
    if k == 0:     # the shark leaps... and gets crossed out
        img = np.array(bg_sea())
        x, y, ang, flying = shark_pos(t)
        tl, te = shark_times()

        def draw(c):
            if t < tl:     # just a fin cutting the water
                fx = 160 + 40 * t
                c.drawPath(path([(fx - 40, WATER_Y), (fx + 10, WATER_Y - 90), (fx + 40, WATER_Y)]), P(C(110, 130, 150)))
                c.drawPath(path([(fx - 40, WATER_Y), (fx + 10, WATER_Y - 90), (fx + 40, WATER_Y)]), S(OUT, 4))
            elif flying:
                shark(c, x, y, 1.15, ang)
            else:
                for j in range(10):     # the splash where it re-entered
                    u = t - te
                    a_ = math.radians(200 + j * 14)
                    c.drawCircle(x + 260 * u * math.cos(a_), WATER_Y + 260 * u * math.sin(a_) + 0.5 * G_PX * u * u * 0.4, 14,
                                 P(C(255, 255, 255, max(0, int(255 * (1 - u * 2))))))
            big_x(c, 540, 1050, 260, (t - word_t("hook", "shark") - 0.15) / 0.2)
        img = layer_over(img, draw)
        lays = [E.title_layer(t, [("DEADLIEST ANIMAL?", 104, 300, E.WHITE, -0.3)]),
                E.stamp_layer(t, "NOT A SHARK", word_t("hook", "shark") + 0.35, 540, 600, 110)]
        return img, shotcam(t, starts, [(1.0, 540, 980), (1.3, 540, 1080), (1.0, 540, 960)]), lays
    if k == 1:     # extreme close-up: the real killer lands on your arm
        img = np.array(bg_skin())
        u = clamp((t - starts[1]) / 0.5)
        img = layer_over(img, lambda c: mosquito(c, 540, lerp(700, 1080, smooth(u)), 6.0, t, ang=lerp(-20, 0, u)))
        lays = [E.title_layer(t, [("IT'S THIS.", 150, 330, E.GOLD, tthis)])]
        return img, shotcam(t, starts, [(1.0, 540, 980), (1.0, 540, 1000), (1.0, 540, 960)]), lays
    img = np.array(bg_town())          # every mosquito over the town... POOF
    img = layer_over(img, lambda c: swarm(c, t, 40, 540, 1050, 420, 250, 3, 0.9, vanish_t=tv))
    lays = [E.title_layer(t, [("WHAT IF THEY ALL", 90, 300, E.WHITE, twhat), ("VANISHED?", 150, 450, E.GOLD, tv)])]
    return img, shotcam(t, starts, [(1.0, 540, 980), (1.0, 540, 980), (1.04, 540, 1000)]), lays


def sc_lives(t, f):
    a = span("lives")[0]
    tm = word_t("lives", "malaria")
    tmost = word_t("lives", "most")
    tov = word_t("lives", "overnight")
    starts = [a, tm - 0.05, tmost - 0.05, tov - 0.05]
    k = shot_of(t, starts)
    if k < 3:
        img = np.array(bg_clinic())
        sad = t > tm
        img = char(img, MOM, 760, 1820, 1.7, dict(eyes="sad" if sad else "open", brows="sad", mouth="frown" if sad else "smile",
                                                   look=(-0.8, 0.2), hands=[(-80, 20), (20, 120)]), t)
        img = char(img, KID, 330, 1860, 1.6, dict(eyes="sad", brows="sad", mouth="frown", look=(0.5, 0), hands=[(-20, 120), (20, 120)]), t)

        def draw(c):
            net(c, 130, 1000, 540, 1640)
            counter(c, 1640, top=(240, 240, 235), front=(120, 170, 180), stripe=(80, 130, 140))
            if t > tm:
                swarm(c, t, 6, 560, 1000, 380, 160, 5, 0.6)
        img = layer_over(img, draw)
        lays = [E.title_layer(t, [("THE GOOD NEWS", 100, 290, E.GOLD, a + 0.1)]),
                E.title_layer(t, [("600,000 A YEAR", 110, 440, E.WHITE, word_t("lives", "600", "six"))]),
                E.stamp_layer(t, "MOSTLY KIDS", tmost + 0.5, 540, 640, 110)]
        return img, shotcam(t, starts, [(1.0, 540, 980), (1.15, 640, 1040), (1.3, 420, 1200), (1.0, 540, 960)]), lays
    img = np.array(bg_clinic(dawn=True))      # overnight: the kid jumps up, healthy
    u = t - tov
    hop = max(0.0, 900 * u - 0.5 * G_PX * u * u) if u < 0.5 else 0
    img = char(img, KID, 540, 1860 - hop, 1.8, dict(eyes="squint", brows="up", mouth="grin", hands=[(-60, -170), (60, -170)]), t, shadow=0.4)
    lays = [E.title_layer(t, [("OVERNIGHT...", 100, 300, E.WHITE, tov)]),
            E.stamp_layer(t, "LIVES SAVED", word_t("lives", "stop") + 0.4, 540, 600, 120, (40, 140, 70), -6)]
    return img, shotcam(t, starts, [(1.0, 540, 980), (1.15, 640, 1040), (1.3, 420, 1200), (1.0, 540, 980)]), lays


def sc_quiet(t, f):
    a = span("quiet")[0]
    tb = word_t("quiet", "buzzing")
    t3 = word_t("quiet", "3am", "am", "at")
    starts = [a, tb - 0.05, t3 - 0.05]
    k = shot_of(t, starts)
    img = np.array(bg_bedroom())
    if k == 0:
        img = char(img, SLEEPER, 540, 1800, 2.0, dict(eyes="closed", brows="flat", mouth="smile", hands=[(-40, 40), (40, 40)], tilt=-8), t)

        def draw(c):
            F.counter(c, 1500, top=(240, 240, 235), front=(90, 120, 200), stripe=(70, 95, 170))
            for j in range(3):
                ph = (t * 0.7 + j / 3) % 1.0
                text(c, "z", 720 + 40 * j + 30 * ph, 1100 - 200 * ph, 60 + 20 * j, C(255, 255, 255, int(255 * (1 - ph))))
        img = layer_over(img, draw)
        lays = [E.title_layer(t, [("NO MORE BITES", 110, 320, E.GOLD, word_t("quiet", "bites", "more"))])]
        return img, shotcam(t, starts, [(1.0, 540, 980), (1.5, 640, 1080), (1.0, 540, 980)]), lays
    if k == 1:     # ear close-up: the buzz is crossed out
        img = char(img, SLEEPER, 540, 1800, 2.0, dict(eyes="closed", brows="flat", mouth="smile", hands=[(-40, 40), (40, 40)], tilt=-8), t)

        def draw(c):
            text(c, "bzzz", 830, 1020, 70, C(255, 255, 255, 200))
            big_x(c, 830, 1000, 110, (t - tb - 0.2) / 0.2)
        img = layer_over(img, draw)
        lays = [E.title_layer(t, [("NO BUZZING", 130, 320, E.WHITE, tb)])]
        return img, shotcam(t, starts, [(1.0, 540, 980), (1.45, 700, 1040), (1.0, 540, 980)]), lays

    def clock(c):
        c.drawCircle(540, 1080, 300, P(C(250, 245, 230))); c.drawCircle(540, 1080, 300, S(OUT, 10))
        for j in range(12):
            an = j * math.pi / 6
            c.drawLine(540 + 250 * math.cos(an), 1080 + 250 * math.sin(an), 540 + 280 * math.cos(an), 1080 + 280 * math.sin(an), S(OUT, 8))
        c.drawLine(540, 1080, 540, 860, S(OUT, 12)); c.drawLine(540, 1080, 690, 1080, S(OUT, 18))
        c.drawArc(skia.Rect(440, 1100, 640, 1220), 20, 140, False, S(C(60, 150, 90), 12))
    img = layer_over(img, clock)
    lays = [E.title_layer(t, [("3 A.M.: SILENCE", 110, 320, E.GOLD, t3)])]
    return img, shotcam(t, starts, [(1.0, 540, 980), (1.45, 700, 1040), (1.0, 540, 1000)]), lays


def sc_but(t, f):
    a = span("but")[0]
    tbaby = word_t("but", "baby")
    tad = word_t("but", "adults")
    tfish = word_t("but", "fish")
    starts = [a, tbaby - 0.05, tfish - 0.05, tad - 0.05]
    k = shot_of(t, starts)
    if k == 0:     # record-scratch freeze: the happy bedroom goes grey
        img = np.array(bg_bedroom())
        img = char(img, SLEEPER, 540, 1800, 2.0, dict(eyes=1.2, brows="up", mouth="O", hands=[(-60, -40), (60, -40)]), t)
        img = layer_over(img, lambda c: F.counter(c, 1500, top=(240, 240, 235), front=(90, 120, 200), stripe=(70, 95, 170)))
        lum = img[..., :3].mean(axis=2, keepdims=True)
        img[..., :3] = img[..., :3] * 0.3 + lum * 0.7
        lays = [E.stamp_layer(t, "BUT WAIT...", word_t("but", "wait") + 0.3, 540, 440, 118),
                E.title_layer(t, [("NOT THE WHOLE STORY", 76, 640, E.WHITE, word_t("but", "whole", "story"))])]
        return img, shotcam(t, starts, [(1.1, 540, 1000), (1.0, 540, 960), (1.2, 540, 1200), (1.0, 540, 960)]), lays
    if k in (1, 2):    # the pond: larvae rise to the surface; a fish gulps them
        img = np.array(bg_pond())

        def draw(c):
            fx = lerp(1250, 120, clamp((t - tfish) / 2.6)) if t > tfish - 0.2 else 1300
            for j in range(len(LARVAE)):
                x = LARVAE[j][0]
                if fx < x + 40:          # eaten as the fish passes
                    continue
                larva(c, x, larva_y(j, t), 1.4, t, j)
            fish(c, fx, 960 + 40 * math.sin(t * 3), 1.6, 1, mouth=0.5 + 0.5 * math.sin(t * 12))
        img = layer_over(img, draw)
        lays = [E.title_layer(t, [("BABY MOSQUITOES", 92, 300, E.WHITE, tbaby)]),
                E.title_layer(t, [("= FISH FOOD", 120, 450, E.GOLD, tfish)])]
        return img, shotcam(t, starts, [(1.1, 540, 1000), (1.0, 540, 1000), (1.2, 540, 1080), (1.0, 540, 960)]), lays
    img = np.array(bg_dusk())          # adults: birds, bats, frogs
    tbats = word_t("but", "bats")
    tfrogs = word_t("but", "frogs")

    def draw(c):
        swarm(c, t, 10, 540, 1000, 420, 220, 11, 0.6)
        bird(c, lerp(-100, 1180, clamp((t - tad) / 2.2)), 900, 1.6, math.sin(t * 14))
        if t > tbats - 0.2:
            bat(c, lerp(1200, -100, clamp((t - tbats) / 1.8)), 1150, 1.4, math.sin(t * 16))
        frog(c, 540, 1640, 1.6, ramp(t, tfrogs, 0.12) * (1 - ramp(t, tfrogs + 0.25, 0.15)))
    img = layer_over(img, draw)
    lays = [E.title_layer(t, [("BIRDS, BATS, FROGS", 88, 300, E.GOLD, tad)]),
            E.title_layer(t, [("ALL EAT THEM", 90, 450, E.WHITE, tbats)])]
    return img, shotcam(t, starts, [(1.1, 540, 1000), (1.0, 540, 1000), (1.2, 540, 1080), (1.0, 540, 980)]), lays


def sc_arctic(t, f):
    a = span("arctic")[0]
    tcl = word_t("arctic", "clouds")
    tch = word_t("arctic", "change")
    tw = word_t("arctic", "without")
    tchick = word_t("arctic", "chicks")
    starts = [a, tcl - 0.05, tch - 0.05, tw - 0.05]
    k = shot_of(t, starts)
    if k < 3:
        img = np.array(bg_tundra())
        run = 1.0 if t > tch else 0.3

        def draw(c):
            # the cloud: hundreds of dots
            r = random.Random(21)
            cx_, cy_ = 380 + (t - a) * 40, 980
            c.drawCircle(cx_, cy_, 300, P(Shader=T.rad(cx_, cy_, 300, [C(40, 40, 50, 110), C(40, 40, 50, 0)])))
            for j in range(320):          # a dense swarm cloud: gaussian blob, each dot buzzing on its own
                ph = r.uniform(0, 6.28)
                dx, dy = r.gauss(0, 150), r.gauss(0, 100)
                x = cx_ + dx + 14 * math.sin(t * r.uniform(5, 9) + ph)
                y = cy_ + dy + 10 * math.cos(t * r.uniform(5, 9) + ph)
                c.drawCircle(x, y, r.uniform(2.5, 4.5), P(C(25, 25, 30, 230)))
            for j in range(4):    # caribou herd: starts walking on "change"; legs tied to distance travelled
                dist = max(0.0, t - tch) * 110
                x = 150 + j * 210 + dist
                caribou(c, x, 1600 + (j % 2) * 50, 1.2, t, (dist + j * 30) / 25)
        img = layer_over(img, draw)
        lays = [E.title_layer(t, [("THE ARCTIC", 120, 300, E.WHITE, word_t("arctic", "arctic"))]),
                E.title_layer(t, [("HUGE CLOUDS", 110, 450, E.GOLD, tcl)]),
                E.stamp_layer(t, "HERDS MOVE!", word_t("arctic", "walk") + 0.4, 540, 640, 110)]
        return img, shotcam(t, starts, [(1.0, 540, 980), (1.35, 360, 960), (1.0, 640, 1100), (1.0, 540, 960)]), lays
    img = np.array(bg_tundra())        # hungry chicks in a nest

    def draw(c):
        c.drawOval(skia.Rect(260, 1300, 820, 1560), P(C(150, 110, 60))); c.drawOval(skia.Rect(260, 1300, 820, 1560), S(OUT, 5))
        for j, x in enumerate((380, 540, 700)):
            op = 0.5 + 0.5 * abs(math.sin(t * 6 + j))
            c.drawCircle(x, 1300, 70, P(C(250, 220, 120))); c.drawCircle(x, 1300, 70, S(OUT, 4))
            c.drawPath(path([(x - 30, 1290), (x + 30, 1290), (x, 1290 - 60 * op)]), P(C(250, 150, 60)))
            c.drawPath(path([(x - 30, 1300), (x + 30, 1300), (x, 1300 + 40 * op)]), P(C(250, 150, 60)))
            c.drawCircle(x - 25, 1265, 8, P(OUT)); c.drawCircle(x + 25, 1265, 8, P(OUT))
        bird(c, 800, 1000 + 20 * math.sin(t * 4), 2.0, math.sin(t * 10))
        c.drawOval(skia.Rect(780, 1200, 1060, 1290), P(C(255, 255, 255)))
        c.drawOval(skia.Rect(780, 1200, 1060, 1290), S(OUT, 4))
        text(c, "nothing?", 920, 1260, 48, C(40, 30, 25))
    img = layer_over(img, draw)
    lays = [E.title_layer(t, [("WITHOUT THEM...", 96, 300, E.WHITE, tw)]),
            E.stamp_layer(t, "HUNGRY CHICKS", tchick + 0.4, 540, 640, 110)]
    return img, shotcam(t, starts, [(1.0, 540, 980), (1.35, 360, 960), (1.0, 640, 1100), (1.05, 540, 1100)]), lays


def sc_twist(t, f):
    a = span("twist")[0]
    t3k = word_t("twist", "3", "three", "over")
    tfew = word_t("twist", "few")
    tsci = word_t("twist", "scientists")
    tdang = word_t("twist", "dangerous")
    starts = [a, t3k - 0.05, tfew - 0.05, tsci - 0.05]
    k = shot_of(t, starts)
    if k < 3:
        img = np.array(bg_lab())

        def draw(c):
            if k == 0:
                c.drawCircle(540, 1100, 320, P(Shader=T.rad(540, 1100, 320, [C(255, 230, 120, 90), C(255, 230, 120, 0)])))
                mosquito(c, 540, 1100, 4.0, t)
                return
            # a grid of 60 mosquito species; only a few (red) bite humans
            red = {3, 17, 38, 51}
            for j in range(60):
                x = 120 + (j % 6) * 168
                y = 650 + (j // 6) * 110
                show = t > t3k + 0.02 * j
                if show:
                    is_red = j in red and t > tfew
                    dim = (t > tfew and j not in red)
                    mosquito(c, x, y, 0.75, t + j, red=is_red, a=90 if dim else 255)
        img = layer_over(img, draw)
        lays = [E.title_layer(t, [("THE TWIST", 140, 300, E.GOLD, word_t("twist", "twist"))]) if k == 0 else
                E.title_layer(t, [("3,000+ KINDS", 120, 330, E.GOLD, t3k)]) if k == 1 else
                E.title_layer(t, [("ONLY A FEW BITE US", 84, 330, E.WHITE, tfew)])]
        return img, shotcam(t, starts, [(1.0, 540, 1000), (1.0, 540, 1080), (1.05, 540, 1080), (1.0, 540, 980)]), lays
    img = np.array(bg_lab())          # the scientist removes just the dangerous ones
    pose = dict(eyes="open", brows="up", mouth="smile", look=(0.7, -0.3), hands=[(-20, 120), (130, -110)], tilt=-4)
    img = char(img, SCIENTIST, 330, 1820, 1.9, pose, t)

    def draw(c):
        counter(c, 1560, top=(205, 210, 215), front=(70, 80, 95), stripe=(45, 50, 60))
        jx, jy = 800, 1560
        c.drawRoundRect(skia.Rect(jx - 150, jy - 360, jx + 150, jy), 30, 30, P(C(200, 230, 245, 120)))
        c.drawRoundRect(skia.Rect(jx - 150, jy - 360, jx + 150, jy), 30, 30, S(OUT, 5))
        for j in range(7):
            mx, my = jx - 90 + (j % 4) * 60, jy - 280 + (j // 4) * 120 + 15 * math.sin(t * 3 + j)
            if j in (1, 5):     # the dangerous ones: crossed out on "dangerous"
                mosquito(c, mx, my, 0.8, t + j, red=True)
                big_x(c, mx, my + 20, 45, (t - tdang - 0.1) / 0.2)
            else:
                mosquito(c, mx, my, 0.8, t + j)
    img = layer_over(img, draw)
    lays = [E.title_layer(t, [("SCIENTISTS ARE ON IT", 80, 300, E.WHITE, tsci)]),
            E.stamp_layer(t, "ONLY THE KILLERS", tdang + 0.45, 540, 600, 104)]
    return img, shotcam(t, starts, [(1.0, 540, 1000), (1.0, 540, 1080), (1.05, 540, 1080), (1.0, 540, 980)]), lays


def sc_end(t, f):
    a = span("end")[0]
    tj = word_t("end", "just")
    tk = word_t("end", "killers")
    starts = [a, tj - 0.05]
    k = shot_of(t, starts)
    img = np.array(bg_globe())

    def draw(c):
        swarm(c, t, 14, 540, 1100, 460, 380, 13, 0.7)
        if k == 1:      # the killers (red) leave the world, the harmless ones stay
            r = random.Random(17)
            for j in range(5):
                u = max(0.0, t - tj - 0.1 * j)
                ang = r.uniform(0, 6.28)
                d = 300 + 900 * u * u
                mosquito(c, 540 + d * math.cos(ang), 1100 + d * math.sin(ang), 0.9, t + j, red=True)
    img = layer_over(img, draw)
    lays = [E.title_layer(t, [("NOT A WORLD WITHOUT THEM", 66, 300, E.WHITE, a + 0.3)]),
            E.title_layer(t, [("JUST WITHOUT THE KILLERS", 70, 420, E.GOLD, tj)])]
    return img, shotcam(t, starts, [(1.0, 540, 1000), (1.1, 540, 1060)]), lays


def sc_cta(t, f):
    from cta2 import draw_cta2
    img = E.gblur(np.array(bg_globe()), 10 * K)
    img[..., :3] *= 0.6
    t0 = span("cta")[0]
    s, c = E.surf(world=False)
    draw_cta2(c, max(0.0, t - t0), word_t("cta", "like") - t0, word_t("cta", "subscribe") - t0)
    return img, (1.08, 540, 1000), [E.arr(s)]


RENDER = {n: globals()["sc_" + n] for n, _ in SCENES}


def splat_cuts():
    return [CUTS[i] for i in range(1, len(SCENES)) if SCENES[i][0] != "cta"]


def splat_layer(t):
    for i, tc in enumerate(splat_cuts(), start=1):
        k = t - tc
        if -4 / FPS <= k < 5 / FPS:
            u = smooth(clamp((k + 4 / FPS) / (4 / FPS) if k < 0 else 1 - k / (5 / FPS)))
            s, c = E.surf(world=False)
            r = random.Random(i)
            cx, cy = 540 + r.uniform(-120, 120), 960 + r.uniform(-200, 200)
            R_ = 1250 * u
            blob = skia.Path()
            blob.addCircle(cx, cy, R_)
            for j in range(14):
                a = r.uniform(0, 2 * math.pi)
                d = R_ * r.uniform(0.85, 1.1)
                blob.addCircle(cx + d * math.cos(a), cy + d * math.sin(a), R_ * r.uniform(0.12, 0.25))
            c.drawPath(blob, P(Shader=T.rad(cx, cy, max(1, R_), [C(255, 225, 120), C(235, 165, 40), C(190, 120, 25)])))
            return E.arr(s)
    return None


SHAKES = None


def render(f, out=None):
    global SHAKES
    if SHAKES is None:
        SHAKES = [shark_times()[1], word_t("but", "wait") + 0.3, word_t("end", "killers")]
    t = f / FPS
    name = SCENES[scene_at(t)][0]
    img, (z, cx, cy), lays = RENDER[name](t, f)
    shake = (0, 0)
    for at in SHAKES:
        kk = int((t - at) * FPS + 1e-6)
        if 0 <= kk < 3:
            shake = ((4, -3), (-3, 2), (1, -1))[kk]
    rgb = E.crop(img, z, cx, cy, shake)
    for lay in lays:
        rgb = E.comp_screen(rgb, lay)
    cap = caption_layer(t)
    if cap is not None:
        rgb = E.comp_screen(rgb, cap)
    sp = splat_layer(t)
    if sp is not None:
        rgb = E.comp_screen(rgb, sp)
    rgb = E.finish(rgb, f)
    if t > DUR - 0.4:
        rgb *= clamp((DUR - t) / 0.4)
    out = out or os.path.join(OUT_FR, f"{f + 1:04d}.jpg")
    if out.endswith(".jpg"):
        Image.fromarray(np.clip(rgb * 255, 0, 255).astype(np.uint8)).save(out, quality=96, subsampling=0)
    else:
        E.save(rgb, out)
    return f


def shot_starts_all():
    """Every hard cut / shot change (for QC: the pop detector skips them, and the shot-length check)."""
    out = []
    for name, fn in (("hook", None),):
        pass
    out += [word_t("hook", "its", "this") - 0.05, word_t("hook", "so", "what") - 0.05]
    out += [word_t("lives", "malaria") - 0.05, word_t("lives", "most") - 0.05, word_t("lives", "overnight") - 0.05]
    out += [word_t("quiet", "buzzing") - 0.05, word_t("quiet", "3am", "am", "at") - 0.05]
    out += [word_t("but", "baby") - 0.05, word_t("but", "fish") - 0.05, word_t("but", "adults") - 0.05]
    out += [word_t("arctic", "clouds") - 0.05, word_t("arctic", "change") - 0.05, word_t("arctic", "without") - 0.05]
    out += [word_t("twist", "3", "three", "over") - 0.05, word_t("twist", "few") - 0.05, word_t("twist", "scientists") - 0.05]
    out += [word_t("end", "just") - 0.05]
    return sorted(out + CUTS[1:-1])


def physics_report():
    tl, te = shark_times()
    x, y, ang, fl = shark_pos(te)
    assert abs(y - WATER_Y) < 1e-6, "the shark must re-enter exactly at the water surface"
    for tt in np.arange(tl, te, 1 / FPS):
        assert shark_pos(tt)[1] <= WATER_Y + 1e-6, "the shark is in the air during its leap"
    for k in range(len(LARVAE)):
        for tt in np.arange(span("but")[0], span("but")[1], 1 / FPS):
            assert larva_y(k, tt) >= POND_SURF + 30 - 1e-9, "larvae never rise above the surface"
        assert abs(larva_y(k, 1e3) - (POND_SURF + 30)) < 1e-9, "larvae come to rest at the surface"
    ss = shot_starts_all() + [DUR]
    longest = max(b - a for a, b in zip(ss[:-1], ss[1:]) if a < span("cta")[0])
    return dict(shark_launch=tl, shark_splash=te, longest_shot=longest, shots=len(ss) - 1, g_px=G_PX,
                scenes=[(n, round(a, 3)) for n, a in SCENES], dur=DUR)


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "frames"
    rep = physics_report()
    json.dump(rep, open(os.path.join(D, "physics.json"), "w"), indent=1)
    print("duration", DUR, "s,", NF, "frames;", [(n, round(a, 2)) for n, a in SCENES], "longest shot", round(rep["longest_shot"], 2))
    if mode == "stills":
        os.makedirs(os.path.join(D, "stills"), exist_ok=True)
        for ts in sys.argv[2].split(","):
            fr = int(round(float(ts) * FPS))
            render(fr, os.path.join(D, "stills", f"s_{float(ts):05.2f}.png"))
            print("still", ts, SCENES[scene_at(fr / FPS)][0], flush=True)
    else:
        os.makedirs(OUT_FR, exist_ok=True)
        todo = [fr for fr in range(NF) if os.environ.get("SKIP") != "1" or not os.path.exists(os.path.join(OUT_FR, f"{fr + 1:04d}.jpg"))]
        with Pool(int(os.environ.get("PROCS", "4"))) as pool:
            for j, _ in enumerate(pool.imap_unordered(render, todo, chunksize=4)):
                if j % 150 == 0:
                    print("frame", j, "/", len(todo), flush=True)
        print("done")
