import socket
import subprocess
import sys
import time

import pytest
from spade.container import Container


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def port():
    """The port of an XMPP server that lives as long as the tests."""
    client, server = free_port(), free_port()
    command = "from spade.cli import create_cli; create_cli()()"
    options = f"run --memory --client_port {client} --server_port {server}".split()
    process = subprocess.Popen(
        [sys.executable, "-c", command, *options],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 20
        while True:
            try:
                socket.create_connection(("localhost", client), 1).close()
                break
            except OSError:
                if time.monotonic() > deadline or process.poll() is not None:
                    raise RuntimeError("the XMPP server did not start") from None
                time.sleep(0.1)
        yield client
    finally:
        process.terminate()
        process.wait(10)


@pytest.fixture
async def xmpp(port):
    """The server, and a SPADE container in the loop of this test."""
    Container().reset()
    return port
