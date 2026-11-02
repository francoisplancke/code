import unittest
from client_ip import parse_viewer_address, get_client_ip


class ClientIPTests(unittest.TestCase):
    def test_ipv4_port(self):
        self.assertEqual(parse_viewer_address('203.0.113.42:54321'), '203.0.113.42')

    def test_ipv6_port(self):
        self.assertEqual(parse_viewer_address('[2001:db8::abcd]:443'), '2001:db8::abcd')

    def test_bare_ipv6(self):
        self.assertEqual(parse_viewer_address('2001:db8::1'), '2001:db8::1')

    def test_bare_ipv4(self):
        self.assertEqual(parse_viewer_address('203.0.113.42'), '203.0.113.42')

    def test_invalid(self):
        for value in ('', 'unknown', '1.2.3.4, 5.6.7.8', '[2001:db8::1]:abc', '1.2.3.4:99999', ' 1.2.3.4:80'):
            with self.subTest(value=value):
                self.assertIsNone(parse_viewer_address(value))

    def test_fallback(self):
        self.assertEqual(get_client_ip({'CloudFront-Viewer-Address': 'bad'}, '::1'), '::1')

    def test_untrusted_header(self):
        self.assertEqual(get_client_ip({'CloudFront-Viewer-Address': '203.0.113.1:12'}, '127.0.0.1', trust_cloudfront=False), '127.0.0.1')


if __name__ == '__main__':
    unittest.main()
