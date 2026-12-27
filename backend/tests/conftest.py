import socket
import sys
from typing import Any

import pytest

from promptguard.contracts import EvalSuite, Recording
from promptguard.ingest import load_recording, load_suite, preset


@pytest.fixture(autouse=True)
def offline(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("OPENAI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "OLLAMA_HOST"):
        monkeypatch.delenv(key, raising=False)

    connect = socket.socket.connect

    def denied(sock: socket.socket, address: Any) -> None:
        # On Windows asyncio creates its internal wakeup pipe via socket.socketpair.
        if sys._getframe(1).f_code is getattr(socket.socketpair, "__code__", None):
            connect(sock, address)
            return
        pytest.fail("Replay attempted a network connection")

    monkeypatch.setattr(socket.socket, "connect", denied)


@pytest.fixture
def safety() -> tuple[EvalSuite, Recording]:
    root = preset("safety")
    return load_suite(root / "suite.yaml"), load_recording(root / "v1.json")
