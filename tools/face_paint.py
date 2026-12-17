"""The Slicez face print (0.2.0): the flat artwork that is laid on the 3D box by tools/render_pedal.py.

    python tools/face_paint.py            writes tools/chassis/face.png (the colour) and face_mask.png (1 = bare paint)

After the real slicer pedal's top (briefs/Slicez-ref, never shipped): a teal compact enclosure, a black control panel
with BALANCE / ATTACK over TEMPO / DUTY, the VARIATION dial (1-11) and the type dial (SINGLE 1-2, DUAL 3-4, TREMOLO 5,
HARMONIC 6, SFX 7-8) both numbered counter-clockwise as on the real panel, the CHECK lamp, the jack legends, the
Slicez wordmark with a knife cut through it, and the rubber pad with the Greasy.wtf mark moulded in. No maker name,
logo or product name. Everything is drawn from code with fixed seeds; nothing is traced or copied.
MIT, (c) 2026 GreasyCratez.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import face_geom as G  # noqa: E402
import gc_mark  # noqa: E402

K = 4                                                # texture pixels per face unit
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MONT = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")

TEAL = (8, 120, 121)                                 # the 3D box uses the same ground colour
PANEL = (15, 16, 18)
PRINT_W = (240, 242, 240)
PRINT_K = (6, 18, 22)
TEAL_MID = (10, 148, 147)
RUBBER = (30, 32, 36)
OUT = os.path.join(HERE, "chassis")


class Ink:
    """Drawing in face units on a K-times texture."""

    def __init__(self, w, h, ground):
        self.im = Image.new("RGBA", (int(w * K), int(h * K)), ground + (255,))
        self.d = ImageDraw.Draw(self.im, "RGBA")

    def _p(self, pts):
        return [(x * K, y * K) for x, y in pts]

    def line(self, pts, fill, w=1.0):
        self.d.line(self._p(pts), fill=fill, width=max(1, int(round(w * K))))

    def arc(self, box, a0, a1, fill, w=1.0):
        self.d.arc([v * K for v in box], a0, a1, fill=fill, width=max(1, int(round(w * K))))

    def ellipse(self, box, fill=None, outline=None, w=1.0):
        self.d.ellipse([v * K for v in box], fill=fill, outline=outline, width=max(1, int(round(w * K))))

    def rrect(self, box, r, fill=None, outline=None, w=1.0):
        self.d.rounded_rectangle([v * K for v in box], radius=r * K, fill=fill, outline=outline, width=max(1, int(round(w * K))))

    def rect(self, box, fill):
        self.d.rectangle([v * K for v in box], fill=fill)

    def poly(self, pts, fill):
        self.d.polygon(self._p(pts), fill=fill)

    def font(self, path, size):
        return ImageFont.truetype(path, int(round(size * K)))

    def text(self, xy, s, size, fill, track=0.5, anchor="mm", path=FONT_SEMI, font=None):
        """Tracked text; anchor 'mm' centred on xy, 'lm' left, 'rm' right. Returns the width in face units."""
        fnt = font or self.font(path, size)
        widths = [self.d.textlength(ch, font=fnt) for ch in s]
        total = sum(widths) + track * K * (len(s) - 1)
        x = xy[0] * K
        x = x - total / 2 if anchor[0] == "m" else (x - total if anchor[0] == "r" else x)
        asc, desc = fnt.getmetrics()
        y = xy[1] * K - (asc + desc) / 2 + desc * 0.35
        for ch, w_ in zip(s, widths):
            self.d.text((x, y), ch, font=fnt, fill=fill)
            x += w_ + track * K
        return total / K

    def mask_text(self, xy, s, size, track=1.0, path=FONT_SEMI):
        """A text mask the size of the texture (for the cut wordmark)."""
        m = Image.new("L", self.im.size, 0)
        d = ImageDraw.Draw(m)
        save = self.d
        self.d = d
        self.text(xy, s, size, 255, track, "mm", path)
        self.d = save
        return m


def mont(size, weight=800):
    f = ImageFont.truetype(FONT_MONT, int(round(size * K)))
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


def fx(f):
    return f * G.FW


def fy(f):
    return f * G.FH


def dial_pos(c, i, r, squash=1.0):
    """Position i of a dial numbered counter-clockwise from 2 o'clock; squash < 1 pulls the ring in sideways."""
    a = math.radians(60 - 30 * i - 90)
    return c[0] + math.cos(a) * r * squash, c[1] + math.sin(a) * r


def noise(w, h, seed, blur=0.0, amp=1.0):
    rng = np.random.default_rng(seed)
    n = rng.normal(0, 1, (h, w)).astype(np.float32)
    if blur > 0:
        im = Image.fromarray(np.clip(n * 40 + 128, 0, 255).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(blur))
        n = (np.asarray(im, np.float32) - 128) / 40
    return n * amp


def pedal_icon(k, cx, cy, stem):
    """The 'pedal' symbol on the panel: a small ring with a dot, its stem running to the rule (stem = +1 down, -1 up)."""
    k.ellipse([cx - 6.5, cy - 6.5, cx + 6.5, cy + 6.5], outline=PRINT_W + (255,), w=2)
    k.ellipse([cx - 2.2, cy - 2.2, cx + 2.2, cy + 2.2], fill=PRINT_W + (255,))
    k.line([(cx, cy + stem * 6.5), (cx, cy + stem * 12)], PRINT_W + (255,), 2)


def emboss(im, m, depth=1.2):
    """Tone-on-tone moulded outline: a lit edge toward the top left, a dark one under it (worked on the mark's box)."""
    k = max(1, int(depth * K))
    x0, y0, x1, y1 = m.getbbox()
    pad = 3 * k + 2
    box = (x0 - pad, y0 - pad, x1 + pad, y1 + pad)
    mc = m.crop(box)
    edge = ImageChops.subtract(mc.filter(ImageFilter.MaxFilter(2 * k + 1)), mc.filter(ImageFilter.MinFilter(2 * k - 1 if k > 1 else 3)))
    dark = Image.new("RGBA", mc.size, (6, 7, 9, 0))
    dark.putalpha(edge.point(lambda v: int(v * 0.85)))
    lite = Image.new("RGBA", mc.size, (112, 116, 124, 0))
    lite.putalpha(ImageChops.offset(edge, -k, -k).point(lambda v: int(v * 0.60)))
    im.alpha_composite(lite, (box[0], box[1]))
    im.alpha_composite(dark, (box[0], box[1]))


def paint():
    k = Ink(G.FW, G.FH, TEAL)
    W_, K_ = PRINT_W + (255,), PRINT_K + (255,)
    # ground: a hair of grain so the paint is never one flat number
    arr = np.asarray(k.im, np.float32).copy()
    arr[:, :, :3] += noise(arr.shape[1], arr.shape[0], 49, blur=1.2, amp=1.4)[:, :, None]
    k.im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")
    k.d = ImageDraw.Draw(k.im, "RGBA")

    # --- the black control panel -------------------------------------------------------------------------------
    x0, y0, x1, y1 = G.PANEL
    k.rrect([x0, y0, x1, y1], 9, fill=PANEL + (255,))
    pa = np.asarray(k.im, np.float32).copy()
    sl = (slice(int(y0 * K), int(y1 * K)), slice(int(x0 * K), int(x1 * K)))
    pa[sl][:, :, :3] += noise(sl[1].stop - sl[1].start, sl[0].stop - sl[0].start, 3, blur=1.0, amp=1.4)[:, :, None]
    k.im = Image.fromarray(np.clip(pa, 0, 255).astype(np.uint8), "RGBA")
    k.d = ImageDraw.Draw(k.im, "RGBA")
    k.rrect([x0, y0, x1, y1], 9, outline=(0, 0, 0, 255), w=1)

    lab = 16
    num = 15
    leg = 15
    BAL, ATT, VAR, TYP, LED = G.BAL, G.ATT, G.VAR, G.TYP, G.LED
    k.text((LED[0], fy(0.031)), "CHECK", lab, W_, 0.8)
    rx0, rx1 = fx(0.075), fx(0.500)
    pedal_icon(k, ATT[0], fy(0.058), +1)
    k.line([(rx0, fy(0.058) + 12), (rx1, fy(0.058) + 12)], W_, 2)
    yb = fy(0.268)
    k.line([(rx0, yb), (rx1, yb)], W_, 2)
    pedal_icon(k, ATT[0], yb + 13, -1)
    k.text((BAL[0], fy(0.104)), "BALANCE", lab, W_, 0.5)
    k.text((ATT[0], fy(0.104)), "ATTACK", lab, W_, 0.5)
    k.text((BAL[0], fy(0.250)), "TEMPO", lab, W_, 0.5)
    k.text((ATT[0], fy(0.250)), "DUTY", lab, W_, 0.5)
    for c in (BAL, ATT):                                 # the two dots flanking each ring's foot
        for s_ in (-1, 1):
            px_, py_ = c[0] + s_ * 25, c[1] + 36
            k.ellipse([px_ - 3, py_ - 3, px_ + 3, py_ + 3], fill=(200, 202, 204, 255))
    k.text((fx(0.075), yb + 10), "SET LEVEL:", num, W_, 0.3, "lm")
    k.text((fx(0.075), yb + 23), "HOLD PEDAL", num, W_, 0.3, "lm")

    # VARIATION: a tick and a number at each of the 11 steps, counter-clockwise from 2 o'clock (gap at 3 o'clock)
    NUMR = G.DIAL_R + 17
    SQ = 0.90
    k.text((VAR[0] - 5, fy(0.094)), "VARIATION", lab, W_, 0.3)
    for i in range(11):
        k.line([dial_pos(VAR, i, G.DIAL_R + 4), dial_pos(VAR, i, G.DIAL_R + 7)], W_, 2)
        k.text(dial_pos(VAR, i, NUMR, SQ), str(i + 1), num, W_, -0.5)
    # the type dial: ticks, numbers, grey arcs pairing 1-2, 3-4 and 7-8, and the legends on their leader lines
    tx, ty = TYP
    for lo_, hi_ in ((0, 1), (2, 3), (6, 7)):
        a0, a1 = 60 - 30 * hi_ - 90, 60 - 30 * lo_ - 90
        r = G.DIAL_R + 6
        k.arc([tx - r, ty - r, tx + r, ty + r], a0, a1, (176, 178, 182, 255), 4)
    for i in range(8):
        k.line([dial_pos(TYP, i, G.DIAL_R + 4), dial_pos(TYP, i, G.DIAL_R + 7)], W_, 2)
        k.text(dial_pos(TYP, i, NUMR, SQ), str(i + 1), num, W_, -0.5)
    n = [dial_pos(TYP, i, NUMR, SQ) for i in range(8)]
    ys, yd, yt = fy(0.022), fy(0.046), fy(0.066)
    k.text((fx(0.880), ys), "SINGLE", leg, W_, 0.2)
    k.line([(n[1][0] + 2, n[1][1] - 8), (n[1][0] + 2, ys + 8)], W_, 1)
    k.text((n[2][0] - 9, yd), "DUAL", leg, W_, 0.2)
    k.line([(n[2][0] + 1, n[2][1] - 8), (n[2][0] + 1, yd + 8)], W_, 1)
    k.text((n[4][0] + 2, yt), "TREMOLO", leg, W_, 0.2)
    k.line([(n[4][0] - 2, yt + 8), (n[4][0] + 1, n[4][1] - 8)], W_, 1)
    yh, ysfx = fy(0.298), fy(0.278)
    k.line([(n[5][0] - 6, n[5][1] + 8), (n[5][0] - 6, yh - 2)], W_, 1)
    k.text((n[5][0] + 36, yh + 4), "HARMONIC", leg, W_, 0.2)
    k.line([(n[7][0] + 5, n[7][1] + 8), (n[7][0] + 5, ysfx - 8)], W_, 1)
    k.text((n[7][0] + 20, ysfx), "SFX", leg, W_, 0.2)

    # --- lower body print (black on the paint) -----------------------------------------------------------------
    big = 21
    mono = 15

    def arrow_left(x, y, s=1.0):
        k.line([(x + 2, y), (x + 17 * s, y)], K_, 4)
        k.poly([(x - 2, y), (x + 8 * s, y - 8 * s), (x + 8 * s, y + 8 * s)], K_)

    def boxed(x, y, ch):
        k.rrect([x - 10, y - 11, x + 10, y + 11], 3, fill=K_)
        k.text((x, y), ch, 18, TEAL_MID + (255,), 0)

    for (yf, ch) in ((0.408, "B"), (0.455, "A")):
        y = fy(yf)
        arrow_left(fx(0.055), y)
        w_out = k.text((fx(0.125), y), "OUTPUT", big, K_, 0.3, "lm")
        boxed(fx(0.125) + w_out + 14, y, ch)
        ar = fx(0.875)
        boxed(ar - 15, y, ch)
        k.text((ar - 29, y), "INPUT", big, K_, 0.3, "rm")
        arrow_left(ar, y)
    k.text((fx(0.290), fy(0.487)), "(MONO)", mono, K_, 0.3)
    k.text((fx(0.700), fy(0.487)), "(MONO)", mono, K_, 0.3)
    k.text((fx(0.860), fy(0.516)), "CTL/EXP", 17, K_, 0.3, "rm")
    arrow_left(fx(0.875), fy(0.516), 0.85)

    # the wordmark (our spin: one knife cut runs through it, the halves a hair apart)
    wm = mont(61, 800)
    m = Image.new("L", k.im.size, 0)
    save = k.d
    k.d = ImageDraw.Draw(m)
    k.text((fx(0.462), fy(0.549)), "Slicez", 0, 255, 1.0, "mm", font=wm)
    k.d = save
    box = m.getbbox()
    cut = int(box[1] + (box[3] - box[1]) * 0.58)
    two = int(2 * K / 2)
    lay2 = Image.new("L", m.size, 0)
    lay2.paste(m.crop((0, 0, m.width, cut)), (0, 0))
    lay2.paste(m.crop((0, cut + two, m.width, m.height)), (two, cut + two))
    ink = Image.new("RGBA", m.size, K_)
    ink.putalpha(lay2)
    k.im.alpha_composite(ink)
    k.d = ImageDraw.Draw(k.im, "RGBA")
    k.text((fx(0.925), fy(0.608)), "SZ-1", 0, K_, 0.5, "rm", font=mont(25, 520))
    k.text((fx(0.080), fy(0.611)), "SET TEMPO: HOLD", 15, K_, 0.5, "lm")

    # --- the rubber pad (raised in 3D); the Greasy.wtf mark moulded in --------------------------------------------
    px0, py0, px1, py1 = G.PAD
    pw, ph = px1 - px0, py1 - py0
    n_ = np.zeros((int(ph * K), int(pw * K), 3), np.float32) + np.array(RUBBER, np.float32)
    yy = np.linspace(0, 1, n_.shape[0], dtype=np.float32)[:, None, None]
    n_ += 5 - 9 * yy
    n_ += noise(n_.shape[1], n_.shape[0], 5, blur=0.8, amp=3.4)[:, :, None]
    pad = Image.fromarray(np.clip(n_, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    pm = Image.new("L", pad.size, 0)
    ImageDraw.Draw(pm).rounded_rectangle([0, 0, pad.width - 1, pad.height - 1], radius=16 * K, fill=255)
    k.im.paste(pad, (int(px0 * K), int(py0 * K)), pm)
    mk = gc_mark.mask(int(0.62 * G.FW * K))
    lm = Image.new("L", k.im.size, 0)
    lm.paste(mk, (int((px0 + px1) / 2 * K - mk.width / 2), int((py0 + 0.30 * ph) * K - mk.height / 2)))
    emboss(k.im, lm, 1.2)
    # the dull, light-grey moulded legend under it
    k.d = ImageDraw.Draw(k.im, "RGBA")

    # the paint-or-not mask: 255 where the box shows its own metallic paint
    arr = np.asarray(k.im.convert("RGB"), np.float32)
    dist = np.abs(arr - np.array(TEAL, np.float32)).sum(axis=2)
    mask = Image.fromarray(np.where(dist < 34, 255, 0).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(0.7 * K))
    return k.im.convert("RGB"), mask


def main():
    os.makedirs(OUT, exist_ok=True)
    face, mask = paint()
    face.save(os.path.join(OUT, "face.png"), optimize=True)
    mask.save(os.path.join(OUT, "face_mask.png"), optimize=True)
    print("face.png %dx%d" % face.size)


if __name__ == "__main__":
    main()
