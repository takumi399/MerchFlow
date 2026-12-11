"""SSRF protection for outbound product URL ingestion."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from typing import Awaitable, Callable
from urllib.parse import urljoin, urlparse

import httpx

from app.config import settings

ResolverFn = Callable[[str, int], Awaitable[list[str]]]

_BLOCKED_HOSTNAMES = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata",
    "169.254.169.254",
}

_MAX_HTML_BYTES = 1_500_000
_TUN_FAKE_IP_NETWORK = ipaddress.ip_network("198.18.0.0/15")


class SSRFBlockedError(ValueError):
    """Raised when a URL or redirect target violates SSRF security rules."""


def _parse_ip_literal(hostname: str) -> str | None:
    """Return canonical IP if hostname is IPv4/IPv6/decimal/hex/octal/shorthand IP literal."""
    clean = (hostname or "").strip().split("%")[0]
    if not clean:
        return None
    try:
        return str(ipaddress.ip_address(clean))
    except ValueError:
        pass
    try:
        packed = socket.inet_aton(clean)
        return str(ipaddress.IPv4Address(packed))
    except OSError:
        pass
    if clean.isdigit() or clean.lower().startswith("0x"):
        return clean
    return None


def _is_ip_literal(hostname: str) -> bool:
    """Return True if hostname is any form of IP literal (including decimal/hex/octal/shorthand)."""
    return _parse_ip_literal(hostname) is not None


def _is_tun_fake_ip(ip_str: str) -> bool:
    """Return True if the IP falls in RFC 2544 198.18.0.0/15 (used by macOS TUN fake-ip DNS)."""
    try:
        ip_obj = ipaddress.ip_address(ip_str.split("%")[0])
    except ValueError:
        return False
    return isinstance(ip_obj, ipaddress.IPv4Address) and ip_obj in _TUN_FAKE_IP_NETWORK


def _is_ip_forbidden(ip_str: str) -> bool:
    """Return True if the IP is loopback, private, link-local, multicast, reserved, or unspecified."""
    try:
        ip_obj = ipaddress.ip_address(ip_str.split("%")[0])
    except ValueError:
        return True

    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        ip_obj = ip_obj.ipv4_mapped

    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
        or not ip_obj.is_global
    )


async def _default_resolver(hostname: str, port: int) -> list[str]:
    """Resolve hostname to IP addresses asynchronously."""
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    ips: list[str] = []
    for info in infos:
        sockaddr = info[4]
        if sockaddr:
            ips.append(str(sockaddr[0]))
    return list(dict.fromkeys(ips))


async def validate_url_safe(
    url: str,
    resolver: ResolverFn | None = None,
    *,
    allow_tun_fake_ip: bool = False,
) -> str:
    """Validate URL scheme, hostname, and resolved IPs against SSRF rules.

    Args:
        url: Target URL string.
        resolver: Optional async callable `(hostname, port) -> list[str]` for testing.
        allow_tun_fake_ip: When True, allow RFC 2544 `198.18.0.0/15` results returned
            by DNS resolution of a non-internal domain name (e.g. macOS TUN fake-ip DNS),
            while still rejecting direct `198.18.0.0/15` IP literals and all private/
            loopback/link-local/CGNAT/reserved ranges.

    Returns:
        Normalized URL string if safe.

    Raises:
        SSRFBlockedError: If scheme is not http/https, hostname is forbidden,
            DNS resolution fails, or any resolved IP is non-global.
    """
    raw = (url or "").strip()
    if not raw:
        raise SSRFBlockedError("URL cannot be empty")

    parsed = urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    if scheme not in {"http", "https"}:
        raise SSRFBlockedError(f"Blocked URL scheme '{parsed.scheme}': only http/https allowed")

    if not parsed.netloc or not parsed.hostname:
        raise SSRFBlockedError("Invalid URL: missing hostname")

    hostname = parsed.hostname.lower().rstrip(".")
    if hostname in _BLOCKED_HOSTNAMES or hostname.endswith(".local") or hostname.endswith(".internal"):
        raise SSRFBlockedError(f"Blocked internal hostname '{hostname}'")

    port = parsed.port or (443 if scheme == "https" else 80)

    # Direct IP literal check before DNS (including decimal, hex, octal, shorthand IPv4)
    literal_ip = _parse_ip_literal(hostname)
    is_ip_literal = literal_ip is not None
    if literal_ip is not None:
        ips = [literal_ip]
    else:
        resolve_fn = resolver or _default_resolver
        try:
            ips = await resolve_fn(hostname, port)
        except Exception as exc:
            raise SSRFBlockedError(f"DNS resolution failed for '{hostname}': {exc}") from exc

    if not ips:
        raise SSRFBlockedError(f"No IP addresses resolved for '{hostname}'")

    for ip in ips:
        if _is_ip_forbidden(ip):
            if allow_tun_fake_ip and not is_ip_literal and _is_tun_fake_ip(ip):
                continue
            raise SSRFBlockedError(f"Blocked non-public IP '{ip}' for host '{hostname}'")

    return raw


async def safe_fetch_html(
    url: str,
    timeout: float = 10.0,
    max_redirects: int = 5,
    client: httpx.AsyncClient | None = None,
    resolver: ResolverFn | None = None,
    allow_tun_fake_ip: bool | None = None,
) -> tuple[str, str]:
    """Fetch HTML from a URL safely, validating the initial URL and every redirect hop.

    Returns:
        Tuple of `(final_url, html_text)`.
    """
    tun_allowed = (
        settings.ssrf_allow_tun_fake_ip
        if allow_tun_fake_ip is None
        else allow_tun_fake_ip
    )
    current_url = await validate_url_safe(
        url, resolver=resolver, allow_tun_fake_ip=tun_allowed
    )

    owns_client = client is None
    if client is None:
        client = httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=False,
            trust_env=False,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                    "MerchFlowIngestBot/1.0"
                )
            },
        )

    try:
        for _ in range(max_redirects + 1):
            current_url = await validate_url_safe(
                current_url, resolver=resolver, allow_tun_fake_ip=tun_allowed
            )
            async with client.stream(
                "GET", current_url, follow_redirects=False
            ) as response:
                if response.status_code in {301, 302, 303, 307, 308}:
                    location = response.headers.get("location")
                    if not location:
                        raise SSRFBlockedError("Redirect response missing Location header")
                    next_url = urljoin(current_url, location)
                    current_url = await validate_url_safe(
                        next_url, resolver=resolver, allow_tun_fake_ip=tun_allowed
                    )
                    continue

                response.raise_for_status()
                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes(chunk_size=16384):
                    if not chunk:
                        continue
                    remaining = _MAX_HTML_BYTES - total
                    if remaining <= 0:
                        break
                    if len(chunk) > remaining:
                        chunks.append(chunk[:remaining])
                        total += remaining
                        break
                    chunks.append(chunk)
                    total += len(chunk)
                encoding = response.encoding or "utf-8"
                text = b"".join(chunks).decode(encoding, errors="replace")
                return current_url, text

        raise SSRFBlockedError(f"Exceeded maximum redirect hops ({max_redirects})")
    finally:
        if owns_client:
            await client.aclose()
