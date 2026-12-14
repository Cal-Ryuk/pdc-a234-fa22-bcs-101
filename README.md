# CSC334 Parallel & Distributed Computing — Assignment 3 & 4

**Zain ul Hassan · FA22-BCS-101 · BCS-8 · Fall 2026**  
Report: [`report/FA22-BCS-101.pdf`](report/FA22-BCS-101.pdf)

| Part | Folder | Run | Key result |
|---|---|---|---|
| I – log pipeline | `pipeline/` | `python gen_log.py FA22-BCS-101 log.txt`<br>`python pipeline/data_parallel.py log.txt`<br>`python pipeline/pipeline.py log.txt`<br>`python pipeline/threaded.py log.txt` | multiprocessing 2.69× on 4 workers; threads ≈1.0× (GIL); 3-stage pipeline 1,026,361 lines/s vs 860,877 baseline |
| II – Bully election | `election/` | `python election/node.py --id <0-4>` (×5) or `python election/failover_test.py` | new leader (highest alive id) agreed 2.42 s after `kill -9` of the leader |
| III – CUDA blur | `gpu/` | on a T4: `bash gpu/run_gpu.sh` | naive 1.95 ms · shared-mem 1.18 ms (1.65×) · 4-stream async 2.07 ms vs 3.59 ms synchronous |
| IV – cloud vs edge | `cloud_edge/` | `gcc -O3 -fopenmp blur_cpu.c -o blur_cpu && ./blur_cpu image.raw 10` | edge 21.4 ms, cloud 37.1 ms, upload of the input 9.42 s — see `timing_notes.md` |
| V – MapReduce | `mapreduce/` | `bash mapreduce/spark_cluster.sh start; … add 1; … add 2`<br>`spark-submit --master spark://127.0.0.1:7077 --py-files mapreduce/mapper.py mapreduce/spark_job.py log.txt --workers 2` | top path `/checkout` 62,770; 1 vs 2 workers 2.50 s / 2.48 s (500k lines), 6.34 s / 4.57 s (4M lines) |

Required output files (repo root): `summary_data_parallel.json`, `summary_pipeline.json`, `summary_threaded.json`,
`results.csv`, `kernel_metrics_naive.json`, `kernel_metrics_optimized.json`, `kernel_metrics_async.json`, `mapreduce_metrics.json`.
Raw evidence: `pipeline_trace.csv`, `election/election_log.txt`, `gpu/results/` (ptxas, Nsight Compute, nsys, timeline),
`cloud_edge/run_*.txt`, `mapreduce/evidence/` (Spark REST dumps + UI screenshots).

`gen_log.py` and `gen_image.py` are the unmodified generators from Appendices A and B.  
The Hadoop-Streaming pair works stand-alone too: `cat log.txt | python mapreduce/mapper.py | sort | python mapreduce/reducer.py`.

Machines: laptop i5-13500HX (Linux VM, 4 vCPU) for Parts I, IV-edge and V timings; 2-vCPU Xeon cloud VM for Part II,
IV-cloud and the Spark UI screenshots; Google Colab Tesla T4 (CUDA 13.0) for Part III.
