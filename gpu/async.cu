// Version 3 - ASYNCHRONOUS 5x5 box blur with 4 CUDA streams.
// The image is split into 4 horizontal bands. Band b is handled entirely in
// stream b:  H2D copy (band rows + 2-row halo) -> shared-memory blur kernel on
// the band -> D2H copy of the band's output. Host buffers are pinned
// (cudaMallocHost) so cudaMemcpyAsync is truly asynchronous, and the T4's
// copy engines overlap band b's transfers with band b-1's kernel.
// Per-operation cudaEvents give a timeline that shows the overlap.
// Build: nvcc -O3 -arch=sm_75 -Xptxas -v async.cu -o async
// Run:   ./async image.raw
#define NO_MAIN
#include "optimized.cu"

static const int NS = 4;

int main(int argc, char** argv) {
    auto img = read_raw(argc > 1 ? argv[1] : "image.raw");
    std::vector<unsigned char> ref((size_t)N * N);
    unsigned char *h_in, *h_out, *d_in, *d_out;
    CHECK(cudaMallocHost(&h_in, (size_t)N * N)); CHECK(cudaMallocHost(&h_out, (size_t)N * N));
    memcpy(h_in, img.data(), (size_t)N * N);
    CHECK(cudaMalloc(&d_in, (size_t)N * N)); CHECK(cudaMalloc(&d_out, (size_t)N * N));
    cudaStream_t st[NS];
    for (int s = 0; s < NS; s++) CHECK(cudaStreamCreate(&st[s]));
    const int band = N / NS;
    dim3 block(BX, BY);

    // ---- compute-only time: the 4 band kernels with data already resident
    for (int s = 0; s < NS; s++) {
        dim3 grid((N + BX - 1) / BX, (band + BY - 1) / BY);
        blur_shared<<<grid, block, 0, st[s]>>>(d_in, d_out, N, s * band, (s + 1) * band);
    }
    CHECK(cudaDeviceSynchronize());
    cudaEvent_t k0, k1; cudaEventCreate(&k0); cudaEventCreate(&k1);
    cudaEventRecord(k0);
    for (int r = 0; r < REPS; r++)
        for (int s = 0; s < NS; s++) {
            dim3 grid((N + BX - 1) / BX, (band + BY - 1) / BY);
            blur_shared<<<grid, block>>>(d_in, d_out, N, s * band, (s + 1) * band);
        }
    cudaEventRecord(k1); CHECK(cudaEventSynchronize(k1));
    float kernel_ms; cudaEventElapsedTime(&kernel_ms, k0, k1); kernel_ms /= REPS;

    // ---- one pipelined run: H2D / kernel / D2H of the 4 bands overlapped
    auto run_async = [&](bool record, cudaEvent_t ev[NS][6], cudaEvent_t t0, cudaEvent_t t1) {
        cudaEventRecord(t0);
        for (int s = 0; s < NS; s++) {
            int r0 = s * band, r1 = (s + 1) * band;
            int c0 = r0 - R < 0 ? 0 : r0 - R, c1 = r1 + R > N ? N : r1 + R;   // rows to copy incl. halo
            if (record) cudaEventRecord(ev[s][0], st[s]);
            cudaMemcpyAsync(d_in + (size_t)c0 * N, h_in + (size_t)c0 * N, (size_t)(c1 - c0) * N,
                            cudaMemcpyHostToDevice, st[s]);
            if (record) cudaEventRecord(ev[s][1], st[s]);
            dim3 grid((N + BX - 1) / BX, (band + BY - 1) / BY);
            if (record) cudaEventRecord(ev[s][2], st[s]);
            blur_shared<<<grid, block, 0, st[s]>>>(d_in, d_out, N, r0, r1);
            if (record) cudaEventRecord(ev[s][3], st[s]);
            if (record) cudaEventRecord(ev[s][4], st[s]);
            cudaMemcpyAsync(h_out + (size_t)r0 * N, d_out + (size_t)r0 * N, (size_t)band * N,
                            cudaMemcpyDeviceToHost, st[s]);
            if (record) cudaEventRecord(ev[s][5], st[s]);
        }
        for (int s = 0; s < NS; s++) cudaStreamSynchronize(st[s]);
        cudaEventRecord(t1); cudaEventSynchronize(t1);
    };
    cudaEvent_t ev[NS][6], t0, t1;
    for (int s = 0; s < NS; s++) for (int i = 0; i < 6; i++) cudaEventCreate(&ev[s][i]);
    cudaEventCreate(&t0); cudaEventCreate(&t1);
    run_async(false, ev, t0, t1);                               // warm-up
    float async_ms = 0;
    for (int r = 0; r < REPS; r++) { run_async(false, ev, t0, t1); float m; cudaEventElapsedTime(&m, t0, t1); async_ms += m; }
    async_ms /= REPS;

    // ---- the same work done SYNCHRONOUSLY (copy all -> kernel -> copy all), for comparison
    float sync_ms = 0;
    for (int r = 0; r < REPS; r++) {
        cudaEventRecord(t0);
        cudaMemcpy(d_in, h_in, (size_t)N * N, cudaMemcpyHostToDevice);
        dim3 grid((N + BX - 1) / BX, (N + BY - 1) / BY);
        blur_shared<<<grid, block>>>(d_in, d_out, N, 0, N);
        cudaMemcpy(h_out, d_out, (size_t)N * N, cudaMemcpyDeviceToHost);
        cudaEventRecord(t1); cudaEventSynchronize(t1);
        float m; cudaEventElapsedTime(&m, t0, t1); sync_ms += m;
    }
    sync_ms /= REPS;

    // ---- final recorded run -> timeline + correctness
    memset(h_out, 0, (size_t)N * N);
    run_async(true, ev, t0, t1);
    FILE* tl = fopen("async_timeline.csv", "w");
    fprintf(tl, "stream,op,start_ms,end_ms\n");
    const char* ops[3] = {"H2D", "kernel", "D2H"};
    printf("\nTimeline of one asynchronous run (ms from start):\n");
    for (int s = 0; s < NS; s++)
        for (int o = 0; o < 3; o++) {
            float a, b; cudaEventElapsedTime(&a, t0, ev[s][2 * o]); cudaEventElapsedTime(&b, t0, ev[s][2 * o + 1]);
            fprintf(tl, "%d,%s,%.4f,%.4f\n", s, ops[o], a, b);
            printf("  stream %d %-6s %8.4f -> %8.4f\n", s, ops[o], a, b);
        }
    fclose(tl);
    blur_cpu(img.data(), ref.data());
    size_t mm = count_mismatch(h_out, ref.data());
    write_raw("blur_async.raw", h_out);
    printf("\nasync: compute-only %.4f ms | total incl. transfers %.4f ms (4 streams) vs %.4f ms synchronous | "
           "overlap saves %.1f%% | mismatches vs CPU = %zu\n",
           kernel_ms, async_ms, sync_ms, 100.0 * (sync_ms - async_ms) / sync_ms, mm);
    write_metrics("async", kernel_ms, async_ms, mm);
    FILE* f = fopen("async_vs_sync.json", "w");
    fprintf(f, "{\"async_ms\": %.4f, \"sync_ms\": %.4f}\n", async_ms, sync_ms); fclose(f);
    return 0;
}
