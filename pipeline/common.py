"""Shared stage functions for the three Part-I pipeline versions.

Stage 1  Parse            raw line  -> record (ip, status, bytes)  [strings]
Stage 2  Filter/Transform record    -> (ip, bucket, bytes) or dropped if malformed
Stage 3  Aggregate        records   -> per-IP [requests, bytes] + per-bucket counts
"""
import json, os, re

ROLL = "FA22-BCS-101"
LOG_RE = re.compile(r'^(\S+) \S+ \S+ \[[^\]]*\] "[^"]*" (\S+) (\S+)\s*$')
BUCKETS = ("2xx", "3xx", "4xx", "5xx")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


# ---------------- stage 1: parse ----------------
def parse(lines):
    """Return one record per line; malformed lines become None."""
    out = []
    match = LOG_RE.match
    for line in lines:
        m = match(line)
        out.append((m.group(1), m.group(2), m.group(3)) if m else None)
    return out


# ---------------- stage 2: filter / transform ----------------
def filter_transform(records):
    """Drop malformed records, convert fields, bucket the status code."""
    out = []
    for r in records:
        if r is None:
            continue
        ip, status, nbytes = r
        if not (status.isdigit() and nbytes.isdigit()):
            continue
        s = int(status)
        if not 200 <= s <= 599:
            continue
        out.append((ip, BUCKETS[s // 100 - 2], int(nbytes)))
    return out


# ---------------- stage 3: aggregate ----------------
def new_agg():
    return {"lines": 0, "per_ip": {}, "status": dict.fromkeys(BUCKETS, 0)}


def aggregate(records, agg, n_lines):
    per_ip, status = agg["per_ip"], agg["status"]
    for ip, bucket, nbytes in records:
        e = per_ip.get(ip)
        if e is None:
            per_ip[ip] = [1, nbytes]
        else:
            e[0] += 1
            e[1] += nbytes
        status[bucket] += 1
    agg["lines"] += n_lines
    return agg


def merge(aggs):
    """Root-side reduction of N partial aggregates."""
    total = new_agg()
    for a in aggs:
        total["lines"] += a["lines"]
        for b in BUCKETS:
            total["status"][b] += a["status"][b]
        for ip, (c, nb) in a["per_ip"].items():
            e = total["per_ip"].get(ip)
            if e is None:
                total["per_ip"][ip] = [c, nb]
            else:
                e[0] += c
                e[1] += nb
    return total


def run_stages(lines, agg=None):
    """Full Parse -> Filter -> Aggregate on one chunk (used by data-parallel workers)."""
    agg = agg or new_agg()
    return aggregate(filter_transform(parse(lines)), agg, len(lines))


# ---------------- input splitting ----------------
def chunk_offsets(path, n):
    """Split the file into n byte ranges of (almost) equal size, aligned to line starts."""
    size = os.path.getsize(path)
    cuts = [0]
    with open(path, "rb") as f:
        for i in range(1, n):
            f.seek(size * i // n)
            f.readline()                     # move to the start of the next line
            cuts.append(f.tell())
    cuts.append(size)
    return [(cuts[i], cuts[i + 1]) for i in range(n)]


def read_range(path, start, end):
    with open(path, "rb") as f:
        f.seek(start)
        data = f.read(end - start)
    return data.decode().splitlines()


# ---------------- output ----------------
def summary(agg, mode, workers, elapsed):
    top_ip, (top_req, _) = max(agg["per_ip"].items(), key=lambda kv: (kv[1][0], kv[0]))
    return {
        "roll": ROLL,
        "mode": mode,
        "num_workers": workers,
        "elapsed_seconds": round(elapsed, 4),
        "total_lines": agg["lines"],
        "status_counts": agg["status"],
        "top_ip": top_ip,
        "top_ip_requests": top_req,
    }


def write_summary(s):
    path = os.path.join(ROOT, f"summary_{s['mode']}.json")
    with open(path, "w") as f:
        json.dump(s, f, indent=2)
    return path


def append_result(mode, workers, run, elapsed, extra=""):
    path = os.path.join(ROOT, "results.csv")
    new = not os.path.exists(path)
    with open(path, "a") as f:
        if new:
            f.write("mode,workers,run,elapsed_seconds,lines_per_second,note\n")
        f.write(f"{mode},{workers},{run},{elapsed:.4f},{500000/elapsed:.0f},{extra}\n")
