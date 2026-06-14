// The triage sim uses its OWN PRNG (not the game's DIV-based RNG). This is
// intentional: Gen-2 RNG isn't reproducible without cycle-accurate emulation
// (see ../memory/gen2-rng-not-seedable.md), and triage only needs statistically
// sound randomness to estimate whether/how often Blue can win — not seed-exact
// replays. Seed-exact reproduction is Stage 2 (in-process emulator).
#pragma once
#include <cstdint>

namespace tsim {

class Rng {
public:
    explicit Rng(uint64_t seed) : s(seed ? seed : 0x9E3779B97F4A7C15ull) {}

    // xorshift64*
    uint64_t next() {
        s ^= s >> 12; s ^= s << 25; s ^= s >> 27;
        return s * 0x2545F4914F6CDD1Dull;
    }

    // Uniform in [0, n).
    uint32_t below(uint32_t n) { return (uint32_t)(((next() >> 33) * (uint64_t)n) >> 31); }

    // True with probability percent/100.
    bool chance(uint32_t percent) { return below(100) < percent; }

    // Inclusive [lo, hi].
    uint32_t range(uint32_t lo, uint32_t hi) { return lo + below(hi - lo + 1); }

private:
    uint64_t s;
};

} // namespace tsim
