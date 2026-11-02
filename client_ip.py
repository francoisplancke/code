"""Extraction stricte de l'IP du visiteur depuis CloudFront-Viewer-Address."""
from __future__ import annotations

import ipaddress


def parse_viewer_address(value: str | None) -> str | None:
    """Parse CloudFront-Viewer-Address (IP:port), y compris IPv6 sans crochets.

    CloudFront fournit un port source. Pour une IPv6 sans crochets, on
    sépare donc sur le DERNIER ':' avant de valider l'adresse et le port.
    """
    if not value or value != value.strip() or "," in value:
        return None

    if value.startswith("["):
        close = value.find("]")
        if close < 0 or value[close + 1:close + 2] != ":":
            return None
        host = value[1:close]
        port = value[close + 2:]
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            return None
        if ip.version != 6:
            return None
    else:
        host, separator, port = value.rpartition(":")
        if not separator:
            # Compatibilité avec une IPv4 nue (hors format CloudFront habituel).
            try:
                ip = ipaddress.ip_address(value)
                return str(ip) if ip.version == 4 else None
            except ValueError:
                return None
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            return None

    if not port.isascii() or not port.isdecimal() or not 1 <= int(port) <= 65535:
        return None
    return str(ip)


def get_client_ip(headers, remote_addr: str | None, *, trust_cloudfront: bool = True) -> str | None:
    """Utiliser l'en-tête uniquement lorsque l'origine est protégée contre le spoofing."""
    if trust_cloudfront:
        viewer = parse_viewer_address(headers.get('CloudFront-Viewer-Address'))
        if viewer is not None:
            return viewer
    try:
        return str(ipaddress.ip_address(remote_addr)) if remote_addr else None
    except ValueError:
        return None
