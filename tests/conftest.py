"""Every test runs with no speech-to-text key in its environment and no way out to the network: a test that reached for a
service, or for any address, fails on the spot instead of sending anything."""
from __future__ import annotations

import socket
import urllib.request

import pytest

from profile_transcripts import transcripts


@pytest.fixture(autouse=True)
def no_keys_and_no_network(monkeypatch):
    for _, var in transcripts.KEYS:
        monkeypatch.delenv(var, raising=False)

    def refused(*a, **k):
        raise AssertionError("a test reached for the network")
    monkeypatch.setattr(urllib.request, "urlopen", refused)
    monkeypatch.setattr(socket.socket, "connect", refused)
    monkeypatch.setattr(socket, "create_connection", refused)
