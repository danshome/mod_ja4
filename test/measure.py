"""Windows loopback benchmark. See docs/performance.md."""
import json
import os
import re
import socket
import ssl
import statistics
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
import psutil
from modules.ja4.env import JA4TestEnv

out = Path("measurements")
loader = str(Path("../load.exe").resolve())
samples = []
# What a machine must reach without the module before it can be asked to hold
# 1,010 connections a second for ten minutes. One that only just reaches the
# target in a short burst does not hold it, with or without the module.
CAPACITY = 1200


def cpu(proc):
    c = proc.cpu_times()
    return c.user+c.system


def private(proc):
    return proc.memory_info().private


def held(e):
    """Handshake buffers in use, from the status page. None: no answer."""
    text = e.curl_get(e.http_url("/server-status?auto")).stdout
    m = re.search(r"JA4BuffersHeld: (\d+)", text)
    return int(m[1]) if m else None


def server_state(port):
    """What httpd is doing now: one letter per worker, counted."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=3) as s:
            s.sendall(b"GET /server-status?auto HTTP/1.0\r\n\r\n")
            text = b""
            while data := s.recv(65536):
                text += data
        board = re.search(rb"Scoreboard: (\S+)", text)[1].decode()
        return dict(Counter(board))
    except (OSError, TypeError) as ex:
        return f"no answer: {ex}"


class Machine:
    """Which programs used the CPU, so that a slow minute can be explained.
    Sampled each 15 seconds, so a program that ends between two samples, such
    as the load client, reads low by up to a quarter."""
    def __init__(self):
        self.first, self.last = {}, {}
        self.busy = self.system()
        self.sample(self.first)

    @staticmethod
    def system():
        t = psutil.cpu_times()
        return sum(t)-t.idle

    def sample(self, into=None):
        for p in psutil.process_iter(["name", "cpu_times", "create_time"]):
            t = p.info["cpu_times"]
            if t and p.pid:
                key = (p.pid, p.info["create_time"], p.info["name"])
                (self.last if into is None else into)[key] = t.user+t.system

    def report(self):
        self.sample()
        used = Counter()
        for key, seconds in self.last.items():
            used[key[2]] += seconds-self.first.get(key, 0)
        return {"all": round(self.system()-self.busy, 1),
                **{k: round(v, 1) for k, v in used.most_common(5)}}


def keep_log(e, name):
    """Save the error log with the measurements."""
    (out/(name+"-error.log")).write_text(e.error_log())


def start(on, stack, port=5443):
    os.environ["JA4_ADMIN"] = "1"
    os.environ["JA4_STACK"] = str(int(stack))
    e = JA4TestEnv()
    e.https_port, e.http_port = port, port-363
    e.server_dir = e.test_dir / f"tmp_perf_{port}"
    e.setup(
        # As on a live server: info would write several lines per connection
        extra_conf="LogLevel warn\nKeepAlive On\nMaxKeepAliveRequests 0\nKeepAliveTimeout 40\n"
                   "ThreadsPerChild 192\nLimitRequestFields 100",
        ja4_load="last" if on else None,
        ja4_conf="JA4Enable On\nJA4InjectHeaders Off", access_log=False)
    time.sleep(.3)
    return e, psutil.Process(e._httpd_proc.pid)


def measure(proc, on, mode, count, rate=0, strict=True, port=5443, tick=None):
    start_cpu = cpu(proc)
    p = subprocess.Popen([loader, mode, str(count), str(rate), "on" if on else "off", str(port)],
                         stdout=subprocess.PIPE, text=True)
    while True:
        try:
            result, _ = p.communicate(timeout=15)
            break
        except subprocess.TimeoutExpired:
            print("progress", round(cpu(proc)-start_cpu,3), private(proc),
                  server_state(port-363), flush=True)
            if tick: tick()
    used = cpu(proc)-start_cpu
    x = json.loads(result)
    x["us"] = round(used*1e6/max(x['requests'],1),3)
    x["on"] = on
    # A busy test machine drops a few connections before httpd sees them, with
    # and without JA4. More than 1% would be a real failure.
    if not strict: return x
    if x["redials"]*100 > count or x["requests"] != count or x["errors"] or (mode=="new" and x["connections"]!=count):
        raise RuntimeError(str(x))
    return x


def idle(proc):
    ctx = ssl._create_unverified_context()
    before = private(proc)
    clients = []
    try:
        for _ in range(100):
            c = ctx.wrap_socket(socket.create_connection(('127.0.0.1',5443),timeout=5),
                                server_hostname='localhost')
            c.sendall(b'GET /index.html HTTP/1.1\r\nHost: localhost\r\n\r\n')
            if b" 200 " not in c.recv(4096): raise ValueError("idle request")
            clients.append(c)
        time.sleep(.2)
        return round((private(proc)-before)/102400,3)
    finally:
        for c in clients: c.close()


def tls_outcomes():
    results = []
    for data in [bytes.fromhex("1603030004010000"),bytes.fromhex("160303ffff")]:
        with socket.create_connection(("127.0.0.1",5443),timeout=3) as s:
            s.sendall(data)
            s.shutdown(socket.SHUT_WR)
            try:
                results.append(s.recv(64).hex())
            except ConnectionResetError:
                results.append("reset")
    return results


def trial(stack):
    label="stack" if stack else "basic"
    samples.clear()
    for rep in range(5):
        for on in [False, True]:
            e, proc = start(on,stack)
            try:
                measure(proc,on,"new",50)
                row={"rep":rep, "on":on,"stack":stack,"idle":idle(proc),"tls":tls_outcomes()}
                for mode in ["h1","h2","big","h2big","new"]:
                    row[mode]=measure(proc,on,mode,4800 if mode=="new" else 20000)
                samples.append(row)
                print(label, json.dumps(row),flush=True)
                (out/(label+".json")).write_text(json.dumps(samples,indent=2))
            finally:
                keep_log(e, f"{label}-{rep}-{'on' if on else 'off'}")
                e.cleanup()
    med=statistics.median
    delta={}
    for mode in ["h1","h2","big","h2big","new","idle"]:
        def value(row):
            return row[mode] if mode=="idle" else row[mode]["us"]
        delta[mode]=round(med(value(b)-value(a) for a,b in zip(samples[::2],samples[1::2])),3)
    assert all(a['tls']==b['tls'] for a,b in zip(samples[::2],samples[1::2]))
    print("PAIRED MEDIANS", label, delta,flush=True)
    for mode in ("h1", "h2"):
        mean = statistics.mean(b[mode]["us"] - a[mode]["us"]
                               for a, b in zip(samples[::2], samples[1::2]))
        print("MEAN added CPU us", mode, mean, flush=True)
        if mean > 25:
            raise RuntimeError(f"Over the request limit: {mode} average {mean} us")
    # The limits in docs/performance.md, in us and KB. "new" is a handshake
    # and a request.
    limits={"h1":25,"h2":25,"big":150,"h2big":150,"new":125,"idle":64}
    over={k:v for k,v in delta.items() if v>limits[k]}
    if over: raise RuntimeError(f"Over the limits {limits}: {over}")
    if delta["new"]-max(delta["h1"],0) > 100:
        raise RuntimeError("Over the handshake limit")


def check_continuous(row):
    expected = 1010 * 600 + 1
    windows = row["per_minute"]
    if (row["requests"] != expected or row["connections"] != expected
            or row["errors"] or row["redials"] or row["seconds"] < 600
            or row["rate"] < 1000 or len(windows) != 10
            or min(windows) < 60000 or sum(windows) > expected):
        raise RuntimeError(f"Continuous design load not demonstrated: {row}")


def continuous():
    """Keep one Release server busy for the full ten minutes with no rests."""
    # Record the capacity of this specific runner. A slower machine
    # cannot silently reduce the continuous load threshold.
    baseline, process = start(False, True)
    try:
        sample = measure(process, False, "new", 20000)
        print("CONTINUOUS baseline", json.dumps(sample), flush=True)
        (out/"baseline.json").write_text(json.dumps(sample, indent=2))
    finally:
        baseline.cleanup()
    if sample["rate"] < CAPACITY:
        print(f"::warning::Unloaded capacity below {CAPACITY}/s. This runner "
              "cannot qualify for the continuous test.", flush=True)
        return
    e, proc = start(True, True)
    try:
        measure(proc, True, "new", 1000)
        # The final start is scheduled at t=600, closing all ten windows.
        row = measure(proc, True, "new", 1010 * 600 + 1, 1010, strict=False)
        print("CONTINUOUS", json.dumps(row), flush=True)
        (out/"continuous.json").write_text(json.dumps(row, indent=2))
        check_continuous(row)
    finally:
        keep_log(e, "continuous")
        e.cleanup()


def sustained(stack):
    """Two servers on this machine, the same but for the
    module, take the load in turn, a minute each. So each has ten minutes of
    it, and a slow machine is slow for both. A machine that cannot reach the
    design load without the module is tested just below its own limit, and
    judged by added CPU."""
    servers = {}
    rows = {False: [], True: []}
    try:
        for on, port in [(False, 5443), (True, 6443)]:
            e, proc = start(on, stack, port)
            servers[on] = (e, proc, port)
            measure(proc,on,"new",300,port=port)
        # The same warm-up for both: httpd grows once under full load
        limit = [measure(servers[on][1],on,"new",20000,port=servers[on][2])["rate"]
                 for on in (True, False)][1]
        rate = min(1010, int(limit*.85))
        print("LIMIT without JA4", round(limit), "testing at", rate,
              "design load reached:", rate>=1000, flush=True)
        for minute in range(10):
            # Change who goes first, so that neither always has the later turn
            for on in ([False, True] if minute%2==0 else [True, False]):
                e, proc, port = servers[on]
                machine = Machine()
                try:
                    row=measure(proc,on,"new",rate*60,rate,False,port,machine.sample)
                except psutil.NoSuchProcess:
                    raise RuntimeError(f"httpd {'with' if on else 'without'} "
                                       f"JA4 exited in minute {minute+1}")
                row.update(private=private(proc), handles=proc.num_handles(),
                           threads=proc.num_threads(), held=held(e) if on else 0,
                           busiest=machine.report())
                rows[on].append(row)
                print("JA4" if on else "OFF", "minute", minute+1,
                      json.dumps(row), flush=True)
                (out/"hold.json").write_text(json.dumps(
                    {"off": rows[False], "ja4": rows[True]}, indent=2))
    finally:
        for on, (e, proc, port) in servers.items():
            keep_log(e, "hold-ja4" if on else "hold-off")
            e.cleanup()
    judge(rows, rate)


def judge(rows, rate):
    """Raise for a fault of the module, and separately for a test that the
    machine spoiled: that proves nothing either way. Only one server has the
    load at a time, so one or two bad minutes more for JA4 can be chance."""
    med = statistics.median
    off, ja4 = rows[False], rows[True]
    problems, unclear = [], []

    def both(key):
        return [r[key] for r in off], [r[key] for r in ja4]

    def count(what, bad):
        """Compare the number of bad minutes."""
        n = [sum(bool(bad(r)) for r in x) for x in (off, ja4)]
        print(what, "OFF and JA4", n, flush=True)
        return n, f"{what}: {n[1]} with JA4, {n[0]} without"

    for key in ["us", "rate", "slowest_ms", "errors", "redials", "private"]:
        print("OFF and JA4", key, *both(key), flush=True)

    # A handshake and a request. At 1,000 connections a second the same
    # figure is the total CPU.
    added = [b["us"]-a["us"] for a, b in zip(off, ja4)]
    typical, mean = med(added), statistics.mean(added)
    print("ADDED CPU us per connection and request: median", round(typical,1),
          "mean", round(mean,1), "= one-core percent at 1000/s",
          round(typical/10,2), flush=True)
    if typical > 125: problems.append(f"Over the handshake and request limits: {typical:.0f} us")
    elif mean > 125: unclear.append(f"Added CPU varies: {added}")

    # No slower than httpd without the module at the same time
    a, b = (med(x) for x in both("rate"))
    if a < rate*.97: unclear.append(f"The machine held {a:.0f} of {rate}/s")
    elif b < rate*(.99 if rate >= 1000 else .97):
        problems.append(f"Rate with JA4 {b:.0f} of {rate}/s")
    a, b = (med(x) for x in both("slowest_ms"))
    if b > a*1.5+100: problems.append(f"Slowest reply from {a} to {b} ms")
    n, text = count("Slow minutes", lambda r: r["rate"] < rate*.97 or
                    r["slowest_ms"] > 1000)
    if n[1] > n[0]+2: problems.append(text)
    elif n[1] > n[0]+1: unclear.append(text)
    # As in measure(): more than 1% of connections dialled twice is a failure
    n, text = count("Failed minutes", lambda r: r["errors"] or
                    r["requests"] != rate*60 or r["redials"]*100 > rate*60)
    if n[1] > n[0]+2: problems.append(text)
    elif any(n): unclear.append(text)

    # Nothing may build up. Compare minutes 2 to 4, 5 to 7 and 8 to 10.
    # A leak grows all the time; httpd by itself takes a step now and then.
    # The limit of 2 MB is under 16 bytes a connection; one leaked buffer is
    # over 16,000.
    for key, most in [("private",2*1024*1024),("handles",20),("threads",4)]:
        a, b = ([med(r[key] for r in x[k:k+3]) for k in (1, 4, 7)]
                for x in (off, ja4))
        print("GROWTH OFF and JA4", key, a, b, flush=True)
        extra = b[2]-b[0]-max(a[2]-a[0], 0)
        if extra > most:
            steady = min(b[1]-b[0], b[2]-b[1]) > (b[2]-b[0])/4
            (problems if steady else unclear).append(
                f"{key} grows by {b[2]-b[0]}, without JA4 {a[2]-a[0]}")
    if ja4[-1]["held"] is None: problems.append("Status page did not answer")
    elif ja4[-1]["held"] > 2: problems.append("Handshake buffers are not freed")

    if problems: raise RuntimeError("; ".join(problems+unclear))
    if unclear: raise RuntimeError("INCONCLUSIVE, run it again: "+"; ".join(unclear))


if __name__=="__main__":
    out.mkdir(exist_ok=True)
    if sys.argv[1]=="continuous":
        continuous()
    elif sys.argv[1]=="hold":
        sustained(True)
    else:
        trial(sys.argv[1]=="stack")
