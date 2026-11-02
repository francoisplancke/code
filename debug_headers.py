"""Opt-in, loopback-only diagnostic endpoint for proxy headers."""

import os
from ipaddress import ip_address
from flask import jsonify, request


def register_debug_headers(app):
    """Register only when LEGAL_ENABLE_DEBUG_HEADERS=1 at application startup."""
    if os.environ.get("LEGAL_ENABLE_DEBUG_HEADERS") != "1":
        return

    @app.get("/__debug/headers")
    def debug_headers():
        try:
            peer = ip_address(request.remote_addr or "")
        except ValueError:
            return "Forbidden", 403
        if not peer.is_loopback:
            return "Forbidden", 403

        response = jsonify({
            "remote_addr": request.remote_addr,
            "headers": dict(request.headers),
            "environ": {
                "REMOTE_ADDR": request.environ.get("REMOTE_ADDR"),
                "HTTP_HOST": request.environ.get("HTTP_HOST"),
                "HTTP_X_FORWARDED_FOR": request.environ.get("HTTP_X_FORWARDED_FOR"),
                "HTTP_X_FORWARDED_PROTO": request.environ.get("HTTP_X_FORWARDED_PROTO"),
                "wsgi.url_scheme": request.environ.get("wsgi.url_scheme"),
            },
        })
        response.headers["Cache-Control"] = "no-store, private"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response
