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

    def test_auth_and_rate_limit_refusals_are_returned_not_bypassed(self):
        for status in (401, 403, 429):
            f, t = self.fetcher({"https://a.example/x": (status, {}, b"")})
            self.assertEqual(f.get("https://a.example/x").status, status)
            self.assertEqual(len(t.calls), 1, "no retry around a refusal")

    def test_202_means_not_ready_so_it_is_polled_a_few_times_politely(self):
        waits = []
        answers = [(202, {"retry-after": "3"}, b""), (202, {}, b""), (200, {}, b"ready")]

        def transport(url, headers, max_bytes):
            status, hdrs, body = answers.pop(0)
            return Response(status, hdrs, body)

        f = HttpFetcher(("a.example",), resolver=PUBLIC, transport=transport, sleep=waits.append)
        r = f.get("https://a.example/x")
        self.assertEqual((r.status, r.body), (200, b"ready"))
        self.assertEqual(waits[0], 3)                 # honours Retry-After
        self.assertTrue(all(0 < w <= 15 for w in waits))

    def test_202_that_never_completes_is_returned_after_a_bounded_number_of_attempts(self):
        waits = []
        f, t = self.fetcher({"https://a.example/x": (202, {}, b"")})
        f.sleep = waits.append
        self.assertEqual(f.get("https://a.example/x").status, 202)
        self.assertEqual(len(t.calls), 4)             # first try + 3 polls
        self.assertLessEqual(sum(waits), 45)

    def test_first_url_is_checked_against_the_guard(self):
        f, t = self.fetcher({})
        with self.assertRaises(GuardError):
            f.get("http://a.example/x")
        self.assertEqual(t.calls, [])


if __name__ == "__main__":
    unittest.main()
