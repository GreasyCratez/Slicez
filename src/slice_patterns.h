// slice_patterns.h - Slicez's 88 slice patterns: 8 types x 11 variations, one bar each.
//
// SPDX-License-Identifier: MIT
//
// These are our own patterns, written for Slicez. The real pedal's pattern data is not published; only its grouping
// (Single 1-2, Dual 3-4, Tremolo 5, Harmonic 6, SFX 7-8, 11 variations each) is followed here.
//
// A pattern is one bar. Each lane is a string, one character per step; the string's length sets the grid:
//   4 = quarters, 6 = quarter triplets, 8 = eighths, 12 = eighth triplets, 16 = sixteenths, 24 = sixteenth triplets,
//   32 = thirty-seconds.
// Characters:
//   .  gate closed                    -  tie: the step before keeps sounding (same code), the gate stays open
//   x  open, the plain signal         X  the same, accented (any capital letter = accented)
//   u  +12 st    d  -12 st    f  +7 st    q  +5 st    w  +19 st          (pitch steps, a delay-line pitch shifter)
//   l  low-pass  h  thin (wide high band)  b  band-pass  a  filter sweep up  z  filter sweep down   (a resonant state-variable)
//   r  reverse: the last slice's worth of sound played backwards
//   s  stutter: a short piece from the start of the step repeated
//   c  crush: 5-bit (a 4-bit grid plus the sign)
// Dual patterns have a second lane (B). Single, Harmonic and SFX patterns use lane A only. Tremolo patterns are
// waveforms, not steps (see Trem).

#pragma once

namespace slz {

constexpr int kNumTypes = 8;
constexpr int kNumVars = 11;

struct PatDef
{
    const char* a;
    const char* b;     // nullptr = single lane
};

enum TremShape { kSine, kTri, kSquare, kSawDown, kSawUp };
struct TremDef
{
    int shape;
    int cycles;        // per bar
};

// Type 0..7 = Single 1, Single 2, Dual 3, Dual 4, Tremolo 5, Harmonic 6, SFX 7, SFX 8. Index [type][variation].
inline const PatDef& patDef(int type, int var)
{
    static const PatDef p[kNumTypes][kNumVars] = {
        {   // SINGLE 1: the basic chops, straight sixteenths
            { "XxxxXxxxXxxxXxxx", nullptr },
            { "X.x.X.x.X.x.X.x.", nullptr },
            { "X-x-X-x-X-x-X-x-", nullptr },
            { "X.xxX.xxX.xxX.xx", nullptr },
            { "Xx.xXx.xXx.xXx.x", nullptr },
            { "X..xX..xX..xX..x", nullptr },
            { "X.x..x.xX.x..x.x", nullptr },
            { "X-.xX-.xX-.xX-.x", nullptr },
            { "XxXxXxXxXxXxXxXx", nullptr },
            { "XxxxXxxxXxxxXxxxXxxxXxxxXxxxXxxx", nullptr },
            { "X--.X--.X--.X--.", nullptr },
        },
        {   // SINGLE 2: triplets, clave figures, broken grooves
            { "XxxXxxXxxXxx", nullptr },
            { "X.xX.xX.xX.x", nullptr },
            { "XxxXxxXxxXxxXxxXxxXxxXxx", nullptr },
            { "X.x.X.x.X.x.X.x.X.x.X.x.", nullptr },
            { "X..X..X.X..X..X.", nullptr },
            { "X.xX.xX.X.xX.xX.", nullptr },
            { "X.X..X.X..X.X...", nullptr },
            { "XxX.xX.xXxX.xX.x", nullptr },
            { "X...x...X..xX.x.", nullptr },
            { "X.x.xX.x.xX.x.x.", nullptr },
            { "Xx.xx.xXx.xx.xx.", nullptr },
        },
        {   // DUAL 3: two slicers, A on the left, B on the right, interlocking or in cross-rhythm
            { "X.x.X.x.X.x.X.x.", ".x.x.x.x.x.x.x.X" },
            { "X...X...X...X...", "..x...x...x...x." },
            { "XxxXxxXxxXxx", "XxxxXxxxXxxxXxxx" },
            { "X.x.X.x.", "X.xX.xX.xX.x" },
            { "X..xX..xX..xX..x", ".xx..xx..xx..xx." },
            { "X-x.X-x.X-x.X-x.", "..X-..X-..X-..X-" },
            { "XxXxXxXxXxXxXxXx", "X...X...X...X..." },
            { "X..X..X.X..X..X.", ".x..x..x.x..x..x" },
            { "X.X.X.X.", "X.X.X.X.X.X." },
            { "XxxxXxxxXxxxXxxxXxxxXxxxXxxxXxxx", "X...X...X...X..." },
            { "X.......X.......", "..x.x.x...x.x.x." },
        },
        {   // DUAL 4: two slicers layered in the middle, B pitched or filtered
            { "X.x.X.x.X.x.X.x.", ".u.u.u.u.u.u.u.u" },
            { "X...X...X...X...", "..d...d...d...d." },
            { "XxxXxxXxxXxx", "U.u.U.u." },
            { "X.xxX.xxX.xxX.xx", "....f.......f..." },
            { "X-x.X-x.X-x.X-x.", ".hh..hh..hh..hh." },
            { "X..xX..xX..xX..x", "..l...l...l...l." },
            { "XxXxXxXxXxXxXxXx", "a---....z---...." },
            { "X.x.X.x.X.x.X.x.", "..s...s...s...s." },
            { "X..X..X.X..X..X.", ".u..u..u.u..u..u" },
            { "X...X...X...X...", ".f.f.f.f.u.u.u.u" },
            { "X.X.X.X.X.X.X.X.", "...r...r...r...r" },
        },
        {   // TREMOLO 5: lanes unused (see tremDef)
            { "", nullptr }, { "", nullptr }, { "", nullptr }, { "", nullptr }, { "", nullptr }, { "", nullptr },
            { "", nullptr }, { "", nullptr }, { "", nullptr }, { "", nullptr }, { "", nullptr },
        },
        {   // HARMONIC 6: slices that jump in pitch
            { "XuXuXuXuXuXuXuXu", nullptr },
            { "X.u.X.u.X.u.X.u.", nullptr },
            { "XxfxXxfxXxfxXxfx", nullptr },
            { "X.d.X.d.X.d.X.d.", nullptr },
            { "XufuXufuXufuXufu", nullptr },
            { "U-u-F-f-X-x-D-d-", nullptr },
            { "XqfuXqfuXqfuXqfu", nullptr },
            { "Xw.uXw.uXw.uXw.u", nullptr },
            { "XxuXxuXxuXxu", nullptr },
            { "X.f.u.w.X.f.u.w.", nullptr },
            { "D-d-X-x-U-u-W-w-", nullptr },
        },
        {   // SFX 7: filtered slices
            { "LxHxLxHxLxHxLxHx", nullptr },
            { "A---A---A---A---", nullptr },
            { "Z---Z---Z---Z---", nullptr },
            { "A.a.A.a.A.a.A.a.", nullptr },
            { "L.h.B.h.L.h.B.h.", nullptr },
            { "A-z-A-z-A-z-A-z-", nullptr },
            { "XxbxXxbxXxbxXxbx", nullptr },
            { "L-l-H-h-L-l-H-h-", nullptr },
            { "B.b.b.B.b.b.B.b.", nullptr },
            { "A-------Z-------", nullptr },
            { "XlXhXlXhXlXhXlXh", nullptr },
        },
        {   // SFX 8: glitched slices
            { "X.r.X.r.X.r.X.r.", nullptr },
            { "XxxxS---XxxxS---", nullptr },
            { "X.x.C.c.X.x.C.c.", nullptr },
            { "R---X.x.R---X.x.", nullptr },
            { "XsXsXsXsXsXsXsXs", nullptr },
            { "X..rX..rX..sX..s", nullptr },
            { "U.r.X.s.D.r.X.c.", nullptr },
            { "S-s-S-s-X.x.R-r-", nullptr },
            { "XcXcXcXcXcXcXcXc", nullptr },
            { "R-r-R-r-R-r-R-r-", nullptr },
            { "X.s.r.c.X.s.r.c.", nullptr },
        },
    };
    type = type < 0 ? 0 : (type >= kNumTypes ? kNumTypes - 1 : type);
    var = var < 0 ? 0 : (var >= kNumVars ? kNumVars - 1 : var);
    return p[type][var];
}

inline const TremDef& tremDef(int var)
{
    static const TremDef t[kNumVars] = {
        { kSine, 4 }, { kSine, 8 }, { kTri, 8 }, { kSine, 12 }, { kSquare, 8 }, { kSquare, 16 },
        { kSawDown, 8 }, { kSawUp, 8 }, { kSine, 16 }, { kTri, 24 }, { kSine, 2 },
    };
    var = var < 0 ? 0 : (var >= kNumVars ? kNumVars - 1 : var);
    return t[var];
}

constexpr int kTremolo = 4;
inline bool isDual(int type) { return type == 2 || type == 3; }

inline const char* typeName(int t)
{
    static const char* n[kNumTypes] = { "Single 1", "Single 2", "Dual 3", "Dual 4", "Tremolo 5", "Harmonic 6",
                                        "SFX 7", "SFX 8" };
    return n[t < 0 ? 0 : (t >= kNumTypes ? kNumTypes - 1 : t)];
}

}  // namespace slz
