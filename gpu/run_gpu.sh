#!/usr/bin/env bash
# Builds and benchmarks the three blur kernels on the T4 and collects evidence.
# Usage (from repo root, on a T4 GPU machine): bash gpu/run_gpu.sh
set -e
cd "$(dirname "$0")"
[ -f image.raw ] || python3 ../gen_image.py FA22-BCS-101 image.raw
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv | tee gpu_info.txt
nvcc --version | tail -2 | tee -a gpu_info.txt

# compiler diagnostics: -Xptxas -v reports registers and "bytes smem" per kernel
for v in naive optimized async; do
  echo "===== nvcc -O3 -arch=sm_75 -Xptxas -v $v.cu" | tee -a ptxas_report.txt
  nvcc -O3 -arch=sm_75 -Xptxas -v $v.cu -o $v 2>&1 | tee -a ptxas_report.txt
done

./naive image.raw     | tee run_naive.txt
./optimized image.raw | tee run_optimized.txt
./async image.raw     | tee run_async.txt
cat kernel_metrics_*.json
# keep the clean benchmark results: the profiler runs below re-run the binaries and would overwrite them
mkdir -p results && cp kernel_metrics_*.json async_timeline.csv async_vs_sync.json results/

# profiler evidence (best effort - some hosted GPUs restrict perf counters)
if command -v nsys >/dev/null; then
  nsys profile -o async_profile --force-overwrite true --stats=true ./async image.raw > nsys_async.txt 2>&1 || true
  nsys profile -o opt_profile --force-overwrite true --stats=true ./optimized image.raw > nsys_optimized.txt 2>&1 || true
fi
if command -v ncu >/dev/null; then
  ncu --kernel-name regex:blur --launch-count 2 \
      --metrics l1tex__data_pipe_lsu_wavefronts_mem_shared_op_ld.sum,l1tex__t_bytes_pipe_lsu_mem_global_op_ld.sum,dram__bytes_read.sum,gpu__time_duration.sum \
      ./optimized image.raw > ncu_optimized.txt 2>&1 || true
  ncu --kernel-name regex:blur --launch-count 1 \
      --metrics l1tex__data_pipe_lsu_wavefronts_mem_shared_op_ld.sum,l1tex__t_bytes_pipe_lsu_mem_global_op_ld.sum,dram__bytes_read.sum,gpu__time_duration.sum \
      ./naive image.raw > ncu_naive.txt 2>&1 || true
fi
cp results/kernel_metrics_*.json . && cp results/async_timeline.csv results/async_vs_sync.json .
rm -f image.raw *.raw
