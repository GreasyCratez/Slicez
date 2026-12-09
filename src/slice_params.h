// slice_params.h - Slicez parameter list.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin, the Q-Links and the MPC Sample Knob FX mapping
// depend on it). Only ever append.
//
// The real pedal's face, left to right: BALANCE with TEMPO on the ring round it, ATTACK with DUTY round it, VARIATION
// (1-11), the type knob (SINGLE 1-2, DUAL 3-4, TREMOLO 5, HARMONIC 6, SFX 7-8), the pedal switch. Its hidden
// functions: SET LEVEL (hold the pedal, turn a knob) and OUTPUT MODE (a power-up setting). Knobs are 0..127 like the
// rest of the family, except TEMPO, which is in BPM (40..300, the pedal's range).

#pragma once

namespace szp {

enum P
{
    kLevel,                                     // SET LEVEL: output level, +-12 dB. Parameter 0 is nudged by the host on load.
    // --- the pedal face ------------------------------------------------------------------------------------------
    kBalance,                                   // BALANCE (inner knob): direct <-> effect
    kTempo,                                     // TEMPO (ring round BALANCE): 40..300 BPM
    kAttack,                                    // ATTACK (inner knob): the accent at the head of each slice
    kDuty,                                      // DUTY (ring round ATTACK): how long each slice sounds
    kVariation,                                 // VARIATION: 1..11
    kType,                                      // the type knob: Single 1 .. SFX 8
    kEngage,                                    // the pedal switch
    // --- ours / the pedal's hidden settings, on the deck -------------------------------------------------------------
    kSync,                                      // follow the MPC's tempo and bar while it plays
    kSpeed,                                     // Half / Normal / Double: the bar played at half or double speed
    kSwing,                                     // off-beat sixteenths late, 50..75 %
    kOutMode,                                   // OUTPUT MODE: Fixed, Efx/Dir, Random, Ping-Pong, Auto, 3D Cross, 3D Rot
    kMakeup,                                    // level-match the slicer to bypass (ours)
    kTap,                                       // tap tempo: every press is a tap
    // --- BENT page: circuit bends, all inert while Bend is down ----------------------------------------------------------
    kBSkip, kBSmear, kBStick, kBXtal, kBCrush, kBBleed, kBChip, kBend,
    kNumParams
};

}  // namespace szp
