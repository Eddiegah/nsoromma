// The two slow steps of the receiver: searching for satellites and following them.
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <vector>

#include "kernels.hpp"

namespace nsoromma {

inline constexpr int kChips = 1023;
inline constexpr double kChipRate = 1.023e6;
inline constexpr double kCarrier = 1575.42e6;

enum class Kind { int16, one_bit };

// A recording in memory, or in a file that the system maps into memory. See recording.py for the two kinds.
struct Recording {
    const std::uint8_t* bytes;
    std::int64_t length;  // samples
    Kind kind;
    double rate;

    // Where I and Q of `count` samples are, in turns. If they have to be unpacked, they are written into `room`, which needs
    // space for 64 numbers more.
    const std::int16_t* pairs(std::int64_t first, std::int64_t count, std::int16_t* room) const;
};

using Codes = const std::int8_t*;  // 1023 chips, +1 or -1, for every satellite, one after the other

struct Start {
    int satellite;  // counted from 0
    double start, doppler;
};

struct Track {
    std::vector<double> start, doppler;
    std::vector<std::int64_t> prompt;  // I and Q in turns
};

// The numbers of track.py. They come from there, so that they exist only once.
struct Loops {
    double pull, learn, shift;
    std::array<std::int32_t, 32> wave;  // cosine and sine in turns
};

std::vector<Track> follow(const Recording& recording, Codes codes, const std::vector<Start>& found, const Loops& loops,
                          std::int64_t periods, int threads, const Kernels& kernels);

struct Found {
    int satellite;  // counted from 0
    double doppler, start, strength;
};

// `steps` frequencies on both sides of zero, 250 Hz apart. `needed` and `clearly` are explained in search.py.
std::vector<Found> search(const Recording& recording, Codes codes, int satellites, int periods, int steps, double needed,
                          double clearly, int threads, const Kernels& kernels);

// The Fourier transform of n numbers, for kLanes of them at the same time. Public for the tests.
class Fourier {
public:
    explicit Fourier(std::size_t n);
    std::size_t size() const { return n_; }
    // Real and imaginary parts, n times kLanes each. `spare` has room for all of it. The result is in re and im.
    void run(const Kernels& kernels, float* re, float* im, float* spare) const;

private:
    std::size_t n_;
    std::vector<int> factors_;
    std::vector<float> cos_, sin_;  // one turn in n steps, clockwise
};

}  // namespace nsoromma
