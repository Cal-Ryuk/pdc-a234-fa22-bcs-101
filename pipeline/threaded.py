"""Part I.3 - MULTITHREADING version of the data-parallel pipeline.

Identical to data_parallel.py (same byte-range split, same full
Parse -> Filter -> Aggregate per chunk, same root-side merge) except the N
workers are threading.Thread objects inside ONE Python process instead of N
processes. Because the work is pure-Python and CPU-bound, the Global
Interpreter Lock lets only one thread execute bytecode at a time.

Usage: python pipeline/threaded.py [log.txt] [--workers 1 2 4 8] [--runs 3]
"""
import argparse, statistics, threading, time
import common as C


def run(path, n):
    t0 = time.perf_counter()
    ranges = C.chunk_offsets(path, n)
    partials = [None] * n

    def worker(i, start, end):
        partials[i] = C.run_stages(C.read_range(path, start, end))

    threads = [threading.Thread(target=worker, args=(i, s, e)) for i, (s, e) in enumerate(ranges)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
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
            C.append_result("threaded", n, r, el)
            if n == a.summary_workers and r == a.runs:
                s = C.summary(agg, "threaded", n, statistics.median(times))
                print("wrote", C.write_summary(s))
        print(f"threaded N={n}: median {statistics.median(times):.3f}s  runs={['%.3f' % t for t in times]}")
