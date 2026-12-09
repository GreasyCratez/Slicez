// slice_engine.h - Slicez DSP: a tempo-locked pattern slicer (audio gate in one-bar patterns), modelled on the
// behaviour of the SL-2 Slicer pedal as its manual describes it.
//
// SPDX-License-Identifier: MIT
//
// Signal flow (per sample):
//   in -> capture ring (both channels; the reverse, stutter and pitch steps read from it)
//      -> VOICE A (and VOICE B on the Dual types):
//           source = the step's code: plain / pitch-shifted / filtered (resonant SVF) / reversed / stuttered / crushed,
//                    crossfaded over 1.3 ms whenever the code changes, so legato slices never click
//           x GATE   (open for DUTY of each step, ties keep it open; linear 0.7 ms attack, 2 ms release per sample)
//           x ATTACK (an accent at the head of each slice that decays over about a third of a step, and a
//                     lower body as ATTACK rises)
//           [Dual: each voice panned; Tremolo: the gate is a waveform instead of steps]
//      -> MAKEUP (ours: most of the pattern's average loss made up, up to +3.2 dB, so the slicer is level-matched to bypass)
//      -> [BENT: crush, bleed]
//      -> OUTPUT MODE (Fixed, Efx/Dir, Random, Ping-Pong, Auto, 3D Cross, 3D Rotation)
//   out = direct * (1 - BALANCE) + effect * BALANCE, then LEVEL (+-12 dB), then the footswitch (crossfaded bypass,
//   bit-exact dry once it is off).
// Tempo: the MPC's while it plays (the bar phase follows the song position, so slices land on the grid), else the
// TEMPO knob or the tapped tempo. SPEED plays the bar at half or double speed. SWING delays the off-beat sixteenths.
// BENT: six bends + a step-counter switch, all gated by the Bend master, with their own random generator, so the stock
// path is bit-identical while Bend is Off (and with Bend On and every bend at zero).
//
// Realtime: nothing is allocated in process(); the rings are sized once in the constructor. No transcendental
// functions per sample: tan / pow / exp / sin are per 16-sample control block or on a pattern change.

#pragma once

#include "slice_patterns.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace slz {

constexpr float kPi = 3.14159265358979f;
constexpr int kBlk = 16;                 // control-rate step
constexpr int kRingBits = 18;
constexpr int kRing = 1 << kRingBits;    // samples per channel: 5.4 s at 48 kHz
constexpr int kRingMask = kRing - 1;
constexpr int kMaxSteps = 32;
constexpr int kShiftWin = 2048;          // pitch shifter window (43 ms at 48 kHz)
constexpr int kNumOut = 7;

inline float clamp127(float v) { return v < 0.0f ? 0.0f : (v > 127.0f ? 127.0f : v); }
inline float clampf(float v, float lo, float hi) { return v < lo ? lo : (v > hi ? hi : v); }

// --- parameter maps (shared by the plugin's value text and the tests) -------------------------------------------------
inline float levelDb(float v) { v = clamp127(v); return v <= 64.0f ? (v - 64.0f) / 64.0f * 12.0f : (v - 64.0f) / 63.0f * 12.0f; }
inline float levelGain(float v) { return std::pow(10.0f, levelDb(v) / 20.0f); }
inline float dutyFrac(float d) { return 0.08f + 0.92f * clamp127(d) / 127.0f; }          // share of a step the gate is open
inline float tremSkew(float d) { return 0.1f + 0.8f * clamp127(d) / 127.0f; }            // tremolo: where the peak sits
inline float attackAmt(float a) { return clamp127(a) / 127.0f; }
inline float swingFrac(float s) { return 0.5f + 0.25f * clamp127(s) / 127.0f; }         // 50 % .. 75 %
constexpr float kSpeed[3] = { 0.5f, 1.0f, 2.0f };
inline const char* speedName(int i) { static const char* n[3] = { "Half", "Normal", "Double" }; return n[std::clamp(i, 0, 2)]; }
inline const char* outName(int i)
{
    static const char* n[kNumOut] = { "Fixed", "Efx/Dir", "Random", "Ping-Pong", "Auto", "3D Cross", "3D Rot" };
    return n[std::clamp(i, 0, kNumOut - 1)];
}

struct Settings
{
    float level = 64, balance = 127, tempo = 120, attack = 64, duty = 64;
    int variation = 0, type = 0;
    bool engage = true;
    bool sync = true;
    int speed = 1;
    float swing = 0;
    int outMode = 0;
    bool makeup = true;
    bool tap = false;
    // host tempo, filled in by the plugin each block
    double hostBpm = 0.0;          // > 0 while the MPC plays with a tempo
    bool hostPhaseValid = false;
    double hostPhase = 0.0;        // pattern phase (0..1) at the first sample of this block
    // BENT
    bool bend = false;
    float bSkip = 0, bSmear = 0, bStick = 0, bXtal = 0, bCrush = 0, bBleed = 0;
    int bChip = 0;                 // 0 stock, 1 back (the counter runs backwards), 2 dice (random steps)
};

// --- the step codes -----------------------------------------------------------------------------------------------
enum Code : uint8_t { cPlain, cPitch, cLP, cHP, cBP, cUp, cDown, cRev, cStut, cCrush };

struct Step
{
    bool on = false, start = false, acc = false;
    uint8_t code = cPlain;
    int8_t semis = 0;
    uint8_t pos = 0, len = 1;      // place in its run (a start and its ties) and the run's length, in steps
};

struct Lane
{
    int n = 0;
    Step s[kMaxSteps];
    bool hasFilter = false, hasPitch = false;
};

inline void decode(char ch, Step& st)
{
    st.acc = ch >= 'A' && ch <= 'Z';
    const char c = st.acc ? (char)(ch - 'A' + 'a') : ch;
    st.semis = 0;
    switch (c)
    {
        case 'u': st.code = cPitch; st.semis = 12; break;
        case 'd': st.code = cPitch; st.semis = -12; break;
        case 'f': st.code = cPitch; st.semis = 7; break;
        case 'q': st.code = cPitch; st.semis = 5; break;
        case 'w': st.code = cPitch; st.semis = 19; break;
        case 'l': st.code = cLP; break;
        case 'h': st.code = cHP; break;
        case 'b': st.code = cBP; break;
        case 'a': st.code = cUp; break;
        case 'z': st.code = cDown; break;
        case 'r': st.code = cRev; break;
        case 's': st.code = cStut; break;
        case 'c': st.code = cCrush; break;
        default: st.code = cPlain; break;
    }
}

inline void compileLane(const char* str, Lane& L)
{
    L = Lane();
    if (!str) return;
    int n = 0;
    while (str[n] && n < kMaxSteps) ++n;
    L.n = n;
    for (int i = 0; i < n; ++i)
    {
        Step& st = L.s[i];
        const char ch = str[i];
        if (ch == '.') { st.on = false; continue; }
        if (ch == '-')
        {
            if (i > 0 && L.s[i - 1].on) { st = L.s[i - 1]; st.start = false; st.acc = false; }
            else st.on = false;
            continue;
        }
        st.on = true; st.start = true;
        decode(ch, st);
    }
    // runs: a start and the ties after it
    for (int i = 0; i < n; ++i)
    {
        if (!L.s[i].start) continue;
        int len = 1;
        while (i + len < n && L.s[i + len].on && !L.s[i + len].start) ++len;
        for (int k = 0; k < len; ++k) { L.s[i + k].pos = (uint8_t)k; L.s[i + k].len = (uint8_t)len; }
    }
    for (int i = 0; i < n; ++i)
    {
        if (!L.s[i].on) continue;
        const uint8_t c = L.s[i].code;
        if (c == cLP || c == cHP || c == cBP || c == cUp || c == cDown) L.hasFilter = true;
        if (c == cPitch) L.hasPitch = true;
    }
}

// Where in the bar: step index and fraction, with swing on 8- and 16-step lanes (the off-beat step starts late).
inline void stepAt(double phase, int n, float swing, int& k, float& frac)
{
    const double sp = phase * n;
    k = (int)sp;
    if (k >= n) k = n - 1;
    if (k < 0) k = 0;
    frac = (float)(sp - k);
    if (swing > 0.5001f && (n == 16 || n == 8))
    {
        const double t = sp - 2.0 * (k / 2);          // 0..2 within the pair
        const double split = 2.0 * swing;             // 1.0 (straight) .. 1.5
        const int pair = k / 2;
        if (t < split) { k = pair * 2; frac = (float)(t / split); }
        else { k = pair * 2 + 1; frac = (float)((t - split) / (2.0 - split)); }
    }
}

struct Svf
{
    float ic1 = 0, ic2 = 0, a1 = 1, a2 = 0, a3 = 0, k = 1.4f;
    float lp = 0, bp = 0, hp = 0;
    void set(float fc, float q, float fs)
    {
        fc = clampf(fc, 20.0f, 0.45f * fs);
        const float g = std::tan(kPi * fc / fs);
        k = 1.0f / clampf(q, 0.3f, 12.0f);
        a1 = 1.0f / (1.0f + g * (g + k)); a2 = g * a1; a3 = g * a2;
    }
    void tick(float v0)
    {
        const float v3 = v0 - ic2;
        const float v1 = a1 * ic1 + a2 * v3;
        const float v2 = ic2 + a2 * ic1 + a3 * v3;
        ic1 = 2.0f * v1 - ic1; ic2 = 2.0f * v2 - ic2;
        lp = v2; bp = v1; hp = v0 - k * v1 - v2;
    }
    void clear() { ic1 = ic2 = lp = bp = hp = 0.0f; }
};

// Rnd: xorshift32, the stock and the bent generators are separate instances.
struct Rnd
{
    uint32_t s;
    explicit Rnd(uint32_t seed = 0x1234567u) : s(seed ? seed : 1u) {}
    uint32_t next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return s; }
    float uni() { return (float)(next() >> 8) * (1.0f / 16777216.0f); }      // 0..1
};

// A value that walks to its target in a straight line over a given number of samples.
struct Ramp
{
    float v = 0, tgt = 0, inc = 0; int left = 0;
    void snap(float x) { v = tgt = x; left = 0; inc = 0; }
    void to(float x, int n)
    {
        if (x == tgt && left == 0 && v == x) return;
        tgt = x; left = std::max(1, n); inc = (tgt - v) / (float)left;
    }
    float tick() { if (left > 0) { v += inc; if (--left == 0) v = tgt; } return v; }
};

inline void panGains(float p, float& gl, float& gr)
{
    // equal power, 1.0 at the centre
    const float a = (clampf(p, -1.0f, 1.0f) + 1.0f) * 0.25f * kPi;
    gl = 1.41421356f * std::cos(a); gr = 1.41421356f * std::sin(a);
}

class Engine
{
public:
    Engine()
    {
        ring_[0].assign(kRing, 0.0f); ring_[1].assign(kRing, 0.0f);
        prepare(48000.0f);
    }

    void prepare(float fs)
    {
        fs_ = fs < 8000.0f ? 8000.0f : fs;
        upInc_ = 1.0f / (0.0007f * fs_);
        downInc_ = 1.0f / (0.002f * fs_);
        xfN_ = std::max(16, (int)(0.0013f * fs_));
        reset();
    }

    void reset()
    {
        for (auto& r : ring_) std::fill(r.begin(), r.end(), 0.0f);
        wpos_ = 0;
        phase_ = 0.0; samples_ = 0;
        for (Voice& v : vo_) v.clearState();
        stockRnd_ = Rnd(0x2545F491u); bentRnd_ = Rnd(0x7F4A7C15u);
        engage_.snap(tgtEngage_); first_ = true;
        lastTap_ = s_.tap; tapAt_ = -1; tapBpm_ = 0.0; tapActive_ = false;
        pingSide_ = 1.0f; walk_ = 0.0f; bleedPh_ = 0.0f;
        crushHold_[0] = crushHold_[1] = 0.0f; crushCnt_ = 0;
        behindLp_[0] = behindLp_[1] = 0.0f;
        lastType_ = -1; lastVar_ = -1; makeupKey_[0] = -1.0f;
        oGl_.snap(1.0f); oGr_.snap(1.0f); oBehind_.snap(0.0f);
    }

    void set(const Settings& s)
    {
        const bool wasEngaged = s_.engage;
        const float lastKnob = s_.tempo;
        s_ = s;
        s_.type = std::clamp(s_.type, 0, kNumTypes - 1);
        s_.variation = std::clamp(s_.variation, 0, kNumVars - 1);
        s_.outMode = std::clamp(s_.outMode, 0, kNumOut - 1);
        s_.speed = std::clamp(s_.speed, 0, 2);
        s_.tempo = clampf(s_.tempo, 40.0f, 300.0f);
        tgtEngage_ = s.engage ? 1.0f : 0.0f;

        // tap tempo: every change of the Tap parameter is one tap
        if (!first_ && s.tap != lastTap_)
        {
            const double now = (double)samples_;
            if (tapAt_ >= 0.0)
            {
                const double sec = (now - tapAt_) / fs_;
                if (sec > 0.18 && sec < 1.6)
                {
                    const double b = 60.0 / sec;
                    tapBpm_ = tapActive_ ? 0.5 * (tapBpm_ + b) : b;
                    tapBpm_ = std::clamp(tapBpm_, 40.0, 300.0);
                    tapActive_ = true;
                }
            }
            tapAt_ = now;
        }
        lastTap_ = s.tap;
        if (!first_ && std::fabs(s_.tempo - lastKnob) > 0.25f) tapActive_ = false;   // the knob takes over again

        // the pattern
        if (s_.type != lastType_ || s_.variation != lastVar_)
        {
            const PatDef& p = patDef(s_.type, s_.variation);
            compileLane(p.a, vo_[0].lane);
            compileLane(isDual(s_.type) ? p.b : nullptr, vo_[1].lane);
            vo_[0].pan = s_.type == 2 ? -0.7f : (s_.type == 3 ? -0.2f : 0.0f);
            vo_[1].pan = s_.type == 2 ? 0.7f : 0.2f;
            for (Voice& v : vo_) { v.lastK = -1; v.f[0].clear(); v.f[1].clear(); }
            lastType_ = s_.type; lastVar_ = s_.variation;
        }

        // tempo and the pattern length
        bpm_ = s.hostBpm > 0.0 ? s.hostBpm : (tapActive_ ? tapBpm_ : (double)s_.tempo);
        bpm_ = std::clamp(bpm_, 20.0, 400.0);
        barSamples_ = 4.0 * 60.0 / bpm_ * fs_ / kSpeed[s_.speed];
        if (s.hostPhaseValid) phase_ = s.hostPhase - std::floor(s.hostPhase);
        else if (!wasEngaged && s.engage && !first_) phase_ = 0.0;     // free running: the pattern starts on the switch

        duty_ = dutyFrac(s_.duty);
        att_ = attackAmt(s_.attack);
        swing_ = swingFrac(s_.swing);
        updateMakeup();

        const float lg = levelGain(s_.level);
        if (first_) { engage_.snap(tgtEngage_); makeup_.snap(makeupTgt_); lvl_.snap(lg); first_ = false; }
        else
        {
            engage_.to(tgtEngage_, (int)(0.004f * fs_));
            makeup_.to(makeupTgt_, (int)(0.03f * fs_));
            lvl_.to(lg, (int)(0.02f * fs_));
        }
    }

    // readouts for the screen and the tests
    double bpm() const { return bpm_; }
    bool tapped() const { return tapActive_; }
    double phase() const { return phase_; }
    float makeupGain() const { return makeupTgt_; }
    float gateA() const { return vo_[0].g; }
    int stepA() const { return vo_[0].lastK; }

    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        int i = 0;
        while (i < n)
        {
            const int m = std::min(kBlk, n - i);
            control(m);
            for (int j = 0; j < m; ++j, ++i) sample(inL[i], inR[i], outL[i], outR[i]);
        }
    }

private:
    struct Voice
    {
        Lane lane;
        float pan = 0.0f;
        int lastK = -1;
        Step cur;                  // the step now sounding (after the bends)
        float g = 0.0f;            // gate
        float acc = 0.0f;          // accent envelope
        float accW = 0.0f;
        uint8_t code = cPlain, prevCode = cPlain;
        int8_t semis = 0;
        int xf = 0;                // samples left in a source crossfade
        long run = 0;              // samples since the run started
        double runLen = 1.0;       // its expected length in samples
        uint32_t revStart = 0, stutStart = 0;
        int stutLen = 512, revLen = 1;
        float shPh = 0.0f, shInc = 0.0f;
        float sweepT = 0.0f;
        Svf f[2];
        float gl = 1.0f, gr = 1.0f;
        int cyc = -1;              // tremolo cycle
        void clearState()
        {
            lastK = -1; cur = Step(); g = 0.0f; acc = 0.0f; accW = 0.0f; code = prevCode = cPlain; semis = 0; xf = 0;
            run = 0; runLen = 1.0; revStart = stutStart = 0; shPh = 0.0f; shInc = 0.0f; sweepT = 0.0f;
            f[0].clear(); f[1].clear(); cyc = -1;
        }
    };

    // --- control rate ---------------------------------------------------------------------------------------------
    void control(int m)
    {
        stepSamples_ = barSamples_ / std::max(1, vo_[0].lane.n > 0 ? vo_[0].lane.n : 16);
        const float tau = clampf((float)(0.33 * stepSamples_), 0.004f * fs_, 0.15f * fs_);
        accDecay_ = std::exp(-1.0f / tau);
        for (int v = 0; v < 2; ++v)
        {
            Voice& vc = vo_[v];
            if (vc.lane.hasFilter) filterCoeffs(vc);
            panGains(vc.pan, vc.gl, vc.gr);
        }
        // output mode panning
        const int om = s_.outMode;
        float pan = 0.0f, behind = 0.0f;
        if (om == 2 || om == 3) pan = rpan_;
        else if (om == 4) pan = std::sin(2.0f * kPi * (float)phase_);
        else if (om == 5) { pan = std::sin(2.0f * kPi * (float)phase_); behind = 0.5f - 0.5f * std::cos(4.0f * kPi * (float)phase_); }
        else if (om == 6) { const float th = 2.0f * kPi * (float)phase_; pan = std::sin(th); behind = std::max(0.0f, -std::cos(th)); }
        float gl, gr;
        panGains(pan, gl, gr);
        const int rampN = (om == 2 || om == 3) ? (int)(0.003f * fs_) : m;
        oGl_.to(gl, rampN); oGr_.to(gr, rampN); oBehind_.to(behind, m);
        // BENT, control rate
        if (s_.bend)
        {
            if (s_.bXtal > 0.0f)
            {
                walk_ += (bentRnd_.uni() - 0.5f) * 0.25f;
                walk_ *= 0.995f;
                walk_ = clampf(walk_, -1.0f, 1.0f);
            }
            if (s_.bCrush > 0.0f)
            {
                const float c = s_.bCrush / 127.0f;
                crushStep_ = std::pow(2.0f, -(15.0f - 11.0f * c));
                crushHoldN_ = 1 + (int)(c * 7.0f);
            }
        }
    }

    void filterCoeffs(Voice& vc)
    {
        float fc = 1000.0f, q = 0.707f;
        switch (vc.code)
        {
            case cLP: fc = 520.0f; q = 0.75f; break;
            case cHP: fc = 2000.0f; q = 0.55f; break;      // 'thin': a wide band-pass high up (a plain high-pass spikes on saws)
            case cBP: fc = 1100.0f; q = 1.8f; break;
            case cUp: fc = 160.0f * std::pow(50.0f, vc.sweepT); q = 3.2f; break;
            case cDown: fc = 8000.0f * std::pow(0.02f, vc.sweepT); q = 3.2f; break;
            default: return;
        }
        vc.f[0].set(fc, q, fs_); vc.f[1] = withState(vc.f[1], vc.f[0]);
    }

    static Svf withState(const Svf& st, const Svf& co)
    {
        Svf r = co; r.ic1 = st.ic1; r.ic2 = st.ic2; r.lp = st.lp; r.bp = st.bp; r.hp = st.hp; return r;
    }

    // --- the makeup gain: the pattern's mean power, simulated over one bar (on a change only) --------------------------
    void updateMakeup()
    {
        const float key[6] = { (float)s_.type, (float)s_.variation, s_.duty, s_.attack, s_.swing, s_.makeup ? 1.0f : 0.0f };
        bool same = true;
        for (int i = 0; i < 6; ++i) same = same && key[i] == makeupKey_[i];
        if (same) return;
        for (int i = 0; i < 6; ++i) makeupKey_[i] = key[i];
        if (!s_.makeup) { makeupTgt_ = 1.0f; return; }
        constexpr int N = 512;
        double pw = 0.0;
        const float body = 1.0f - 0.55f * att_;
        if (s_.type == kTremolo)
        {
            const TremDef& t = tremDef(s_.variation);
            for (int j = 0; j < N; ++j)
            {
                const float w = tremW(t.shape, std::fmod((j + 0.5f) / N * t.cycles, 1.0f), tremSkew(s_.duty));
                pw += (double)(w * w);
            }
            pw /= N;
        }
        else
        {
            const float dec = std::exp(-1.0f / std::max(1.0f, 0.33f * (float)N / std::max(1, vo_[0].lane.n)));
            float accs[2] = { 0, 0 };
            int lk[2] = { -1, -1 };
            float pgl[2], pgr[2];
            for (int v = 0; v < 2; ++v) panGains(vo_[v].pan, pgl[v], pgr[v]);
            const bool dual = isDual(s_.type);
            for (int j = 0; j < N; ++j)
            {
                const double ph = (j + 0.5) / N;
                float L = 0.0f, R = 0.0f;
                for (int v = 0; v < (dual ? 2 : 1); ++v)
                {
                    const Lane& ln = vo_[v].lane;
                    if (ln.n <= 0) continue;
                    int k; float fr;
                    stepAt(ph, ln.n, swing_, k, fr);
                    const Step& st = ln.s[k];
                    if (k != lk[v]) { lk[v] = k; if (st.on && st.start) accs[v] = st.acc ? 1.0f : 0.55f; }
                    const bool open = st.on && (st.pos + fr) < (st.len - 1 + duty_);
                    const float gn = open ? body + 0.75f * att_ * accs[v] : 0.0f;
                    accs[v] *= dec;
                    if (dual) { L += gn * pgl[v]; R += gn * pgr[v]; }
                    else { L += gn; R += gn; }
                }
                pw += 0.5 * (double)(L * L + R * R);
            }
            pw /= N;
        }
        makeupTgt_ = pw > 1e-6 ? clampf((float)std::pow(pw, -0.3), 1.0f, 1.45f) : 1.0f;
    }

    static float tremW(int shape, float t, float skew)
    {
        // warp the phase so the peak / edge sits at `skew` (0.5 = symmetric)
        float u = t < skew ? 0.5f * t / skew : 0.5f + 0.5f * (t - skew) / (1.0f - skew);
        switch (shape)
        {
            case kSine:
            {   // cos^2(pi u) = 1 - sin^2(pi u), Bhaskara's sine
                const float y = u * (1.0f - u);
                const float s = 16.0f * y / (5.0f - 4.0f * y);
                return 1.0f - s * s;
            }
            case kTri: return std::fabs(1.0f - 2.0f * u);
            case kSquare: return t < skew ? 1.0f : 0.0f;
            case kSawDown: return 1.0f - u;
            case kSawUp: return u;
            default: return 1.0f;
        }
    }

    // --- a new step of a voice -------------------------------------------------------------------------------------
    void onStep(int v, Voice& vc, int k)
    {
        const Lane& ln = vc.lane;
        Step st = ln.s[k];
        if (s_.bend && s_.bChip > 0)
        {
            const int kk = s_.bChip == 1 ? ln.n - 1 - k : (int)(bentRnd_.uni() * ln.n) % ln.n;
            st = ln.s[kk];
            if (st.on) { st.start = true; st.pos = 0; st.len = 1; }
        }
        if (s_.bend && s_.bSkip > 0.0f && bentRnd_.uni() < s_.bSkip / 127.0f * 0.45f)
        {
            st.on = !st.on;
            if (st.on) { st.start = true; st.pos = 0; st.len = 1; st.code = cPlain; st.acc = false; }
        }
        vc.cur = st;
        if (!(st.on && st.start)) return;
        // a new slice: accent, source, run length
        vc.accW = st.acc ? 1.0f : 0.55f;
        vc.acc = vc.accW;
        vc.run = 0;
        vc.runLen = st.len * stepSamples(vc);
        uint8_t code = st.code;
        if (s_.bend && s_.bStick > 0.0f && bentRnd_.uni() < s_.bStick / 127.0f * 0.6f) code = cStut;
        if (code != vc.code || st.semis != vc.semis)
        {
            const bool pitchToPitch = code == cPitch && vc.code == cPitch;
            if (!pitchToPitch) { vc.prevCode = vc.code; vc.xf = xfN_; }
            vc.code = code;
        }
        vc.semis = st.semis;
        if (code == cPitch)
        {
            const float ratio = std::pow(2.0f, st.semis / 12.0f);
            vc.shInc = (1.0f - ratio) / (float)kShiftWin;
        }
        if (code == cRev) { vc.revStart = wpos_; vc.revLen = std::max(64, std::min((int)vc.runLen, kRing / 2 - 64)); }
        if (code == cStut)
        {
            vc.stutLen = std::max(64, std::min((int)(stepSamples(vc) * 0.5), kRing / 4));
            vc.stutStart = (uint32_t)(wpos_ - (uint32_t)vc.stutLen) & kRingMask;
        }
        if (code == cUp || code == cDown) { vc.sweepT = 0.0f; filterCoeffs(vc); }
        else if (code == cLP || code == cHP || code == cBP) filterCoeffs(vc);
        if (v == 0)
        {   // output mode events happen on voice A's slices
            if (s_.outMode == 2) { const float r = stockRnd_.uni(); rpan_ = r < 0.333f ? -1.0f : (r < 0.667f ? 0.0f : 1.0f); }
            else if (s_.outMode == 3) { pingSide_ = -pingSide_; rpan_ = pingSide_; }
        }
    }

    double stepSamples(const Voice& vc) const { return barSamples_ / std::max(1, vc.lane.n); }

    float ringRead(int c, float d) const
    {
        // fractional delay behind the write head (d >= 1)
        const int di = (int)d;
        const float fr = d - (float)di;
        const float a = ring_[c][(wpos_ - (uint32_t)di) & kRingMask];
        const float b = ring_[c][(wpos_ - (uint32_t)di - 1u) & kRingMask];
        return a + (b - a) * fr;
    }

    float source(const Voice& vc, uint8_t code, int c, float x) const
    {
        switch (code)
        {
            case cPitch:
            {
                const float p1 = vc.shPh;
                float p2 = p1 + 0.5f; if (p2 >= 1.0f) p2 -= 1.0f;
                const float w1 = 1.0f - std::fabs(2.0f * p1 - 1.0f);
                const float w2 = 1.0f - std::fabs(2.0f * p2 - 1.0f);
                return w1 * ringRead(c, 4.0f + p1 * kShiftWin) + w2 * ringRead(c, 4.0f + p2 * kShiftWin);
            }
            case cLP: case cUp: case cDown: return vc.f[c].lp;
            case cHP: return 1.05f * vc.f[c].k * vc.f[c].bp;
            case cBP: return 1.2f * vc.f[c].k * vc.f[c].bp;      // k = 1/Q: unity at the centre, then a little lift
            case cRev:
            {
                const long k = vc.run % vc.revLen;
                return ring_[c][(vc.revStart - 1u - (uint32_t)k) & kRingMask];
            }
            case cStut:
            {
                const int mm = (int)(vc.run % vc.stutLen);
                const float ramp = 0.001f * fs_;
                const float w = std::min(1.0f, std::min((float)mm, (float)(vc.stutLen - mm)) / ramp);
                return w * ring_[c][(vc.stutStart + (uint32_t)mm) & kRingMask];
            }
            case cCrush:
            {
                const float q = 1.0f / 16.0f;
                return (float)(int)(x / q) * q;
            }
            default: return x;
        }
    }

    // one voice, one sample: returns its gain (gate x accent) and writes its source for both channels
    float voiceTick(int v, Voice& vc, double ph, float x0, float x1, float& s0, float& s1)
    {
        float gate;
        if (s_.type == kTremolo)
        {
            const TremDef& t = tremDef(s_.variation);
            const double cp = ph * t.cycles;
            const int cyc = (int)cp;
            if (cyc != vc.cyc) { vc.cyc = cyc; vc.acc = 1.0f; }
            const float target = tremW(t.shape, (float)(cp - cyc), tremSkew(s_.duty));
            // slew-limit (square and saw edges)
            if (target > vc.g) vc.g = std::min(target, vc.g + upInc_);
            else vc.g = std::max(target, vc.g - downInc_);
            gate = vc.g;
            s0 = x0; s1 = x1;
            const float body = 1.0f - 0.55f * att_;
            const float out = gate * (body + 0.75f * att_ * vc.acc);
            vc.acc *= accDecay_;
            return out;
        }
        const Lane& ln = vc.lane;
        if (ln.n <= 0) { s0 = s1 = 0.0f; return 0.0f; }
        int k; float fr;
        stepAt(ph, ln.n, swing_, k, fr);
        if (k != vc.lastK) { vc.lastK = k; onStep(v, vc, k); }
        const Step& st = vc.cur;
        const bool open = st.on && (st.pos + fr) < (st.len - 1 + duty_);
        float gFloor = 0.0f, down = downInc_;
        if (s_.bend && s_.bSmear > 0.0f)
        {
            const float sm = s_.bSmear / 127.0f;
            gFloor = 0.3f * sm;
            down = downInc_ / (1.0f + 60.0f * sm);
        }
        if (open) vc.g = std::min(1.0f, vc.g + upInc_);
        else vc.g = std::max(gFloor, vc.g - down);
        if (vc.code == cUp || vc.code == cDown) vc.sweepT = clampf((float)(vc.run / std::max(1.0, vc.runLen)), 0.0f, 1.0f);

        // the source, crossfaded from the previous code
        if (ln.hasFilter) { vc.f[0].tick(x0); vc.f[1].tick(x1); }
        float a0 = source(vc, vc.code, 0, x0), a1 = source(vc, vc.code, 1, x1);
        if (vc.xf > 0)
        {
            const float t = (float)vc.xf / (float)xfN_;      // 1 -> 0
            a0 += (source(vc, vc.prevCode, 0, x0) - a0) * t;
            a1 += (source(vc, vc.prevCode, 1, x1) - a1) * t;
            --vc.xf;
        }
        if (vc.code == cPitch || (vc.xf > 0 && vc.prevCode == cPitch))
        {
            vc.shPh += vc.shInc;
            if (vc.shPh >= 1.0f) vc.shPh -= 1.0f;
            if (vc.shPh < 0.0f) vc.shPh += 1.0f;
        }
        ++vc.run;
        s0 = a0; s1 = a1;
        const float body = 1.0f - 0.55f * att_;
        const float out = vc.g * (body + 0.75f * att_ * vc.acc);
        vc.acc *= accDecay_;
        return out;
    }

    void sample(float xl, float xr, float& yl, float& yr)
    {
        if (!std::isfinite(xl)) xl = 0.0f;
        if (!std::isfinite(xr)) xr = 0.0f;
        ring_[0][wpos_] = xl; ring_[1][wpos_] = xr;

        double ph = phase_;
        if (s_.bend && s_.bXtal > 0.0f)
        {
            ph += (double)(s_.bXtal / 127.0f * 0.04f * walk_);
            ph -= std::floor(ph);
        }

        float fl = 0.0f, fr = 0.0f;
        const bool dual = isDual(s_.type);
        float gA = 0.0f;
        {
            float s0, s1;
            const float g = voiceTick(0, vo_[0], ph, xl, xr, s0, s1);
            gA = vo_[0].g;
            if (dual) { const float mono = 0.5f * (s0 + s1) * g; fl += mono * vo_[0].gl; fr += mono * vo_[0].gr; }
            else { fl += s0 * g; fr += s1 * g; }
        }
        if (dual)
        {
            float s0, s1;
            const float g = voiceTick(1, vo_[1], ph, xl, xr, s0, s1);
            const float mono = 0.5f * (s0 + s1) * g;
            fl += mono * vo_[1].gl; fr += mono * vo_[1].gr;
            gA = std::max(gA, vo_[1].g);
        }
        const float mk = makeup_.tick();
        fl *= mk; fr *= mk;

        if (s_.bend)
        {
            if (s_.bBleed > 0.0f)
            {   // the VCA leaks: the gaps carry a buzzing ghost of the input
                bleedPh_ += 330.0f / fs_;
                if (bleedPh_ >= 1.0f) bleedPh_ -= 1.0f;
                const float sq = bleedPh_ < 0.5f ? 1.0f : -1.0f;
                const float leak = (1.0f - gA) * s_.bBleed / 127.0f * 0.4f * sq;
                fl += xl * leak; fr += xr * leak;
            }
            if (s_.bCrush > 0.0f)
            {
                if (crushCnt_ <= 0)
                {
                    crushHold_[0] = (float)(int)(fl / crushStep_) * crushStep_;
                    crushHold_[1] = (float)(int)(fr / crushStep_) * crushStep_;
                    crushCnt_ = crushHoldN_;
                }
                --crushCnt_;
                fl = crushHold_[0]; fr = crushHold_[1];
            }
        }

        // output mode
        const float ogl = oGl_.tick(), ogr = oGr_.tick(), beh = oBehind_.tick();
        const float bal = clamp127(s_.balance) / 127.0f;
        float ol, orr;
        if (s_.outMode == 1)
        {   // Efx/Dir: effect on the left, direct on the right
            ol = 0.5f * (fl + fr);
            orr = 0.5f * (xl + xr);
        }
        else
        {
            if (s_.outMode >= 2)
            {
                float mono = 0.5f * (fl + fr);
                if (s_.outMode >= 5)
                {   // "behind the head": darker and a little quieter
                    behindLp_[0] += (mono - behindLp_[0]) * 0.12f;
                    mono += (behindLp_[0] - mono) * beh * 0.8f;
                    mono *= 1.0f - 0.25f * beh;
                }
                fl = mono * ogl; fr = mono * ogr;
            }
            ol = xl * (1.0f - bal) + fl * bal;
            orr = xr * (1.0f - bal) + fr * bal;
        }
        const float lvl = lvl_.tick();
        ol *= lvl; orr *= lvl;

        const float e = engage_.tick();
        if (e <= 0.0f) { yl = xl; yr = xr; }
        else if (e >= 1.0f) { yl = ol; yr = orr; }
        else { yl = xl + (ol - xl) * e; yr = xr + (orr - xr) * e; }

        wpos_ = (wpos_ + 1u) & kRingMask;
        ++samples_;
        phase_ += 1.0 / barSamples_;
        if (phase_ >= 1.0) phase_ -= 1.0;
    }

    Settings s_;
    float fs_ = 48000.0f;
    std::vector<float> ring_[2];
    uint32_t wpos_ = 0;
    double phase_ = 0.0;
    double samples_ = 0.0;
    double bpm_ = 120.0, barSamples_ = 96000.0, stepSamples_ = 6000.0;
    float upInc_ = 0.03f, downInc_ = 0.01f;
    int xfN_ = 64;
    float duty_ = 0.55f, att_ = 0.5f, swing_ = 0.5f;
    float accDecay_ = 0.999f;
    Voice vo_[2];
    Rnd stockRnd_{ 0x2545F491u }, bentRnd_{ 0x7F4A7C15u };
    float rpan_ = 0.0f, pingSide_ = 1.0f;
    Ramp oGl_, oGr_, oBehind_, engage_, makeup_, lvl_;
    float tgtEngage_ = 1.0f, makeupTgt_ = 1.0f, makeupKey_[6] = { -1, -1, -1, -1, -1, -1 };
    bool first_ = true;
    int lastType_ = -1, lastVar_ = -1;
    // tap
    bool lastTap_ = false, tapActive_ = false;
    double tapAt_ = -1.0, tapBpm_ = 0.0;
    // bends
    float walk_ = 0.0f, bleedPh_ = 0.0f;
    float crushStep_ = 1.0f / 16384.0f; int crushHoldN_ = 1;
    float crushHold_[2] = { 0, 0 }; int crushCnt_ = 0;
    float behindLp_[2] = { 0, 0 };
};

}  // namespace slz
