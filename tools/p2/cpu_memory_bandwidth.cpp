// Lightweight STREAM-style CPU memory bandwidth test (not official STREAM).
// Build: cl /O2 /openmp cpu_memory_bandwidth.cpp /Fe:cpu_memory_bandwidth.exe
// Output: CSV rows on stdout; '#' lines carry metadata.
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <malloc.h>
#include <chrono>
#include <string>
#include <vector>
#include <algorithm>

#ifdef _OPENMP
#include <omp.h>
#endif

static double now_seconds() {
    using clock = std::chrono::steady_clock;
    return std::chrono::duration<double>(clock::now().time_since_epoch()).count();
}

static volatile double g_sink = 0.0;

static double checksum(const double *a, size_t n) {
    return a[0] + a[n / 2] + a[n - 1];
}

static void run_operation(const std::string &op, size_t n, int threads,
                          double q, double *a, double *b, double *c,
                          int repetition, double array_mib) {
    const double t0 = now_seconds();
#ifdef _OPENMP
#pragma omp parallel for num_threads(threads) schedule(static)
#endif
    for (long long i = 0; i < (long long)n; ++i) {
        if (op == "copy") {
            a[i] = b[i];
        } else if (op == "scale") {
            a[i] = q * b[i];
        } else if (op == "add") {
            a[i] = b[i] + c[i];
        } else {
            a[i] = b[i] + q * c[i];
        }
    }
    const double elapsed = now_seconds() - t0;
    const double moved = (op == "add" || op == "triad")
                             ? 3.0 * array_mib
                             : 2.0 * array_mib;
    const double moved_bytes = moved * 1024.0 * 1024.0;
    const double gbps = moved_bytes / elapsed / 1e9;
    const double sum = checksum(a, n);
    g_sink += sum;
    std::printf("%s,%d,%.1f,%d,%.6f,%.3f,%.6f\n", op.c_str(), threads, array_mib,
                repetition, elapsed, gbps, sum);
}

int main(int argc, char **argv) {
    double array_mib = 128.0;
    int reps = 5;
    std::vector<int> threads = {1, 4, 6, 10, 16};
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--array-mib") == 0 && i + 1 < argc) {
            array_mib = std::atof(argv[++i]);
        } else if (std::strcmp(argv[i], "--reps") == 0 && i + 1 < argc) {
            reps = std::atoi(argv[++i]);
        } else if (std::strcmp(argv[i], "--threads") == 0 && i + 1 < argc) {
            threads.clear();
            std::string list = argv[++i];
            size_t start = 0;
            while (start < list.size()) {
                size_t comma = list.find(',', start);
                threads.push_back(std::atoi(list.substr(start, comma - start).c_str()));
                if (comma == std::string::npos) break;
                start = comma + 1;
            }
        }
    }

    size_t bytes = (size_t)(array_mib * 1024.0 * 1024.0);
    size_t n = bytes / sizeof(double);
    bytes = n * sizeof(double);

    double *a = (double *)_aligned_malloc(bytes, 64);
    double *b = (double *)_aligned_malloc(bytes, 64);
    double *c = (double *)_aligned_malloc(bytes, 64);
    if (!a || !b || !c) {
        std::fprintf(stderr, "allocation failed for %.1f MiB per array\n", array_mib);
        return 2;
    }
    for (size_t i = 0; i < n; ++i) {
        a[i] = 0.0;
        b[i] = 1.0 + (double)(i % 17) / 17.0;
        c[i] = 2.0 + (double)(i % 13) / 13.0;
    }

#ifdef _OPENMP
    std::printf("# openmp_supported=1 openmp_max_threads=%d\n", omp_get_max_threads());
#else
    std::printf("# openmp_supported=0\n");
#endif
    std::printf("# array_mib=%.1f array_bytes=%zu elements=%zu reps=%d\n",
                array_mib, bytes, n, reps);
    std::printf("operation,threads,array_mib,repetition,elapsed_s,"
                "effective_bandwidth_gbps,checksum\n");

    const double q = 3.0;
    const char *ops[] = {"copy", "scale", "add", "triad"};
    for (int t : threads) {
        for (const char *op : ops) {
            // warmup, not recorded
            run_operation(op, n, t, q, a, b, c, -1, array_mib);
            for (int r = 0; r < reps; ++r) {
                run_operation(op, n, t, q, a, b, c, r, array_mib);
            }
        }
    }
    std::printf("# checksum_sink=%.6f\n", g_sink);
    _aligned_free(a);
    _aligned_free(b);
    _aligned_free(c);
    return 0;
}
