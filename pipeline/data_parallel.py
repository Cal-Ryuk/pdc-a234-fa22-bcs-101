"""Part I.1 - DATA PARALLELISM (multiprocessing.Pool).

log.txt is split into N equal byte ranges. Each worker process runs the WHOLE
Parse -> Filter -> Aggregate sequence on its own range and returns a small
partial aggregate (one entry per IP). The root process merges the N partials.

Usage: python pipeline/data_parallel.py [log.txt] [--workers 1 2 4 8] [--runs 3]
"""
import argparse, statistics, time
from multiprocessing import Pool
import common as C


def worker(job):
    path, start, end = job
    return C.run_stages(C.read_range(path, start, end))


def run(path, n):
    t0 = time.perf_counter()
    jobs = [(path, s, e) for s, e in C.chunk_offsets(path, n)]
    with Pool(n) as pool:
        partials = pool.map(worker, jobs)
    agg = C.merge(partials)
    return agg, time.perf_counter() - t0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("log", nargs="?", default="log.txt")
    ap.add_argument("--workers", type=int, nargs="+", default=[1, 2, 4, 8])
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--summary-workers", type=int, default=4)
    a = ap.parse_args()
    for n in a.workers:
        times = []
        for r in range(1, a.runs + 1):
            agg, el = run(a.log, n)
            times.append(el)
            C.append_result("data_parallel", n, r, el)
            if n == a.summary_workers and r == a.runs:
                s = C.summary(agg, "data_parallel", n, statistics.median(times))
                print("wrote", C.write_summary(s))
        print(f"data_parallel N={n}: median {statistics.median(times):.3f}s  runs={['%.3f' % t for t in times]}")
