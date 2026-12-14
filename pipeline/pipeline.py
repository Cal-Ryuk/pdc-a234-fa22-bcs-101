"""Part I.2 - TASK / PIPELINE PARALLELISM (producer-consumer over queues).

The data is NOT split among identical workers. Instead the three STAGES run as
three concurrent processes connected by multiprocessing queues:

  reader (main) --q1--> [Parse proc] --q2--> [Filter proc] --q3--> [Aggregate proc] --result-->

The log is streamed in chunks of CHUNK lines. While chunk i is being
Aggregated, chunk i+1 can be in Filter and chunk i+2 in Parse. Each stage logs
the wall-clock start/end of every chunk it handles to pipeline_trace.csv, which
is used to prove (and plot) that the stages really overlap in time.

Usage: python pipeline/pipeline.py [log.txt] [--chunk 10000] [--runs 3]
"""
import argparse, os, statistics, time
from itertools import islice
from multiprocessing import Process, Queue
import common as C

STOP = None


def parse_stage(qin, qout, tq, t0):
    trace = []
    while (item := qin.get()) is not STOP:
        i, lines = item
        a = time.perf_counter()
        recs = C.parse(lines)
        trace.append(("parse", i, a - t0, time.perf_counter() - t0))
        qout.put((i, recs, len(lines)))
    qout.put(STOP); tq.put(trace)


def filter_stage(qin, qout, tq, t0):
    trace = []
    while (item := qin.get()) is not STOP:
        i, recs, n = item
        a = time.perf_counter()
        out = C.filter_transform(recs)
        trace.append(("filter", i, a - t0, time.perf_counter() - t0))
        qout.put((i, out, n))
    qout.put(STOP); tq.put(trace)


def aggregate_stage(qin, res, tq, t0):
    trace, agg = [], C.new_agg()
    while (item := qin.get()) is not STOP:
        i, recs, n = item
        a = time.perf_counter()
        C.aggregate(recs, agg, n)
        trace.append(("aggregate", i, a - t0, time.perf_counter() - t0))
    res.put(agg); tq.put(trace)


def run(path, chunk):
    q1, q2, q3, res, tq = Queue(8), Queue(8), Queue(8), Queue(), Queue()
    t0 = time.perf_counter()
    procs = [Process(target=parse_stage, args=(q1, q2, tq, t0)),
             Process(target=filter_stage, args=(q2, q3, tq, t0)),
             Process(target=aggregate_stage, args=(q3, res, tq, t0))]
    for p in procs:
        p.start()
    with open(path) as f:                      # producer: stream the file chunk by chunk
        i = 0
        while buf := list(islice(f, chunk)):
            q1.put((i, buf)); i += 1
    q1.put(STOP)
    agg = res.get()
    traces = [tq.get() for _ in procs]
    for p in procs:
        p.join()
    elapsed = time.perf_counter() - t0
    return agg, elapsed, [t for tr in traces for t in tr]


def baseline(path):
    """Single-process baseline: same three stages, one after the other, same chunking."""
    t0 = time.perf_counter()
    agg = C.new_agg()
    with open(path) as f:
        lines = f.read().splitlines()
    for s in range(0, len(lines), CHUNK):
        part = lines[s:s + CHUNK]
        C.aggregate(C.filter_transform(C.parse(part)), agg, len(part))
    return agg, time.perf_counter() - t0


CHUNK = 10000
if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("log", nargs="?", default="log.txt")
    ap.add_argument("--chunk", type=int, default=10000)
    ap.add_argument("--runs", type=int, default=3)
    a = ap.parse_args()
    CHUNK = a.chunk

    bt = []
    for r in range(1, a.runs + 1):
        _, el = baseline(a.log); bt.append(el)
        C.append_result("sequential_baseline", 1, r, el)
    pt = []
    for r in range(1, a.runs + 1):
        agg, el, trace = run(a.log, CHUNK); pt.append(el)
        C.append_result("pipeline", 3, r, el, f"chunk={CHUNK}")
    s = C.summary(agg, "pipeline", 3, statistics.median(pt))
    print("wrote", C.write_summary(s))

    with open(os.path.join(C.ROOT, "pipeline_trace.csv"), "w") as f:
        f.write("stage,chunk,start_s,end_s\n")
        for st, i, a0, a1 in sorted(trace, key=lambda t: (t[2], t[0])):
            if st != "read":
                f.write(f"{st},{i},{a0:.5f},{a1:.5f}\n")
    # how many chunk-handlings were running at the same moment as another stage?
    busy = {st: sum(e - s for x, _, s, e in trace if x == st) for st in ("parse", "filter", "aggregate")}
    b, p = statistics.median(bt), statistics.median(pt)
    print(f"baseline (1 process, sequential stages): {b:.3f}s -> {500000/b:,.0f} lines/s")
    print(f"pipeline (3 stage processes):            {p:.3f}s -> {500000/p:,.0f} lines/s  (x{b/p:.2f})")
    print("busy time per stage (last run):", {k: round(v, 3) for k, v in busy.items()})
