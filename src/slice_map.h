// slice_map.h - parameter defaults, the plain-value -> engine Settings map and the factory programs.
//
// SPDX-License-Identifier: MIT
//
// Shared by the plugin and tests/dsp_test.cpp, so the tests render exactly the programs the user gets.

#pragma once

#include "slice_engine.h"
#include "slice_params.h"

#include <cmath>
#include <initializer_list>

namespace szp {

// Plain defaults, in parameter order (knobs 0..127, Tempo in BPM, choices = index, switches 0/1).
constexpr float kDef[kNumParams] = {
    64,                       // Level: 0 dB
    127, 120, 48, 64,         // Balance (effect only), Tempo, Attack, Duty
    1, 0,                     // Variation 2, Type Single 1: straight eighths, the classic chop
    1,                        // Engage on
    1, 1, 0, 0, 1, 0,         // Sync on, Speed Normal, Swing 50 %, Output Fixed, Makeup on, Tap
    0, 0, 0, 0, 0, 0, 0, 0,   // BENT
};

inline slz::Settings toSettings(const float* v)
{
    auto i = [&](int k) { return (int)std::lround(v[k]); };
    auto b = [&](int k) { return v[k] >= 0.5f; };
    slz::Settings s;
    s.level = v[kLevel]; s.balance = v[kBalance]; s.tempo = v[kTempo]; s.attack = v[kAttack]; s.duty = v[kDuty];
    s.variation = std::clamp(i(kVariation), 0, slz::kNumVars - 1);
    s.type = std::clamp(i(kType), 0, slz::kNumTypes - 1);
    s.engage = b(kEngage);
    s.sync = b(kSync);
    s.speed = std::clamp(i(kSpeed), 0, 2);
    s.swing = v[kSwing];
    s.outMode = std::clamp(i(kOutMode), 0, slz::kNumOut - 1);
    s.makeup = b(kMakeup);
    s.tap = b(kTap);
    s.bend = b(kBend);
    s.bSkip = v[kBSkip]; s.bSmear = v[kBSmear]; s.bStick = v[kBStick]; s.bXtal = v[kBXtal];
    s.bCrush = v[kBCrush]; s.bBleed = v[kBBleed];
    s.bChip = std::clamp(i(kBChip), 0, 2);
    return s;
}

struct KV { int p; float v; };
struct ProgDef { const char* name; std::initializer_list<KV> kv; };

// Factory programs, each built around a different type or setting. The last five carry bends.
// Variation and Type are indices (Variation 0 = "1", Type 0 = Single 1).
inline const std::initializer_list<ProgDef>& programs()
{
    static const std::initializer_list<ProgDef> p = {
        { "Init", {} },
        { "Boom Bap Chop", { { kType, 0 }, { kVariation, 3 }, { kDuty, 76 }, { kAttack, 70 }, { kSwing, 50 } } },
        { "Hat Roll Gate", { { kType, 0 }, { kVariation, 9 }, { kDuty, 52 }, { kAttack, 30 } } },
        { "Dotted Pump", { { kType, 0 }, { kVariation, 10 }, { kDuty, 90 }, { kAttack, 90 } } },
        { "Shuffle Gate", { { kType, 1 }, { kVariation, 1 }, { kDuty, 70 }, { kAttack, 56 } } },
        { "Clave Cut", { { kType, 1 }, { kVariation, 4 }, { kDuty, 64 }, { kAttack, 64 } } },
        { "Stereo Zipper", { { kType, 2 }, { kVariation, 0 }, { kDuty, 70 }, { kAttack, 40 }, { kLevel, 60 } } },
        { "Three Over Four", { { kType, 2 }, { kVariation, 2 }, { kDuty, 60 }, { kAttack, 50 }, { kLevel, 56 } } },
        { "Octave Ghosts", { { kType, 3 }, { kVariation, 0 }, { kDuty, 72 }, { kAttack, 44 } } },
        { "Sub Drop Layer", { { kType, 3 }, { kVariation, 1 }, { kDuty, 90 }, { kAttack, 40 } } },
        { "Helicopter", { { kType, 4 }, { kVariation, 5 }, { kDuty, 64 }, { kAttack, 20 } } },
        { "Slow Swell", { { kType, 4 }, { kVariation, 10 }, { kDuty, 90 }, { kAttack, 0 }, { kBalance, 110 } } },
        { "Arp Steps", { { kType, 5 }, { kVariation, 6 }, { kDuty, 96 }, { kAttack, 40 } } },
        { "Octave Hopper", { { kType, 5 }, { kVariation, 1 }, { kDuty, 80 }, { kAttack, 60 } } },
        { "Wah Steps", { { kType, 6 }, { kVariation, 1 }, { kDuty, 110 }, { kAttack, 30 }, { kLevel, 56 } } },
        { "Filter Ladder", { { kType, 6 }, { kVariation, 7 }, { kDuty, 80 }, { kAttack, 20 } } },
        { "Tape Reverse", { { kType, 7 }, { kVariation, 0 }, { kDuty, 100 }, { kAttack, 30 } } },
        { "Stutter Edit", { { kType, 7 }, { kVariation, 1 }, { kDuty, 90 }, { kAttack, 50 } } },
        { "Glitch Mosaic", { { kType, 7 }, { kVariation, 10 }, { kDuty, 80 }, { kAttack, 60 } } },
        { "Ping Pong Chop", { { kType, 0 }, { kVariation, 1 }, { kOutMode, 3 }, { kDuty, 70 }, { kLevel, 54 } } },
        { "Rotating Room", { { kType, 4 }, { kVariation, 1 }, { kOutMode, 6 }, { kDuty, 64 }, { kBalance, 112 }, { kLevel, 60 } } },
        { "Half Time Drift", { { kType, 1 }, { kVariation, 7 }, { kSpeed, 0 }, { kOutMode, 4 }, { kDuty, 80 }, { kLevel, 56 } } },
        { "Bent: Skippy Counter", { { kBend, 1 }, { kBSkip, 70 }, { kBChip, 2 }, { kType, 0 }, { kVariation, 0 }, { kDuty, 60 } } },
        { "Bent: Leaky VCA", { { kBend, 1 }, { kBSmear, 80 }, { kBBleed, 60 }, { kType, 1 }, { kVariation, 4 } } },
        { "Bent: Stuck Counter", { { kBend, 1 }, { kBStick, 70 }, { kBXtal, 50 }, { kType, 0 }, { kVariation, 3 } } },
        { "Bent: Crushed Clock", { { kBend, 1 }, { kBCrush, 90 }, { kBXtal, 80 }, { kType, 5 }, { kVariation, 4 } } },
        { "Bent: Backwards Chip", { { kBend, 1 }, { kBChip, 1 }, { kBSkip, 30 }, { kBStick, 30 }, { kType, 7 }, { kVariation, 6 } } },
    };
    return p;
}

}  // namespace szp
