import os
import unittest
from unittest.mock import patch
from flask import Flask
from debug_headers import register_debug_headers


class DebugHeadersTests(unittest.TestCase):
    def make_app(self, enabled):
        with patch.dict(os.environ, {"LEGAL_ENABLE_DEBUG_HEADERS": enabled}):
            app = Flask(__name__)
            register_debug_headers(app)
        return app

    def test_disabled_is_not_registered(self):
        app = self.make_app("0")
        self.assertEqual(app.test_client().get("/__debug/headers").status_code, 404)

    def test_enabled_loopback_ipv4(self):
        app = self.make_app("1")
        result = app.test_client().get("/__debug/headers", environ_overrides={"REMOTE_ADDR": "127.0.0.1"}, headers={"CloudFront-Viewer-Address": "[2001:db8::1]:123"})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json["headers"]["Cloudfront-Viewer-Address"], "[2001:db8::1]:123")
        self.assertEqual(result.json["remote_addr"], "127.0.0.1")
        self.assertIn("no-store", result.headers["Cache-Control"])

    def test_enabled_loopback_ipv6(self):
        app = self.make_app("1")
        self.assertEqual(app.test_client().get("/__debug/headers", environ_overrides={"REMOTE_ADDR": "::1"}).status_code, 200)

    def test_remote_forbidden_even_with_spoofed_forwarded_header(self):
        app = self.make_app("1")
        result = app.test_client().get("/__debug/headers", environ_overrides={"REMOTE_ADDR": "203.0.113.4"}, headers={"X-Forwarded-For": "127.0.0.1"})
        self.assertEqual(result.status_code, 403)

    def test_only_literal_one_enables(self):
        self.assertEqual(self.make_app("true").test_client().get("/__debug/headers").status_code, 404)


if __name__ == "__main__":
    unittest.main()
