// Which kernels can this processor run?
#include "kernels.hpp"

#if defined(NSOROMMA_HAS_AVX2) && defined(_MSC_VER)
#include <immintrin.h>
#include <intrin.h>
#endif

namespace nsoromma {

namespace plain {
extern const Kernels kKernels;
}
#ifdef NSOROMMA_HAS_AVX2
namespace avx2 {
extern const Kernels kKernels;
}

static bool has_avx2() {
#ifdef _MSC_VER
    int r[4];
    __cpuid(r, 0);
    if (r[0] < 7) return false;
    __cpuid(r, 1);
    // The system must also save the long registers when it switches between programs.
    if (!(r[2] & 1 << 27) || (_xgetbv(0) & 6) != 6) return false;
    __cpuidex(r, 7, 0);
    return r[1] & 1 << 5;
#else
    return __builtin_cpu_supports("avx2");
#endif
}
#endif

const Kernels& plain_kernels() { return plain::kKernels; }

const Kernels& kernels() {
#ifdef NSOROMMA_HAS_AVX2
    static const bool fast = has_avx2();
    if (fast) return avx2::kKernels;
#endif
    return plain::kKernels;
}

}  // namespace nsoromma
