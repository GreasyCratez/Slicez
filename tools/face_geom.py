"""Slicez face geometry, shared by the painter (face_paint.py) and the 3D bake (render_pedal.py). No dependencies.

Face units: 321 wide x 601 tall, origin top left, laid out from the reference photo (briefs/Slicez-ref, never shipped):
the compact twin-pedal slicer seen straight down (the 0.1.x 2D face used the same units as pixels).
Model space (Blender): inches, x to the right, y to the back (top of the pedal), z up, origin under the box's centre.
"""
FW, FH = 321, 601
PED_W = 2.75                         # inches across
PED_L = PED_W * FH / FW              # 5.15 long
UNIT = PED_W / FW                    # inches per face unit
H = 1.00                             # the lower body's height
H_UP = 0.14                          # the upper housing (round the black panel) stands this much higher

HOOD_V = 0.340 * FH                  # where the upper housing meets the lower body (face units from the top)
PANEL = (0.050 * FW, 0.008 * FH, 0.962 * FW, 0.322 * FH)      # the black control panel
PAD = (0.042 * FW, 0.642 * FH, 0.962 * FW, 0.965 * FH)        # the rubber pedal pad (the pedal switch)

RING_R = 28                          # TEMPO / DUTY ring, face units
CAP_R = 16.5                         # BALANCE / ATTACK cap standing in the ring
DIAL_R = 24                          # VARIATION / TYPE
BAL = (0.150 * FW, 0.170 * FH)
ATT = (0.385 * FW, 0.170 * FH)
VAR = (0.604 * FW, 0.176 * FH)
TYP = (0.846 * FW, 0.176 * FH)
LED = (0.512 * FW, 0.062 * FH)
LED_R = 7.0
SCREWS = []                          # the real pedal has none on the top
THUMB = (FW / 2.0, FH)               # the thumbscrew at the front edge
JACKS_L = (0.272, 0.408, 0.452)      # side jacks, as fractions of the length
JACKS_R = (0.272, 0.408, 0.452, 0.540)


def model_xy(u, v):
    """Face units -> model x, y."""
    return (u - FW / 2.0) * UNIT, (FH / 2.0 - v) * UNIT
