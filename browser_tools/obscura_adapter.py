"""SSRF-protected Obscura browser adapter gated by PermissionManager."""

from __future__ import annotations

import ipaddress
import urllib.parse
from dataclasses import dataclass, field
from typing import Callable, List, Optional

from permission_manager.core.permission_registry import PermissionManager


class BrowserSecurityError(PermissionError):
    """Raised when a browser request violates SSRF or permission policy."""


@dataclass
class BrowserPage:
    url: str
    text: str
    links: List[str] = field(default_factory=list)


def validate_public_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise BrowserSecurityError(f"Unsupported URL scheme: {parsed.scheme}")
    host = (parsed.hostname or "").lower()
    if not host or host in ("localhost", "127.0.0.1", "::1", "0.0.0.0"):
        raise BrowserSecurityError(f"SSRF blocked for host: {host}")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise BrowserSecurityError(f"SSRF blocked for private/reserved IP: {host}")
    except ValueError:
        pass
    return url


class ObscuraAdapter:
    """Adapter for Obscura headless browser with SSRF and permission enforcement."""

    def __init__(
        self,
        permissions: Optional[PermissionManager] = None,
        transport: Optional[Callable[[str], BrowserPage]] = None,
    ):
        self.permissions = permissions or PermissionManager()
        self.transport = transport
        self.history: List[str] = []

    def navigate(self, url: str) -> BrowserPage:
        validate_public_url(url)
        if not self.permissions.check("access_network", actor="browser"):
            raise BrowserSecurityError("Permission denied: access_network")
        self.history.append(url)
        if self.transport:
            return self.transport(url)
        raise RuntimeError("Obscura browser runtime not installed; configure transport or install obscura.")
