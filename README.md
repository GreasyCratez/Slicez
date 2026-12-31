# Slicez

![Slicez](docs/screenshots/slicez.png)

A pattern slicer for Akai MPC standalones: it chops whatever runs through it into rhythmic slices, in time with the
MPC. 88 one-bar patterns (8 types x 11 variations): plain gates, stereo pairs, tremolos, pitched arpeggio steps,
filter steps and glitch steps (reverse, stutter, bit crush). Modelled on the SL-2 Slicer pedal (a GreasyCratez
recreation: our own code and our own patterns, no brand, logo or text of the original anywhere in the plugin). It adds
MPC tempo and bar sync, swing, a Speed switch, level makeup, a pattern display and a BENT page of circuit bends.

- uid `Slcz`, version 0.2.0, effect (stereo in / stereo out), BENT rev GC-55 (jade board, a sliced loaf in the copper).
- Needs MPC OS 3.10.1 or later with External Plugin Support on (Preferences > Enhancements (Beta)). On the MPC Sample
  it runs as Knob FX (see below). Effects only: there is no MIDI in or out.

## Controls

The pedal's own (on the face, all touchable):

- **BALANCE** (inner knob, left) effect against direct sound: full right is effect only, as on the pedal.
- **TEMPO** (outer ring, left) 40 to 300 BPM when the MPC is not playing. While the MPC plays and SYNC MPC is on,
  the slicer follows the MPC's tempo and bar instead (the readout says "MPC 92").
- **ATTACK** (inner knob, right) how hard the accented steps hit: low is even, high pushes the accents and pulls the
  other steps down.
- **DUTY** (outer ring, right) how long each slice stays open: 8 % (clicky stabs) to 100 % (legato, only the gaps close).
- **VARIATION** 1 to 11, the pattern inside the type. **TYPE** Single 1 / Single 2 (gates), Dual 3 (two patterns,
  left and right), Dual 4 (a second, filtered or pitched layer), Tremolo 5, Harmonic 6 (pitch steps), SFX 7 (filter
  steps), SFX 8 (reverse, stutter, crush steps).
- **The pedal pad** (touch it) engages the effect; the CHECK lamp is red when on, green when bypassed (true bypass,
  bit-exact dry).

The deck (ours, not on the pedal): **SWING** 50 to 75 % on the 8 and 16 step grids; **LEVEL** +-12 dB (parameter 0,
unity at noon); **SPEED** Half / Normal / Double; **OUTPUT MODE** Fixed, Efx/Dir (effect left, direct right, as the
pedal's), Random, Ping-Pong, Auto (pan follows the pattern), 3D Cross, 3D Rot; **SYNC MPC**; **MAKEUP** (raises a sparse
pattern so it does not sound quieter than bypass, at most +3.2 dB); a **TAP** pad (tap in time to set the tempo, as
the pedal's "SET TEMPO: HOLD" does; turning TEMPO takes over again). The pattern display draws the selected pattern,
one bar left to right: teal plain slices, amber pitched steps (higher = up), violet filter steps, red glitch steps,
taller bars accented.

## Pages and Q-Links (MPC Key 61)

Function keys: **PEDAL**, **BENT**. Q-Links are vertical columns of four, read top to bottom:

| Column | Q-Links | Controls |
|---|---|---|
| A PATTERN | 13, 9, 5, 1 | Variation, Type, Duty, Attack |
| B MIX + TIME | 14, 10, 6, 2 | Balance, Tempo, Swing, Level |
| C SETUP | 15, 11, 7, 3 | Speed, Output Mode, Sync MPC, Makeup |

The face carries the pedal's six controls in its own places (four in one row, as on the pedal), so the Q-Link columns
live on the deck. Program Mode Q-Links: the same three columns, plus Engage on 16.

BENT: two columns, 13 / 9 / 5 / 1 = Skip, Smear, Stick, Xtal; 14 / 10 / 6 / 2 = Crush, Bleed, Chip, BEND.

## BENT (REV GC-55)

All inert while BEND is down (bit-identical to the stock pedal, tested). Skip: a lifted pin on the pattern ROM, steps
drop out or sneak in. Smear: a fat cap on the VCA, slices run into each other. Stick: the step counter sticks, slices
stutter. Xtal: the clock wanders, the grid drifts. Crush: fewer bits, held samples. Bleed: a buzzing ghost of the input
leaks through the gaps. Chip: Stock / Back (the counter runs backwards) / Dice (random steps).

## Programs (27)

Init, Boom Bap Chop, Hat Roll Gate, Dotted Pump, Shuffle Gate, Clave Cut, Stereo Zipper, Three Over Four, Octave
Ghosts, Sub Drop Layer, Helicopter, Slow Swell, Arp Steps, Octave Hopper, Wah Steps, Filter Ladder, Tape Reverse,
Stutter Edit, Glitch Mosaic, Ping Pong Chop, Rotating Room, Half Time Drift, and five "Bent:" programs (Skippy Counter,
Leaky VCA, Stuck Counter, Crushed Clock, Backwards Chip).

## MPC Sample (Knob FX)

shortName `SLICEZ`. On the MPC Sample there is no screen: these six are the whole pedal; everything else stays at
program 0's value (engaged, Sync on, Speed Normal, Output Fixed, Makeup on, Tempo 120).

| Knob | Normal | SHIFT |
|---|---|---|
| 1 | Pattern (Variation 1-11) | Type (Single 1 ... SFX 8) |
| 2 | Duty | Attack |
| 3 | Balance | Speed (Half / Normal / Double) |

Tempo is not on the six knobs: the slicer runs at 120 BPM there unless the MPC Sample reports a playing transport
(not checked on an MPC Sample yet).

## How it works, and what is measured

See `docs/DESIGN.md`. The engine (`src/slice_engine.h`) compiles each pattern into steps and runs a gate with short
linear ramps (0.7 ms up, 2 ms down) so there are no clicks; pitch steps use a two-tap delay-line pitch shifter, reverse
and stutter read a 6-second capture ring, filter steps a TPT state-variable filter updated every 16 samples. Measured
offline by `tests/dsp_test.cpp` (all pass): bypass bit-exact; Bend Off bit-identical; gate opens on the steps and Duty
sets the open share; follows the MPC's tempo and bar position; Speed Half doubles the step length; no clicks on 10
hard cases (worst step under 3.4 x a sine's own); the octave step plays a 1.97 x frequency; the Tremolo square gates
fully 8 times a bar; four taps 0.4 s apart give 150 BPM; every program finite and under full scale; 30 s of random
settings and block sizes stay bounded.

Levels (house level check, plucked saw and pad, K-weighted against bypass): Init +1.0 / -3.3 dB, peak 0.81; all 27
programs between -5.1 and +2.1 dB, peaks at most 0.92.

## CPU and memory

About 0.13 % of one PC core on average in the host simulator (261 x real time for the heaviest type in the DSP test);
the MPC is slower and has not been measured. Memory: a capture ring of 2 x 262144 floats (2 MB) per instance,
allocated once in the constructor. Nothing is allocated, locked, logged or read from disk in `process()`; no threads.

## Not implemented / our reading

- The 88 patterns are ours, written to the pedal's type names (we did not copy its pattern table).
- No expression pedal or control input, no MIDI clock (the MPC's transport is used instead), no "hold the pedal to set
  the level" (LEVEL is a knob), no pattern editing.
- The CHECK lamp shows on / off; it does not blink with the tempo as the pedal's does.
- In Efx/Dir the BALANCE knob is ignored (effect left, direct right).

## Look

0.2.0 (2026-12-14): the pedal as a 3D object, standing on a warm wooden table: a path-traced teal metal-flake enclosure
(Blender, `tools/render_pedal.py`; the print is `tools/face_paint.py`) with real knurled knobs (the two concentric pairs
and the two dials), the black control panel, side jacks, a raised rubber pad with the Greasy.wtf mark moulded in, and
engraved white pointer lines that turn with each knob. The deck (Q-Links, values, pattern card, TAP) lies on the table
beside it. The BENT page is unchanged. Skin only: sound, parameters and Q-Links are as in 0.1.3.

Earlier look, 0.1.x (flat 2D face):

0.1.0: the face follows the real pedal's top-view photo: a metal-flake teal compact enclosure (0.53 : 1), the black
panel with two concentric knobs (BALANCE in TEMPO, ATTACK in DUTY), the VARIATION dial numbered 1 to 11 and the type
dial with its SINGLE / DUAL / TREMOLO / HARMONIC / SFX legends (both numbered counter-clockwise, as on the panel), the
CHECK lamp, the jack legends, chrome and knurled jacks on the sides, the rubber pedal pad and the thumbscrew. Ours:
the wordmark reads "Slicez" with one knife cut through it, "SZ-1" where the model code sits, and our crate and
GREASYCRATEZ moulded into the rubber where the maker's logo sits. The deck on the right is ours and labelled so.

## Status

0.1.1 (2026-12-10): skin only: the CHECK lamp is dark when bypassed (it was green, so it read as on both ways), and the status LEDs glow when on and stay dark when off, so a footswitch's state reads at a glance (`tools/led_glow.py`). Built and tested offline 2026-12-10 (validator 0 errors / 0 warnings, host_sim PASS, Q-Links unchanged), released on GitHub 2026-12-10; tested on the MPC Key 61 (MPC OS 3.10.1.12) on 2026-12-10.

0.1.0 built and tested offline on 2026-12-09 (python tools/build_all.py: DSP tests, validator 0 errors / 0 warnings,
native + arm32 + arm64, host_sim PASS; desktop build and snapshots OK). Installed on the MPC Key 61 (MPC OS 3.10.1.12)
the same day; not tried on an MPC Sample.

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez) and [mpcplug.com](https://mpcplug.com).
The plugins are free. [Leave a tip](https://ko-fi.com/greazy).

## Licence

MIT licence. Copyright (c) 2026 GreasyCratez. No third-party DSP code; Barlow Semi Condensed, Montserrat and Sedgwick
Ave (OFL) are used for the skin art (licences in tools/fonts).

## Changes

* **0.2.0** (2026-12-14): Skin only: a new 3D pedal skin (the route of Howlz): a rendered teal enclosure on a wooden table, real 3D knobs and dials with engraved pointer lines, a raised rubber pad carrying the Greasy.wtf mark, and the deck laid beside it. No parameter, Q-Link or sound change. Built and tested offline; tested on an MPC Key 61 (MPC OS 3.11.0.12) on 2026-12-17.
* **0.1.3** (2026-12-14): Skin only: the pedal pad now carries the Greasy.wtf mark in place of the old crate icon and GREASYCRATEZ lettering. No parameter, Q-Link or sound change.
* **0.1.2** (2026-12-12): picking a preset in the MPC's PRESET menu now moves the knobs on the screen to the preset's values. Before, the sound changed but the knobs kept showing the old settings. Sound and parameters unchanged.
* **0.1.1** (2026-12-10): The CHECK lamp now lights only when the pedal is on (it used to be green when bypassed, so
  it read as on both ways) and glows so its state reads at a glance on the MPC screen. Skin only: sound, parameters
  and Q-Links unchanged.
* **0.1.0** (2026-12-09): First release: pedal face, 8 types x 11 patterns, MPC tempo and bar sync, swing, pattern display, BENT page, 27 programs.
