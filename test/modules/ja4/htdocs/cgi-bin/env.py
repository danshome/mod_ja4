#!/usr/bin/env python3
"""CGI script that dumps all environment variables.

Used by integration tests to verify that mod_ja4 sets the expected
subprocess_env entries (SSL_JA4).
"""
import os

print("Content-Type: text/plain")
print()

for key in sorted(os.environ):
    print(f"{key}={os.environ[key]}")
