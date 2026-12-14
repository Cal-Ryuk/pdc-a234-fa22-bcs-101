#!/usr/bin/env bash
# Polls (every 10 ms) for a file being copied in from the edge device and logs
# when it first appears and when it reaches its full size.
f="$1"; size="$2"; out="$3"
while [ ! -e "$f" ]; do sleep 0.01; done
echo "first_byte $(date +%s.%N)" >> "$out"
while [ "$(stat -c %s "$f" 2>/dev/null || echo 0)" -lt "$size" ]; do sleep 0.01; done
echo "complete $(date +%s.%N)" >> "$out"
