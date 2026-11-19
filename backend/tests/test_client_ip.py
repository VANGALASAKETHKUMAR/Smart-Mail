"""D3: proxy-aware client-IP resolution and rate-limit keying.

Forwarded headers must never be trusted from an untrusted peer, and changing a
spoofed ``X-Forwarded-For`` value must not move a client into a fresh bucket.
"""

from __future__ import annotations

import ipaddress

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.core.client_ip import resolve_client_ip
from app.core.config import settings
from app.main import app


def _request(peer: tuple[str, int] | None, forwarded: str | None = None) -> Request:
    headers = []
    if forwarded is not None:
        headers.append((b"x-forwarded-for", forwarded.encode("latin-1")))
    scope = {
        "type": "http",
        "http_version": "1.1",
        "method": "GET",
        "path": "/",
        "scheme": "http",
        "query_string": b"",
        "headers": headers,
        "client": peer,
        "server": ("testserver", 80),
    }
    return Request(scope)


def _nets(*entries: str) -> list[ipaddress.IPv4Network | ipaddress.IPv6Network]:
    return [ipaddress.ip_network(entry, strict=False) for entry in entries]


def test_no_client_returns_unknown():
    assert resolve_client_ip(_request(None, "203.0.113.7"), _nets("10.0.0.0/8")) == "unknown"


def test_direct_client_uses_peer_and_ignores_forwarded_header():
    request = _request(("203.0.113.9", 1234), "10.0.0.1")
    assert resolve_client_ip(request, []) == "203.0.113.9"


def test_untrusted_peer_ignores_forwarded_header():
    request = _request(("203.0.113.9", 1234), "10.0.0.1")
    assert resolve_client_ip(request, _nets("192.168.0.0/16")) == "203.0.113.9"


def test_trusted_peer_uses_forwarded_client():
    request = _request(("10.0.0.5", 1234), "198.51.100.7")
    assert resolve_client_ip(request, _nets("10.0.0.0/8")) == "198.51.100.7"


def test_trusted_chain_uses_rightmost_untrusted_hop():
    request = _request(("10.0.0.5", 1234), "203.0.113.250, 10.0.0.9")
    assert resolve_client_ip(request, _nets("10.0.0.0/8")) == "203.0.113.250"


def test_attacker_value_left_of_real_client_is_ignored():
    request = _request(("10.0.0.5", 1234), "203.0.113.250, 198.51.100.7")
    assert resolve_client_ip(request, _nets("10.0.0.0/8")) == "198.51.100.7"


def test_malformed_forwarded_header_falls_back_to_peer():
    request = _request(("10.0.0.5", 1234), "not-an-ip")
    assert resolve_client_ip(request, _nets("10.0.0.0/8")) == "10.0.0.5"


def test_empty_trusted_proxy_list_disables_forwarded_trust():
    request = _request(("10.0.0.5", 1234), "198.51.100.7")
    assert resolve_client_ip(request, []) == "10.0.0.5"


_LOGIN = {"email": "limit@example.com", "password": "Password123!"}
_LOGIN_LIMIT = 20


def _hammer(client: TestClient, *, header: str | None, count: int = _LOGIN_LIMIT + 1) -> list[int]:
    headers = {"X-Forwarded-For": header} if header is not None else {}
    return [
        client.post("/api/v1/auth/login", json=_LOGIN, headers=headers).status_code
        for _ in range(count)
    ]


def test_direct_client_without_proxy_is_limited(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxies", "")
    with TestClient(app, client=("203.0.113.10", 5001)) as client:
        codes = _hammer(client, header=None)
    assert codes[-1] == 429
    assert 429 not in codes[:-1]


def test_untrusted_forwarded_header_cannot_bypass_limit(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxies", "")
    with TestClient(app, client=("203.0.113.11", 5002)) as client:
        # Rotating a spoofed header must not create new buckets for a direct peer.
        codes = [
            client.post(
                "/api/v1/auth/login", json=_LOGIN, headers={"X-Forwarded-For": f"10.0.0.{i}"}
            ).status_code
            for i in range(_LOGIN_LIMIT + 1)
        ]
    assert codes[-1] == 429


def test_trusted_proxy_client_is_keyed_by_forwarded_address(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxies", "127.0.0.1")
    with TestClient(app, client=("127.0.0.1", 5003)) as client:
        codes = _hammer(client, header="198.18.0.1")
        assert codes[-1] == 429
        response = client.post(
            "/api/v1/auth/login", json=_LOGIN, headers={"X-Forwarded-For": "198.18.0.1"}
        )
    assert response.status_code == 429
    assert response.headers.get("retry-after")


def test_trusted_proxy_distinct_forwarded_clients_are_separate_buckets(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxies", "127.0.0.1")
    with TestClient(app, client=("127.0.0.1", 5004)) as client:
        codes = [
            client.post(
                "/api/v1/auth/login", json=_LOGIN, headers={"X-Forwarded-For": f"198.18.0.{i}"}
            ).status_code
            for i in range(_LOGIN_LIMIT + 1)
        ]
    assert 429 not in codes


def test_malformed_forwarded_header_from_trusted_proxy_falls_back_to_peer(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxies", "127.0.0.1")
    with TestClient(app, client=("127.0.0.1", 5005)) as client:
        codes = _hammer(client, header="not-an-ip")
    assert codes[-1] == 429
