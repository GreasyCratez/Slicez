# Slicez: design notes

## What it recreates

The SL-2 Slicer, the compact pattern-slicer pedal (2015 on): stereo in and out, BALANCE, TEMPO, ATTACK, DUTY,
VARIATION (11) and TYPE (8: Single 1-2, Dual 3-4, Tremolo 5, Harmonic 6, SFX 7-8), CHECK lamp, hold the pedal to set
the level, hold it to tap the tempo, CTL/EXP jack. Sources (read 2026-12-09): the maker's product page and the SL-2
owner's manual pages (controls, types, output modes, tempo setting). No firmware, pattern table or art was copied: the
88 patterns in `src/slice_patterns.h` are ours, written to the type names, and the face is drawn in code.

## Engine (src/slice_engine.h)

- A pattern is one or two lanes of step characters (`src/slice_patterns.h` documents them): off, tie, plain, accent,
  pitch (+12 / -12 / +7 / +5 / +19), filter (low-pass, thin band, band-pass, sweep up / down), reverse, stutter, crush.
  The lane length sets the grid (4, 6, 8, 12, 16, 24, 32 steps a bar).
- Each step opens a linear gate (0.7 ms up, 2 ms down) for DUTY of its length; an accent envelope adds ATTACK.
- Pitch: a two-tap delay-line shifter (2048-sample triangle windows) reading the capture ring. Reverse and stutter read
  the same ring (2^18 samples per channel). Filters: TPT SVF, coefficients every 16 samples, crossfaded on change.
- Tempo: the MPC's (while it plays and SYNC MPC is on, phase-locked to the bar), else the tapped tempo, else the knob.
- MAKEUP: the pattern's simulated mean power over a bar -> gain pw^-0.3, clamped to 1 .. 1.45.
- Output modes after the makeup; Efx/Dir puts the effect left and the direct sound right (BALANCE ignored), as the
  pedal's stereo-out "EFX/DIR" mode does. The pan and 3D modes are our reading of the manual's descriptions.
- Bypass is bit-exact; Bend Off is bit-identical (the bends only run when BEND is up, with their own RNG).

## The face (tools/make_skin.py)

0.2.0 turned the face into a 3D plate (tools/render_pedal.py, face_paint.py, face_geom.py; see handbook
references/pedal-3d-process.md): the table below describes the real pedal and our reading of it, the 3D plate keeps
the same layout. Knobs are real geometry (ring + cap, two dials); each has a film strip holding only an engraved
pointer line (shared/knob_indent_line.py) drawn from tools/chassis/anchors.json. The ring's pointer is masked where the
cap stands in front of it, and the cap's touch cell is smaller than the ring's. The lamp and the pad switch stay 2D
overlays on the plate. The plate is a wood-table scene with a soft vignette added in make_skin.py.

Reference: the maker's top-view product photo, saved as screenshots in `briefs/Slicez-ref/` (front, knob detail,
lower detail). Measured body 0.534 : 1 (x 268..529, y 42..531 in the 800 x 600 screenshot); colours sampled.

| Real pedal | Ours |
|---|---|
| Metal-flake teal (about 7, 119, 119), bright bevels | Same colour, fine flake, edge bevels, a soft gloss band |
| Upper housing slightly narrower than the body | Drawn so (3 px each side) |
| Black panel 0.01-0.32 of the height | Same |
| Concentric BALANCE/TEMPO, ATTACK/DUTY; white dots | Two film strips each (ring + cap), dots at the ring's ends |
| VARIATION 1-11 and TYPE 1-8, numbered counter-clockwise from 2 o'clock | Same; number rings pulled in sideways (0.9) so the dials' facing numbers do not run together |
| Type legends SINGLE, DUAL, TREMOLO (top), SFX, HARMONIC (bottom) with leader lines, grey arcs | Same layout; text 15 px (bigger than the real print, for the MPC screen) |
| CHECK lamp red / green | Film strip bound to Engage: green off, red on (does not blink with tempo) |
| Jack legends OUTPUT/INPUT B, A (MONO), CTL/EXP | Same, drawn |
| Wordmark "Slicer", model code "SL-2" | "Slicez" with one horizontal knife cut (the lower half 2 px right), "SZ-1" |
| Maker's logo moulded into the rubber pad | Our crate and GREASYCRATEZ moulded there |
| Chrome jacks top sides and lower right, dark knurled pairs | Same |
| Thumbscrew | Same |

What still differs: the panel lettering is larger than the real print (15 px minimum on the MPC screen), so the type
legends are stacked a little higher; the real pad's texture is finer than a 1x screen shows.

## Why the Q-Links are on the deck

The pedal's six controls sit in one row of four knobs. Vertical Q-Link columns (the house rule) cannot enclose them
without crossing the panel print, so the face is touch only and the deck carries three columns of four: PATTERN
(Variation, Type, Duty, Attack), MIX + TIME (Balance, Tempo, Swing, Level), SETUP (Speed, Output, Sync, Makeup). The
deck switches are drawn the height of a knob cell with a caption, so all three frames are the same size and sit evenly.

## Reviews

2026-12-09: five look-and-fix rounds against `briefs/Slicez-ref/compare.png`, then a reviewer agent. Fixed from the
review: type-legend collisions, thumbscrew clipped at the screen edge, the knife cut merging "l" and "i", uneven Q-Link
frames, BENT notes over chips. Kept: the family's BENT footer and the sticker behind the Chip card (shared board look).
