// What Python sees.
#include <nanobind/nanobind.h>
#include <nanobind/ndarray.h>
#include <nanobind/stl/string.h>
#include <nanobind/stl/tuple.h>
#include <nanobind/stl/vector.h>

#include <algorithm>
#include <cmath>
#include <string>
#include <tuple>
#include <utility>

#include "engine.hpp"

namespace nb = nanobind;
using namespace nb::literals;

namespace {

template <class T>
using Column = nb::ndarray<const T, nb::ndim<1>, nb::c_contig, nb::device::cpu>;
template <class T>
using Matrix = nb::ndarray<const T, nb::ndim<2>, nb::c_contig, nb::device::cpu>;

template <class T>
nb::object give(std::vector<T>&& values, std::size_t columns = 0) {
    auto* kept = new std::vector<T>(std::move(values));
    nb::capsule owner(kept, [](void* p) noexcept { delete static_cast<std::vector<T>*>(p); });
    if (columns) return nb::cast(nb::ndarray<nb::numpy, T, nb::ndim<2>>(kept->data(), {kept->size() / columns, columns}, owner));
    return nb::cast(nb::ndarray<nb::numpy, T, nb::ndim<1>>(kept->data(), {kept->size()}, owner));
}

nsoromma::Recording recording(const Column<std::uint8_t>& bytes, const std::string& kind, double rate) {
    if (!(rate >= 2e6 && rate <= 1e9)) throw nb::value_error("the rate has to be between 2e6 and 1e9 samples per second");
    const auto size = static_cast<std::int64_t>(bytes.shape(0));
    if (kind == "int16") return {bytes.data(), size / 4, nsoromma::Kind::int16, rate};
    if (kind == "1bit") return {bytes.data(), size / 8 * 32, nsoromma::Kind::one_bit, rate};
    throw nb::value_error("unknown kind of recording");
}

const nsoromma::Kernels& pick(bool plain) { return plain ? nsoromma::plain_kernels() : nsoromma::kernels(); }

void check_codes(const Matrix<std::int8_t>& codes) {
    if (codes.shape(1) != nsoromma::kChips) throw nb::value_error("a code has 1023 chips");
}

nb::list follow(const Column<std::uint8_t>& bytes, const std::string& kind, double rate, const Matrix<std::int8_t>& codes,
                const std::vector<std::tuple<int, double, double>>& found, double pull, double learn, double shift,
                const Matrix<std::int32_t>& wave, std::int64_t periods, int threads, bool plain) {
    const auto r = recording(bytes, kind, rate);
    check_codes(codes);
    if (wave.shape(0) != 16 || wave.shape(1) != 2) throw nb::value_error("the wave has 16 steps");
    nsoromma::Loops loops{pull, learn, shift, {}};
    std::copy_n(wave.data(), 32, loops.wave.begin());
    std::vector<nsoromma::Start> starts;
    for (const auto& [satellite, start, doppler] : found) {
        if (satellite < 0 || static_cast<std::size_t>(satellite) >= codes.shape(0)) throw nb::value_error("no such satellite");
        if (!(start >= 0) || !(std::abs(doppler) < 1e5)) throw nb::value_error("start or frequency out of range");
        starts.push_back({satellite, start, doppler});
    }
    std::vector<nsoromma::Track> tracks;
    {
        nb::gil_scoped_release release;
        tracks = nsoromma::follow(r, codes.data(), starts, loops, periods, threads, pick(plain));
    }
    nb::list out;
    for (auto& t : tracks) out.append(nb::make_tuple(give(std::move(t.start)), give(std::move(t.doppler)), give(std::move(t.prompt), 2)));
    return out;
}

std::vector<std::tuple<int, double, double, double>> search(const Column<std::uint8_t>& bytes, const std::string& kind, double rate,
                                                            const Matrix<std::int8_t>& codes, int periods, int steps, double needed,
                                                            double clearly, int threads, bool plain) {
    const auto r = recording(bytes, kind, rate);
    check_codes(codes);
    if (periods < 1 || steps < 0) throw nb::value_error("nothing to search");
    if (r.length < std::llround(rate / 1000) * periods) throw nb::value_error("the recording is too short to search");
    std::vector<std::tuple<int, double, double, double>> out;
    nb::gil_scoped_release release;
    for (const auto& f : nsoromma::search(r, codes.data(), static_cast<int>(codes.shape(0)), periods, steps, needed, clearly, threads, pick(plain)))
        out.emplace_back(f.satellite, f.doppler, f.start, f.strength);
    return out;
}

std::pair<nb::object, nb::object> fourier(const Matrix<float>& re, const Matrix<float>& im, bool plain) {
    const std::size_t n = re.shape(0);
    if (n < 1 || im.shape(0) != n || re.shape(1) != nsoromma::kLanes || im.shape(1) != nsoromma::kLanes)
        throw nb::value_error("two arrays of n times 8 are needed");
    std::vector<float> a(re.data(), re.data() + re.size()), b(im.data(), im.data() + im.size()), spare(2 * re.size());
    nsoromma::Fourier(n).run(pick(plain), a.data(), b.data(), spare.data());
    return {give(std::move(a), nsoromma::kLanes), give(std::move(b), nsoromma::kLanes)};
}

}  // namespace

NB_MODULE(_engine, m) {
    m.def("follow", &follow, "bytes"_a, "kind"_a, "rate"_a, "codes"_a, "found"_a, "pull"_a, "learn"_a, "shift"_a, "wave"_a,
          "periods"_a, "threads"_a, "plain"_a = false);
    m.def("search", &search, "bytes"_a, "kind"_a, "rate"_a, "codes"_a, "periods"_a, "steps"_a, "needed"_a, "clearly"_a, "threads"_a, "plain"_a = false);
    m.def("fourier", [](const Matrix<float>& re, const Matrix<float>& im, bool plain) {
        auto [a, b] = fourier(re, im, plain);
        return nb::make_tuple(a, b);
    }, "re"_a, "im"_a, "plain"_a = false);
    m.def("kernels", [] { return nsoromma::kernels().name; });
}
