// Version 2 - OPTIMIZED 5x5 box blur with SHARED MEMORY tiling.
// Each 32x16 block cooperatively loads its (32+4)x(16+4) input tile (tile +
// 2-pixel halo) into shared memory ONCE, using row-contiguous (coalesced)
// global loads: consecutive threadIdx.x -> consecutive addresses. Every pixel
// is then read 25x from fast on-chip shared memory instead of global memory,
// so overlapping neighbours are no longer re-fetched by each thread.
// The block is 32 wide so each warp covers one full 32-byte-aligned row segment.
// Build: nvcc -O3 -arch=sm_75 -Xptxas -v optimized.cu -o optimized
//        (-Xptxas -v prints "bytes smem" -> proof shared memory is used)
// Run:   ./optimized image.raw
#include "common.h"

#define BX 32
#define BY 16
#define TW (BX + 2 * R)   // 36
#define TH (BY + 2 * R)   // 20

__global__ void blur_shared(const unsigned char* __restrict__ in, unsigned char* __restrict__ out,
                            int n, int row0, int row1) {
    __shared__ unsigned char tile[TH][TW + 1];   // +1 column padding
    int x0 = blockIdx.x * BX, y0 = row0 + blockIdx.y * BY;
    int tid = threadIdx.y * BX + threadIdx.x;

    // cooperative, coalesced load of tile + halo (720 bytes by 512 threads)
    for (int i = tid; i < TH * TW; i += BX * BY) {
        int ty = i / TW, tx = i % TW;
        int gy = min(max(y0 + ty - R, 0), n - 1);
        int gx = min(max(x0 + tx - R, 0), n - 1);
        tile[ty][tx] = in[gy * n + gx];
    }
    __syncthreads();

    int x = x0 + threadIdx.x, y = y0 + threadIdx.y;
    if (x >= n || y >= row1) return;
    int s = 0;
    #pragma unroll
    for (int dy = 0; dy < 5; dy++)
        #pragma unroll
        for (int dx = 0; dx < 5; dx++)
            s += tile[threadIdx.y + dy][threadIdx.x + dx];   // 25 shared-memory reads
    out[y * n + x] = (unsigned char)(s / 25);
}

#ifndef NO_MAIN
int main(int argc, char** argv) {
    auto img = read_raw(argc > 1 ? argv[1] : "image.raw");
    std::vector<unsigned char> out((size_t)N * N), ref((size_t)N * N);
    unsigned char *d_in, *d_out;
    CHECK(cudaMalloc(&d_in, (size_t)N * N)); CHECK(cudaMalloc(&d_out, (size_t)N * N));
    CHECK(cudaMemcpy(d_in, img.data(), (size_t)N * N, cudaMemcpyHostToDevice));

    dim3 block(BX, BY), grid((N + BX - 1) / BX, (N + BY - 1) / BY);
    blur_shared<<<grid, block>>>(d_in, d_out, N, 0, N);       // warm-up
    CHECK(cudaDeviceSynchronize());
    cudaEvent_t a, b; cudaEventCreate(&a); cudaEventCreate(&b);
    cudaEventRecord(a);
    for (int r = 0; r < REPS; r++) blur_shared<<<grid, block>>>(d_in, d_out, N, 0, N);
    cudaEventRecord(b); CHECK(cudaEventSynchronize(b));
    float ms; cudaEventElapsedTime(&ms, a, b); ms /= REPS;

    CHECK(cudaMemcpy(out.data(), d_out, (size_t)N * N, cudaMemcpyDeviceToHost));
    blur_cpu(img.data(), ref.data());
    size_t mm = count_mismatch(out.data(), ref.data());
    write_raw("blur_optimized.raw", out.data());
    cudaFuncAttributes fa; cudaFuncGetAttributes(&fa, blur_shared);
    printf("optimized: %.4f ms/kernel (avg of %d), static shared mem per block = %zu bytes, mismatches vs CPU = %zu\n",
           ms, REPS, fa.sharedSizeBytes, mm);
    write_metrics("optimized", ms, -1, mm);
    return 0;
}
#endif
