"""Isolated long-archive experiment. No benchmarks are added to the public catalog."""
from __future__ import annotations
import argparse
import os
import subprocess
import threading

from mindtrace import server
from mindtrace.archive import save
from mindtrace.settings import DEFAULT, HOME, new_id


def record():
    from mindtrace.run import run

    folder = HOME / ".bench" / "long" / new_id()
    folder.mkdir(parents=True)
    spec = dict(DEFAULT, seed=49, seconds=120, map="map02")
    save(folder / "spec.json", spec)
    result = run(spec, folder)
    print(folder, result["frames"], result["tics_per_sec"], result["anomalies"])


def measure():
    server.HOME = HOME / ".bench" / "long"
    with server.ThreadingHTTPServer(("127.0.0.1", 0), server.Server) as http:
        thread = threading.Thread(target=http.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{http.server_port}"
            subprocess.run(["node", "tests/long.cjs"], check=True,
                           env=dict(os.environ, MINDTRACE_TEST_URL=url))
        finally:
            http.shutdown()
            thread.join()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["record", "measure"])
    (record if cli.parse_args().action == "record" else measure)()
