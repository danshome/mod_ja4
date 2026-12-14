"""Restart, HTTP/2, oversized handshakes and configuration scope."""
import contextlib
import http.client
import os
import re
import ssl
import time
import pytest
from modules.ja4.env import JA4TestEnv


@contextlib.contextmanager
def server(port, **conf):
    e = JA4TestEnv()
    e.https_port, e.http_port = port, port+1
    e.server_dir = e.test_dir / f"tmp_{port}"
    try:
        e.setup(**conf)
        yield e
    finally:
        e.cleanup()


def test_restart(monkeypatch):
    """Counters and fingerprints survive a restart. On Windows this runs a
    service, with a parent and a child: the child attaches to the counters
    that the parent made. The other tests run one process with -X."""
    win = os.name == "nt"
    if win and not os.getenv("CI"):
        pytest.skip("installs a Windows service, so only on a CI machine")
    monkeypatch.setenv("JA4_ADMIN", "1")
    with server(6043) as e:
        conf = ["-f", str(e.conf_dir / "httpd.conf")]
        service = ["-n", "mod_ja4_test"] if win else []

        def control(action):
            r = e._exec([e.httpd, "-k", action] + service +
                        (conf if action == "install" or not win else []), timeout=60)
            assert r.ok, (action, r.stdout + r.stderr, e.error_log()[-1500:])

        def stat(key):
            m = re.search(key + r": (\d+)",
                          e.curl_get(e.http_url("/server-status?auto")).stdout)
            return int(m[1]) if m else -1

        if win:
            e.stop_httpd()
            control("install")
        try:
            if win:
                control("start")
                e._wait_for_httpd(30)
            fp = e.get_cgi_env(scheme="https")["SSL_JA4"]
            # Logged each time the server, or on Windows a child, has started
            started = "AH00354" if win else "AH00489"
            starts = e.error_log().count(started)
            count = stat("JA4Fingerprinted")
            assert count > 0
            control("restart" if win else "graceful")
            end = time.monotonic() + 30
            while e.error_log().count(started) <= starts:
                assert time.monotonic() < end, e.error_log()[-1500:]
                time.sleep(.2)
            time.sleep(1)
            assert e.get_cgi_env(scheme="https")["SSL_JA4"] == fp
            assert stat("JA4Fingerprinted") > count
            assert stat("JA4BuffersHeld") == 0
            assert "JA4 status counters unavailable" not in e.error_log()
        finally:
            if win:
                e._exec([e.httpd, "-k", "stop"] + service, timeout=60)
                control("uninstall")


def test_h2_same_connection(env):
    if "HTTP2" not in env._exec([env.curl_bin, "-V"]).stdout:
        pytest.skip("curl has no HTTP/2 (ci/load.go checks this on Windows)")
    url = env.https_url("/cgi-bin/env.py")
    out = env.curl_get(url, extra_args=[
        "--http2", url, url, "-w", "\nC=%{http_version},%{num_connects}\n"]).stdout
    assert re.findall(r"^C=(.*)", out, re.M) == ["2,1", "2,0", "2,0"]
    values = re.findall(r"^SSL_JA4=(\S+)", out, re.M)
    assert len(values) == 3 and len(set(values)) == 1


def test_large_hello(env):
    """Only the first ALPN entry contributes, even over several records."""
    values = []
    for count in (5, 80, 245):
        ctx = ssl._create_unverified_context()
        ctx.set_alpn_protocols(["http/1.1"] + ["x" * 250] * count)
        with contextlib.closing(http.client.HTTPSConnection(
                "127.0.0.1", env.https_port, timeout=10, context=ctx)) as c:
            c.request("GET", "/cgi-bin/env.py", headers={"X-JA4": "forged"})
            r = c.getresponse()
            body = r.read().decode()
            assert r.status == 200 and "forged" not in body
            value = re.search(r"^SSL_JA4=(\S+)", body, re.M)[1]
            assert env.is_valid_ja4(value) and f"HTTP_X_JA4={value}" in body
            values.append(value)
    assert len(set(values)) == 1


@pytest.mark.parametrize("vhost", ["JA4Enable On", "JA4InjectHeaders Off"])
def test_server_scope(vhost):
    with server(6053, ja4_conf=vhost,
                extra_conf="JA4InjectHeaders On\nJA4HeaderPrefix Edge-") as e:
        v = e.get_cgi_env(scheme="https", extra_args=["-H", "Edge-JA4: forged"])
        assert e.is_valid_ja4(v["SSL_JA4"])
        assert v.get("HTTP_EDGE_JA4") == (None if "Off" in vhost else v["SSL_JA4"])


@pytest.mark.parametrize("line", [
    "JA4Enable Maybe", "JA4InjectHeaders 2", 'JA4HeaderPrefix "X:"',
    "JA4HeaderPrefix " + "a" * 121])
def test_bad_value(line):
    with pytest.raises(RuntimeError, match="(?m)^" + line.split()[0] + " "):
        with server(6063, ja4_conf=line):
            pass


def test_error_page_is_not_counted_as_forged(monkeypatch):
    """The ErrorDocument redirect keeps the value and drops forged headers,
    and only the client's own request is counted."""
    monkeypatch.setenv("JA4_ADMIN", "1")
    mod = JA4TestEnv().httpd_libexecdir
    with server(6073, extra_conf=f"""
LoadModule alias_module "{mod}/mod_alias.so"
ErrorDocument 410 /cgi-bin/env.py
Redirect gone /gone""") as e:
        def stripped():
            text = e.curl_get(e.http_url("/server-status?auto")).stdout
            return int(re.search(r"JA4StrippedRequests: (\d+)", text)[1])

        for headers, counted in [([], 0), (["-H", "X-JA4: forged"], 1)]:
            before = stripped()
            out = e.curl_get(e.https_url("/gone"), extra_args=headers).stdout
            value = re.search(r"^SSL_JA4=(\S+)", out, re.M)[1]
            assert e.is_valid_ja4(value) and "forged" not in out
            assert f"HTTP_X_JA4={value}" in out
            assert stripped() - before == counted


def test_proxy_protocol():
    """Behind a load balancer that sends the PROXY protocol, the value is the
    same as for a direct connection."""
    mod = JA4TestEnv().httpd_libexecdir
    port = 6085
    with server(6083, extra_conf=f"""
LoadModule remoteip_module "{mod}/mod_remoteip.so"
Listen {port}
<VirtualHost *:{port}>
    RemoteIPProxyProtocol On
    SSLEngine on
    SSLCertificateFile ssl/server.pem
    SSLCertificateKeyFile ssl/server.key
    Header always set X-Test-JA4 "%{{SSL_JA4}}e"
</VirtualHost>""") as e:
        def value(url, *args):
            out = e.curl_get(url, extra_args=["--http1.1", *args]).stdout
            return re.search(r"X-Test-JA4: (\S+)", out)[1]
        direct = value(e.https_url("/index.html"))
        assert e.is_valid_ja4(direct)
        assert value(f"https://127.0.0.1:{port}/index.html",
                     "--haproxy-protocol") == direct


@pytest.mark.parametrize("default,secondary,warn", [
    ("Off", "On", True), ("On", "Off", False), ("On", "On", False)])
def test_capture_scope(default, secondary, warn):
    with server(6093, ja4_conf=f"JA4Enable {default}", extra_conf=f"""
<VirtualHost *:6093>
    ServerName secondary.example
    SSLEngine on
    SSLCertificateFile ssl/server.pem
    SSLCertificateKeyFile ssl/server.key
    JA4Enable {secondary}
</VirtualHost>""") as e:
        # A listening socket may accept before post_config finishes on Unix.
        assert e.response_status(e.curl_get(e.https_url("/index.html")).stdout) == 200
        assert ("JA4 capture disabled on default virtual host" in e.error_log()) == warn


@pytest.mark.skipif(os.getenv("JA4_STACK") != "1", reason="needs ModSecurity")
def test_observe_example(tmp_path):
    from pathlib import Path
    example = Path(__file__).resolve().parents[3] / "windows/phase1-observe.conf.example"

    def request(port):
        with contextlib.closing(http.client.HTTPSConnection(
                "127.0.0.1", port, timeout=10,
                context=ssl._create_unverified_context())) as c:
            c.request("GET", "/index.html")
            r = c.getresponse()
            r.read()
            assert r.status == 200
            return r.getheader("X-Observed")

    for expected, enabled in [(1100103, "On"), (1100106, "On"), (1100105, "Off")]:
        rules = example
        if expected == 1100106:
            rules = tmp_path / "known.conf"
            rules.write_text(example.read_text().replace("UNCONFIGURED", value))
        with server(6103, extra_conf=f"""
Listen 127.0.0.1:6105
<VirtualHost *:6105>
    ServerName localhost
    SSLEngine on
    SSLCertificateFile ssl/server.pem
    SSLCertificateKeyFile ssl/server.key
    JA4Enable {enabled}
    Header always set X-Observed "%{{SSL_JA4}}e"
    Include "{rules.as_posix()}"
</VirtualHost>""") as e:
            baseline = len(e.error_log())
            e.curl_get(e.http_url("/index.html"))
            assert "JA4 missing on HTTPS" not in e.error_log()[baseline:]
            value = request(6105)
            if enabled == "On":
                assert e.is_valid_ja4(value)
            log = e.error_log()[baseline:]
            for rule in (1100103, 1100106, 1100105):
                assert (f'[id "{rule}"]' in log) == (rule == expected), log[-1500:]


def test_continuous_acceptance():
    from measure import check_continuous
    valid = dict(requests=606001, connections=606001, errors=0, redials=0,
                 seconds=600.002, rate=1009.9, per_minute=[60600]*10)
    check_continuous(valid)
    for key, value in [
        ("requests", 606000), ("connections", 606002), ("errors", 1),
        ("redials", 1), ("seconds", 599.99), ("rate", 999.99),
        ("per_minute", [60600]*9),
        ("per_minute", [59999, 61201] + [60600]*8),
        ("per_minute", [60601]*10),
    ]:
        with pytest.raises(RuntimeError, match="Continuous design load"):
            check_continuous({**valid, key: value})
