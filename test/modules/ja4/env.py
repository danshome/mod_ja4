"""
JA4-specific test environment -- extends HttpdTestEnv with JA4 helpers.
"""

import logging
import re
from pathlib import Path

from pyhttpd.env import HttpdTestEnv, ExecResult

log = logging.getLogger(__name__)


class JA4TestEnv(HttpdTestEnv):
    """Test environment for mod_ja4 integration and e2e tests."""

    def __init__(self):
        project_dir = Path(__file__).resolve().parent.parent.parent.parent
        super().__init__(project_dir=str(project_dir))

    def setup(self, **conf):
        """Full setup: certs, config, htdocs, start httpd."""
        self.generate_tls_certs()
        self._install_htdocs()
        self.write_httpd_conf(**conf)
        # An earlier run may have used this folder. Its log must not count.
        for log in self.logs_dir.iterdir():
            log.unlink()
        r = self.start_httpd()
        if not r.ok:
            raise RuntimeError(
                f"Failed to start httpd: {r.stderr}\n"
                f"Error log:\n{self.error_log()}"
            )

    def _install_htdocs(self):
        """Copy test htdocs (CGI scripts, etc.) into the server tree."""
        src = Path(__file__).parent / "htdocs"
        if src.exists():
            import shutil
            # Copy cgi-bin
            cgi_src = src / "cgi-bin"
            cgi_dst = self.htdocs_dir / "cgi-bin"
            if cgi_src.exists():
                if cgi_dst.exists():
                    shutil.rmtree(cgi_dst)
                shutil.copytree(cgi_src, cgi_dst)
                # Make CGI scripts executable
                for f in cgi_dst.glob("*"):
                    f.chmod(0o755)

        # Create a simple index.html
        index = self.htdocs_dir / "index.html"
        if not index.exists():
            index.write_text("<html><body>mod_ja4 test</body></html>\n")

    # ---- JA4-specific helpers ----

    def http_url(self, path: str = "/") -> str:
        return f"http://127.0.0.1:{self.http_port}{path}"

    def https_url(self, path: str = "/") -> str:
        return f"https://127.0.0.1:{self.https_port}{path}"

    def get_cgi_env(self, path: str = "/cgi-bin/env.py",
                    scheme: str = "http",
                    extra_args: list = None) -> dict:
        """Hit the env CGI script and parse the returned env vars."""
        if scheme == "https":
            url = self.https_url(path)
        else:
            url = self.http_url(path)
        r = self.curl_get(url, extra_args=extra_args)
        assert r.ok and self.response_status(r.stdout) == 200, (
            r.stderr + r.stdout[:500] + self.error_log()[-1500:])
        # CGI returns KEY=VALUE lines after the HTTP headers
        env = {}
        in_body = False
        for line in r.stdout.split("\n"):
            if in_body:
                if "=" in line:
                    k, v = line.strip().split("=", 1)
                    env[k] = v
            elif line.strip() == "":
                in_body = True
        return env

    @staticmethod
    def is_valid_ja4(fp: str) -> bool:
        """Check if a string looks like a valid JA4 fingerprint."""
        # Format: {t}{ver:2}{d|i}{cc:02}{ec:02}{alpn:2}_{12hex}_{12hex}
        return bool(re.match(
            r'^t\w{2}[di]\d{2}\d{2}\w{2}_[0-9a-f]{12}_[0-9a-f]{12}$',
            fp))
