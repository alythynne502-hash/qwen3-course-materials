// GPU memory and PCIe transfer microbenchmark (CUDA Runtime).
// Build: nvcc -O2 -arch=native cuda_memory_bandwidth.cu -o cuda_memory_bandwidth.exe
// CSV on stdout; '#' metadata lines. Host wall time is recorded for transfers
// because CUDA events alone do not describe end-to-end pageable copy cost.
#include <cuda_runtime.h>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <chrono>
#include <string>
#include <vector>

#define CK(expr) do { cudaError_t err__ = (expr); if (err__ != cudaSuccess) { \
    std::fprintf(stderr, "CUDA error %s at %s:%d: %s\n", #expr, __FILE__, __LINE__, \
                 cudaGetErrorString(err__)); std::exit(2); } } while (0)

static double now_seconds() {
    using clock = std::chrono::steady_clock;
    return std::chrono::duration<double>(clock::now().time_since_epoch()).count();
}

__global__ void copy_kernel(const float *__restrict__ src, float *__restrict__ dst,
                            size_t n) {
    for (size_t i = blockIdx.x * blockDim.x + threadIdx.x; i < n;
         i += (size_t)blockDim.x * gridDim.x) {
        dst[i] = src[i];
    }
}

__global__ void triad_kernel(const float *__restrict__ b, const float *__restrict__ c,
                             float *__restrict__ a, size_t n, float q) {
    for (size_t i = blockIdx.x * blockDim.x + threadIdx.x; i < n;
         i += (size_t)blockDim.x * gridDim.x) {
        a[i] = b[i] + q * c[i];
    }
}

struct Result {
    const char *test;
    double event_ms;
    double wall_ms;
    double gbps_event;
    double gbps_wall;
    bool verified;
};

static Result measure_copy(const char *test, bool h2d, bool pinned, size_t bytes,
                           void *dst, const void *src) {
    Result r{test, 0.0, 0.0, 0.0, 0.0, false};
    cudaEvent_t start, stop;
    CK(cudaEventCreate(&start));
    CK(cudaEventCreate(&stop));
    CK(cudaEventRecord(start));
    const double t0 = now_seconds();
    if (pinned) {
        CK(cudaMemcpyAsync(dst, src, bytes, h2d ? cudaMemcpyHostToDevice
                                                : cudaMemcpyDeviceToHost));
        CK(cudaDeviceSynchronize());
    } else {
        CK(cudaMemcpy(dst, src, bytes, h2d ? cudaMemcpyHostToDevice
                                           : cudaMemcpyDeviceToHost));
    }
    const double wall = now_seconds() - t0;
    CK(cudaEventRecord(stop));
    CK(cudaEventSynchronize(stop));
    float event_ms = 0.0f;
    CK(cudaEventElapsedTime(&event_ms, start, stop));
    CK(cudaEventDestroy(start));
    CK(cudaEventDestroy(stop));
    r.event_ms = event_ms;
    r.wall_ms = wall * 1000.0;
    r.gbps_event = (double)bytes / (event_ms / 1000.0) / 1e9;
    r.gbps_wall = (double)bytes / wall / 1e9;
    return r;
}

static Result measure_device_copy(bool kernel, size_t bytes, float *dst, float *src,
                                  float *third, size_t n, cudaStream_t stream) {
    const char *test = kernel ? "d2d_kernel" : "d2d_copy";
    Result r{test, 0.0, 0.0, 0.0, 0.0, false};
    cudaEvent_t start, stop;
    CK(cudaEventCreate(&start));
    CK(cudaEventCreate(&stop));
    CK(cudaEventRecord(start, stream));
    const double t0 = now_seconds();
    if (kernel) {
        copy_kernel<<<256, 256, 0, stream>>>(src, dst, n);
    } else {
        CK(cudaMemcpyAsync(dst, src, bytes, cudaMemcpyDeviceToDevice, stream));
    }
    CK(cudaStreamSynchronize(stream));
    const double wall = now_seconds() - t0;
    CK(cudaEventRecord(stop, stream));
    CK(cudaEventSynchronize(stop));
    float event_ms = 0.0f;
    CK(cudaEventElapsedTime(&event_ms, start, stop));
    CK(cudaEventDestroy(start));
    CK(cudaEventDestroy(stop));
    const double moved = kernel ? 2.0 * bytes : 2.0 * bytes;
    r.event_ms = event_ms;
    r.wall_ms = wall * 1000.0;
    r.gbps_event = moved / (event_ms / 1000.0) / 1e9;
    r.gbps_wall = moved / wall / 1e9;
    return r;
}

static void print_row(const Result &r, double size_mib, int rep, double bytes,
                      bool verified) {
    std::printf("%s,%.1f,%d,%.0f,%.6f,%.6f,%.3f,%.3f,%d\n", r.test, size_mib, rep,
                bytes, r.event_ms, r.wall_ms, r.gbps_event, r.gbps_wall,
                verified ? 1 : 0);
}

int main(int argc, char **argv) {
    std::vector<double> sizes = {64, 128, 256};
    int reps = 5;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--reps") == 0 && i + 1 < argc) {
            reps = std::atoi(argv[++i]);
        } else if (std::strcmp(argv[i], "--sizes") == 0 && i + 1 < argc) {
            sizes.clear();
            std::string list = argv[++i];
            size_t start = 0;
            while (start < list.size()) {
                size_t comma = list.find(',', start);
                sizes.push_back(std::atof(list.substr(start, comma - start).c_str()));
                if (comma == std::string::npos) break;
                start = comma + 1;
            }
        }
    }

    int device = 0;
    cudaDeviceProp prop{};
    CK(cudaGetDevice(&device));
    CK(cudaGetDeviceProperties(&prop, device));
    int runtime_version = 0;
    CK(cudaRuntimeGetVersion(&runtime_version));
    std::printf("# device=%s compute=%d.%d sms=%d runtime=%d\n", prop.name,
                prop.major, prop.minor, prop.multiProcessorCount, runtime_version);
    std::printf("test,size_mib,repetition,bytes,event_ms,wall_ms,"
                "gbps_event,gbps_wall,verified\n");

    const size_t verify_bytes = 4096;
    std::vector<float> expected(verify_bytes / sizeof(float));
    std::vector<float> got(verify_bytes / sizeof(float));

    for (double size_mib : sizes) {
        const size_t bytes = (size_t)(size_mib * 1024.0 * 1024.0);
        const size_t n = bytes / sizeof(float);
        const size_t real_bytes = n * sizeof(float);

        float *d_a = nullptr, *d_b = nullptr, *d_c = nullptr;
        void *h_page = nullptr, *h_pin = nullptr, *h_out = nullptr;
        CK(cudaMalloc(&d_a, real_bytes));
        CK(cudaMalloc(&d_b, real_bytes));
        CK(cudaMalloc(&d_c, real_bytes));
        h_page = std::malloc(real_bytes);
        h_out = std::malloc(real_bytes);
        CK(cudaHostAlloc(&h_pin, real_bytes, cudaHostAllocDefault));
        if (!h_page || !h_out) {
            std::fprintf(stderr, "host allocation failed for %.1f MiB\n", size_mib);
            return 2;
        }
        float *hp = (float *)h_page;
        float *hin = (float *)h_pin;
        float *hres = (float *)h_out;
        for (size_t i = 0; i < n; ++i) {
            hp[i] = 1.0f + (float)(i % 101) / 101.0f;
            hin[i] = 2.0f + (float)(i % 97) / 97.0f;
            hres[i] = 0.0f;
        }
        std::memcpy(expected.data(), hp, verify_bytes);
        CK(cudaMemcpy(d_b, hp, real_bytes, cudaMemcpyHostToDevice));
        CK(cudaMemcpy(d_c, hin, real_bytes, cudaMemcpyHostToDevice));
        CK(cudaMemcpy(d_a, hres, verify_bytes, cudaMemcpyHostToDevice));

        struct Item {
            const char *name;
            bool h2d;
            bool pinned;
        } items[] = {{"h2d_pageable", true, false},
                     {"h2d_pinned", true, true},
                     {"d2h_pageable", false, false},
                     {"d2h_pinned", false, true}};

        // warmup + measured copy tests
        for (const auto &item : items) {
            void *host_dst = item.h2d ? (void *)d_a : (void *)hres;
            void *host_src = item.h2d ? (void *)hp : (void *)d_b;
            if (item.pinned && !item.h2d) host_dst = (void *)h_pin;
            if (item.pinned && item.h2d) host_src = (void *)h_pin;
            for (int r = -1; r < reps; ++r) {
                if (r >= 0 && item.h2d) {
                    CK(cudaMemcpy(d_a, hres, verify_bytes, cudaMemcpyHostToDevice));
                }
                Result res = measure_copy(item.name, item.h2d, item.pinned,
                                          real_bytes, host_dst, host_src);
                bool ok = false;
                if (r >= 0) {
                    if (item.h2d) {
                        CK(cudaMemcpy(got.data(), d_a, verify_bytes,
                                      cudaMemcpyDeviceToHost));
                        const float *ref = item.pinned ? hin : hp;
                        ok = std::memcmp(got.data(), ref, verify_bytes) == 0;
                    } else {
                        const float *ref = item.pinned ? hin : hp;
                        ok = std::memcmp(item.pinned ? h_pin : hres, ref,
                                         verify_bytes) == 0;
                    }
                    print_row(res, size_mib, r, (double)real_bytes, ok);
                }
            }
            // restore device buffer after d2h tests for the next test
            CK(cudaMemcpy(d_b, hp, real_bytes, cudaMemcpyHostToDevice));
        }

        cudaStream_t stream;
        CK(cudaStreamCreate(&stream));
        const char *dev_tests[] = {"d2d_copy", "d2d_kernel"};
        for (const char *name : dev_tests) {
            for (int r = -1; r < reps; ++r) {
                Result res = measure_device_copy(std::strcmp(name, "d2d_kernel") == 0,
                                                 real_bytes, d_a, d_b, d_c, n, stream);
                bool ok = false;
                if (r >= 0) {
                    CK(cudaMemcpy(got.data(), d_a, verify_bytes,
                                  cudaMemcpyDeviceToHost));
                    ok = std::memcmp(got.data(), expected.data(), verify_bytes) == 0;
                    print_row(res, size_mib, r, 2.0 * real_bytes, ok);
                }
                CK(cudaMemcpy(d_a, hres, verify_bytes, cudaMemcpyHostToDevice));
            }
        }
        // d2h_pinned wrote device data into h_pin; restore the original
        // pattern so the triad reference values match d_c.
        for (size_t i = 0; i < n; ++i) {
            hin[i] = 2.0f + (float)(i % 97) / 97.0f;
        }
        CK(cudaMemcpy(d_c, hin, real_bytes, cudaMemcpyHostToDevice));

        // warmup + measured triad kernel
        for (int r = -1; r < reps; ++r) {
            cudaEvent_t start, stop;
            CK(cudaEventCreate(&start));
            CK(cudaEventCreate(&stop));
            CK(cudaEventRecord(start, stream));
            const double t0 = now_seconds();
            triad_kernel<<<256, 256, 0, stream>>>(d_b, d_c, d_a, n, 3.0f);
            CK(cudaStreamSynchronize(stream));
            const double wall = now_seconds() - t0;
            CK(cudaEventRecord(stop, stream));
            CK(cudaEventSynchronize(stop));
            if (r >= 0) {
                float event_ms = 0.0f;
                CK(cudaEventElapsedTime(&event_ms, start, stop));
                Result res{"d2d_triad", event_ms, wall * 1000.0,
                           3.0 * real_bytes / (event_ms / 1000.0) / 1e9,
                           3.0 * real_bytes / wall / 1e9, false};
                CK(cudaMemcpy(got.data(), d_a, verify_bytes,
                              cudaMemcpyDeviceToHost));
                std::vector<float> want(verify_bytes / sizeof(float));
                for (size_t i = 0; i < want.size(); ++i) {
                    want[i] = hp[i] + 3.0f * hin[i];
                }
                // Device code contracts b + q*c into FMA while the host loop does
                // not, so results differ in the last bits; compare numerically.
                bool ok = true;
                for (size_t i = 0; i < want.size(); ++i) {
                    const float diff = std::fabs(got[i] - want[i]);
                    const float scale = std::fmax(1.0f, std::fabs(want[i]));
                    if (diff > 1e-5f * scale) { ok = false; break; }
                }
                print_row(res, size_mib, r, 3.0 * real_bytes, ok);
            }
            CK(cudaEventDestroy(start));
            CK(cudaEventDestroy(stop));
        }
        CK(cudaStreamDestroy(stream));
        CK(cudaFree(d_a));
        CK(cudaFree(d_b));
        CK(cudaFree(d_c));
        std::free(h_page);
        std::free(h_out);
        CK(cudaFreeHost(h_pin));
    }
    CK(cudaDeviceSynchronize());
    return 0;
}
