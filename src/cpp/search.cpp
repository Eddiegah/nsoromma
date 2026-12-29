// The same search as in search.py. It works with fractions, so the strengths may differ in the last digits.
#include <algorithm>
#include <cmath>
#include <complex>
#include <numbers>

#include "engine.hpp"
#include "pool.hpp"

namespace nsoromma {

namespace {

constexpr std::size_t W = kLanes;
constexpr int kPerBin = 4;  // frequencies between two lines of the spectrum: 1000 Hz / 250 Hz

struct Lanes {
    std::vector<float> re, im;
    explicit Lanes(std::size_t n) : re(n * W), im(n * W) {}
};

struct Peak {
    float power = 0;
    std::size_t shift = 0;
    int step = 0;
};

struct Thin {
    std::vector<std::complex<float>> samples;
    std::size_t per_period;
    int group;
};

// Averages of neighbours, so that about four samples per chip are left.
Thin thinner(const Recording& r, int periods) {
    const auto n = static_cast<std::int64_t>(std::llround(r.rate / 1000));
    int group = std::max(static_cast<int>(r.rate / (4 * kChipRate)), 1);
    while (n % group) --group;
    std::vector<std::int16_t> room(static_cast<std::size_t>(2 * n * periods + 128));
    const std::int16_t* x = r.pairs(0, n * periods, room.data());
    Thin thin{{}, static_cast<std::size_t>(n / group), group};
    thin.samples.resize(thin.per_period * static_cast<std::size_t>(periods));
    for (auto& s : thin.samples) {
        float i = 0, q = 0;
        for (int k = 0; k < group; ++k, x += 2) i += x[0], q += x[1];
        s = {i / static_cast<float>(group), q / static_cast<float>(group)};
    }
    return thin;
}

// Where the frequency lies between two lines of the FFT of one satellite, see finer_frequency() in search.py.
double finer(const Recording& r, const std::int8_t* chips, double doppler, double start, int periods, const Kernels& kernels) {
    constexpr std::size_t kSize = 4096;
    const std::int64_t count = std::llround(r.rate / 1000) * periods;
    std::vector<std::int16_t> room(static_cast<std::size_t>(2 * count + 128));
    const std::int16_t* x = r.pairs(0, count, room.data());
    const double speed = kChipRate * (1 + doppler / kCarrier) / r.rate;
    const auto last = static_cast<std::int64_t>(std::floor((static_cast<double>(count - 1) - start) * speed / kChips));
    std::vector<std::complex<double>> arrows(static_cast<std::size_t>(std::max<std::int64_t>(last, 0)));
    const double turn = -2 * std::numbers::pi * doppler / r.rate;
    for (std::int64_t n = 0; n < count; ++n) {
        const double chip = (static_cast<double>(n) - start) * speed;
        if (chip < 0) continue;
        const auto whole = static_cast<std::int64_t>(chip);
        const std::int64_t period = whole / kChips;
        if (period >= last) break;
        const std::complex<double> sample(x[2 * n], x[2 * n + 1]);
        arrows[static_cast<std::size_t>(period)] +=
            sample * std::polar(1.0, turn * static_cast<double>(n)) * static_cast<double>(chips[whole % kChips]);
    }
    Lanes z(kSize);
    for (std::size_t k = 0; k < arrows.size(); ++k) {
        const auto square = arrows[k] * arrows[k];
        z.re[k * W] = static_cast<float>(square.real());
        z.im[k * W] = static_cast<float>(square.imag());
    }
    std::vector<float> spare(2 * kSize * W);
    Fourier(kSize).run(kernels, z.re.data(), z.im.data(), spare.data());
    std::size_t best = 0;
    float most = -1;
    for (std::size_t k = 0; k < kSize; ++k) {
        const float power = z.re[k * W] * z.re[k * W] + z.im[k * W] * z.im[k * W];
        if (power > most) most = power, best = k;
    }
    const double line = best < kSize / 2 ? static_cast<double>(best) : static_cast<double>(best) - kSize;
    return doppler + line * 1000.0 / kSize / 2;
}

}  // namespace

Fourier::Fourier(std::size_t n) : n_(n), cos_(n), sin_(n) {
    for (std::size_t k = 0; k < n; ++k) {
        const double angle = -2 * std::numbers::pi * static_cast<double>(k) / static_cast<double>(n);
        cos_[k] = static_cast<float>(std::cos(angle));
        sin_[k] = static_cast<float>(std::sin(angle));
    }
    for (int p : {4, 2, 3, 5})
        for (; n % p == 0; n /= p) factors_.push_back(p);
    for (int p = 7; n > 1; p += 2)
        for (; n % p == 0; n /= p) factors_.push_back(p);
}

void Fourier::run(const Kernels& kernels, float* re, float* im, float* spare) const {
    kernels.fourier(n_, factors_.data(), factors_.size(), cos_.data(), sin_.data(), re, im, spare);
}

std::vector<Found> search(const Recording& recording, Codes codes, int satellites, int periods, int steps, double needed,
                          double clearly, int threads, const Kernels& kernels) {
    const Thin thin = thinner(recording, periods);
    const std::size_t n = thin.per_period, blocks = static_cast<std::size_t>(periods);
    const double rate = recording.rate / thin.group;
    const Fourier fourier(n);
    Pool pool(threads);

    // The spectra of all codes, eight satellites side by side.
    const std::size_t groups = (static_cast<std::size_t>(satellites) + W - 1) / W;
    std::vector<Lanes> wanted(groups, Lanes(n));
    pool.run(groups, [&](std::size_t g) {
        for (std::size_t w = 0; w < W && g * W + w < static_cast<std::size_t>(satellites); ++w)
            for (std::size_t k = 0; k < n; ++k) {
                const auto chip = static_cast<std::size_t>(static_cast<double>(k) * kChipRate / rate) % kChips;
                wanted[g].re[k * W + w] = codes[(g * W + w) * kChips + chip];
            }
        std::vector<float> spare(2 * n * W);
        fourier.run(kernels, wanted[g].re.data(), wanted[g].im.data(), spare.data());
    });

    // The spectra of the samples, for the frequencies between two lines. Whole lines only move the spectrum.
    std::vector<std::complex<float>> spectra(kPerBin * blocks * n);
    const std::size_t batches = (blocks + W - 1) / W;
    pool.run(kPerBin * batches, [&](std::size_t job) {
        const std::size_t part = job / batches, begin = job % batches * W;
        Lanes z(n);
        std::vector<float> spare(2 * n * W);
        for (std::size_t w = 0; w < W && begin + w < blocks; ++w)
            for (std::size_t k = 0; k < n; ++k) {
                const std::size_t at = (begin + w) * n + k;
                const double turns = static_cast<double>(part) / kPerBin * static_cast<double>(at) / static_cast<double>(n);
                const auto s = thin.samples[at] * std::complex<float>(std::polar(1.0, -2 * std::numbers::pi * turns));
                z.re[k * W + w] = s.real();
                z.im[k * W + w] = s.imag();
            }
        fourier.run(kernels, z.re.data(), z.im.data(), spare.data());
        for (std::size_t w = 0; w < W && begin + w < blocks; ++w)
            for (std::size_t k = 0; k < n; ++k)
                spectra[(part * blocks + begin + w) * n + k] = {z.re[k * W + w], z.im[k * W + w]};
    });

    const int tried = 2 * steps + 1;
    const auto chip = static_cast<std::size_t>(std::ceil(rate / kChipRate));
    const auto apart = [&](std::size_t a, std::size_t b) {
        const std::size_t d = (a + n - b) % n;
        return d > 2 * chip && d < n - 2 * chip;
    };
    // Two peaks per frequency and satellite: the highest, and the highest that has nothing to do with it.
    std::vector<Peak> peaks(static_cast<std::size_t>(tried * satellites) * 2);
    std::vector<double> noise(static_cast<std::size_t>(tried) * groups);
    pool.run(static_cast<std::size_t>(tried) * groups, [&](std::size_t job) {
        const int step = static_cast<int>(job / groups) - steps;
        const std::size_t g = job % groups;
        const std::size_t part = static_cast<std::size_t>((step % kPerBin + kPerBin) % kPerBin);
        const int lines = (step - static_cast<int>(part)) / kPerBin;
        const std::size_t move = static_cast<std::size_t>((lines % static_cast<int>(n) + static_cast<int>(n))) % n;
        thread_local std::vector<float> spare, power;
        thread_local Lanes z(0);
        spare.resize(2 * n * W);
        power.assign(n * W, 0.0f);
        z.re.resize(n * W);
        z.im.resize(n * W);
        const Lanes& c = wanted[g];
        for (std::size_t b = 0; b < blocks; ++b) {
            const std::complex<float>* x = &spectra[(part * blocks + b) * n];
            // The spectrum begins with line `move` and goes on with line 0 after the last one.
            const std::size_t front = n - move;
            const auto* parts = reinterpret_cast<const float*>(x);
            kernels.multiply(parts + 2 * move, c.re.data(), c.im.data(), z.re.data(), z.im.data(), front);
            kernels.multiply(parts, c.re.data() + front * W, c.im.data() + front * W, z.re.data() + front * W,
                             z.im.data() + front * W, move);
            fourier.run(kernels, z.re.data(), z.im.data(), spare.data());
            kernels.add_power(z.re.data(), z.im.data(), power.data(), n * W);
        }
        double all = 0;
        for (std::size_t w = 0; w < W && g * W + w < static_cast<std::size_t>(satellites); ++w) {
            Peak first, second;
            for (std::size_t k = 0; k < n; ++k) {
                const float v = power[k * W + w];
                all += v;
                if (v > first.power) first = {v, k, step};
            }
            for (std::size_t k = 0; k < n; ++k)
                if (power[k * W + w] > second.power && apart(k, first.shift)) second = {power[k * W + w], k, step};
            Peak* place = &peaks[(static_cast<std::size_t>(step + steps) * static_cast<std::size_t>(satellites) + g * W + w) * 2];
            place[0] = first;
            place[1] = second;
        }
        noise[job] = all;
    });

    double average = 0;
    for (const double v : noise) average += v;
    average /= static_cast<double>(n) * satellites * tried;
    std::vector<Found> found;
    for (int s = 0; s < satellites; ++s) {
        Peak best;
        float other = 0;
        const auto each = [&](const auto& look) {
            for (int f = 0; f < tried; ++f)
                for (int k = 0; k < 2; ++k) look(peaks[static_cast<std::size_t>((f * satellites + s) * 2 + k)]);
        };
        each([&](const Peak& p) { if (p.power > best.power) best = p; });
        each([&](const Peak& p) { if (p.power > other && apart(p.shift, best.shift)) other = p.power; });
        const double strength = best.power / average;
        if (strength > needed && best.power > clearly * other)
            found.push_back({s, best.step * 1000.0 / kPerBin,
                             static_cast<double>(best.shift) * thin.group + (thin.group - 1) / 2.0, strength});
    }
    pool.run(found.size(), [&](std::size_t k) {
        Found& f = found[k];
        f.doppler = finer(recording, codes + f.satellite * kChips, f.doppler, f.start, periods, kernels);
    });
    std::stable_sort(found.begin(), found.end(), [](const Found& a, const Found& b) { return a.strength > b.strength; });
    return found;
}

}  // namespace nsoromma
