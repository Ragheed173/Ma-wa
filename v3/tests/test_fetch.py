import unittest

from maawa_v3.fetch import FetchError, HttpFetcher, Response
from maawa_v3.netguard import GuardError

PUBLIC = lambda host: ["104.18.1.1"]


def transport_from(routes):
    calls = []

    def transport(url, headers, max_bytes):
        calls.append(url)
        status, hdrs, body = routes[url]
        if len(body) > max_bytes:
            raise FetchError("response exceeds size limit")
        return Response(status, hdrs, body)

    transport.calls = calls
    return transport


class HttpFetcherTest(unittest.TestCase):
    def fetcher(self, routes, allowed=("a.example",), max_bytes=1000):
        t = transport_from(routes)
        return HttpFetcher(allowed, resolver=PUBLIC, transport=t, max_bytes=max_bytes), t

    def test_returns_response(self):
        f, _ = self.fetcher({"https://a.example/x": (200, {"etag": "1"}, b"ok")})
        r = f.get("https://a.example/x")
        self.assertEqual((r.status, r.body), (200, b"ok"))

    def test_follows_redirect_within_allowlist(self):
        f, t = self.fetcher({"https://a.example/x": (302, {"location": "https://a.example/y"}, b""),
                             "https://a.example/y": (200, {}, b"done")})
        self.assertEqual(f.get("https://a.example/x").body, b"done")
        self.assertEqual(t.calls, ["https://a.example/x", "https://a.example/y"])

    def test_redirect_to_unlisted_host_is_blocked(self):
        f, _ = self.fetcher({"https://a.example/x": (302, {"location": "https://evil.example/y"}, b"")})
        with self.assertRaises(GuardError):
            f.get("https://a.example/x")

    def test_redirect_loop_is_stopped(self):
        f, _ = self.fetcher({"https://a.example/x": (302, {"location": "https://a.example/x"}, b"")})
        with self.assertRaisesRegex(FetchError, "redirect"):
            f.get("https://a.example/x")

    def test_oversized_body_is_rejected(self):
        f, _ = self.fetcher({"https://a.example/x": (200, {}, b"z" * 2000)}, max_bytes=1000)
        with self.assertRaisesRegex(FetchError, "size"):
            f.get("https://a.example/x")

    def test_challenge_and_auth_statuses_are_returned_not_bypassed(self):
        for status in (202, 401, 403, 429):
            f, t = self.fetcher({"https://a.example/x": (status, {}, b"")})
            self.assertEqual(f.get("https://a.example/x").status, status)
            self.assertEqual(len(t.calls), 1, "no retry around a refusal")

    def test_first_url_is_checked_against_the_guard(self):
        f, t = self.fetcher({})
        with self.assertRaises(GuardError):
            f.get("http://a.example/x")
        self.assertEqual(t.calls, [])


if __name__ == "__main__":
    unittest.main()
