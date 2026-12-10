"""Tests for SSRF URL validation and multi-hop redirect protection."""

from __future__ import annotations

import httpx
import pytest

from app.services.ssrf_guard import SSRFBlockedError, safe_fetch_html, validate_url_safe


async def _mock_resolver(hostname: str, _port: int) -> list[str]:
    mapping = {
        "shop.example.com": ["93.184.216.34"],
        "cdn.example.com": ["93.184.216.35"],
        "rebind.example.com": ["127.0.0.1"],
        "intranet.example.com": ["10.20.30.40"],
    }
    return mapping.get(hostname, ["93.184.216.34"])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "file:///etc/passwd",
        "ftp://example.com/file",
        "javascript:alert(1)",
        "http://127.0.0.1/admin",
        "http://127.0.0.1:8000/api/v1/health",
        "http://localhost:8000/secret",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/internal",
        "http://172.16.5.4/internal",
        "http://192.168.1.100/router",
        "https://rebind.example.com/item",
        "https://intranet.example.com/item",
        "http://metadata.google.internal/computeMetadata/v1/",
    ],
)
async def test_validate_url_blocks_unsafe_targets(bad_url: str) -> None:
    with pytest.raises(SSRFBlockedError):
        await validate_url_safe(bad_url, resolver=_mock_resolver)


@pytest.mark.asyncio
async def test_validate_url_allows_safe_public_url() -> None:
    safe_url = "https://shop.example.com/products/123"
    result = await validate_url_safe(safe_url, resolver=_mock_resolver)
    assert result == safe_url


@pytest.mark.asyncio
async def test_safe_fetch_blocks_redirect_to_loopback() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://shop.example.com/redirect-local":
            return httpx.Response(
                302,
                headers={"Location": "http://127.0.0.1/admin"},
            )
        return httpx.Response(200, text="<html>should not reach</html>")

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport, follow_redirects=False) as client:
        with pytest.raises(SSRFBlockedError):
            await safe_fetch_html(
                "https://shop.example.com/redirect-local",
                client=client,
                resolver=_mock_resolver,
            )


@pytest.mark.asyncio
async def test_safe_fetch_blocks_redirect_to_private_domain() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://shop.example.com/redirect-intranet":
            return httpx.Response(
                302,
                headers={"Location": "https://intranet.example.com/secret"},
            )
        return httpx.Response(200, text="<html>should not reach</html>")

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport, follow_redirects=False) as client:
        with pytest.raises(SSRFBlockedError):
            await safe_fetch_html(
                "https://shop.example.com/redirect-intranet",
                client=client,
                resolver=_mock_resolver,
            )


@pytest.mark.asyncio
async def test_safe_fetch_follows_safe_public_redirect() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://shop.example.com/old":
            return httpx.Response(
                302,
                headers={"Location": "https://cdn.example.com/new"},
            )
        if str(request.url) == "https://cdn.example.com/new":
            return httpx.Response(
                200,
                text="<html><title>Test Product</title><body><p>Hello</p></body></html>",
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport, follow_redirects=False) as client:
        final_url, html = await safe_fetch_html(
            "https://shop.example.com/old",
            client=client,
            resolver=_mock_resolver,
        )

    assert final_url == "https://cdn.example.com/new"
    assert "<title>Test Product</title>" in html
