import subprocess


def pytest_report_header(config):
    try:
        r = subprocess.run(["httpd", "-v"], capture_output=True, text=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        lines = r.stdout.strip().split("\n") if r.returncode == 0 else ["httpd not found"]
    except FileNotFoundError:
        lines = ["httpd not found on PATH"]
    return lines
