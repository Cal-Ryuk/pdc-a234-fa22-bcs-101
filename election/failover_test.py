"""Fault-tolerance test for Part II.

1. starts node0..node4 as 5 separate OS processes
2. waits for them to agree on a leader (expected: node4, the highest id)
3. kill -9's the leader's process (SIGKILL - no clean shutdown, no goodbye message)
4. polls the survivors every 100 ms until ALL of them report the same new leader,
   checks it is the highest-id node still alive, and that it happened within 10 s
5. repeats with the new leader (kills node3 -> expects node2)
6. restarts node4 -> it bullies its way back to leadership
No surviving node is ever restarted. Results -> failover_result.txt
"""
import os, signal, subprocess, sys, time, datetime, xmlrpc.client
HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "election_log.txt")
N = 5


def stamp(msg):
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    with open(LOG, "a") as f:
        f.write(f"{ts} | TEST  | {msg}\n")
    print(ts, msg, flush=True)


def leaders(alive):
    out = {}
    for i in alive:
        try:
            out[i] = xmlrpc.client.ServerProxy(f"http://127.0.0.1:{9000+i}").status()["leader"]
        except Exception:
            out[i] = "?"
    return out


def start(i):
    return subprocess.Popen([sys.executable, os.path.join(HERE, "node.py"), "--id", str(i)])


def wait_agree(alive, expect, t0, limit=10.0):
    while time.time() - t0 < limit:
        l = leaders(alive)
        if all(v == expect for v in l.values()):
            return time.time() - t0, l
        time.sleep(0.1)
    return None, leaders(alive)


if __name__ == "__main__":
    if os.path.exists(LOG):
        os.remove(LOG)
    res = []
    procs = {i: start(i) for i in range(N)}
    stamp(f"started 5 node processes, pids={ {i: p.pid for i, p in procs.items()} }")
    dt, l = wait_agree(set(procs), 4, time.time(), 15)
    stamp(f"initial agreement on leader node4 after {dt:.2f}s: {l}")
    res.append(f"initial leader: node4 (all agree after {dt:.2f}s from launch) {l}")
    time.sleep(4)                                   # steady state: heartbeats flowing

    for victim, expect in ((4, 3), (3, 2)):
        stamp(f"KILL -9 leader node{victim} (pid {procs[victim].pid})")
        t0 = time.time()
        os.kill(procs[victim].pid, signal.SIGKILL); procs[victim].wait(); del procs[victim]
        dt, l = wait_agree(set(procs), expect, t0)
        ok = dt is not None and dt <= 10
        stamp(f"survivors {sorted(procs)} agree on leader node{expect} {dt:.2f}s after the kill -> {'PASS' if ok else 'FAIL'} {l}")
        res.append(f"kill node{victim}: new leader node{expect} agreed by all survivors after {dt:.2f}s  [{'PASS' if ok else 'FAIL'} <= 10s]  {l}")
        time.sleep(4)

    stamp("RESTART node4 (recovered node rejoins)")
    t0 = time.time(); procs[4] = start(4)
    dt, l = wait_agree(set(procs), 4, t0)
    stamp(f"all nodes accept node4 as leader again after {dt:.2f}s {l}")
    res.append(f"node4 restarted: bullies back to leader after {dt:.2f}s {l}")
    time.sleep(2)
    for p in procs.values():
        p.kill()
    open(os.path.join(HERE, "failover_result.txt"), "w").write("\n".join(res) + "\n")
    print("\n".join(res))
