"""
Package-scoped fixture: start httpd once for the entire JA4 test suite.
"""

import logging
import pytest

from modules.ja4.env import JA4TestEnv

log = logging.getLogger(__name__)


@pytest.fixture(scope="package")
def env():
    """Provide a JA4TestEnv with httpd running.
    Starts once, shared across all tests in this package."""
    e = JA4TestEnv()
    try:
        e.setup()
    except RuntimeError as ex:
        log.error("httpd setup failed: %s", ex)
        # Print error log if available for CI debugging
        try:
            elog = e.error_log()
            if elog:
                log.error("httpd error_log:\n%s", elog[-3000:])
        except Exception:
            pass
        pytest.fail(f"httpd setup failed: {ex}")
    yield e
    e.cleanup()
