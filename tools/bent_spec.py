"""bent_spec.py - Slicez's BENT page: the slicer's board after a circuit bender got to it (drawn by tools/bent_board.py,
the family's shared board; this file only says what is on Slicez's board).

The board: a small DSP (U1) clocked by a crystal (Y1), the pattern ROM (U2) that holds the 88 one-bar patterns, the
step counter (U3) that walks through them, the VCA that does the chopping (U4) and the DAC (U5). The bends:
  SKIP    a lifted address pin on the pattern ROM, on a pot    -> steps drop out, or sneak in where none were
  SMEAR   a fat electrolytic across the VCA's control cap      -> slices smear into each other, the gate never shuts
  STICK   a bodge wire on the step counter's first output      -> the counter sticks: slices stutter
  XTAL    a pot spliced into the crystal's line                -> the clock wanders: the grid drifts
  CRUSH   kapton over the DAC's low bit lines                  -> fewer bits, held samples
  BLEED   a resistor bridging the VCA                          -> the gaps leak a buzzing ghost of the input
  CHIP    three jumpers on the counter's firmware pins         -> Stock / Back (counts backwards) / Dice (random steps)
  BEND    the toggle that switches all of it in (down = the stock pedal)
Jade solder mask, a sliced loaf of bread in the copper, REV GC-55.

Q-Links in COLUMNS (the house direction): left column (bank 1) Skip, Smear, Stick, Xtal; right column (bank 2)
Crush, Bleed, Chip, BEND. The two-column layout is registered here at import (the Lost Hertz / Puddlez way), so
bent_board.py stays identical to MoodRing's master. The jade mask and the loaf are registered here too.
"""

import bent_board as bb

# ---- Slicez's own mask and mascot (added to the shared board's tables at import)
bb.MASKS.setdefault("jade", dict(sub=(8, 46, 34), pour=(22, 104, 74), hi=(30, 122, 88), hi2=(48, 150, 110),
                                 hatch=(44, 140, 104), panel=(6, 30, 22), line=(220, 244, 232),
                                 dim=(186, 222, 206), edge=(6, 34, 24), bevel=(42, 132, 96)))

_mascot_mask = bb.mascot_mask


def _loaf_mask(kind, x, y, s=1.0):
    """A sliced loaf: a domed bread with the knife's cuts through it, the end slice falling away, a few crumbs."""
    if kind != "sliced loaf":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def poly(points, fill=255):
        d.polygon(bb.pts([T(*q) for q in points]), fill=fill)

    def ell(cx, cy, rx, ry, fill=255):
        a, b = T(cx - rx, cy - ry), T(cx + rx, cy + ry)
        d.ellipse([bb.P(a[0]), bb.P(a[1]), bb.P(b[0]), bb.P(b[1])], fill=fill)

    # the loaf: a box with a domed crust on top
    poly([(0, 90), (200, 90), (204, 200), (-4, 200)])
    ell(100, 92, 104, 64)
    ell(30, 84, 40, 40)
    ell(170, 84, 40, 40)
    # the knife's cuts, slightly leaning, cut out of the loaf
    for k in range(5):
        x0 = 34 + k * 34
        poly([(x0, 18), (x0 + 5, 18), (x0 + 9, 206), (x0 + 4, 206)], 0)
    # the end slice, falling away to the right
    poly([(226, 70), (262, 76), (250, 214), (214, 208)])
    ell(244, 74, 19, 14)
    poly([(232, 96), (246, 98), (238, 190), (226, 188)], 0)                     # the soft crumb inside, cut out
    # a crumb trail and a knife-swish line
    for k, (cx, cy) in enumerate(((270, 226), (286, 232), (300, 224))):
        dots.append((T(cx, cy)[0], T(cx, cy)[1], (5 - k) * s))
    extras.append((bb.bezier(T(-30, 10), T(60, -18), T(160, -18), T(250, 20), 30), 2.0))
    return m, extras, dots


bb.mascot_mask = _loaf_mask

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)                 # left / right column of panels
ROW_Y = (44, 186, 328, 470)       # the four panels of a column, top to bottom


def _slot_box(row, col):
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14
RPAD = -14


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
Y1 = (430, 96)           # crystal
RV1 = (400, 176)         # XTAL pot in the crystal's line
U1 = (640, 100)          # the DSP
U2 = (470, 290)          # pattern ROM
U3 = (820, 250)          # step counter
U4 = (650, 400)          # VCA
C9 = (760, 420)          # SMEAR cap
U5 = (470, 470)          # DAC
U6 = (850, 100)          # output amp
R12 = (690, 800, 528)    # BLEED resistor (x0, x1, y)
JMP = (850, 470)         # CHIP jumpers


def parts(d, lyr):
    _ = lyr
    bb.crystal(d, Y1[0], Y1[1], "12.288")
    bb.silk_text(d, (Y1[0] - 10, Y1[1] - 32), "Y1", 13)
    bb.ceramic(d, Y1[0] + 50, Y1[1] + 26, 9, "22p")
    bb.trimpot(d, RV1[0], RV1[1], 28, 60)
    bb.silk_text(d, (RV1[0] - 12, RV1[1] + 22), "RV1", 13)
    bb.dip(d, U1[0], U1[1], 16, 190, 58, ["SLICE DSP", "48K  24-BIT"], print_size=14)
    bb.silk_text(d, (U1[0] - 120, U1[1] + 38), "U1", 14)
    bb.dip(d, U2[0], U2[1], 16, 150, 48, ["PATTERN ROM", "88 x 1 BAR"], print_size=13)
    bb.silk_text(d, (U2[0] - 96, U2[1] + 22), "U2", 14)
    bb.dip(d, U3[0], U3[1], 16, 130, 44, ["STEP CTR", "4040"], print_size=13)
    bb.silk_text(d, (U3[0] + 70, U3[1] - 10), "U3", 14)
    bb.dip(d, U4[0], U4[1], 8, 96, 40, ["VCA", "CHOPPER"], print_size=13)
    bb.silk_text(d, (U4[0] - 70, U4[1] - 36), "U4", 14)
    bb.electrolytic(d, C9[0], C9[1], 22, "470u")
    bb.silk_text(d, (C9[0] - 10, C9[1] + 28), "C9", 12)
    bb.dip(d, U5[0], U5[1], 8, 96, 40, ["DAC", "24-BIT"], print_size=13)
    bb.silk_text(d, (U5[0] - 70, U5[1] - 36), "U5", 14)
    bb.dip(d, U6[0], U6[1], 8, 90, 38, ["OUT", "NE5532"], print_size=13)
    bb.silk_text(d, (U6[0] + 52, U6[1] - 6), "U6", 14)
    bb.resistor(d, R12[0], R12[1], R12[2])
    bb.silk_text(d, (R12[0] + 44, R12[2] - 30), "R12", 13)
    for k in range(3):
        bb.silk_rect(d, (JMP[0] - 30 + k * 34 - 12, JMP[1] - 10, JMP[0] - 30 + k * 34 + 12, JMP[1] + 10), r=3)
    bb.silk_text(d, (JMP[0] - 48, JMP[1] + 16), "JP1  STOCK BACK DICE", 12)
    bb.ceramic(d, 700, 220, 9, "10n")
    bb.led(d, 920, 380, 9, (222, 30, 38))
    bb.silk_text(d, (900, 398), "CHECK", 12)


SPEC = dict(
    mask="jade",
    title="SLICEZ",
    rev="REV GC-55",
    mascot=("sliced loaf", 548, 176, 0.78),
    seed=49,
    top=[
        dict(kind="knob", param="Skip", name="Skip", pad_dx=LPAD, to=(U2[0] - 60, U2[1] - 26),
             path=bb.route_hv(lpad(0), (U2[0] - 60, U2[1] - 26))),
        dict(kind="knob", param="Smear", name="Smear", pad_dx=LPAD, to=(C9[0] - 20, C9[1] - 14),
             path=bb.route_hv(lpad(1), (C9[0] - 20, C9[1] - 14))),
        dict(kind="knob", param="Stick", name="Stick", pad_dx=LPAD, to=(U3[0] - 56, U3[1] + 24),
             path=bb.route_hv(lpad(2), (U3[0] - 56, U3[1] + 24))),
        dict(kind="knob", param="Xtal", name="Xtal", pad_dx=LPAD, to=(RV1[0] - 14, RV1[1] + 10),
             path=bb.route_hv(lpad(3), (RV1[0] - 14, RV1[1] + 10))),
    ],
    bottom=[
        dict(kind="knob", param="Crush", name="Crush", pad_dx=RPAD, to=(U5[0] + 44, U5[1] - 20),
             path=bb.route_hv(rpad(0), (U5[0] + 44, U5[1] - 20))),
        dict(kind="knob", param="Bleed", name="Bleed", pad_dx=RPAD, to=(R12[1] - 6, R12[2]),
             path=bb.route_hv(rpad(1), (R12[1] - 6, R12[2]))),
        dict(kind="seg", param="Chip", name="Chip", options=["Stock", "Back", "Dice"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(Y1[0] + 30, Y1[1]), (U1[0] - 96, U1[1])],                                    # crystal -> DSP
        [(U1[0] + 96, U1[1]), (U6[0] - 46, U6[1])],                                    # DSP -> out amp
        [(U2[0] + 76, U2[1]), (U1[0] - 40, U2[1]), (U1[0] - 40, U1[1] + 30)],          # ROM -> DSP
        [(U3[0] - 66, U3[1]), (U2[0] + 76, U2[1] - 14)],                               # counter -> ROM address
        [(U1[0] + 40, U1[1] + 30), (U1[0] + 40, 330), (U4[0], U4[1] - 20)],            # DSP -> VCA control
        [(U5[0] + 48, U5[1]), (U4[0] - 48, U4[1] + 10)],                               # DAC -> VCA
        [(U4[0] + 48, U4[1]), (C9[0] - 22, C9[1])],                                    # VCA -> control cap
    ],
    parts=parts,
    tape=[(560, 470, 70, 20, -8, 49)],
    wires=[
        ((U3[0] - 40, U3[1] - 24), (760, 180), (700, 180), (U1[0] + 60, U1[1] + 28), (226, 60, 60)),            # STICK
        ((RV1[0] + 12, RV1[1] - 10), (410, 140), (420, 120), (Y1[0] - 20, Y1[1] + 8), (60, 160, 236)),          # XTAL
        ((U2[0] + 60, U2[1] + 24), (560, 330), (600, 360), (U4[0] - 40, U4[1] - 18), (240, 200, 40)),          # SKIP
    ],
    leads=[((R12[0] - 6, R12[2]), (U4[0] + 30, U4[1] + 22), 20, 160, (220, 40, 40), 50)],                      # BLEED
    glue=[(C9[0], C9[1], 36, 28)],
    kapton=[(U5[0] + 4, U5[1] + 30, 70, 14, 6, 49)],
    sticker=(1190, 396),
    notes=[
        (340, 226, "lift a pin", 19, -3),
        (760, 360, "fat cap", 19, 3),
        (560, 158, "stick a bit", 19, -3),
        (380, 40, "wobble the clock", 19, 4),
        (380, 520, "cut the low bits", 19, -4),
        (770, 556, "let it leak", 19, 3),
        (860, 420, "pick a chip", 19, 4),
        (1130, 548, "flip it", 20, -5),
    ],
    arrows=[[(900, 560), (920, 552), (944, 540)]],
    skulls=[(1150, 120, 10)],
    stars=[(352, 128), (930, 300)],
    tag=(840, 330),
    legend=(360, 566),
)

PRODUCT = "Slicez"
TABS = ["PEDAL", "BENT"]
ACTIVE = 1
DEMO = {"Skip": (0.4, "40 %"), "Smear": (0.25, "25 %"), "Stick": (0.0, "Off"), "Xtal": (0.35, "35 %"),
        "Crush": (0.5, "50 %"), "Bleed": (0.15, "15 %"), "Chip": (1, ""), "Bend": (1, "")}
