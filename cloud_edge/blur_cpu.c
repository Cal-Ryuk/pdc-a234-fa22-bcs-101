/* Part IV - CPU-only 5x5 box blur (same filter as Part III), parallelised with OpenMP.
 * The SAME program/binary-source is run on the edge device and on the cloud VM.
 *
 * Build: gcc -O3 -fopenmp blur_cpu.c -o blur_cpu
 * Run:   ./blur_cpu image.raw [reps] [threads]
 * Prints machine info, per-thread-count timings, and writes blur_cpu_<host>.json
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <omp.h>

#define N 4096
#define R 2

static void blur(const unsigned char *in, unsigned char *out) {
    #pragma omp parallel for schedule(static)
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

int main(int argc, char **argv) {
    const char *path = argc > 1 ? argv[1] : "image.raw";
    int reps = argc > 2 ? atoi(argv[2]) : 10;
    int maxt = argc > 3 ? atoi(argv[3]) : omp_get_num_procs();
    unsigned char *in = malloc((size_t)N * N), *out = malloc((size_t)N * N);
    FILE *f = fopen(path, "rb");
    if (!f || fread(in, 1, (size_t)N * N, f) != (size_t)N * N) { fprintf(stderr, "cannot read %s\n", path); return 1; }
    fclose(f);
    char host[128]; gethostname(host, sizeof host);
    printf("host=%s logical_cpus=%d\n", host, omp_get_num_procs());

    double best1 = 0, bestp = 0; unsigned long checksum = 0;
    int ts[16], nt = 0;
    for (int t = 1; t < maxt; t *= 2) ts[nt++] = t;
    ts[nt++] = maxt;
    for (int k = 0; k < nt; k++) {
        int t = ts[k];
        omp_set_num_threads(t);
        blur(in, out);                                    /* warm-up */
        double t0 = omp_get_wtime();
        for (int r = 0; r < reps; r++) blur(in, out);
        double ms = (omp_get_wtime() - t0) * 1000.0 / reps;
        printf("threads=%d  %.2f ms per blur (avg of %d)\n", t, ms, reps);
        if (t == 1) best1 = ms;
        bestp = ms;
    }
    for (size_t i = 0; i < (size_t)N * N; i++) checksum += out[i];
    char name[200]; snprintf(name, sizeof name, "blur_cpu_%s.json", host);
    f = fopen(name, "w");
    fprintf(f, "{\"host\": \"%s\", \"logical_cpus\": %d, \"ms_1_thread\": %.2f, \"ms_all_threads\": %.2f, \"reps\": %d, \"checksum\": %lu}\n",
            host, omp_get_num_procs(), best1, bestp, reps, checksum);
    fclose(f);
    printf("checksum=%lu  wrote %s\n", checksum, name);
    return 0;
}
