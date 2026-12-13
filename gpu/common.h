// Shared helpers for the three 5x5 box-blur versions (naive / optimized / async).
#pragma once
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include <cuda_runtime.h>

#define ROLL "FA22-BCS-101"
#define R 2                       // 5x5 window -> radius 2
#define CHECK(x) do { cudaError_t e = (x); if (e != cudaSuccess) { \
    fprintf(stderr, "CUDA error %s at %s:%d\n", cudaGetErrorString(e), __FILE__, __LINE__); exit(1);} } while (0)

static const int N = 4096;        // image is N x N, 8-bit grayscale, row-major
static const int REPS = 50;       // timed repetitions (after a warm-up launch)

static std::vector<unsigned char> read_raw(const char* path) {
    std::vector<unsigned char> img((size_t)N * N);
    FILE* f = fopen(path, "rb");
    if (!f || fread(img.data(), 1, img.size(), f) != img.size()) { fprintf(stderr, "cannot read %s\n", path); exit(1); }
    fclose(f);
    return img;
}

static void write_raw(const char* path, const unsigned char* p) {
    FILE* f = fopen(path, "wb"); fwrite(p, 1, (size_t)N * N, f); fclose(f);
}

// CPU reference (clamp-to-edge borders) - used to verify every GPU version
static void blur_cpu(const unsigned char* in, unsigned char* out) {
    for (int y = 0; y < N; y++)
        for (int x = 0; x < N; x++) {
            int s = 0;
            for (int dy = -R; dy <= R; dy++) {
                int yy = y + dy < 0 ? 0 : (y + dy >= N ? N - 1 : y + dy);
                for (int dx = -R; dx <= R; dx++) {
                    int xx = x + dx < 0 ? 0 : (x + dx >= N ? N - 1 : x + dx);
                    s += in[(size_t)yy * N + xx];
                }
            }
            out[(size_t)y * N + x] = (unsigned char)(s / 25);
        }
}

static size_t count_mismatch(const unsigned char* a, const unsigned char* b) {
    size_t m = 0;
    for (size_t i = 0; i < (size_t)N * N; i++) m += a[i] != b[i];
    return m;
}

static double read_naive_ms() {
    FILE* f = fopen("kernel_metrics_naive.json", "r");
    if (!f) return -1;
    char buf[1024]; size_t n = fread(buf, 1, sizeof buf - 1, f); buf[n] = 0; fclose(f);
    const char* p = strstr(buf, "\"kernel_ms\":");
    return p ? atof(p + 12) : -1;
}

static void write_metrics(const char* version, double kernel_ms, double async_ms, size_t mismatches) {
    double naive = strcmp(version, "naive") == 0 ? kernel_ms : read_naive_ms();
    char name[64]; snprintf(name, sizeof name, "kernel_metrics_%s.json", version);
    FILE* f = fopen(name, "w");
    cudaDeviceProp p; cudaGetDeviceProperties(&p, 0);
    const char* gpu = strstr(p.name, "T4") ? "T4" : p.name;
    fprintf(f, "{\n  \"roll\": \"%s\",\n  \"version\": \"%s\",\n  \"image_size\": \"%dx%d\",\n"
               "  \"gpu\": \"%s\",\n  \"kernel_ms\": %.4f,\n", ROLL, version, N, N, gpu, kernel_ms);
    if (async_ms >= 0) fprintf(f, "  \"async_ms\": %.4f,\n", async_ms);
    fprintf(f, "  \"speedup_vs_naive\": %.2f,\n  \"mismatched_pixels_vs_cpu\": %zu\n}\n",
            naive > 0 ? naive / kernel_ms : 1.0, mismatches);
    fclose(f);
    printf("wrote %s (kernel %.4f ms%s)\n", name, kernel_ms, async_ms >= 0 ? ", async total below" : "");
}
