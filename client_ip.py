"""Extraction stricte de l'IP du visiteur depuis CloudFront-Viewer-Address."""
from __future__ import annotations

import ipaddress


def parse_viewer_address(value: str | None) -> str | None:
    """Accepte IPv4:port, [IPv6]:port et IP nue; refuse les valeurs ambiguës."""
    if not value or value != value.strip() or ',' in value:
        return None
    host = value
    if value.startswith('['):
        close = value.find(']')
        if close < 0:
            return None
        host = value[1:close]
        suffix = value[close + 1:]
        if suffix and (not suffix.startswith(':') or not suffix[1:].isdigit()):
            return None
        if suffix and not 0 <= int(suffix[1:]) <= 65535:
            return None
        try:
            ip = ipaddress.ip_address(host)
            return str(ip) if ip.version == 6 else None
        except ValueError:
            return None
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:
        pass
    if value.count(':') == 1:
        host, port = value.rsplit(':', 1)
        if not port.isdigit() or not 0 <= int(port) <= 65535:
            return None
        try:
            ip = ipaddress.ip_address(host)
            return str(ip) if ip.version == 4 else None
        except ValueError:
            return None
    return None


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
