"""SSRF guard: every outbound URL must be https, on an allowlisted host, resolving to public addresses only."""
from __future__ import annotations

import ipaddress
import socket
from typing import Callable, Iterable
from urllib.parse import urlsplit


class GuardError(ValueError):
    pass


def system_resolver(host: str) -> list[str]:
    return sorted({info[4][0] for info in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)})


def _host_allowed(host: str, allowed: Iterable[str]) -> bool:
    for pattern in allowed:
        if pattern.startswith("*."):
            if host.endswith(pattern[1:]) and host != pattern[2:]:
                return True
        elif host == pattern:
            return True
    return False


def check_url(url: str, allowed: Iterable[str], resolver: Callable[[str], list[str]] = system_resolver) -> str:
    parts = urlsplit(url)
    if parts.scheme != "https":
        raise GuardError(f"only https URLs are allowed: {url}")
    if parts.username or parts.password:
        raise GuardError("URLs with credentials are not allowed")
    host = (parts.hostname or "").lower()
    if not host:
        raise GuardError("URL has no host")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise GuardError("IP literal hosts are not allowed")
    if not _host_allowed(host, allowed):
        raise GuardError(f"host {host} is not in the source allowlist")
    for addr in resolver(host):
        ip = ipaddress.ip_address(addr)
        if not ip.is_global:
            raise GuardError(f"host {host} resolves to non-public address {addr}")
    return url


def allowed_hosts_for(source) -> list[str]:
    hosts = set(source.get("allowed_hosts") or [])
    if source.endpoint:
        host = urlsplit(source.endpoint).hostname
        if host:
            hosts.add(host.lower())
    return sorted(hosts)
