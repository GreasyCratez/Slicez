// dsp_test.cpp - Slicez engine tests. Built and run by tools/run_tests.py (exit code = number of failures).
//
// SPDX-License-Identifier: MIT

#include "slice_engine.h"
#include "slice_map.h"
#include "slice_params.h"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <memory>
#include <random>
#include <vector>

using namespace szp;

static int gFail = 0;
static void check(bool ok, const char* what)
{
    std::printf("%s  %s\n", ok ? "PASS" : "FAIL", what);
    if (!ok) ++gFail;
}

constexpr float FS = 48000.0f;

static std::vector<float> defaults()
{
    std::vector<float> v(kNumParams);
    for (int i = 0; i < kNumParams; ++i) v[(size_t)i] = kDef[i];
    v[kSync] = 0;      // offline: free tempo unless a test says otherwise
    return v;
}

static void sawIn(std::vector<float>& L, std::vector<float>& R, int n, float amp = 0.5f)
{
    L.resize((size_t)n); R.resize((size_t)n);
    for (int i = 0; i < n; ++i)
    {
        const double t = i / (double)FS;
        double s = 0.0;
        for (double f : { 110.0, 138.6, 164.8 }) s += 2.0 * std::fmod(t * f, 1.0) - 1.0;
        L[(size_t)i] = (float)(amp * s / 3.0);
        R[(size_t)i] = (float)(amp * s / 3.0 * 0.9);
    }
}

static void sineIn(std::vector<float>& L, std::vector<float>& R, int n, float f, float amp = 0.5f)
{
    L.resize((size_t)n); R.resize((size_t)n);
    for (int i = 0; i < n; ++i) L[(size_t)i] = R[(size_t)i] = amp * (float)std::sin(2.0 * 3.14159265358979 * f * i / FS);
}

// Render with fixed settings; block size 128. hostPhase < 0 = free running.
static void render(const std::vector<float>& v, const std::vector<float>& inL, const std::vector<float>& inR,
                   std::vector<float>& oL, std::vector<float>& oR, double hostBpm = 0.0, double startPhase = -1.0,
                   int block = 128)
{
    auto e = std::make_unique<slz::Engine>();
    e->prepare(FS);
    const int n = (int)inL.size();
    oL.assign((size_t)n, 0.0f); oR.assign((size_t)n, 0.0f);
    slz::Settings s = toSettings(v.data());
    for (int i = 0; i < n; i += block)
    {
        const int m = std::min(block, n - i);
        s.hostBpm = hostBpm;
        if (startPhase >= 0.0 && hostBpm > 0.0)
        {
            const double bar = 4.0 * 60.0 / hostBpm * FS / slz::kSpeed[s.speed];
            double ph = startPhase + i / bar;
            s.hostPhaseValid = true; s.hostPhase = ph - std::floor(ph);
        }
        e->set(s);
        e->process(inL.data() + i, inR.data() + i, oL.data() + i, oR.data() + i, m);
    }
}

static double rms(const std::vector<float>& x, size_t a, size_t b)
{
    double s = 0.0;
    for (size_t i = a; i < b && i < x.size(); ++i) s += (double)x[i] * x[i];
    return std::sqrt(s / std::max<size_t>(1, b - a));
}

static double peak(const std::vector<float>& x)
{
    double p = 0.0;
    for (float s : x) p = std::max(p, (double)std::fabs(s));
    return p;
}

static bool finite(const std::vector<float>& x)
{
    for (float s : x) if (!std::isfinite(s)) return false;
    return true;
}

// largest sample-to-sample move of y over that of x (a step reads 15..130, a proper fade under 3)
static double jumpRatio(const std::vector<float>& y, const std::vector<float>& x, size_t from)
{
    double dy = 0.0, dx = 0.0;
    for (size_t i = from + 1; i < y.size(); ++i)
    {
        dy = std::max(dy, (double)std::fabs(y[i] - y[i - 1]));
        dx = std::max(dx, (double)std::fabs(x[i] - x[i - 1]));
    }
    return dy / std::max(1e-9, dx);
}

static int zeroCrossings(const std::vector<float>& x, size_t a, size_t b)
{
    int z = 0;
    for (size_t i = a + 1; i < b; ++i) if ((x[i - 1] < 0.0f) != (x[i] < 0.0f)) ++z;
    return z;
}

static void testBypass()
{
    std::vector<float> L, R, oL, oR;
    sawIn(L, R, 48000);
    auto v = defaults();
    v[kEngage] = 0;
    render(v, L, R, oL, oR);
    bool same = true;
    for (size_t i = 0; i < L.size(); ++i) same = same && oL[i] == L[i] && oR[i] == R[i];
    check(same, "bypass (Engage off) is bit-exact dry");
}

static void testBendOff()
{
    std::vector<float> L, R;
    sawIn(L, R, 96000);
    std::mt19937 rng(7);
    bool allSame = true, onZeroSame = true;
    for (int type = 0; type < slz::kNumTypes; ++type)
        for (int out = 0; out < slz::kNumOut; out += 3)
        {
            auto a = defaults();
            a[kType] = (float)type; a[kVariation] = (float)(type * 3 % 11); a[kOutMode] = (float)out;
            a[kBalance] = 100; a[kSwing] = 40;
            auto b = a;
            for (int k = kBSkip; k <= kBBleed; ++k) b[k] = (float)(rng() % 128);
            b[kBChip] = (float)(rng() % 3);
            b[kBend] = 0;
            auto c = a;
            c[kBend] = 1;   // on, every bend at zero
            std::vector<float> aL, aR, bL, bR, cL, cR;
            render(a, L, R, aL, aR);
            render(b, L, R, bL, bR);
            render(c, L, R, cL, cR);
            for (size_t i = 0; i < L.size(); ++i)
            {
                allSame = allSame && aL[i] == bL[i] && aR[i] == bR[i];
                onZeroSame = onZeroSame && aL[i] == cL[i] && aR[i] == cR[i];
            }
        }
    check(allSame, "Bend Off: bit-identical whatever the bend knobs say (every type, 3 output modes)");
    check(onZeroSame, "Bend On with every bend at zero: bit-identical to stock");
}

static void testGateTiming()
{
    // Single 1, variation 2 = X.x.X.x. ... : sixteenths 1, 3, 5 ... open; 120 BPM -> a step is 6000 samples
    std::vector<float> L(96000, 0.5f), R(96000, 0.5f), oL, oR;
    auto v = defaults();
    v[kType] = 0; v[kVariation] = 1; v[kDuty] = 64; v[kAttack] = 0; v[kMakeup] = 0;
    render(v, L, R, oL, oR);
    const double open = rms(oL, 600, 2400), shut = rms(oL, 4800, 5800), open2 = rms(oL, 12600, 14400);
    std::printf("      step 1 open %.3f, its gap %.4f, step 3 %.3f\n", open, shut, open2);
    check(open > 0.45 && shut < 0.002 && open2 > 0.45, "gate opens on the pattern's steps and closes between them");
    // duty: at 64 the gate is open for 54 % of the step
    int len = 0;
    for (int i = 0; i < 6000; ++i) if (oL[(size_t)i] > 0.25f) ++len;
    const double frac = len / 6000.0;
    std::printf("      open for %.1f %% of the step (duty %.0f %%)\n", frac * 100.0, slz::dutyFrac(64) * 100.0);
    check(std::fabs(frac - slz::dutyFrac(64)) < 0.03, "duty sets the open share of each step");
}

static void testSync()
{
    // the MPC's bar decides the step: start at half a bar -> step 9 (an X) is open at once
    std::vector<float> L(24000, 0.5f), R(24000, 0.5f), oL, oR;
    auto v = defaults();
    v[kSync] = 1; v[kType] = 0; v[kVariation] = 1; v[kAttack] = 0; v[kMakeup] = 0;
    render(v, L, R, oL, oR, 90.0, 0.5);
    // 90 BPM: a sixteenth is 8000 samples; at phase .5 the step (index 8) is open for the first ~4300 samples
    const double a = rms(oL, 200, 3000), b = rms(oL, 5500, 7800), c = rms(oL, 16200, 19000);
    std::printf("      synced at 90 BPM: %.3f / %.4f / %.3f\n", a, b, c);
    check(a > 0.45 && b < 0.002 && c > 0.45, "follows the MPC's tempo and bar position");
    // Speed Half: the same phase spans twice the time
    auto h = v; h[kSpeed] = 0;
    render(h, L, R, oL, oR, 90.0, 0.5);
    const double d = rms(oL, 200, 8000), e = rms(oL, 11000, 15500);
    check(d > 0.45 && e < 0.002, "Speed Half doubles the step length");
}

static void testClicks()
{
    std::vector<float> L, R, oL, oR;
    sineIn(L, R, 192000, 440.0f);
    struct C { int type, var; float duty; const char* what; };
    const C cs[] = {
        { 0, 0, 64, "Single 1-1 (sixteenths)" }, { 0, 2, 127, "Single 1-3 legato ties" }, { 5, 5, 127, "Harmonic 6-6 legato pitch" },
        { 6, 5, 127, "SFX 7-6 legato filters" }, { 7, 3, 110, "SFX 8-4 reverse" }, { 7, 1, 100, "SFX 8-2 stutter" },
        { 4, 4, 64, "Tremolo 5-5 square" }, { 4, 6, 64, "Tremolo 5-7 saw" }, { 3, 6, 90, "Dual 4-7 sweeps" },
    };
    for (const C& c : cs)
    {
        auto v = defaults();
        v[kType] = (float)c.type; v[kVariation] = (float)c.var; v[kDuty] = c.duty; v[kAttack] = 0; v[kMakeup] = 0;
        render(v, L, R, oL, oR);
        const double j = jumpRatio(oL, L, 4800);
        char msg[160];
        std::snprintf(msg, sizeof msg, "no clicks: %s, worst step %.2f x the sine's own (< 4)", c.what, j);
        check(j < 4.0, msg);
    }
    // Random output mode moves the pan between slices: no step either
    auto v = defaults();
    v[kOutMode] = 2; v[kVariation] = 0; v[kDuty] = 127; v[kAttack] = 0;
    render(v, L, R, oL, oR);
    char msg[120];
    std::snprintf(msg, sizeof msg, "no clicks: Random pan, legato, worst %.2f", std::max(jumpRatio(oL, L, 4800), jumpRatio(oR, R, 4800)));
    check(std::max(jumpRatio(oL, L, 4800), jumpRatio(oR, R, 4800)) < 4.0, msg);
}

static void testPitch()
{
    // Harmonic 6-1 = XuXu...: steps alternate unison and an octave up; a 200 Hz sine, 120 BPM, legato
    std::vector<float> L, R, oL, oR;
    sineIn(L, R, 96000, 200.0f);
    auto v = defaults();
    v[kType] = 5; v[kVariation] = 0; v[kDuty] = 127; v[kAttack] = 0;
    render(v, L, R, oL, oR);
    // second bar of steps 0 (unison) and 1 (octave up): each 6000 samples; use the middle 4000
    const int z0 = zeroCrossings(oL, 1000, 5000), z1 = zeroCrossings(oL, 7000, 11000);
    std::printf("      zero crossings unison %d, octave step %d (ratio %.2f)\n", z0, z1, z1 / (double)std::max(1, z0));
    check(z1 > 1.85 * z0 && z1 < 2.15 * z0, "Harmonic: the u step plays an octave up");
}

static void testTremolo()
{
    std::vector<float> L(96000, 0.5f), R(96000, 0.5f), oL, oR;
    auto v = defaults();
    v[kType] = 4; v[kVariation] = 4; v[kAttack] = 0; v[kMakeup] = 0;   // square, 8 a bar: 12000-sample cycles
    render(v, L, R, oL, oR);
    const double hi = rms(oL, 12000 + 1000, 12000 + 5000), lo = rms(oL, 12000 + 7000, 12000 + 11000);
    std::printf("      square tremolo: on %.3f, off %.4f\n", hi, lo);
    check(hi > 0.45 && lo < 0.002, "Tremolo square gates fully, 8 times a bar");
}

static void testTap()
{
    auto e = std::make_unique<slz::Engine>();
    e->prepare(FS);
    auto v = defaults();
    v[kTempo] = 90;
    slz::Settings s = toSettings(v.data());
    std::vector<float> in(128, 0.0f), out(128);
    bool tap = false;
    for (int blk = 0; blk < 1500; ++blk)          // 4 s; a tap every 0.4 s = 150 BPM
    {
        if (blk > 0 && blk % 150 == 0 && blk <= 600) tap = !tap;
        s.tap = tap;
        e->set(s);
        e->process(in.data(), in.data(), out.data(), out.data(), 128);
    }
    std::printf("      tapped tempo %.1f BPM\n", e->bpm());
    check(e->tapped() && std::fabs(e->bpm() - 150.0) < 3.0, "tap tempo: four taps 0.4 s apart give 150 BPM");
    s.tempo = 100;
    e->set(s);
    check(!e->tapped() && std::fabs(e->bpm() - 100.0) < 0.01, "turning TEMPO takes over from the tapped tempo");
}

static void testPrograms()
{
    std::vector<float> L, R, oL, oR;
    sawIn(L, R, 4 * 48000);
    const double inRms = rms(L, 0, L.size());
    int n = 0;
    for (const ProgDef& pd : programs())
    {
        auto v = defaults();
        for (const KV& x : pd.kv) v[(size_t)x.p] = x.v;
        v[kSync] = 0;
        render(v, L, R, oL, oR);
        const double p = std::max(peak(oL), peak(oR));
        const double r = std::sqrt(0.5 * (rms(oL, 0, oL.size()) * rms(oL, 0, oL.size()) + rms(oR, 0, oR.size()) * rms(oR, 0, oR.size())));
        const double db = 20.0 * std::log10(r / inRms + 1e-12);
        char msg[160];
        std::snprintf(msg, sizeof msg, "program %-22s finite, peak %.2f < 1, rms %+.1f dB vs input (-7 .. +4)", pd.name, p, db);
        check(finite(oL) && finite(oR) && p < 1.0 && db > -7.0 && db < 4.0, msg);
        ++n;
    }
    std::printf("      %d programs\n", n);
}

static void testFuzz()
{
    std::mt19937 rng(1234);
    auto e = std::make_unique<slz::Engine>();
    e->prepare(FS);
    std::vector<float> L, R;
    sawIn(L, R, 30 * 48000, 0.8f);
    std::vector<float> oL(L.size()), oR(R.size());
    auto v = defaults();
    size_t i = 0;
    double pk = 0.0;
    bool fin = true;
    while (i < L.size())
    {
        const int m = std::min<int>(32 + (int)(rng() % 481), (int)(L.size() - i));
        for (int k = 0; k < kNumParams; ++k)
        {
            if (rng() % 6 != 0) continue;
            if (k == kTempo) v[(size_t)k] = 40.0f + (float)(rng() % 261);
            else if (k == kVariation) v[(size_t)k] = (float)(rng() % 11);
            else if (k == kType) v[(size_t)k] = (float)(rng() % 8);
            else if (k == kSpeed || k == kBChip) v[(size_t)k] = (float)(rng() % 3);
            else if (k == kOutMode) v[(size_t)k] = (float)(rng() % 7);
            else if (k == kEngage || k == kSync || k == kMakeup || k == kTap || k == kBend) v[(size_t)k] = (float)(rng() % 2);
            else v[(size_t)k] = (float)(rng() % 128);
        }
        slz::Settings s = toSettings(v.data());
        if (rng() % 2) { s.hostBpm = 60.0 + rng() % 120; s.hostPhaseValid = true; s.hostPhase = (rng() % 1000) / 1000.0; }
        e->set(s);
        e->process(L.data() + i, R.data() + i, oL.data() + i, oR.data() + i, m);
        for (int k = 0; k < m; ++k)
        {
            fin = fin && std::isfinite(oL[i + k]) && std::isfinite(oR[i + k]);
            pk = std::max(pk, (double)std::max(std::fabs(oL[i + k]), std::fabs(oR[i + k])));
        }
        i += (size_t)m;
    }
    char msg[120];
    std::snprintf(msg, sizeof msg, "fuzz: 30 s of random settings and block sizes: finite, peak %.2f < 8 (Level reaches +12 dB)", pk);
    check(fin && pk < 8.0, msg);
}

static void testCpu()
{
    std::vector<float> L, R, oL, oR;
    sawIn(L, R, 20 * 48000);
    auto v = defaults();
    v[kType] = 3; v[kVariation] = 0; v[kOutMode] = 6;     // Dual 4 with an octave lane, 3D rotation: the heaviest path
    const auto t0 = std::chrono::steady_clock::now();
    render(v, L, R, oL, oR);
    const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    std::printf("      CPU: 20 s of audio in %.3f s (%.0f x real time on this PC, heaviest type)\n", sec, 20.0 / sec);
    check(sec < 2.0, "CPU: comfortably faster than real time");
}

int main()
{
    testBypass();
    testBendOff();
    testGateTiming();
    testSync();
    testClicks();
    testPitch();
    testTremolo();
    testTap();
    testPrograms();
    testFuzz();
    testCpu();
    std::printf("\n%s: %d failure(s)\n", gFail ? "FAILED" : "ALL PASS", gFail);
    return gFail;
}
