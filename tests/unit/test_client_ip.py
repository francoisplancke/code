import unittest
from client_ip import get_client_ip, parse_viewer_address


class TestCloudFrontViewerAddress(unittest.TestCase):
    def test_real_cloudfront_ipv6_without_brackets(self):
        self.assertEqual(parse_viewer_address('2a01:e0a:1044:9b50:cd4:dee8:949e:736e:65325'),
                         '2a01:e0a:1044:9b50:cd4:dee8:949e:736e')

    def test_compressed_ipv6_with_port(self):
        self.assertEqual(parse_viewer_address('2001:db8::1:443'), '2001:db8::1')

    def test_bracketed_ipv6(self):
        self.assertEqual(parse_viewer_address('[2001:db8::1]:443'), '2001:db8::1')

    def test_ipv4(self):
        self.assertEqual(parse_viewer_address('203.0.113.42:54321'), '203.0.113.42')

    def test_invalid_values(self):
        for value in ('', None, 'not-an-ip:443', '203.0.113.1:0',
                      '203.0.113.1:65536', '203.0.113.1:abc',
                      '203.0.113.1:443, 10.0.0.1', '[2001:db8::1]:',
                      '[2001:db8::1]:443junk'):
            with self.subTest(value=value):
                self.assertIsNone(parse_viewer_address(value))

    def test_fallback(self):
        self.assertEqual(get_client_ip({}, '127.0.0.1'), '127.0.0.1')
        self.assertEqual(get_client_ip({'CloudFront-Viewer-Address': 'invalid'}, '127.0.0.1'), '127.0.0.1')

    def test_opt_out(self):
        headers = {'CloudFront-Viewer-Address': '203.0.113.42:12345'}
        self.assertEqual(get_client_ip(headers, '127.0.0.1', trust_cloudfront=False), '127.0.0.1')


if __name__ == '__main__':
    unittest.main()
