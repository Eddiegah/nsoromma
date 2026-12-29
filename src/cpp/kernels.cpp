#include "kernels.hpp"

#include <algorithm>
#include <utility>

#ifdef NSOROMMA_AVX2
#include <immintrin.h>
#define NAMESPACE avx2
#else
#define NAMESPACE plain
#if defined(_M_X64) || defined(__x86_64__)
#include <emmintrin.h>
#endif
#endif

namespace nsoromma::NAMESPACE {

namespace {

// Eight numbers that are always treated alike.
#ifdef NSOROMMA_AVX2
struct Eight {
    __m256 v;
    static Eight load(const float* p) { return {_mm256_loadu_ps(p)}; }
    static Eight all(float x) { return {_mm256_set1_ps(x)}; }
    void store(float* p) const { _mm256_storeu_ps(p, v); }
};
inline Eight operator+(Eight a, Eight b) { return {_mm256_add_ps(a.v, b.v)}; }
inline Eight operator-(Eight a, Eight b) { return {_mm256_sub_ps(a.v, b.v)}; }
inline Eight operator*(Eight a, Eight b) { return {_mm256_mul_ps(a.v, b.v)}; }
#elif defined(_M_X64) || defined(__x86_64__)
struct Eight {  // two times four, which every 64-bit processor of this family can do
    __m128 low, high;
    static Eight load(const float* p) { return {_mm_loadu_ps(p), _mm_loadu_ps(p + 4)}; }
    static Eight all(float x) { return {_mm_set1_ps(x), _mm_set1_ps(x)}; }
    void store(float* p) const { _mm_storeu_ps(p, low), _mm_storeu_ps(p + 4, high); }
};
inline Eight operator+(Eight a, Eight b) { return {_mm_add_ps(a.low, b.low), _mm_add_ps(a.high, b.high)}; }
inline Eight operator-(Eight a, Eight b) { return {_mm_sub_ps(a.low, b.low), _mm_sub_ps(a.high, b.high)}; }
inline Eight operator*(Eight a, Eight b) { return {_mm_mul_ps(a.low, b.low), _mm_mul_ps(a.high, b.high)}; }
#else
struct Eight {
    float v[8];
    static Eight load(const float* p) {
        Eight e;
        std::copy_n(p, 8, e.v);
        return e;
    }
    static Eight all(float x) {
        Eight e;
        std::fill_n(e.v, 8, x);
        return e;
    }
    void store(float* p) const { std::copy_n(v, 8, p); }
};
inline Eight operator+(Eight a, const Eight& b) {
    for (int k = 0; k < 8; ++k) a.v[k] += b.v[k];
    return a;
}
inline Eight operator-(Eight a, const Eight& b) {
    for (int k = 0; k < 8; ++k) a.v[k] -= b.v[k];
    return a;
}
inline Eight operator*(Eight a, const Eight& b) {
    for (int k = 0; k < 8; ++k) a.v[k] *= b.v[k];
    return a;
}
#endif

struct Complex {
    Eight re, im;
};
inline Complex operator+(const Complex& a, const Complex& b) { return {a.re + b.re, a.im + b.im}; }
inline Complex operator-(const Complex& a, const Complex& b) { return {a.re - b.re, a.im - b.im}; }
inline Complex operator*(const Complex& a, const Complex& b) { return {a.re * b.re - a.im * b.im, a.re * b.im + a.im * b.re}; }
inline Complex times(const Complex& a, Eight b) { return {a.re * b, a.im * b}; }
inline Complex turn_right(const Complex& a) { return {a.im, Eight::all(0) - a.re}; }  // times -i

// Stockham's way: after each step, x[j][k] holds the transform of every (n / done)-th number, beginning with number k.
// A step joins p of these into one that is p times as long. No reordering is needed at the end.
void fourier(std::size_t n, const int* factors, std::size_t count, const float* cosine, const float* sine, float* re, float* im,
             float* spare) {
    constexpr std::size_t W = kLanes;
    float *from_re = re, *from_im = im, *to_re = spare, *to_im = spare + n * W;
    std::size_t done = 1;
    for (std::size_t f = 0; f < count; ++f) {
        const auto p = static_cast<std::size_t>(factors[f]);
        const std::size_t rest = n / (done * p);
        for (std::size_t j = 0; j < done; ++j) {
            const auto in = [&](std::size_t q, std::size_t k) {
                const std::size_t at = ((j * p + q) * rest + k) * W;
                return Complex{Eight::load(from_re + at), Eight::load(from_im + at)};
            };
            const auto out = [&](std::size_t s, std::size_t k, const Complex& x) {
                const std::size_t at = ((j + done * s) * rest + k) * W;
                x.re.store(to_re + at);
                x.im.store(to_im + at);
            };
            const auto twist = [&](std::size_t steps) {
                return Complex{Eight::all(cosine[steps % n]), Eight::all(sine[steps % n])};
            };
            const Complex t1 = twist(j * rest), t2 = twist(2 * j * rest), t3 = twist(3 * j * rest), t4 = twist(4 * j * rest);
            if (p == 4) {
                for (std::size_t k = 0; k < rest; ++k) {
                    const Complex x0 = in(0, k), x1 = in(1, k) * t1, x2 = in(2, k) * t2, x3 = in(3, k) * t3;
                    const Complex a = x0 + x2, b = x0 - x2, c = x1 + x3, d = turn_right(x1 - x3);
                    out(0, k, a + c), out(1, k, b + d), out(2, k, a - c), out(3, k, b - d);
                }
            } else if (p == 5) {
                const Eight c1 = Eight::all(0.309016994f), c2 = Eight::all(-0.809016994f);  // cosines of 72 and 144 degrees
                const Eight s1 = Eight::all(0.951056516f), s2 = Eight::all(0.587785252f);   // and the sines
                for (std::size_t k = 0; k < rest; ++k) {
                    const Complex x0 = in(0, k), x1 = in(1, k) * t1, x2 = in(2, k) * t2, x3 = in(3, k) * t3, x4 = in(4, k) * t4;
                    const Complex a = x1 + x4, b = x2 + x3, c = turn_right(x1 - x4), d = turn_right(x2 - x3);
                    const Complex e = x0 + times(a, c1) + times(b, c2), g = x0 + times(a, c2) + times(b, c1);
                    const Complex u = times(c, s1) + times(d, s2), v = times(c, s2) - times(d, s1);
                    out(0, k, x0 + a + b), out(1, k, e + u), out(2, k, g + v), out(3, k, g - v), out(4, k, e - u);
                }
            } else {
                for (std::size_t s = 0; s < p; ++s)
                    for (std::size_t k = 0; k < rest; ++k) {
                        Complex sum = in(0, k);
                        for (std::size_t q = 1; q < p; ++q) sum = sum + in(q, k) * twist(q * (j + done * s) * rest);
                        out(s, k, sum);
                    }
            }
        }
        std::swap(from_re, to_re);
        std::swap(from_im, to_im);
        done *= p;
    }
    if (from_re != re) {
        std::copy_n(from_re, n * W, re);
        std::copy_n(from_im, n * W, im);
    }
}

void multiply(const float* one, const float* re, const float* im, float* to_re, float* to_im, std::size_t n) {
    for (std::size_t k = 0; k < n; ++k) {
        // The inverse transform is the forward one of the mirrored spectrum, if only the power is needed.
        const Complex a{Eight::all(one[2 * k]), Eight::all(-one[2 * k + 1])};
        const Complex x = a * Complex{Eight::load(re + k * kLanes), Eight::load(im + k * kLanes)};
        x.re.store(to_re + k * kLanes);
        x.im.store(to_im + k * kLanes);
    }
}

void add_power(const float* re, const float* im, float* power, std::size_t count) {
    for (std::size_t k = 0; k < count; k += kLanes) {
        const Eight a = Eight::load(re + k), b = Eight::load(im + k);
        (Eight::load(power + k) + a * a + b * b).store(power + k);
    }
}

void edges(double start, double half, double first, std::int32_t* out, int count) {
    int k = 0;
#ifdef NSOROMMA_AVX2
    const __m256d from = _mm256_set1_pd(start), by = _mm256_set1_pd(half), zero = _mm256_set1_pd(first);
    __m256d number = _mm256_setr_pd(-1, 0, 1, 2);
    for (; k + 4 <= count; k += 4) {
        const __m256d at = _mm256_sub_pd(_mm256_add_pd(from, _mm256_mul_pd(number, by)), zero);
        _mm_storeu_si128(reinterpret_cast<__m128i*>(out + k), _mm256_cvttpd_epi32(_mm256_ceil_pd(at)));
        number = _mm256_add_pd(number, _mm256_set1_pd(4));
    }
#endif
    for (; k < count; ++k) {
        // The difference of two numbers this close has no rounding error, so rounding up after it is the same.
        const double at = start + (k - 1.0) * half - first;
        const auto down = static_cast<std::int32_t>(at);
        out[k] = down + (static_cast<double>(down) < at);
    }
}

void wipe(const std::int16_t* x, std::int32_t count, const std::int32_t* wave, std::uint32_t angle, std::uint32_t step,
          std::int64_t* i, std::int64_t* q) {
    std::int64_t a = 0, b = 0;
    std::int32_t n = 0;
#ifdef NSOROMMA_AVX2
    // Two tables of 16 pairs: (cosine, sine) gives I * cosine + Q * sine, and (-sine, cosine) gives the other one.
    alignas(32) std::int16_t first[32], second[32];
    for (int k = 0; k < 16; ++k) {
        first[2 * k] = second[2 * k + 1] = static_cast<std::int16_t>(wave[2 * k]);
        first[2 * k + 1] = static_cast<std::int16_t>(wave[2 * k + 1]);
        second[2 * k] = static_cast<std::int16_t>(-wave[2 * k + 1]);
    }
    const auto table = [](const std::int16_t* p) { return _mm256_load_si256(reinterpret_cast<const __m256i*>(p)); };
    const __m256i f0 = table(first), f1 = table(first + 16), s0 = table(second), s1 = table(second + 16);
    __m256i turned = _mm256_add_epi32(_mm256_set1_epi32(static_cast<int>(angle)),
                                      _mm256_mullo_epi32(_mm256_set1_epi32(static_cast<int>(step)), _mm256_setr_epi32(0, 1, 2, 3, 4, 5, 6, 7)));
    const __m256i eight = _mm256_set1_epi32(static_cast<int>(step * 8));
    const auto pick = [](__m256i low, __m256i high, __m256i at) {
        // The highest bit of the angle chooses the table, the next three the place in it.
        const __m256i place = _mm256_srli_epi32(at, 28);
        return _mm256_castps_si256(_mm256_blendv_ps(_mm256_castsi256_ps(_mm256_permutevar8x32_epi32(low, place)),
                                                    _mm256_castsi256_ps(_mm256_permutevar8x32_epi32(high, place)), _mm256_castsi256_ps(at)));
    };
    alignas(32) std::int32_t c[8], d[8];
    for (; n + 8 <= count; n += 8) {
        const __m256i samples = _mm256_loadu_si256(reinterpret_cast<const __m256i*>(x + 2 * n));
        _mm256_store_si256(reinterpret_cast<__m256i*>(c), _mm256_madd_epi16(samples, pick(f0, f1, turned)));
        _mm256_store_si256(reinterpret_cast<__m256i*>(d), _mm256_madd_epi16(samples, pick(s0, s1, turned)));
        turned = _mm256_add_epi32(turned, eight);
        for (int k = 0; k < 8; ++k) {
            i[n + k] = a, a += c[k];
            q[n + k] = b, b += d[k];
        }
    }
    angle += step * static_cast<std::uint32_t>(n);
#endif
    for (; n < count; ++n, angle += step) {
        const std::int32_t* w = &wave[2 * (angle >> 28)];
        i[n] = a, a += x[2 * n] * w[0] + x[2 * n + 1] * w[1];
        q[n] = b, b += x[2 * n + 1] * w[0] - x[2 * n] * w[1];
    }
    i[count] = a;
    q[count] = b;
}

}  // namespace

#ifdef NSOROMMA_AVX2
constexpr const char* kName = "AVX2";
#else
constexpr const char* kName = "plain";
#endif
extern const Kernels kKernels;
const Kernels kKernels{kName, wipe, edges, fourier, multiply, add_power};

}  // namespace nsoromma::NAMESPACE
