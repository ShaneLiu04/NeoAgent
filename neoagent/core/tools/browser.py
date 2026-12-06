"""Web browsing tool using httpx + BeautifulSoup (lightweight, no extra browser).

CyberClaw has no browser capability — this provides headless page fetching
for tasks like scraping and content extraction.
"""

from __future__ import annotations

import asyncio
import ipaddress
import os
import socket
from urllib.parse import urljoin, urlsplit

from ..security import Capability
from .base import RiskLevel, neoagent_tool

MAX_REDIRECTS = 5
MAX_BODY_BYTES = 2_000_000
#: Opt-in for intranet use. Off by default: a prompt-injected page must not be able to make the
#: agent read cloud metadata (169.254.169.254), localhost control planes or other private hosts.
ALLOW_PRIVATE_ENV = "NEOAGENT_ALLOW_PRIVATE_FETCH"


def _assert_public_host(host: str) -> None:
    if os.environ.get(ALLOW_PRIVATE_ENV) == "1":
        return
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        raise ValueError(f"Cannot resolve host {host!r}: {exc}") from exc
    for info in infos:
        ip = ipaddress.ip_address(str(info[4][0]).split("%", 1)[0])
        if not ip.is_global:
            raise ValueError(f"Blocked non-public address {ip} for host {host!r}")


async def _fetch_text(url: str) -> tuple[str, str]:
    """GET ``url`` following redirects manually so every hop is re-checked; body capped."""
    import httpx

    async with httpx.AsyncClient(
        timeout=20.0,
        follow_redirects=False,
        headers={"User-Agent": "NeoAgent/2.0 (Web Fetcher; +https://github.com/neoagent)"},
    ) as client:
        for _ in range(MAX_REDIRECTS + 1):
            parts = urlsplit(url)
            if parts.scheme not in ("http", "https") or not parts.hostname:
                raise ValueError(f"Unsupported URL: {url}")
            await asyncio.to_thread(_assert_public_host, parts.hostname)
            async with client.stream("GET", url) as response:
                if response.is_redirect:
                    location = response.headers.get("location")
                    if not location:
                        raise ValueError("Redirect without Location header")
                    url = urljoin(url, location)
                    continue
                response.raise_for_status()
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk[: MAX_BODY_BYTES - len(body)])
                    if len(body) >= MAX_BODY_BYTES:
                        break
                return url, body.decode(response.encoding or "utf-8", errors="replace")
    raise ValueError(f"Too many redirects (>{MAX_REDIRECTS})")


@neoagent_tool(
    name="browse_webpage",
    description="Fetch and extract text content from a webpage URL.",
    capabilities=Capability.NETWORK_OUTBOUND,
    risk_level=RiskLevel.MEDIUM,
    timeout_seconds=30.0,
    tags=["web", "browser", "scraping"],
)
async def browse_webpage(url: str, extract_mode: str = "text") -> str:
    """Fetch a webpage and extract its text content.

    Args:
        url: The webpage URL to fetch
        extract_mode: 'text' (readable text), 'html' (raw HTML), or 'links' (list all links)
    """
    if not url.startswith(("http://", "https://")):
        return "Error: URL must start with http:// or https://"

    try:
        from bs4 import BeautifulSoup

        url, html_text = await _fetch_text(url)
        soup = await asyncio.to_thread(BeautifulSoup, html_text, "html.parser")

        # Remove script, style, nav, footer
        for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
            tag.decompose()

        if extract_mode == "links":
            links = []
            for a in soup.find_all("a", href=True):
                href = a["href"]
                text = a.get_text(strip=True)
                if text and href:
                    links.append(f"  - {text}: {href}")
            return f"Links from {url}:\n" + "\n".join(links[:100])

        elif extract_mode == "html":
            # Return prettified HTML (truncated)
            html = soup.prettify()
            if len(html) > 50_000:
                html = html[:50_000] + "\n... [truncated]"
            return html

        else:  # text
            text = soup.get_text(separator="\n", strip=True)
            # Remove excessive newlines
            import re
            text = re.sub(r'\n{3,}', '\n\n', text)
            if len(text) > 30_000:
                text = text[:30_000] + "\n\n... [truncated]"
            return f"Content from {url}:\n\n{text}"

    except ImportError as e:
        return f"Missing dependency: {e}. Install with: pip install httpx beautifulsoup4"
    except Exception as e:
        return f"Failed to fetch {url}: {e}"
