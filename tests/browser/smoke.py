"""Optional live dashboard test. Requires an external Node Playwright install."""

import os
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import uvicorn

from loomledger.server import application, issue
from loomledger.store import Store


def smoke():
    os.environ["LOOMLEDGER_ORIGIN"] = "https://memory.example"
    with tempfile.TemporaryDirectory() as directory, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        key = issue(directory, "fixture", [], role="admin")
        app = application(Store(Path(directory) / "fixture.db"), directory)
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        thread = threading.Thread(
            target=server.run, kwargs={"sockets": [sock]}, daemon=True
        )
        thread.start()
        deadline = time.monotonic() + 10
        try:
            while not server.started:
                if not thread.is_alive() or time.monotonic() > deadline:
                    raise RuntimeError("Temporary dashboard server failed to start")
                time.sleep(0.05)
            subprocess.run(
                ["node", str(Path(__file__).with_suffix(".cjs")), url],
                env={**os.environ, "FIXTURE": key},
                check=True,
                timeout=90,
            )
        finally:
            server.should_exit = True
            thread.join(timeout=10)


if __name__ == "__main__":
    smoke()
