// Slicez.cpp - Slicez: a pattern slicer (a tempo-locked audio gate in one-bar patterns) insert effect for standalone
// MPCs, modelled on the SL-2 Slicer pedal.
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/slice_engine.h (signal flow in its header), the 88 patterns in src/slice_patterns.h, the
// parameter list in src/slice_params.h, the defaults / settings map / factory programs in src/slice_map.h (shared with
// the tests). This file feeds the engine, follows the MPC's tempo and bar, and formats the values for the screen.
//
// Threads (the MoodRing 0.1.3 way): Slicez never calls the host, never writes its own parameters and starts no
// threads. prepare() / reset() can arrive on the UI thread while process() runs (host contract), so they only raise a
// flag and the engine is reset at the start of the next block, on the audio thread. The CHECK lamp is drawn by the
// skin straight from the Engage parameter.
//
// MIDI: the MPC gives effects no MIDI, so the tempo comes from the MPC's transport instead of MIDI clock.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "slice_engine.h"
#include "slice_map.h"
#include "slice_params.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

using namespace szp;

class Slicez : public mpc::Plugin
{
public:
    Slicez() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto knob = [&](const char* id, const char* name, int idx) { addParam(floatParam(id, name, 0.0f, 127.0f, kDef[idx], "", 0)); };
        auto sw = [&](const char* id, const char* name, int idx) { addParam(boolParam(id, name, kDef[idx] >= 0.5f)); };
        knob("level", "Level", kLevel);
        // the pedal face
        knob("balance", "Balance", kBalance);
        addParam(floatParam("tempo", "Tempo", 40.0f, 300.0f, kDef[kTempo], "", 0));
        knob("attack", "Attack", kAttack);
        knob("duty", "Duty", kDuty);
        addParam(choiceParam("variation", "Variation", { "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11" }, (int)kDef[kVariation]));
        addParam(choiceParam("type", "Type", { "Single 1", "Single 2", "Dual 3", "Dual 4", "Tremolo 5", "Harmonic 6", "SFX 7", "SFX 8" }, (int)kDef[kType]));
        sw("engage", "Engage", kEngage);
        // ours / the pedal's hidden settings
        sw("sync", "Sync", kSync);
        addParam(choiceParam("speed", "Speed", { "Half", "Normal", "Double" }, (int)kDef[kSpeed]));
        knob("swing", "Swing", kSwing);
        addParam(choiceParam("output", "Output", { "Fixed", "Efx/Dir", "Random", "Ping-Pong", "Auto", "3D Cross", "3D Rot" }, (int)kDef[kOutMode]));
        sw("makeup", "Makeup", kMakeup);
        sw("tap", "Tap", kTap);
        // BENT page: circuit bends on the slicer's board. Plugin-only; inert while Bend is down.
        knob("b_skip", "Skip", kBSkip);       // a lifted address line on the pattern ROM: steps drop out or sneak in
        knob("b_smear", "Smear", kBSmear);    // a fat cap on the VCA: slices smear, the gate never shuts
        knob("b_stick", "Stick", kBStick);    // a stuck bit on the step counter: slices stutter
        knob("b_xtal", "Xtal", kBXtal);       // a pot on the clock crystal: the grid drifts
        knob("b_crush", "Crush", kBCrush);    // the DAC's low bits cut
        knob("b_bleed", "Bleed", kBBleed);    // the VCA leaks the clock buzz into the gaps
        addParam(choiceParam("b_chip", "Chip", { "Stock", "Back", "Dice" }, 0));   // the step counter's firmware
        addParam(boolParam("b_bend", "Bend", false));                              // the master toggle: down = stock
        if (numParams() != kNumParams) mpc::log("Slicez: parameter count mismatch");
        addPrograms();
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { fs_ = newFs; engine_.prepare((float)fs_); resetPending_.store(false); }
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) engine_.reset();

        float v[kNumParams];
        for (int i = 0; i < kNumParams; ++i) v[i] = param(i).toPlain(getNormalised(i));
        slz::Settings s = toSettings(v);
        // tempo and bar: the MPC's while it plays, else the knob (or the tapped tempo)
        const mpc::Transport& t = ctx.transport;
        if (s.sync && t.playing && t.tempoValid && t.bpm > 1.0)
        {
            s.hostBpm = std::clamp(t.bpm, 20.0, 400.0);
            if (t.ppqValid)
            {
                const double num = t.timeSigNumerator > 0 ? t.timeSigNumerator : 4;
                const double den = t.timeSigDenominator > 0 ? t.timeSigDenominator : 4;
                const double lenQ = num * 4.0 / den / slz::kSpeed[std::clamp(s.speed, 0, 2)];
                double pos = std::fmod(t.ppqPos, lenQ);
                if (pos < 0.0) pos += lenQ;
                s.hostPhaseValid = true;
                s.hostPhase = pos / lenQ;
            }
        }
        engine_.set(s);
        hostBpm_.store((float)s.hostBpm, std::memory_order_relaxed);
        shownBpm_.store((float)engine_.bpm(), std::memory_order_relaxed);
        tapped_.store(engine_.tapped(), std::memory_order_relaxed);

        const int n = ctx.numFrames;
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_.process(inL, inR, outL, outR, n);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[40];
        const int iv = (int)std::lround(v);
        auto pct = [&](float x) { std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(x / 127.0f * 100.0f)); return std::string(buf); };
        switch (index)
        {
            case kLevel:
                std::snprintf(buf, sizeof buf, "%+.1f dB", (double)slz::levelDb(v)); out = buf; return true;
            case kBalance:
            {
                const int e = (int)std::lround(slz::clamp127(v) / 127.0f * 100.0f);
                if (e >= 100) out = "Effect";
                else if (e <= 0) out = "Direct";
                else { std::snprintf(buf, sizeof buf, "E %d : D %d", e, 100 - e); out = buf; }
                return true;
            }
            case kTempo:
            {
                if (hostBpm_.load(std::memory_order_relaxed) > 0.0f)
                    std::snprintf(buf, sizeof buf, "MPC %.0f", (double)hostBpm_.load(std::memory_order_relaxed));
                else if (tapped_.load(std::memory_order_relaxed))
                    std::snprintf(buf, sizeof buf, "Tap %.0f", (double)shownBpm_.load(std::memory_order_relaxed));
                else std::snprintf(buf, sizeof buf, "%.0f BPM", (double)v);
                out = buf; return true;
            }
            case kAttack: case kBSkip: case kBSmear: case kBStick: case kBXtal: case kBCrush: case kBBleed:
                if (index != kAttack && iv <= 0) { out = "Off"; return true; }
                out = pct(v); return true;
            case kDuty:
                std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(slz::dutyFrac(v) * 100.0f)); out = buf; return true;
            case kSwing:
                std::snprintf(buf, sizeof buf, "%.1f %%", (double)(slz::swingFrac(v) * 100.0f)); out = buf; return true;
            default: break;
        }
        if (index < kNumParams && param(index).kind == mpc::Param::Kind::Float)
        {
            std::snprintf(buf, sizeof buf, "%d", iv);
            out = buf; return true;
        }
        return false;
    }

private:
    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Slicez";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('S', 'l', 'c', 'z');   // == "uid" in plugin.json
        i.version = 1020;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;
        i.wantsMidi = false;
        i.tailSamples = 0;
        return i;
    }

    void addPrograms()
    {
        for (const ProgDef& pd : programs())
        {
            std::vector<float> v((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) v[(size_t)i] = param(i).def;
            for (const KV& x : pd.kv) v[(size_t)x.p] = x.v;
            addProgram(pd.name, v);
        }
    }

    slz::Engine engine_;
    double fs_ = 48000.0;
    std::atomic<float> hostBpm_{ 0.0f }, shownBpm_{ 120.0f };
    std::atomic<bool> tapped_{ false };
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
};

GC_PLUGIN_ENTRY(Slicez)
