"""Real httpd requests. Exercise the trust boundary with both load orders."""
import http.client
import os
import ssl
import pytest
from modules.ja4.env import JA4TestEnv

FORGED = ["-H", "x-Ja4: forged", "-H", "X-JA4-Extra: forged",
          "-H", "X-JA4: forged", "-H", "Unrelated: retained"]


def test_live_ja4(env):
    assert env.is_httpd_running()
    values = env.get_cgi_env(scheme="https", extra_args=FORGED)
    value = values["SSL_JA4"]
    assert len(value) == 36 and env.is_valid_ja4(value)
    assert values["HTTP_X_JA4"] == values["HTTP_X_EARLY"] == value
    assert "HTTP_X_JA4_EXTRA" not in values
    assert values["HTTP_UNRELATED"] == "retained"
    assert not any(k.startswith("SSL_JA4") and k != "SSL_JA4" for k in values)


def test_plain(env):
    values = env.get_cgi_env(extra_args=FORGED)
    assert values["HTTP_UNRELATED"] == "retained"
    assert "SSL_JA4" not in values
    assert not any(k.startswith("HTTP_X_JA4") for k in values)


def test_keepalive_log_and_error(env):
    c = http.client.HTTPSConnection("127.0.0.1", env.https_port, timeout=10,
                                    context=ssl._create_unverified_context())
    results = []
    try:
        c.connect()
        sock = c.sock
        for path, status in [("/index.html", 200), ("/missing", 404)]:
            c.request("GET", path)
            r = c.getresponse()
            r.read()
            assert r.status == status and c.sock is sock
            results.append(r.getheader("X-Test-JA4"))
    finally:
        c.close()
    assert env.is_valid_ja4(results[0]) and results[0] == results[1]
    assert results[0] in (env.logs_dir / "test.log").read_text()


@pytest.mark.parametrize("first,inject", [(a,b) for a in [True,False] for b in [True,False]])
def test_consumer_order(first, inject):
    e = JA4TestEnv()
    e.https_port, e.http_port = 5543, 5180
    e.server_dir = e.test_dir / "tmp_order"
    try:
        e.setup(ja4_load="first" if first else "last",
                ja4_conf="JA4Enable On\nJA4InjectHeaders " +
                         ("On" if inject else "Off"))
        values = e.get_cgi_env(scheme="https", extra_args=FORGED)
        value = values["SSL_JA4"]
        assert e.is_valid_ja4(value)
        assert values["HTTP_X_EARLY"] == value
        assert "HTTP_X_JA4_EXTRA" not in values
        assert values.get("HTTP_X_JA4") == (value if inject else None)
        if os.getenv("JA4_STACK") == "1":
            check = e.curl_get(e.https_url("/phase-one-check"), extra_args=FORGED)
            assert e.response_status(check.stdout) == 403, (check.stdout, e.error_log()[-1500:])
            assert values.get("JA4_SEEN", values.get("ja4_seen")) == value, {
                k:v for k,v in values.items() if "JA4" in k.upper()}
            assert values.get("JA4_QOS") == "1"
    finally:
        e.cleanup()


@pytest.mark.parametrize("directive", ["JA4Enable Off", "JA4HeaderPrefix Internal-"])
def test_settings(directive):
    e = JA4TestEnv()
    e.https_port, e.http_port = 5643, 5280
    e.server_dir = e.test_dir / "tmp_toggles"
    try:
        e.setup(ja4_conf=directive+"\nJA4InjectHeaders On")
        data = e.get_cgi_env(scheme="https", extra_args=FORGED + ["-H","Internal-JA4: forged"])
        if directive.endswith("Off"):
            assert "SSL_JA4" not in data
        else:
            assert e.is_valid_ja4(data["SSL_JA4"])
            assert data["HTTP_INTERNAL_JA4"] == data["SSL_JA4"]
            assert "HTTP_X_JA4" not in data
    finally:
        e.cleanup()


def test_admin(monkeypatch):
    import re
    monkeypatch.setenv("JA4_ADMIN", "1")
    e = JA4TestEnv()
    e.https_port, e.http_port = 5743, 5380
    e.server_dir = e.test_dir / "tmp_admin"
    try:
        e.setup()
        fp = e.get_cgi_env(scheme="https", extra_args=FORGED)["SSL_JA4"]
        status = e.curl_get(e.http_url("/server-status?auto")).stdout
        assert "JA4Version: 1.0.0-rc2" in status, status[-1200:]
        assert fp not in status
        for metric in ["JA4Fingerprinted", "JA4StrippedRequests"]:
            assert re.search(metric+r": [1-9]", status), status[-1200:]
        assert "JA4Missing:" in status
        html = e.curl_get(e.http_url("/server-status")).stdout
        assert "JA4Fingerprinted:" in html and fp not in html
        info = e.curl_get(e.http_url("/server-info?mod_ja4.c")).stdout
        for name in ("JA4Enable", "JA4InjectHeaders", "JA4HeaderPrefix"):
            assert name in info, info[-1500:]
        assert "mod_ja4 1.0.0-rc2 enabled" in e.error_log(), e.error_log()[-1000:]
    finally:
        e.cleanup()


def test_buffers_are_freed():
    """Every handshake buffer is released: after a normal request, after a
    connection that stops after one byte, and after a damaged handshake."""
    import re
    import socket
    import time
    e = JA4TestEnv()
    e.https_port, e.http_port = 5843, 5480
    e.server_dir = e.test_dir / "tmp_buffers"
    os.environ["JA4_ADMIN"] = "1"

    def metric(name):
        text = e.curl_get(e.http_url("/server-status?auto")).stdout
        return int(re.search(name+r": (\d+)", text).group(1))

    try:
        e.setup(extra_conf="LogLevel ja4:trace2")
        while metric("JA4Missing") == 0:  # the check that httpd has started
            time.sleep(.1)
        before = metric("JA4BuffersAllocated")
        e.curl_get(e.https_url("/index.html"))
        idle = socket.create_connection(("127.0.0.1", e.https_port), timeout=5)
        idle.sendall(b"\x16")  # Linux waits for data before accepting
        time.sleep(1)
        assert metric("JA4BuffersHeld") == 1
        idle.close()
        with socket.create_connection(("127.0.0.1", e.https_port), timeout=5) as s:
            s.sendall(bytes.fromhex("160303ffff"))
        for _ in range(50):
            if metric("JA4BuffersHeld") == 0:
                break
            time.sleep(.1)
        assert metric("JA4BuffersHeld") == 0
        assert metric("JA4BuffersAllocated") - before == 3
        log = e.error_log()
        # The check that httpd has started also makes a connection
        assert log.count("handshake buffer allocated") == before+3
        assert log.count("handshake buffer freed") == before+3
    finally:
        del os.environ["JA4_ADMIN"]
        e.cleanup()


def test_missing_is_counted_and_explained(monkeypatch):
    """Each kind of failure raises JA4Missing and logs its own reason."""
    import re
    import socket
    import time
    monkeypatch.setenv("JA4_ADMIN", "1")
    e = JA4TestEnv()
    e.https_port, e.http_port = 5943, 5580
    e.server_dir = e.test_dir / "tmp_missing"

    def missing():
        text = e.curl_get(e.http_url("/server-status?auto")).stdout
        return int(re.search(r"JA4Missing: (\d+)", text).group(1))

    try:
        e.setup(extra_conf="LogLevel ja4:debug")
        while missing() == 0:  # the check that httpd has started
            time.sleep(.1)
        for data, reason in [
                ("1603010100", "closed before a complete ClientHello"),
                ("160303ffff", "malformed, oversized or not TLS")]:
            before, lines = missing(), e.error_log().count(reason)
            with socket.create_connection(("127.0.0.1", e.https_port),
                                          timeout=5) as s:
                s.sendall(bytes.fromhex(data))
            for _ in range(50):
                if missing() > before:
                    break
                time.sleep(.1)
            assert missing() == before+1
            assert e.error_log().count(reason) == lines+1, e.error_log()[-1500:]
    finally:
        e.cleanup()


def test_handshake_in_pieces(env):
    """A ClientHello that arrives in many TCP segments gives the same value.
    So does one with an empty record before it, which OpenSSL accepts."""
    import socket
    import time

    def fetch(size, first=b""):
        ctx = ssl._create_unverified_context()
        incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
        tls = ctx.wrap_bio(incoming, outgoing, server_hostname="localhost")
        with socket.create_connection(("127.0.0.1", env.https_port),
                                      timeout=10) as s:
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            s.sendall(first)

            def run(action):
                while True:
                    try:
                        result = action()
                        s.sendall(outgoing.read())
                        return result
                    except ssl.SSLWantReadError:
                        data = outgoing.read()
                        step = size or len(data) or 1
                        for i in range(0, len(data), step):
                            s.sendall(data[i:i+step])
                            if size:
                                time.sleep(.002)
                        incoming.write(s.recv(65536))

            run(tls.do_handshake)
            run(lambda: tls.write(b"GET /index.html HTTP/1.1\r\nHost: localhost"
                                  b"\r\nConnection: close\r\n\r\n"))
            reply = b""
            while b"\r\n\r\n" not in reply:
                reply += run(lambda: tls.read(65536))
        for line in reply.decode().split("\r\n"):
            if line.lower().startswith("x-test-ja4: "):
                return line.split(": ")[1]
        raise AssertionError(reply)

    whole = fetch(0)
    assert env.is_valid_ja4(whole)
    assert fetch(1) == fetch(7) == whole
    for empty in ("1603010000", "1403010000"):
        empty = bytes.fromhex(empty)
        assert fetch(0, empty) == fetch(7, empty * 3) == whole
