"""
test_001 -- Verify httpd is running and mod_ja4 is loaded.
"""

import pytest


class TestHttpdAlive:
    """Basic sanity checks that the test httpd is functional."""

    def test_001_01_https_get(self, env):
        """HTTPS GET returns 200."""
        r = env.curl_get(env.https_url("/index.html"))
        assert r.ok, f"curl failed: {r.stderr}"
        assert env.response_status(r.stdout) == 200

    def test_001_02_cgi_works(self, env):
        """CGI env script responds with 200."""
        r = env.curl_get(env.https_url("/cgi-bin/env.py"))
        assert r.ok, f"curl failed: {r.stderr}"
        status = env.response_status(r.stdout)
        assert status == 200, (
            f"CGI returned {status}, "
            f"error log:\n{env.error_log()[-2000:]}"
        )
