"""Start testsitene i en baggrundstråd (til tests, eval og CLI)."""

from __future__ import annotations

import socket
import threading
import time
from contextlib import contextmanager
from typing import Iterator

import uvicorn

HOST = "127.0.0.1"


def free_port() -> int:
    with socket.socket() as s:
        s.bind((HOST, 0))
        return s.getsockname()[1]


@contextmanager
def serve(port: int | None = None) -> Iterator[str]:
    """Kør testsitene, så længe with-blokken varer. Giver base-URL'en."""
    from testsites.app import app

    port = port or free_port()
    config = uvicorn.Config(app, host=HOST, port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not server.started:
        if time.time() > deadline:
            raise RuntimeError("Testsitene startede ikke inden for 10 sekunder")
        time.sleep(0.05)
    try:
        yield f"http://{HOST}:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=5)


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Server testsitene lokalt")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    print(f"Testsites kører på http://{HOST}:{args.port}  (Ctrl+C for at stoppe)")
    uvicorn.run("testsites.app:app", host=HOST, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
