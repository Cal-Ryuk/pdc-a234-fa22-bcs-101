# Part IV - Cloud vs. Edge timing notes (FA22-BCS-101)

Program: `blur_cpu.c` - CPU-only 5x5 box blur of the 4096x4096 Part-III image, OpenMP-parallel,
built with `gcc -O3 -fopenmp blur_cpu.c -o blur_cpu` and run as `./blur_cpu image.raw 10`
(10 timed repetitions after one warm-up, for 1, 2, ... all logical CPUs). Same source on both machines;
identical output checksum (2114390673) on both, and identical input (md5 dce6cd976d32bd7a1849f3a7310930ed).

| | Edge device | Cloud VM |
|---|---|---|
| Machine | Zain's laptop, Intel Core i5-13500HX, Linux VM with 4 vCPU / 4 GB (Ubuntu 22.04) | Remote cloud Linux VM in a data centre, 2 vCPU Intel Xeon @ 2.30 GHz / 8 GB (Ubuntu 24.04) |
| Reached via | local shell | remote shell session over the internet |
| 1 thread | 62.38 ms / blur | 76.07 ms / blur |
| 2 threads | 31.52 ms / blur | 37.07 ms / blur |
| all vCPUs | 21.43 ms / blur (4 threads; 17.27 ms in an earlier run) | 37.07 ms / blur (2 threads) |

## Data-transfer cost (edge -> cloud copy of the input)

Measured end-to-end over the internet (file copy through the remote session, used in place of scp): the copy was started on the edge side and a watcher on the cloud VM
(`watch_arrival.sh`, polls every 10 ms) logged when the complete file had arrived; md5 checked after.

| File | Size | Edge -> cloud copy time | Effective rate |
|---|---|---|---|
| image.raw (Part III/IV input) | 16.8 MB | 9.42 s | 1.8 MB/s |
| log.txt (Part I/V input) | 38.4 MB | 17.29 s | 2.2 MB/s |

The two points give a marginal bandwidth of (38.4-16.8) MB / (17.29-9.42) s = ~2.7 MB/s (~22 Mbit/s uplink)
plus ~3.2 s of fixed per-transfer overhead (connection/session setup, authentication).

## Bottom line

Compute for one blur: 21 ms (edge) vs 37 ms (cloud). Copying its input to the cloud: ~9,400 ms.
Offloading this job to the cloud is ~250x slower end-to-end than just running it on the edge.
Break-even: the cloud would only pay off if the job reused the same uploaded data for thousands of
blurs, or if the cloud instance were much larger (e.g. a 32-vCPU VM or a GPU instance) AND the data
were already in the cloud.

Note on the cloud machine: the course's free-tier options (AWS t2/t3.micro, GCP e2-micro, Azure B1s)
are 1-2 vCPU burstable VMs, i.e. the same class as the 2-vCPU VM used here.
