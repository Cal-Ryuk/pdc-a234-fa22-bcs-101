#!/usr/bin/env python3
# mapper.py - MAP step: emits (path, 1) for every request line.
# Adapted from the Appendix C starter: the regex accepts any HTTP method (gen_log.py
# only produces GET, but this keeps the mapper correct for real logs) and skips
# malformed lines. Works as a Hadoop Streaming mapper (stdin -> "path\t1" lines)
# and is imported by spark_job.py so both engines use the same map function.
import sys, re

PATTERN = re.compile(r'"[A-Z]+ (\S+) HTTP/[\d.]+"')


def map_line(line):
    m = PATTERN.search(line)
    if m:
        yield (m.group(1), 1)


if __name__ == "__main__":
    for line in sys.stdin:
        for path, one in map_line(line):
            print(f"{path}\t{one}")
