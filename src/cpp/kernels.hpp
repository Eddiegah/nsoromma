// The innermost loops. kernels.cpp is compiled twice on Intel and AMD processors, once for all of them and once for those
// that can work on eight numbers at a time (AVX2). The program picks one when it starts. Both give the same whole numbers.
#pragma once

#include <cstddef>
#include <cstdint>

namespace nsoromma {

inline constexpr std::size_t kLanes = 8;

struct Kernels {
    const char* name;

    // Multiplies `count` samples (I and Q in turns) with the wave and writes the running sums, beginning with zero:
    // count + 1 values of I and as many of Q. `wave` has cosine and sine in turns, for 16 steps of a turn.
    void (*wipe)(const std::int16_t* pairs, std::int32_t count, const std::int32_t* wave, std::uint32_t angle,
                 std::uint32_t step, std::int64_t* i, std::int64_t* q);

    // The first whole number that is not below start + (k - 1) * half, for every k, counted from `first`.
    void (*edges)(double start, double half, double first, std::int32_t* out, int count);

    // See Fourier in engine.hpp.
    void (*fourier)(std::size_t n, const int* factors, std::size_t count, const float* cosine, const float* sine, float* re,
                    float* im, float* spare);

    // One spectrum (real and imaginary part in turns), turned over and multiplied with eight others.
    void (*multiply)(const float* one, const float* re, const float* im, float* to_re, float* to_im, std::size_t n);

    // power += re * re + im * im
    void (*add_power)(const float* re, const float* im, float* power, std::size_t count);
};

const Kernels& kernels();       // the best ones for this processor
const Kernels& plain_kernels();  // those that work everywhere

}  // namespace nsoromma
