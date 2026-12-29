// The same steps as track.py, in another order. Whole numbers give the same sums in any order, and the few steps with
// fractions are written exactly as there, so that they round in the same way.
#include <cmath>
#include <cstring>

#include "engine.hpp"
#include "pool.hpp"

namespace nsoromma {

namespace {

// Eight bits are four samples. The first one is in the highest two bits, and a 1 means minus.
struct Unpack {
    std::int16_t values[256][8];
    constexpr Unpack() : values{} {
        for (int byte = 0; byte < 256; ++byte)
            for (int k = 0; k < 8; ++k) values[byte][k] = (byte >> (7 - k)) & 1 ? -1 : 1;
    }
};
constexpr Unpack kUnpack;

double size(std::int64_t i, std::int64_t q) {
    const double a = static_cast<double>(i), b = static_cast<double>(q);
    return std::sqrt(a * a + b * b);
}

struct Sum {
    std::int64_t i = 0, q = 0;
};

class Follower {
public:
    Follower(const Recording& recording, const std::int8_t* chips, const Loops& loops, const Kernels& kernels)
        : recording_(recording), chips_(chips), loops_(loops), edges_(2 * kChips + 3), kernels_(kernels) {
        for (int k = 1; k < kChips; ++k)
            if (chips[k] != chips[k - 1]) (chips[k] > 0 ? up_ : down_).push_back(2 * k);
    }

    Track run(Start found, std::int64_t periods) {
        const double rate = recording_.rate;
        double start = found.start, doppler = found.doppler, steady = doppler;
        double width = rate / (kChipRate * (1 + doppler / kCarrier));
        if (start < width) start += kChips * width;
        std::uint32_t angle = 0;
        Track track;
        for (std::int64_t k = 0; periods < 0 || k < periods; ++k) {
            const std::int64_t first = find_edges(start, width);
            if (first + edges_.back() > recording_.length) break;
            // Counted in parts of a turn, and an unsigned number drops whole turns by itself.
            const auto step =
                static_cast<std::uint32_t>(static_cast<std::int64_t>(std::floor(doppler / rate * 4294967296.0 + 0.5)));
            Sum early, prompt, late;
            add_up(first, angle, step, early, prompt, late);
            track.start.push_back(start);
            track.doppler.push_back(doppler);
            track.prompt.push_back(prompt.i);
            track.prompt.push_back(prompt.q);

            const double length = size(prompt.i, prompt.q);
            const double wrong = length != 0 ? static_cast<double>(prompt.i >= 0 ? prompt.q : -prompt.q) / length : 0.0;
            steady += loops_.learn * wrong;
            const double following = steady + loops_.pull * wrong;
            const double a = size(early.i, early.q), b = size(late.i, late.q);
            const double before = a + b != 0 ? (a - b) / (a + b) : 0.0;
            start += (kChips - loops_.shift * before) * width;
            doppler = following;
            width = rate / (kChipRate * (1 + following / kCarrier));
            const auto next = static_cast<std::int64_t>(std::ceil(start - width / 2));
            angle += step * static_cast<std::uint32_t>(next - first);
        }
        return track;
    }

private:
    // The first sample of every half chip, counted from the first of all, which is returned.
    std::int64_t find_edges(double start, double width) {
        const double half = width / 2, first = std::ceil(start + -1.0 * half);
        kernels_.edges(start, half, first, edges_.data(), static_cast<int>(edges_.size()));
        return static_cast<std::int64_t>(first);
    }

    void add_up(std::int64_t first, std::uint32_t angle, std::uint32_t step, Sum& early, Sum& prompt, Sum& late) {
        const std::int32_t count = edges_.back();
        if (i_.size() <= static_cast<std::size_t>(count)) {
            i_.resize(static_cast<std::size_t>(count) + 64);
            q_.resize(static_cast<std::size_t>(count) + 64);
            room_.resize(2 * static_cast<std::size_t>(count) + 128);
        }
        kernels_.wipe(recording_.pairs(first, count, room_.data()), count, loops_.wave.data(), angle, step, i_.data(), q_.data());
        // A chip of the early copy lies between edges 2k and 2k + 2, one of the others one or two edges later. Its sum is
        // the difference of the running sums at its two ends. Where the code does not change, the end of one chip and the
        // beginning of the next cancel out, so only the changes have to be visited.
        Sum* sums[3] = {&early, &prompt, &late};
        for (int copy = 0; copy < 3; ++copy) {
            const std::int32_t* edge = edges_.data() + copy;
            const std::int32_t from = edge[0], to = edge[2 * kChips];
            std::int64_t a = chips_[kChips - 1] * i_[to] - chips_[0] * i_[from];
            std::int64_t b = chips_[kChips - 1] * q_[to] - chips_[0] * q_[from];
            for (const int k : up_) a -= 2 * i_[edge[k]], b -= 2 * q_[edge[k]];
            for (const int k : down_) a += 2 * i_[edge[k]], b += 2 * q_[edge[k]];
            *sums[copy] = {a, b};
        }
    }

    const Recording& recording_;
    const std::int8_t* chips_;
    const Loops& loops_;
    std::vector<std::int32_t> edges_;
    std::vector<int> up_, down_;  // the edges at which the code changes from -1 to +1, and back
    std::vector<std::int64_t> i_, q_;
    const Kernels& kernels_;
    std::vector<std::int16_t> room_;
};

}  // namespace

const std::int16_t* Recording::pairs(std::int64_t first, std::int64_t count, std::int16_t* room) const {
    if (kind == Kind::int16) {
        return reinterpret_cast<const std::int16_t*>(bytes) + 2 * first;
    }
    std::int16_t* to = room;
    for (std::int64_t group = first / 4; 4 * group < first + count; ++group, to += 8) {
        // Eight bytes are one number, and its lowest byte comes first in the file.
        std::memcpy(to, kUnpack.values[bytes[group / 8 * 8 + 7 - group % 8]], 16);
    }
    return room + 2 * (first % 4);
}

std::vector<Track> follow(const Recording& recording, Codes codes, const std::vector<Start>& found, const Loops& loops,
                          std::int64_t periods, int threads, const Kernels& kernels) {
    std::vector<Track> tracks(found.size());
    Pool pool(threads);
    pool.run(found.size(), [&](std::size_t k) {
        Follower follower(recording, codes + found[k].satellite * kChips, loops, kernels);
        tracks[k] = follower.run(found[k], periods);
    });
    return tracks;
}

}  // namespace nsoromma
