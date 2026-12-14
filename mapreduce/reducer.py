#!/usr/bin/env python3
# reducer.py - REDUCE step: sums the counts per path and prints the top 20.
# Hadoop Streaming hands the reducer its input sorted by key, so a running sum
# per key is enough (no need to keep every key in memory); the top-20 is then
# taken over all keys this reducer saw. Run the job with ONE reduce task
# (-numReduceTasks 1) so that reducer sees every path and its top-20 is global.
import sys, heapq

TOP = 20


def reduce_sorted(lines):
    cur, total = None, 0
    for line in lines:
        path, count = line.rstrip("\n").split("\t")
        if path != cur:
            if cur is not None:
                yield cur, total
            cur, total = path, 0
        total += int(count)
    if cur is not None:
        yield cur, total


if __name__ == "__main__":
    for path, c in heapq.nlargest(TOP, reduce_sorted(sys.stdin), key=lambda kv: (kv[1], kv[0])):
        print(f"{path}\t{c}")
