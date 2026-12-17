#!/usr/bin/env python3
"""Slicez skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

0.2.0: the pedal as a 3D object, after the real slicer pedal's top view (handbook references/pedal-3d-process.md, the
route of Howlz / Junkz 0.2.0). tools/chassis/pedal.png is a path-traced colour plate (tools/render_pedal.py, Blender;
the print is tools/face_paint.py): a teal metal-flake compact enclosure on a warm wooden table, the black control panel
with two concentric knobs (BALANCE inside TEMPO, ATTACK inside DUTY), the VARIATION dial (1-11) and the type dial
(SINGLE 1-2, DUAL 3-4, TREMOLO 5, HARMONIC 6, SFX 7-8), both numbered counter-clockwise as on the real panel, the CHECK
lamp, the jack legends, the wordmark (Slicez with the knife's cuts through it) and the rubber pad with the Greasy.wtf
mark moulded in. The plate and anchors.json are checked in, so this script needs only Pillow and numpy. Live on the
pedal: the six knob pointers (engraved lines drawn in each knob top's own plane from the anchors), the CHECK lamp and
the whole rubber pad as the pedal switch. No brand, logo or product name of the real pedal anywhere.

On the right, the deck (ours, labelled so) lies on the table: three Q-Link columns in the pedal's own black-panel style,
  A  PATTERN   Variation, Type, Duty, Attack
  B  MIX/TIME  Balance, Tempo, Swing, Level
  C  SETUP     Speed, Output, Sync MPC, Makeup
and a pattern card that draws the selected pattern step by step, a tempo readout and a TAP pad (a little rubber pad
like the pedal's). Q-Links.json is byte-identical to 0.1.3.

BENT: the circuit-bent slicer board (tools/bent_board.py, shared by the family; tools/bent_spec.py), two Q-Link
columns: Skip, Smear, Stick, Xtal | Crush, Bleed, Chip, BEND.

One layout table drives both the TUI.json and the preview renders, so the previews show exactly the geometry the MPC
gets (text is approximate: the MPC draws live values in Titillium Web).

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--marker-font <path, mock-ups only>]
"""
import argparse
import json
import math
import os
import random
import shutil
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
_HB = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "GreasyCratez-Handbook", "shared")
sys.path.insert(0, _HB)
sys.path.insert(0, HERE)
from knob_indent_line import indent_line_frame  # noqa: E402  the engraved pointer line (house asset)
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import gc_mark     # noqa: E402  the Greasy.wtf mark
import bent_spec   # noqa: E402

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_MONT = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")          # OFL

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/slice_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Level", "Balance", "Tempo", "Attack", "Duty", "Variation", "Type", "Engage", "Sync", "Speed", "Swing",
          "Output", "Makeup", "Tap", "Skip", "Smear", "Stick", "Xtal", "Crush", "Bleed", "Chip", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
CHOICES = {"Variation": [str(i) for i in range(1, 12)],
           "Type": ["Single 1", "Single 2", "Dual 3", "Dual 4", "Tremolo 5", "Harmonic 6", "SFX 7", "SFX 8"],
           "Speed": ["Half", "Normal", "Double"],
           "Output": ["Fixed", "Efx/Dir", "Random", "Ping-Pong", "Auto", "3D Cross", "3D Rot"],
           "Chip": ["Stock", "Back", "Dice"]}
BOOLS = ["Engage", "Sync", "Makeup", "Tap", "Bend"]
RANGES = {"Tempo": (40.0, 300.0)}


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette (sampled from the photo) and geometry
# ------------------------------------------------------------------------------------------------------------------
TEAL = (6, 118, 119)
TEAL_HI = (78, 196, 184)
TEAL_MID = (10, 148, 147)
TEAL_LO = (3, 72, 74)
TEAL_HOOD = (14, 52, 52)
PANEL = (15, 16, 18)
PRINT_W = (240, 242, 240)        # white print on the black panel
PRINT_K = (6, 18, 22)            # black print on the teal
RUBBER = (34, 37, 41)
LED_RED = (255, 24, 48)
LED_GREEN = (40, 230, 90)
LED_UNLIT = (78, 16, 22)      # the CHECK lens with no light behind it
BG_TOP, BG_BOT = (40, 44, 46), (14, 16, 17)
DECK = (16, 17, 19)
DECK_LINE = (70, 190, 178)
VAL_COL = (236, 244, 240)
W, HT = 1280, 628
SS = 4

# the pedal (73 x 129 mm, as in the photo); fractions below are of the body
PX, PY, PW, PH = 40, 4, 321, 601   # 0.534 wide, as the photo measures (body x 268..529, y 42..531)


def fx(f):
    return PX + f * PW


def fy(f):
    return PY + f * PH


PANEL_BOX = (0.050, 0.008, 0.962, 0.322)       # the black panel
HOOD_Y = 0.340                                 # the lit top edge of the lower body
KR = 27                                        # outer ring radius (TEMPO / DUTY), px
CAPR = 18                                      # inner cap radius (BALANCE / ATTACK)
DIALR = 26                                     # VARIATION / type dial radius
NUMR = DIALR + 15
SQ = 0.90                                      # number rings pulled in sideways (the two dials sit close)
BAL_C = (fx(0.150), fy(0.170))
ATT_C = (fx(0.385), fy(0.170))
VAR_C = (fx(0.612), fy(0.176))
TYP_C = (fx(0.856), fy(0.176))
LED_C = (fx(0.512), fy(0.062))
PAD_BOX = (0.042, 0.642, 0.962, 0.965)         # the rubber pedal pad (the pedal switch)

# the deck
DX0, DX1 = 392, 1270
COL_CX = (482, 658, 834)
ROW_CY = (116, 248, 380, 512)
DKNOB = 72
NAME_DY = 13                  # knob name centre below the knob
PILL_DY = 26                  # value pill top below the knob
VAL_H = 22
CELL_W = 140
CARD_X0, CARD_X1 = 930, 1258
DISP = (942, 58, 304, 206)    # the pattern display (x, y, w, h)
TAP_BOX = (946, 470, 296, 112)
TEMPO_BOX = (946, 404, 296, 44)


def font(path, size):
    return ImageFont.truetype(path, size)


def mont(size, weight=800):
    f = ImageFont.truetype(FONT_MONT, size)
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Text with letter spacing. anchor 'mm' = centred on xy, 'lm' = left, 'rm' = right."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35 if anchor[1] == "m" else xy[1]
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def linear(w, h, c1, c2, angle_deg=90):
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    proj = xx * dx + yy * dy
    lo, hi = proj.min(), proj.max()
    t = ((proj - lo) / max(1e-6, hi - lo))[:, :, None]
    c1a, c2a = np.array(c1, np.float32), np.array(c2, np.float32)
    return Image.fromarray(np.clip(c1a + (c2a - c1a) * t, 0, 255).astype(np.uint8), "RGB")


def radial(size, inner, outer, centre=(0.5, 0.5), power=1.0):
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    r = np.hypot(xx - centre[0] * size, yy - centre[1] * size) / (size / 2)
    t = (np.clip(r, 0, 1) ** power)[:, :, None]
    a, b = np.array(inner, np.float32), np.array(outer, np.float32)
    return Image.fromarray(np.clip(a + (b - a) * t, 0, 255).astype(np.uint8), "RGB")


def circle_mask(size, r, cx=None, cy=None):
    m = Image.new("L", (size, size), 0)
    cx = size / 2 if cx is None else cx
    cy = size / 2 if cy is None else cy
    ImageDraw.Draw(m).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    return m


def noise(w, h, seed, blur=0.0, amp=1.0):
    rng = np.random.default_rng(seed)
    n = rng.normal(0, 1, (h, w)).astype(np.float32)
    if blur > 0:
        im = Image.fromarray(np.clip(n * 40 + 128, 0, 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(blur))
        n = (np.asarray(im, np.float32) - 128) / 40
    return n * amp


# ------------------------------------------------------------------------------------------------------------------
# Hardware: the pedal's knobs (black knurled caps with a white line), the CHECK lamp, the rubber pad
# ------------------------------------------------------------------------------------------------------------------
def clock_angle_deg(v, frames, start, step):
    """Pointer angle in clock degrees (0 = 12 o'clock, clockwise positive)."""
    return start + step * v


def knurled_cap(big, r, cx, cy, ridges=40, top_frac=0.78):
    """A black knurled knob seen from above: ridged skirt, a smooth slightly domed top; one top-left light."""
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([cx - r * 0.98 + r * 0.10, cy - r * 0.98 + r * 0.16, cx + r * 0.98 + r * 0.10, cy + r * 0.98 + r * 0.16],
                               fill=(0, 0, 0, 150))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(r * 0.10)))
    skirt = linear(big, big, (66, 68, 72), (8, 8, 10), 55)
    im.paste(skirt, (0, 0), circle_mask(big, r, cx, cy))
    d = ImageDraw.Draw(im)
    for k in range(ridges):
        a = 2 * math.pi * (k + 0.5) / ridges
        lit = math.cos(a + 2.35)                  # light from the top left
        col = (150, 152, 158, int(40 + 90 * max(0, lit))) if lit > -0.2 else (0, 0, 0, 120)
        r0, r1 = r * top_frac, r * 0.985
        d.line([(cx + math.cos(a) * r0, cy + math.sin(a) * r0), (cx + math.cos(a) * r1, cy + math.sin(a) * r1)],
               fill=col, width=max(1, int(SS * 0.9)))
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(96, 98, 104, 210), width=max(1, int(SS * 0.8)))
    tr = r * top_frac
    top = radial(big, (46, 47, 50), (12, 12, 14), centre=(0.5 - 0.10 * tr / (big / 2), 0.5 - 0.14 * tr / (big / 2)), power=1.1)
    m = circle_mask(big, tr, cx, cy)
    im.paste(top, (0, 0), m)
    d = ImageDraw.Draw(im)
    d.ellipse([cx - tr, cy - tr, cx + tr, cy + tr], outline=(4, 4, 5, 255), width=max(1, int(SS * 0.9)))
    d.arc([cx - tr + SS * 2, cy - tr + SS * 2, cx + tr - SS * 2, cy + tr - SS * 2], 200, 290, fill=(255, 255, 255, 60), width=SS)
    return im


def pointer_bar(d, cx, cy, ang_deg, r0, r1, w, col=(246, 246, 244, 255)):
    a = math.radians(ang_deg - 90)
    ux, uy = math.cos(a), math.sin(a)
    nx, ny = -uy, ux
    p = [(cx + ux * r0 + nx * w / 2, cy + uy * r0 + ny * w / 2), (cx + ux * r1 + nx * w / 2, cy + uy * r1 + ny * w / 2),
         (cx + ux * r1 - nx * w / 2, cy + uy * r1 - ny * w / 2), (cx + ux * r0 - nx * w / 2, cy + uy * r0 - ny * w / 2)]
    d.polygon(p, fill=col)
    d.ellipse([cx + ux * r1 - w / 2, cy + uy * r1 - w / 2, cx + ux * r1 + w / 2, cy + uy * r1 + w / 2], fill=col)
    d.ellipse([cx + ux * r0 - w / 2, cy + uy * r0 - w / 2, cx + ux * r0 + w / 2, cy + uy * r0 + w / 2], fill=col)


def cap_strip(r, frames, start, sweep, pad=6, bar=(0.30, 0.78), bar_w=0.17, ridges=36):
    """A knob film strip (the knob only, transparent round it). Pointer: a white bar."""
    size = 2 * (r + pad)
    big = size * SS
    c = big / 2
    base = knurled_cap(big, r * SS, c, c, ridges=ridges)
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        v = fi / max(1, frames - 1)
        im = base.copy()
        pointer_bar(ImageDraw.Draw(im), c, c, start + sweep * v, r * SS * bar[0], r * SS * bar[1], r * SS * bar_w)
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def ring_strip(r_out, r_in, frames, start, sweep, pad=6):
    """The outer ring of a concentric pair (TEMPO, DUTY): a black ribbed ring with a white tick, hollow middle."""
    size = 2 * (r_out + pad)
    big = size * SS
    c = big / 2
    R, Ri = r_out * SS, r_in * SS
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([c - R + R * 0.08, c - R + R * 0.12, c + R + R * 0.08, c + R + R * 0.12], fill=(0, 0, 0, 150))
    base = Image.alpha_composite(base, sh.filter(ImageFilter.GaussianBlur(R * 0.08)))
    body = linear(big, big, (58, 60, 64), (6, 6, 8), 55)
    m = circle_mask(big, R, c, c)
    ImageDraw.Draw(m).ellipse([c - Ri, c - Ri, c + Ri, c + Ri], fill=0)
    base.paste(body, (0, 0), m)
    d = ImageDraw.Draw(base)
    ridges = 56
    for k in range(ridges):
        a = 2 * math.pi * (k + 0.5) / ridges
        lit = math.cos(a + 2.35)
        col = (150, 152, 158, int(40 + 100 * max(0, lit))) if lit > -0.2 else (0, 0, 0, 130)
        d.line([(c + math.cos(a) * R * 0.86, c + math.sin(a) * R * 0.86), (c + math.cos(a) * R * 0.99, c + math.sin(a) * R * 0.99)],
               fill=col, width=max(1, int(SS * 0.9)))
    d.ellipse([c - R, c - R, c + R, c + R], outline=(96, 98, 104, 200), width=max(1, int(SS * 0.8)))
    d.ellipse([c - Ri, c - Ri, c + Ri, c + Ri], outline=(0, 0, 0, 255), width=int(SS * 1.6))
    # the ring's flat top band
    d.ellipse([c - R * 0.84, c - R * 0.84, c + R * 0.84, c + R * 0.84], outline=(30, 31, 34, 255), width=int(SS * 0.8))
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        v = fi / max(1, frames - 1)
        im = base.copy()
        pointer_bar(ImageDraw.Draw(im), c, c, start + sweep * v, R * 0.74, R * 0.95, SS * 2.6)
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def led_strip(size, colours):
    """The CHECK lamp: a small domed lens set in the black panel. Frame 0 = off (unlit), 1 = on (red).
    A colour of None draws the unlit lens (2026-12-10: off used to be a lit green, so the lamp read "on" both ways)."""
    big = size * SS
    c = big / 2
    strip = Image.new("RGBA", (size, size * len(colours)), (0, 0, 0, 0))
    for fi, col in enumerate(colours):
        im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        unlit = col is None
        if unlit:
            col = LED_UNLIT
        else:
            glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
            ImageDraw.Draw(glow).ellipse([c - big * 0.46, c - big * 0.46, c + big * 0.46, c + big * 0.46], fill=rgba(col, 120))
            im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(big * 0.09)))
        d = ImageDraw.Draw(im)
        d.ellipse([c - big * 0.25, c - big * 0.25, c + big * 0.25, c + big * 0.25], fill=(10, 10, 10, 255))
        lens = radial(big, mix(col, (255, 255, 255), 0.18 if unlit else 0.55), mix(col, (0, 0, 0), 0.45 if unlit else 0.25),
                      centre=(0.44, 0.40), power=0.9)
        im.paste(lens, (0, 0), circle_mask(big, big * 0.21, c, c))
        d = ImageDraw.Draw(im)
        d.ellipse([c - big * 0.11, c - big * 0.14, c - big * 0.02, c - big * 0.06], fill=(255, 255, 255, 110 if unlit else 190))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def blank(w, h):
    return Image.new("RGBA", (w, h), (0, 0, 0, 0))


def rubber_pad(w, h, seed, radius=16, ridge=True):
    """A rubber pad seen from above: fine stipple, a raised lip along the top edge, soft shading."""
    big_w, big_h = w * 2, h * 2
    base = np.zeros((big_h, big_w, 3), np.float32) + np.array(RUBBER, np.float32)
    yy = np.linspace(0, 1, big_h, dtype=np.float32)[:, None]
    base += (6 - 12 * yy)[:, :, None]                                     # a little lighter at the top
    n = noise(big_w, big_h, seed, blur=0.7, amp=3.2)
    base += n[:, :, None]
    im = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    m = Image.new("L", (big_w, big_h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, big_w - 1, big_h - 1], radius=radius * 2, fill=255)
    out = Image.new("RGBA", (big_w, big_h), (0, 0, 0, 0))
    out.paste(im, (0, 0), m)
    d = ImageDraw.Draw(out, "RGBA")
    d.rounded_rectangle([1, 1, big_w - 2, big_h - 2], radius=radius * 2, outline=(76, 80, 86, 230), width=3)
    d.rounded_rectangle([5, 5, big_w - 6, big_h - 6], radius=radius * 2 - 4, outline=(18, 19, 22, 200), width=3)
    if ridge:
        d.line([(radius * 2, 8), (big_w - radius * 2, 8)], fill=(96, 100, 108, 150), width=3)
    return downsample(out, w, h)


def emboss_text(im, xy, text, fnt, track=2.0, anchor="mm", depth=1, outline=True):
    """Tone-on-tone moulded letters (outlined, like the logo moulded into the pedal's rubber)."""
    w, h = im.size
    m = Image.new("L", (w, h), 0)
    tracked(ImageDraw.Draw(m), xy, text, fnt, 255, track=track, anchor=anchor)
    emboss_mask(im, m, depth, outline)


def emboss_mask(im, m, depth=1, outline=True):
    if outline:
        edge = ImageChops.subtract(m.filter(ImageFilter.MaxFilter(5)), m.filter(ImageFilter.MinFilter(3)))
    else:
        edge = m
    dark = Image.new("RGBA", im.size, (8, 9, 11, 0))
    dark.putalpha(edge.point(lambda v: int(v * 0.85)))
    lite = Image.new("RGBA", im.size, (92, 96, 104, 0))
    lite.putalpha(ImageChops.offset(edge, -depth, -depth).point(lambda v: int(v * 0.55)))
    im.alpha_composite(lite)
    im.alpha_composite(dark)


def crate_mask(w, h, x, y, s):
    """Our record crate icon as a mask: a slatted crate with two record sleeves sticking out."""
    m = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(m)
    d.rectangle([x + 2 * s, y + 6 * s, x + 30 * s, y + 12 * s], fill=255)               # sleeves
    d.rectangle([x + 6 * s, y + 2 * s, x + 26 * s, y + 8 * s], fill=255)
    d.rectangle([x, y + 11 * s, x + 32 * s, y + 32 * s], fill=255)                     # the crate
    for k in range(3):
        d.rectangle([x + 3 * s, y + (15 + k * 6) * s, x + 29 * s, y + (16.5 + k * 6) * s], fill=0)   # slats
    d.rounded_rectangle([x + 11 * s, y + 13 * s, x + 21 * s, y + 16 * s], radius=s, fill=0)          # hand hole
    return m


# ------------------------------------------------------------------------------------------------------------------
# The pedal
# ------------------------------------------------------------------------------------------------------------------
def body_texture(w, h, seed=49):
    """Metal-flake teal paint, flat as in the photo (body ~ (7, 120, 120)), a fine sparkle, bright bevelled edges."""
    yy = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    xx = np.linspace(0, 1, w, dtype=np.float32)[None, :]
    t = np.clip(0.62 + 0.10 * np.cos((xx - 0.35) * 3.0) - 0.06 * yy, 0, 1)
    lo, hi = np.array(TEAL_LO, np.float32), np.array(TEAL_MID, np.float32)
    base = lo + (hi - lo) * t[:, :, None]
    rng = np.random.default_rng(seed)
    sparkle = rng.random((h, w)).astype(np.float32)
    flake = (sparkle > 0.988).astype(np.float32) * rng.uniform(15, 40, (h, w)).astype(np.float32)
    base += flake[:, :, None] * np.array([0.6, 1.0, 1.0], np.float32)
    base += noise(w, h, seed + 1, blur=0.6, amp=3.0)[:, :, None]
    sheen = np.exp(-(((xx * 0.85 + yy * 0.15) - 0.22) / 0.10) ** 2)          # a broad soft gloss band, light from the left
    base += (sheen * 22.0)[:, :, None] * np.array([0.5, 1.0, 0.95], np.float32)
    edge = np.minimum(xx * w, (1 - xx) * w)
    bev = np.clip(1 - edge / 9.0, 0, 1) ** 1.4
    base = base + (np.array(TEAL_HI, np.float32) - base) * (bev[:, :, None] * 0.70)
    return Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").convert("RGBA")


# ------------------------------------------------------------------------------------------------------------------
# The deck (ours) and the pattern card
# ------------------------------------------------------------------------------------------------------------------
DECK_COLS = (("PATTERN", ("Variation", "Type", "Duty", "Attack")),
             ("MIX + TIME", ("Balance", "Tempo", "Swing", "Level")),
             ("SETUP", ("Speed", "Output", "Sync", "Makeup")))
DECK_NAMES = {"Variation": "VARIATION", "Type": "TYPE", "Duty": "DUTY", "Attack": "ATTACK", "Balance": "BALANCE",
              "Tempo": "TEMPO", "Swing": "SWING", "Level": "LEVEL", "Speed": "SPEED", "Output": "OUTPUT MODE"}


def draw_deck(im):
    # the deck: a black panel in a teal frame, the pedal's own colours
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([DX0 + 3, 12, DX1 + 3, 622], radius=18, fill=(0, 0, 0, 160))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(7)))
    frame = body_texture(DX1 - DX0, 612)
    fm = Image.new("L", frame.size, 0)
    ImageDraw.Draw(fm).rounded_rectangle([0, 0, frame.width - 1, frame.height - 1], radius=18, fill=255)
    im.paste(frame, (DX0, 8), fm)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([DX0, 8, DX1 - 1, 619], radius=18, outline=(2, 40, 42, 255), width=2)
    inner = Image.new("RGBA", (DX1 - DX0 - 16, 596), rgba(DECK))
    arr = np.asarray(inner, np.float32)
    arr[:, :, :3] += noise(inner.width, inner.height, 11, blur=0.8, amp=1.5)[:, :, None]
    inner = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")
    im_ = Image.new("L", inner.size, 0)
    ImageDraw.Draw(im_).rounded_rectangle([0, 0, inner.width - 1, inner.height - 1], radius=12, fill=255)
    im.paste(inner, (DX0 + 8, 16), im_)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([DX0 + 8, 16, DX1 - 9, 611], radius=12, outline=(0, 0, 0, 255), width=1)
    tracked(d, (DX0 + 26, 32), "SLICE DECK", font(FONT_SEMI, 17), rgba(PRINT_W), track=3.0, anchor="lm")
    tracked(d, (CARD_X0 - 16, 32), "OURS: NOT ON THE PEDAL", font(FONT_MED, 14), rgba(DECK_LINE), track=2.0, anchor="rm")
    d.line([(DX0 + 26, 45), (CARD_X0 - 16, 45)], fill=rgba(PRINT_W, 90), width=1)
    for (title, params), cx in zip(DECK_COLS, COL_CX):
        tracked(d, (cx, 60), title, font(FONT_SEMI, 15), rgba(DECK_LINE), track=2.4)
        for r, p in enumerate(params):
            if p in DECK_NAMES:
                tracked(d, (cx, ROW_CY[r] + DKNOB // 2 + NAME_DY), DECK_NAMES[p], font(FONT_SEMI, 17), rgba(PRINT_W), track=1.2)
    # the pattern card
    d.line([(CARD_X0 - 6, 24), (CARD_X0 - 6, 604)], fill=rgba(PRINT_W, 50), width=1)
    tracked(d, ((CARD_X0 + CARD_X1) / 2, 32), "THE PATTERN", font(FONT_SEMI, 17), rgba(PRINT_W), track=3.0)
    x, y, w, h = DISP
    d.rounded_rectangle([x - 4, y - 4, x + w + 4, y + h + 4], radius=8, fill=(6, 7, 8, 255), outline=(60, 64, 70, 255), width=1)
    leg = font(FONT_MED, 15)
    rows = (("SLICE", (60, 196, 182)), ("PITCH", (240, 176, 60)), ("FILTER", (166, 132, 240)), ("GLITCH", (236, 70, 76)))
    for k, (t, col) in enumerate(rows):
        lx = CARD_X0 + 14 + (k % 2) * 160
        ly = 290 + (k // 2) * 26
        d.rounded_rectangle([lx, ly - 7, lx + 14, ly + 7], radius=3, fill=rgba(col))
        d.text((lx + 22, ly - 10), t, font=leg, fill=rgba(PRINT_W, 220))
    d.text((CARD_X0 + 14, 336), "taller = accent    higher = pitched up", font=leg, fill=rgba(PRINT_W, 170))
    d.text((CARD_X0 + 14, 358), "one bar, read left to right", font=leg, fill=rgba(PRINT_W, 170))
    tracked(d, (CARD_X0 + 20, TEMPO_BOX[1] + TEMPO_BOX[3] / 2), "TEMPO", font(FONT_SEMI, 17), rgba(PRINT_W), track=1.5, anchor="lm")
    d.rounded_rectangle([TEMPO_BOX[0] + 96, TEMPO_BOX[1] + 6, TEMPO_BOX[0] + TEMPO_BOX[2] - 6, TEMPO_BOX[1] + TEMPO_BOX[3] - 6],
                        radius=6, fill=(4, 5, 6, 255), outline=(60, 64, 70, 255))
    # the TAP pad: a small rubber pad like the pedal's
    tx, ty, tw, th = TAP_BOX
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([tx, ty + 3, tx + tw, ty + th + 4], radius=12, fill=(0, 0, 0, 200))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(4)))
    im.alpha_composite(rubber_pad(tw, th, seed=9, radius=12), (tx, ty))
    emboss_text(im, (tx + tw / 2, ty + th / 2 - 4), "TAP", mont(40, 900), track=4.0)
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, (tx + tw / 2, ty + th / 2 - 4), "TAP", mont(40, 900), (150, 156, 164, 255), track=4.0)   # moulded, light enough to read
    tracked(d, (tx + tw / 2, ty + th - 18), "TAP IN TIME TO SET THE TEMPO", font(FONT_MED, 15), (150, 156, 164, 255), track=1.0)
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, ((CARD_X0 + CARD_X1) / 2, 598), "SYNC MPC FOLLOWS THE MPC WHILE IT PLAYS", font(FONT_MED, 15),
            rgba(DECK_LINE, 200), track=0.8)


# --- the pattern display: one film strip per type, one frame per variation -----------------------------------------
CODE_COL = {"plain": (60, 196, 182), "pitch": (240, 176, 60), "filter": (166, 132, 240), "glitch": (236, 70, 76)}


def code_family(ch):
    c = ch.lower()
    if c in "udfqw":
        return "pitch"
    if c in "lhbaz":
        return "filter"
    if c in "rsc":
        return "glitch"
    return "plain"


SEMIS = {"u": 12, "d": -12, "f": 7, "q": 5, "w": 19}


def draw_lane(d, x0, y0, w, h, lane):
    n = len(lane)
    sw = w / n
    mid = y0 + h * 0.62
    # beat lines
    for b in range(5):
        xx = x0 + w * b / 4
        d.line([(xx, y0), (xx, y0 + h)], fill=(70, 76, 82, 255) if b in (0, 4) else (44, 48, 52, 255), width=1)
    prev_on = False
    prev_ch = "x"
    for i, ch in enumerate(lane):
        on = ch != "." and not (ch == "-" and not prev_on)
        if ch == "-" and prev_on:
            ch_eff, acc, tie = prev_ch, False, True
        else:
            ch_eff, acc, tie = ch, ch.isupper(), False
        if not on:
            d.rounded_rectangle([x0 + i * sw + 2, mid - 2, x0 + (i + 1) * sw - 2, mid + 2], radius=1, fill=(40, 44, 48, 255))
            prev_on = False
            continue
        fam = code_family(ch_eff)
        col = CODE_COL[fam]
        top = mid - (h * 0.42 if acc else h * 0.30)
        if tie:
            top = mid - h * 0.30
        shift = -SEMIS.get(ch_eff.lower(), 0) / 19.0 * h * 0.28 if fam == "pitch" else 0.0
        xa = x0 + i * sw + (0 if tie else 2)
        xb = x0 + (i + 1) * sw - 2
        d.rounded_rectangle([xa - (3 if tie else 0), top + shift, xb, mid + shift], radius=2, fill=rgba(col))
        c = ch_eff.lower()
        if c in "az":                           # sweep: a diagonal light streak
            d.line([(xa + 1, (mid if c == "a" else top) + shift), (xb - 1, (top if c == "a" else mid) + shift)], fill=(255, 255, 255, 200), width=2)
        if c == "r":                            # reverse: a left-pointing notch
            cy = (top + mid) / 2
            d.polygon([(xa + 2, cy), (xb - 2, cy - 4), (xb - 2, cy + 4)], fill=(20, 10, 12, 255))
        if c == "s":                            # stutter: split into three
            for k in (1, 2):
                xx = xa + (xb - xa) * k / 3
                d.line([(xx, top + shift), (xx, mid + shift)], fill=(20, 10, 12, 255), width=1)
        if c == "c":                            # crush: stairs
            st = [(xa, mid), (xa, mid - 4), (xa + (xb - xa) / 3, mid - 4), (xa + (xb - xa) / 3, mid - 8),
                  (xa + 2 * (xb - xa) / 3, mid - 8), (xa + 2 * (xb - xa) / 3, mid - 12)]
            d.line(st, fill=(20, 10, 12, 255), width=1)
        if acc:
            d.rectangle([xa, top + shift, xb, top + shift + 2], fill=(255, 255, 255, 230))
        prev_on = True
        prev_ch = ch_eff


def trem_curve(shape, cycles, t):
    u = (t * cycles) % 1.0
    if shape == 0:
        return math.cos(math.pi * u) ** 2
    if shape == 1:
        return abs(1 - 2 * u)
    if shape == 2:
        return 1.0 if u < 0.5 else 0.0
    if shape == 3:
        return 1 - u
    return u


TREM = [(0, 4), (0, 8), (1, 8), (0, 12), (2, 8), (2, 16), (3, 8), (4, 8), (0, 16), (1, 24), (0, 2)]


def read_patterns():
    """Reads src/slice_patterns.h, so the display always shows the patterns the engine plays."""
    import re
    src = open(os.path.join(HERE, "..", "src", "slice_patterns.h"), encoding="utf-8").read()
    body = src[src.index("static const PatDef p[kNumTypes][kNumVars]"):src.index("inline const TremDef& tremDef")]
    rows = re.findall(r'\{ "([^"]*)", (nullptr|"([^"]*)") \}', body)
    pats = [(a, c if b != "nullptr" else None) for a, b, c in rows]
    assert len(pats) == 88, len(pats)
    return [pats[t * 11:(t + 1) * 11] for t in range(8)]


def display_strip(t, pats):
    x, y, w, h = DISP
    strip = Image.new("RGBA", (w, h * 11), (0, 0, 0, 0))
    tf = font(FONT_SEMI, 19)
    sf = font(FONT_MED, 15)
    for v in range(11):
        im = Image.new("RGBA", (w * 2, h * 2), (6, 7, 8, 255))
        d = ImageDraw.Draw(im, "RGBA")
        S = 2
        tracked(d, (14 * S, 18 * S), CHOICES["Type"][t].upper(), font(FONT_SEMI, 19 * S), rgba(PRINT_W), track=2.0 * S, anchor="lm")
        tracked(d, (w * S - 14 * S, 18 * S), "VAR %d" % (v + 1), font(FONT_SEMI, 19 * S), rgba(DECK_LINE), track=2.0 * S, anchor="rm")
        if t == 4:
            shape, cyc = TREM[v]
            x0, y0, ww, hh = 14 * S, 50 * S, (w - 28) * S, 120 * S
            for b in range(5):
                xx = x0 + ww * b / 4
                d.line([(xx, y0), (xx, y0 + hh)], fill=(44, 48, 52, 255), width=S)
            ptsl = [(x0 + ww * k / 600, y0 + hh - hh * trem_curve(shape, cyc, k / 600)) for k in range(601)]
            poly = ptsl + [(x0 + ww, y0 + hh), (x0, y0 + hh)]
            d.polygon(poly, fill=rgba(CODE_COL["plain"], 90))
            d.line(ptsl, fill=rgba(CODE_COL["plain"]), width=3 * S)
            names = ["SINE", "TRIANGLE", "SQUARE", "RAMP DOWN", "RAMP UP"]
            tracked(d, (14 * S, 186 * S), "%s  x%d A BAR" % (names[shape], cyc), font(FONT_MED, 15 * S), rgba(PRINT_W, 200), track=1.0 * S, anchor="lm")
        else:
            a, b = pats[t][v]
            lanes = [("A", a)] + ([("B", b)] if b else [])
            lh = 120 if len(lanes) == 1 else 60
            for k, (nm, ln) in enumerate(lanes):
                ly = 46 + k * (lh + 10)
                if len(lanes) > 1:
                    tracked(d, (16 * S, (ly + lh / 2) * S), "L" if (t == 2 and nm == "A") else ("R" if t == 2 else nm), font(FONT_SEMI, 15 * S),
                            rgba(PRINT_W, 200), track=0, anchor="mm")
                lx = 30 if len(lanes) > 1 else 14
                draw_lane(d, lx * S, ly * S, (w - lx - 14) * S, lh * S, ln)
            grid = {4: "QUARTERS", 6: "QUARTER TRIPLETS", 8: "EIGHTHS", 12: "8TH TRIPLETS", 16: "SIXTEENTHS", 24: "16TH TRIPLETS", 32: "32NDS"}
            txt = grid.get(len(a), "")
            if b:
                txt = "%s / %s" % (grid.get(len(a), ""), grid.get(len(b), "")) if len(a) != len(b) else txt
            tracked(d, (14 * S, 186 * S), txt, font(FONT_MED, 15 * S), rgba(PRINT_W, 200), track=1.0 * S, anchor="lm")
        for b in range(4):
            xx = (14 + (w - 28) * (b + 0.5) / 4) * S if t == 4 else None
            _ = xx
        strip.paste(downsample(im, w, h), (0, v * h))
    return strip


# ------------------------------------------------------------------------------------------------------------------
# Buttons on the deck
# ------------------------------------------------------------------------------------------------------------------
PILL_H = 52


def deck_pill(text, on, w, h, caption):
    """A deck switch: a pill the height of a knob, with its caption under it where a knob has its name, so the button
    fills the same cell as a knob (and the Q-Link frame sits evenly round the column)."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    y0, y1 = (DKNOB - PILL_H) / 2 * SS, (DKNOB + PILL_H) / 2 * SS
    r = PILL_H * SS / 2 - SS
    if on:
        glow = Image.new("RGBA", big.size, (0, 0, 0, 0))
        ImageDraw.Draw(glow).rounded_rectangle([SS * 2, y0, w * SS - SS * 2, y1], radius=r, fill=rgba(DECK_LINE, 140))
        big = Image.alpha_composite(big, glow.filter(ImageFilter.GaussianBlur(SS * 3)))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([SS * 2, y0, w * SS - SS * 2, y1], radius=r,
                        fill=rgba(DECK_LINE) if on else (28, 30, 34, 255), outline=rgba(DECK_LINE) if on else (90, 96, 104, 255),
                        width=int(SS * 1.6))
    tracked(d, (w * SS / 2, (y0 + y1) / 2), text, font(FONT_SEMI, int(PILL_H * SS * 0.40)), (8, 20, 22, 255) if on else rgba(PRINT_W),
            track=SS * 1.4)
    tracked(d, (w * SS / 2, (DKNOB + NAME_DY + 4) * SS), caption, font(FONT_MED, 15 * SS), rgba(DECK_LINE if on else PRINT_W, 230),
            track=SS * 1.0)
    return downsample(big, w, h)


# ------------------------------------------------------------------------------------------------------------------
# TUI helpers
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", text=None, handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    if text is not None:
        pairs.append(("text", text))
    return Obj(pairs)


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay, qlink=True, double_click=True):
    a = []
    if qlink:
        a.append(action("Mouse Down", "Q-Link", "Data", ""))
    if double_click:
        a.append(action("Double Click", "Show Overlay", "Data", overlay))
    a.append(action("Enter Pressed", "Show Overlay", "Data", overlay))
    return a


def knob_cell_def(strip, size, frames):
    """Deck knob + value readout (the name is printed in the background between them)."""
    w, h = CELL_W, size + PILL_DY + VAL_H
    kx = (w - size) // 2
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(strip, frames), "%d 0 %d %d" % (kx, size, size), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(VAL_COL), 19.0), "%d %d %d %d" % ((w - 118) // 2, size + PILL_DY - 1, 118, VAL_H),
                      "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000")


def face_knob_def(strip, size, frames):
    children = [focus_child(size, size),
                entry("knob", "Knob", knob_filmstrip_data(strip, frames), "0 0 %d %d" % (size, size), "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000")


def readout_def(w, h):
    children = [entry("value", "Label", label("Value", argb(VAL_COL), 24.0), "0 0 %d %d" % (w, h), "No", "Show", "Always")]
    return component_definition([action("Mouse Down", "Q-Link", "Data", "")], children, "00000000")


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
CHASSIS = os.path.join(HERE, "chassis")
with open(os.path.join(CHASSIS, "anchors.json"), encoding="utf-8") as _f:
    ANCH = json.load(_f)
FACE_CELL = {"Tempo": 80, "Duty": 80, "Balance": 48, "Attack": 48, "Variation": 64, "Type": 64}   # the cap's cell is smaller
# so a touch on the ring outside the cap still reaches the ring; the cap's cell is listed after the ring's
POINTER = {"Tempo": ((0.76, 0.96), 0.15), "Duty": ((0.76, 0.96), 0.15), "Balance": ((0.22, 0.84), 0.17),
           "Attack": ((0.22, 0.84), 0.17), "Variation": ((0.28, 0.86), 0.15), "Type": ((0.28, 0.86), 0.15)}


def face_origin(name):
    c = ANCH["knobs"][name]["c"]
    s_ = FACE_CELL[name]
    return int(round(c[0] - s_ / 2.0)), int(round(c[1] - s_ / 2.0))


def hull(pts):
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def cap_mask(ring, cap, ox, oy, size, ss=4):
    """The cap's outline on the screen (its top and its foot on the ring), as an L mask the size of the ring's cell: the
    ring's pointer is hidden where the cap stands in front of it."""
    a, b = ANCH["knobs"][cap], ANCH["knobs"][ring]
    c1 = np.array(a["c"])
    x1, y1 = np.array(a["ex"]) - c1, np.array(a["ey"]) - c1
    c2 = np.array(b["c"])
    k = np.linalg.norm(np.array(a["ex"]) - c1) / np.linalg.norm(np.array(b["ex"]) - c2)
    x2, y2 = (np.array(b["ex"]) - c2) * k, (np.array(b["ey"]) - c2) * k
    pts = []
    for i in range(64):
        t = i * math.tau / 64
        for c, ex, ey in ((c1, x1, y1), (c2, x2, y2)):
            v = c + ex * math.sin(t) * 1.04 + ey * math.cos(t) * 1.04
            pts.append(((v[0] - ox) * ss, (v[1] - oy) * ss))
    m = Image.new("L", (size * ss, size * ss), 255)
    ImageDraw.Draw(m).polygon(hull(pts), fill=0)
    return m.resize((size, size), Image.LANCZOS)


def pointer_strip(name, frames, angles=None, ring_of=None):
    """The knob's pointer: an engraved off-white line cut into its top (house asset, GreasyCratez-Handbook
    shared/knob_indent_line.py), drawn in the knob top's own plane from the anchors so it turns in the plate's own
    perspective. `angles` (clock degrees) for stepped dials, else 300 degrees from 7 o'clock; `ring_of` is the cap
    that hides part of a ring's pointer."""
    a_ = ANCH["knobs"][name]
    c = np.array(a_["c"])
    ex, ey = np.array(a_["ex"]) - c, np.array(a_["ey"]) - c
    size = FACE_CELL[name]
    ox, oy = face_origin(name)
    centre = (c[0] - ox, c[1] - oy)
    rho, width = POINTER[name]
    mask = cap_mask(name, ring_of, ox, oy, size) if ring_of else None
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        deg = angles[fi] if angles else -150 + 300.0 * fi / (frames - 1)
        im = indent_line_frame(size, math.radians(deg), centre, ex, ey, rho=rho, width=width, depth=1.4)
        if mask is not None:
            im.putalpha(ImageChops.multiply(im.getchannel("A"), mask))
        strip.paste(im, (0, fi * size))
    return strip


def lamp_box():
    c, r = ANCH["led"]["c"], ANCH["led"]["r"]
    s_ = 26
    return int(round(c[0] - s_ / 2)), int(round(c[1] - s_ / 2)), s_


def pad_box():
    x0, y0, x1, y1 = ANCH["pad"]
    return int(round(x0)), int(round(y0)), int(round(x1 - x0)), int(round(y1 - y0))


def frames_of(p):
    return len(CHOICES[p]) if p in CHOICES else 127


FACE_STRIP = {"Tempo": "face_tempo.png", "Duty": "face_duty.png", "Balance": "face_balance.png", "Attack": "face_attack.png",
              "Variation": "face_variation.png", "Type": "face_type.png"}


def face_widgets():
    wg = []
    # the rings first, then the caps standing in them (a later widget sits on top), then the dials, the lamp, the pad
    for p in ("Tempo", "Duty", "Balance", "Attack", "Variation", "Type"):
        x, y = face_origin(p)
        wg.append(dict(kind="face", param=p, x=x, y=y, size=FACE_CELL[p], strip=FACE_STRIP[p], frames=frames_of(p)))
    lx, ly, ls = lamp_box()
    wg.append(dict(kind="led", param="Engage", x=lx, y=ly, size=ls, strip="led_check.png", frames=2))
    x, y, w, h = pad_box()
    wg.append(dict(kind="button", param="Engage", x=x, y=y, w=w, h=h, on="pad_on.png", off="pad_off.png"))
    return wg


def deck_widgets():
    wg = []
    for c, ((title, params), cx) in enumerate(zip(DECK_COLS, COL_CX)):
        for r, p in enumerate(params):
            cy = ROW_CY[r]
            if p in ("Sync", "Makeup"):
                pw, ph = CELL_W, DKNOB + PILL_DY + VAL_H
                wg.append(dict(kind="pill", param=p, x=cx - pw // 2, y=cy - DKNOB // 2, w=pw, h=ph, img="pill_" + p.lower(),
                               text="SYNC MPC" if p == "Sync" else "MAKEUP",
                               caption="FOLLOWS THE MPC" if p == "Sync" else "LEVEL MATCH", col=c))
            else:
                wg.append(dict(kind="knob", param=p, cx=cx, cy=cy, size=DKNOB, frames=frames_of(p),
                               strip="deck_knob_%d.png" % frames_of(p), col=c))
    tx, ty, tw, th = TAP_BOX
    wg.append(dict(kind="button", param="Tap", x=tx, y=ty, w=tw, h=th, on="tap_img.png", off="tap_img.png"))
    x, y, w, h = TEMPO_BOX
    wg.append(dict(kind="readout", param="Tempo", x=x + 96, y=y + 6, w=w - 102, h=h - 12))
    for t in range(8):
        wg.append(dict(kind="display", param="Variation", type=t, x=DISP[0], y=DISP[1], w=DISP[2], h=DISP[3],
                       strip="disp_%d.png" % t))
    return wg


def pedal_widgets():
    return face_widgets() + deck_widgets()


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
def widget_box(wd):
    k = wd["kind"]
    if k == "knob":
        return wd["cx"] - CELL_W // 2, wd["cy"] - wd["size"] // 2, CELL_W, wd["size"] + PILL_DY + VAL_H
    if k in ("face", "led"):
        return wd["x"], wd["y"], wd["size"], wd["size"]
    return wd["x"], wd["y"], wd["w"], wd["h"]


def column_qrect(col, gap=8):
    """A column's Q-Link frame: fitted round its own cells sideways, the same top and bottom for every column."""
    boxes = [widget_box(wd) for wd in deck_widgets() if wd.get("col") == col]
    every = [widget_box(wd) for wd in deck_widgets() if wd.get("col") is not None]
    l = min(b[0] for b in boxes) - gap
    t = min(b[1] for b in every) - gap
    r = max(b[0] + b[2] for b in boxes) + gap
    btm = max(b[1] + b[3] for b in every) + gap
    return "%d %d %d %d" % (l, t, r - l, btm - t)


def pedal_qrects():
    return [column_qrect(c) for c in range(3)]


def build_tui(widgets, defs_extra):
    defs = list(defs_extra.items())
    bgc = "ff101214"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), bgc)))
    ch = []
    for wd in widgets:
        p = wd["param"]
        remap = [("Data", H(p))]
        k = wd["kind"]
        if k == "knob":
            name = "deck_knob_%d" % wd["frames"]
            x, y, w, h = widget_box(wd)
            ch.append(entry(p, name, obj(("version", 1), ("handleName", "Data")), "%d %d %d %d" % (x, y, w, h), "Yes", "Hide", "Always",
                            remap=remap))
        elif k == "face":
            name = "face_" + wd["strip"].split(".")[0]
            ch.append(entry(p + " face", name, obj(("version", 1), ("handleName", "Data")),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["size"], wd["size"]), "Yes", "Hide", "Always", remap=remap))
        elif k == "pill":
            ch.append(entry(p, "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", 1, 1),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        elif k == "button":
            ch.append(entry(p + " button", "Button", button_data(wd["on"], wd["off"], 1, 1),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        elif k == "led":
            s = wd["size"]
            strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                        ("numFrames", wd["frames"]), ("handleName", "Data"))
            ch.append(entry(p + " led", "Image", strip, "%d %d %d %d" % (wd["x"], wd["y"], s, s), "No", "Hide", "Always", remap=remap))
        elif k == "readout":
            ch.append(entry(p + " readout", "tempo readout", obj(("version", 1), ("handleName", "Data")),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        elif k == "display":
            strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                        ("numFrames", 11), ("handleName", "Data"))
            ch.append(entry("pattern %d" % wd["type"], "Image", strip, "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]),
                            "No", "Hide", "Always", remap=remap,
                            invalidating=["IndexedEnabling/%d/%d/%s" % (wd["type"], 8, H("Type"))]))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs = [obj(("version", 1), ("tabName", "PEDAL"), ("fnKeyIndex", 0), ("fnKeySubIndex", 0),
                ("componentDefinition", component_definition([], ch, "ff101214", bg_image="bg_pedal.png")),
                ("qlinkBoundsData", pedal_qrects())),
            obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 1), ("fnKeySubIndex", 0),
                ("componentDefinition", component_definition([], bchildren, "ff101214", bg_image="bg_bent.png")),
                ("qlinkBoundsData", brects))]
    replacements = []
    for n, c in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(c))))
    for n in BOOLS:
        replacements.append(obj(("key", H(n)), ("value", ["Off", "On"])))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def build_qlinks():
    def qmap(groups):
        m = {}
        for c, params in enumerate(groups):
            for r, p in enumerate(params):
                if p:
                    m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    face = [list(DECK_COLS[0][1]), list(DECK_COLS[1][1]), list(DECK_COLS[2][1]), [None] * 4]
    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(face))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"),
                   ("Q-Links", qmap(bent_spec.qlink_columns(bent_spec.SPEC))))]
    prog = qmap([list(DECK_COLS[0][1]), list(DECK_COLS[1][1]), list(DECK_COLS[2][1]), ["Engage", None, None, None]])
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", prog))


# ------------------------------------------------------------------------------------------------------------------
# Previews
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Level": 64, "Balance": 127, "Tempo": 120, "Attack": 48, "Duty": 64, "Variation": 1, "Type": 0, "Engage": 1,
        "Sync": 1, "Speed": 1, "Swing": 0, "Output": 0, "Makeup": 1, "Tap": 0}
DEMO_TEXT = {"Level": "+0.0 dB", "Balance": "Effect", "Tempo": "120 BPM", "Attack": "38 %", "Duty": "54 %", "Variation": "2",
             "Type": "Single 1", "Swing": "50.0 %", "Speed": "Normal", "Output": "Fixed"}


def norm_of(p):
    v = DEMO.get(p, 0)
    if p in CHOICES:
        return v / max(1, len(CHOICES[p]) - 1)
    if p in BOOLS:
        return float(v)
    if p in RANGES:
        lo, hi = RANGES[p]
        return (v - lo) / (hi - lo)
    return v / 127.0


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def render_preview(bg, widgets, assets, qrects=None):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 17)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        if k == "knob":
            s = wd["size"]
            fi = int(round(norm_of(p) * (wd["frames"] - 1)))
            im.alpha_composite(frame(assets[wd["strip"]], fi, wd["frames"]), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            tracked(d, (wd["cx"], wd["cy"] - s // 2 + s + PILL_DY + VAL_H / 2), DEMO_TEXT.get(p, ""), vf, rgba(VAL_COL), track=0.5)
        elif k == "face":
            fi = int(round(norm_of(p) * (wd["frames"] - 1)))
            im.alpha_composite(frame(assets[wd["strip"]], fi, wd["frames"]), (wd["x"], wd["y"]))
        elif k == "pill":
            on = norm_of(p) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k == "button":
            im.alpha_composite(assets[wd["on"] if norm_of(p) >= 0.5 else wd["off"]], (wd["x"], wd["y"]))
        elif k == "led":
            im.alpha_composite(frame(assets[wd["strip"]], int(DEMO.get(p, 0)), wd["frames"]), (wd["x"], wd["y"]))
        elif k == "readout":
            tracked(d, (wd["x"] + wd["w"] / 2, wd["y"] + wd["h"] / 2), DEMO_TEXT.get(p, ""), font(FONT_SEMI, 22), rgba(VAL_COL), track=0.5)
        elif k == "display":
            if wd["type"] == DEMO["Type"]:
                im.alpha_composite(frame(assets[wd["strip"]], DEMO["Variation"], 11), (wd["x"], wd["y"]))
    for q in (qrects or []):
        x, y, w, h = map(int, q.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


# ------------------------------------------------------------------------------------------------------------------
def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        if p["name"] in CHOICES and p.get("choices") and p["choices"] != CHOICES[p["name"]]:
            sys.exit("make_skin: choices of %s differ: %s" % (p["name"], p["choices"]))


def vignette(im, strength=0.34):
    """A soft darkening toward the corners, so the table falls away from the middle of the screen."""
    w, h = im.size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.hypot((xx - w * 0.42) / (w * 0.62), (yy - h * 0.46) / (h * 0.70))
    t = np.clip((r - 0.55) / 0.75, 0, 1)
    t = t * t * (3 - 2 * t)
    arr = np.asarray(im.convert("RGB"), np.float32) * (1.0 - strength * t)[:, :, None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")


def draw_pedal_tab():
    plate = Image.open(os.path.join(CHASSIS, "pedal.png")).convert("RGBA")
    if plate.size != (W, HT):
        sys.exit("make_skin: tools/chassis/pedal.png must be %dx%d" % (W, HT))
    im = vignette(plate)
    draw_deck(im)
    return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    # the face's knobs: 300 degrees from 7 o'clock for the concentric pairs; the dials step counter-clockwise from 2 o'clock
    save("face_tempo.png", pointer_strip("Tempo", 127, ring_of="Balance"))
    save("face_duty.png", pointer_strip("Duty", 127, ring_of="Attack"))
    save("face_balance.png", pointer_strip("Balance", 127))
    save("face_attack.png", pointer_strip("Attack", 127))
    save("face_variation.png", pointer_strip("Variation", 11, angles=[60 - 30 * i for i in range(11)]))
    save("face_type.png", pointer_strip("Type", 8, angles=[60 - 30 * i for i in range(8)]))
    save("led_check.png", led_strip(26, [None, LED_RED]))
    pad_w, pad_h = pad_box()[2:]
    save("pad_on.png", blank(pad_w, pad_h))
    save("pad_off.png", blank(pad_w, pad_h))
    # the deck: the same knob, bigger, with its own sweep (choices step through their positions)
    r = DKNOB // 2 - 6
    for fr in sorted({wd["frames"] for wd in deck_widgets() if wd["kind"] == "knob"}):
        if fr == 127:
            save("deck_knob_127.png", cap_strip(r, 127, -150, 300, bar=(0.36, 0.82), bar_w=0.15, ridges=44))
        else:
            sweep = 300 if fr > 3 else 120
            save("deck_knob_%d.png" % fr, cap_strip(r, fr, -sweep / 2, sweep, bar=(0.36, 0.82), bar_w=0.15, ridges=44))
    for wd in deck_widgets():
        if wd["kind"] == "pill":
            save(wd["img"] + "_on.png", deck_pill(wd["text"], True, wd["w"], wd["h"], wd["caption"]))
            save(wd["img"] + "_off.png", deck_pill(wd["text"], False, wd["w"], wd["h"], wd["caption"]))
    save("tap_img.png", blank(TAP_BOX[2], TAP_BOX[3]))
    pats = read_patterns()
    for t in range(8):
        save("disp_%d.png" % t, display_strip(t, pats))

    bg_pedal = draw_pedal_tab()
    # value slots printed into the background (an Image widget under the value label was not drawn on the MPC)
    dd = ImageDraw.Draw(bg_pedal, "RGBA")
    for wd in deck_widgets():
        if wd["kind"] == "knob":
            x0 = wd["cx"] - 59
            y0 = wd["cy"] - wd["size"] // 2 + wd["size"] + PILL_DY
            dd.rounded_rectangle([x0, y0, x0 + 118, y0 + VAL_H], radius=5, fill=(4, 5, 6, 255), outline=(60, 64, 70, 255))
    bg_pedal.convert("RGB").save(os.path.join(a.out, "bg_pedal.png"), optimize=True)

    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    defs = {}
    for fr in sorted({wd["frames"] for wd in deck_widgets() if wd["kind"] == "knob"}):
        defs["deck_knob_%d" % fr] = knob_cell_def("deck_knob_%d.png" % fr, DKNOB, fr)
    for wd in face_widgets():
        if wd["kind"] == "face":
            nm = "face_" + wd["strip"].split(".")[0]
            if nm not in defs:
                defs[nm] = face_knob_def(wd["strip"], wd["size"], wd["frames"])
    defs["tempo readout"] = readout_def(TEMPO_BOX[2] - 102, TEMPO_BOX[3] - 12)
    tui = build_tui(pedal_widgets(), defs)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        render_preview(bg_pedal, pedal_widgets(), assets, pedal_qrects()).convert("RGB").save(os.path.join(a.preview, "Slicez - PEDAL.png"))
        render_preview(bg_pedal, pedal_widgets(), assets, None).convert("RGB").save(os.path.join(a.preview, "Slicez - PEDAL (clean).png"))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Slicez - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
