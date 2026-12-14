"""Part II - one cluster node running the BULLY leader-election algorithm over XML-RPC.

Start 5 copies:  python election/node.py --id 0 ... --id 4
Node i listens on port 9000+i and knows all 5 peers' addresses.

RPC methods exposed by every node (xmlrpc.server, one thread per request):
  election(sender)    -> "OK"      sender has a lower id and is starting an election;
                                   we answer OK and take the election over ourselves
  coordinator(leader) -> True      the sender announces itself as the new leader
  heartbeat(sender)   -> "ALIVE"   only answered meaningfully by the current leader
  status()            -> dict      used by the test harness

Failure detection: every follower sends the leader a heartbeat every HB_INTERVAL
seconds; after MISS_LIMIT consecutive failures it starts an election.
Every ELECTION / OK / COORDINATOR message sent or received, and every missed
heartbeat, is appended (with a millisecond timestamp) to election_log.txt.
"""
import argparse, datetime, http.client, os, threading, time, xmlrpc.client
from socketserver import ThreadingMixIn
from xmlrpc.server import SimpleXMLRPCServer, SimpleXMLRPCRequestHandler

HB_INTERVAL = 1.0      # heartbeat period (s)
MISS_LIMIT = 3         # missed heartbeats before an election is started
RPC_TIMEOUT = 0.5      # per-call socket timeout (s)
OK_WAIT = 1.0          # how long to wait for an OK from higher nodes
COORD_WAIT = 3.0       # after an OK, how long to wait for COORDINATOR before retrying


class TimeoutTransport(xmlrpc.client.Transport):
    def make_connection(self, host):
        return http.client.HTTPConnection(host, timeout=RPC_TIMEOUT)


class QuietHandler(SimpleXMLRPCRequestHandler):
    def log_message(self, *a):
        pass


class ThreadedServer(ThreadingMixIn, SimpleXMLRPCServer):
    daemon_threads = True
    allow_reuse_address = True


class Node:
    def __init__(self, nid, n, base_port, host, logfile):
        self.id, self.n = nid, n
        self.peers = {i: f"http://{host}:{base_port + i}" for i in range(n)}
        self.port = base_port + nid
        self.leader = None
        self.lock = threading.Lock()
        self.electing = False
        self.got_ok = threading.Event()
        self.got_coord = threading.Event()
        self.misses = 0
        self.logfile = logfile

    # ---------------- logging ----------------
    def log(self, direction, msg, peer="", extra=""):
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        line = f"{ts} | node{self.id} | {direction:<5} | {msg:<12} | {('node%s' % peer) if peer != '' else '-':<6} | {extra}\n"
        fd = os.open(self.logfile, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        os.write(fd, line.encode())          # single O_APPEND write -> lines never interleave
        os.close(fd)

    def proxy(self, i):
        return xmlrpc.client.ServerProxy(self.peers[i], transport=TimeoutTransport(), allow_none=True)

    # ---------------- RPC handlers ----------------
    def rpc_election(self, sender):
        self.log("RECV", "ELECTION", sender)
        self.log("SEND", "OK", sender, "I am alive and higher - taking over the election")
        threading.Thread(target=self.start_election, args=("received ELECTION from node%d" % sender,), daemon=True).start()
        return "OK"

    def rpc_coordinator(self, leader):
        self.log("RECV", "COORDINATOR", leader, f"new leader = node{leader}")
        with self.lock:
            self.leader = leader
            self.misses = 0
        self.got_coord.set()
        if leader < self.id:                 # a lower node claimed leadership - bully it
            threading.Thread(target=self.start_election, args=("lower node claimed leadership",), daemon=True).start()
        return True

    def rpc_heartbeat(self, sender):
        return "ALIVE" if self.leader == self.id else "NOT_LEADER"

    def rpc_status(self):
        return {"id": self.id, "leader": self.leader, "electing": self.electing}

    # ---------------- Bully algorithm ----------------
    def start_election(self, reason):
        with self.lock:
            if self.electing:
                return
            self.electing = True
        try:
            while True:
                self.log("INFO", "START_ELECT", "", reason)
                self.got_ok.clear(); self.got_coord.clear()
                higher = [i for i in range(self.id + 1, self.n)]
                threads = [threading.Thread(target=self.send_election, args=(i,)) for i in higher]
                for t in threads: t.start()
                for t in threads: t.join(OK_WAIT)
                if not self.got_ok.is_set():
                    self.become_leader()
                    return
                # someone higher is alive and took over - wait for its COORDINATOR
                if self.got_coord.wait(COORD_WAIT):
                    return
                reason = "OK received but no COORDINATOR within %.1fs - retrying" % COORD_WAIT
        finally:
            with self.lock:
                self.electing = False

    def send_election(self, i):
        self.log("SEND", "ELECTION", i)
        try:
            if self.proxy(i).election(self.id) == "OK":
                self.log("RECV", "OK", i)
                self.got_ok.set()
        except Exception as e:
            self.log("INFO", "NO_ANSWER", i, type(e).__name__)

    def become_leader(self):
        with self.lock:
            self.leader = self.id
            self.misses = 0
        self.log("INFO", "I_AM_LEADER", "", "no higher-id node answered")
        for i in range(self.n):
            if i != self.id:
                threading.Thread(target=self.send_coord, args=(i,), daemon=True).start()

    def send_coord(self, i):
        self.log("SEND", "COORDINATOR", i)
        try:
            self.proxy(i).coordinator(self.id)
        except Exception as e:
            self.log("INFO", "NO_ANSWER", i, type(e).__name__)

    # ---------------- heartbeat / failure detector ----------------
    def heartbeat_loop(self):
        while True:
            time.sleep(HB_INTERVAL)
            leader = self.leader
            if leader is None or leader == self.id or self.electing:
                continue
            try:
                ok = self.proxy(leader).heartbeat(self.id) == "ALIVE"
            except Exception:
                ok = False
            if ok:
                self.misses = 0
                continue
            self.misses += 1
            self.log("INFO", "HB_MISS", leader, f"missed heartbeat {self.misses}/{MISS_LIMIT}")
            if self.misses >= MISS_LIMIT:
                self.misses = 0
                self.log("INFO", "LEADER_DOWN", leader, f"leader node{leader} declared failed")
                threading.Thread(target=self.start_election, args=(f"leader node{leader} missed {MISS_LIMIT} heartbeats",), daemon=True).start()

    def serve(self):
        srv = ThreadedServer(("0.0.0.0", self.port), requestHandler=QuietHandler, allow_none=True, logRequests=False)
        for name in ("election", "coordinator", "heartbeat", "status"):
            srv.register_function(getattr(self, "rpc_" + name), name)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.log("INFO", "BOOT", "", f"listening on :{self.port}, peers={list(self.peers)}")
        threading.Thread(target=self.heartbeat_loop, daemon=True).start()
        time.sleep(0.5 + 0.1 * self.id)       # let peers come up, then look for a leader
        self.start_election("startup")
        while True:
            time.sleep(3600)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", type=int, required=True)
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--base-port", type=int, default=9000)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--log", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "election_log.txt"))
    a = ap.parse_args()
    Node(a.id, a.n, a.base_port, a.host, a.log).serve()
