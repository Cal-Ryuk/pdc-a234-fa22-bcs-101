// Version 1 - NAIVE 5x5 box blur.
// One thread per output pixel; each thread reads all 25 neighbours straight
// from global memory (no shared memory, no reuse between threads).
// Build: nvcc -O3 -arch=sm_75 -Xptxas -v naive.cu -o naive
// Run:   ./naive image.raw
#include "common.h"

__global__ void blur_naive(const unsigned char* __restrict__ in, unsigned char* __restrict__ out, int n) {
    int x = blockIdx.x * blockDim.x + threadIdx.x;
    int y = blockIdx.y * blockDim.y + threadIdx.y;
    if (x >= n || y >= n) return;
    int s = 0;
    for (int dy = -R; dy <= R; dy++) {
        int yy = min(max(y + dy, 0), n - 1);
        for (int dx = -R; dx <= R; dx++) {
            int xx = min(max(x + dx, 0), n - 1);
            s += in[yy * n + xx];                 // 25 global-memory loads per thread
        }
    }
    out[y * n + x] = (unsigned char)(s / 25);
}

int main(int argc, char** argv) {
    auto img = read_raw(argc > 1 ? argv[1] : "image.raw");
    std::vector<unsigned char> out((size_t)N * N), ref((size_t)N * N);
    unsigned char *d_in, *d_out;
    CHECK(cudaMalloc(&d_in, (size_t)N * N)); CHECK(cudaMalloc(&d_out, (size_t)N * N));
    CHECK(cudaMemcpy(d_in, img.data(), (size_t)N * N, cudaMemcpyHostToDevice));

    dim3 block(16, 16), grid((N + 15) / 16, (N + 15) / 16);
    blur_naive<<<grid, block>>>(d_in, d_out, N);              // warm-up
    CHECK(cudaDeviceSynchronize());
    cudaEvent_t a, b; cudaEventCreate(&a); cudaEventCreate(&b);
    cudaEventRecord(a);
    for (int r = 0; r < REPS; r++) blur_naive<<<grid, block>>>(d_in, d_out, N);
    cudaEventRecord(b); CHECK(cudaEventSynchronize(b));
    float ms; cudaEventElapsedTime(&ms, a, b); ms /= REPS;

    CHECK(cudaMemcpy(out.data(), d_out, (size_t)N * N, cudaMemcpyDeviceToHost));
    blur_cpu(img.data(), ref.data());
    size_t mm = count_mismatch(out.data(), ref.data());
    write_raw("blur_naive.raw", out.data());
    printf("naive: %.4f ms/kernel (avg of %d), mismatches vs CPU = %zu\n", ms, REPS, mm);
    write_metrics("naive", ms, -1, mm);
    return 0;
}
