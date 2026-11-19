"""Resolve the real client IP for rate limiting.

``X-Forwarded-For`` (and friends) are attacker-controlled unless the request
actually arrived through a proxy we operate, so they are only trusted when the
**direct socket peer** is one of the explicitly configured trusted proxies.

Policy
------
1. Start from the direct peer address (``request.client.host``).
2. If no trusted proxies are configured (the default) — or the peer is not one
   of them — ignore every forwarded header and use the peer address. An
   untrusted caller therefore cannot move itself into another bucket by
   changing a header.
3. If the peer *is* trusted, walk ``X-Forwarded-For`` from right to left,
   skipping trusted proxies, and use the first untrusted address. This is the
   closest hop we can attribute to the real client and is the value the nearest
   trusted proxy appended (any attacker-supplied values sit to its left).
4. A malformed chain falls back to the peer address (fail-safe: all clients
   behind that proxy then share a bucket, which never loosens limits).
"""

from __future__ import annotations

import ipaddress

from fastapi import Request

_IpNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network
_IpAddress = ipaddress.IPv4Address | ipaddress.IPv6Address

UNKNOWN_CLIENT = "unknown"


def _parse_address(value: str) -> _IpAddress | None:
    try:
        return ipaddress.ip_address(value.strip())
    except ValueError:
        return None


def _is_trusted(address: _IpAddress, networks: list[_IpNetwork]) -> bool:
    return any(address in network for network in networks)


def _forwarded_values(request: Request) -> list[str]:
    header = request.headers.get("x-forwarded-for")
    if not header:
        return []
    return [part.strip() for part in header.split(",") if part.strip()]


def resolve_client_ip(request: Request, trusted_networks: list[_IpNetwork]) -> str:
    """Return the client IP to key a rate-limit bucket on.

    ``trusted_networks`` is the parsed ``settings.trusted_proxy_networks``; an
    empty list disables forwarded-header trust entirely.
    """
    peer = request.client.host if request.client and request.client.host else None
    if peer is None:
        return UNKNOWN_CLIENT

    peer_address = _parse_address(peer)
    if peer_address is None or not _is_trusted(peer_address, trusted_networks):
        return peer

    for candidate in reversed(_forwarded_values(request)):
        address = _parse_address(candidate)
        if address is None:
            return peer
        if not _is_trusted(address, trusted_networks):
            return str(address)
    return peer
