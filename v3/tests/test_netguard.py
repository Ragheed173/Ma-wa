import unittest

from maawa_v3.netguard import GuardError, check_url, allowed_hosts_for
from maawa_v3.registry import Source


def resolver(mapping):
    return lambda host: mapping[host]


PUBLIC = resolver({"data.humdata.org": ["104.18.1.1"], "evil.example": ["10.0.0.5"],
                   "loop.example": ["127.0.0.1"], "meta.example": ["169.254.169.254"],
                   "mixed.example": ["104.18.1.1", "192.168.1.9"], "cdn.humdata.org": ["104.18.1.2"]})


class NetGuardTest(unittest.TestCase):
    def test_allows_listed_https_host(self):
        check_url("https://data.humdata.org/x.csv", ["data.humdata.org"], PUBLIC)

    def test_rejects_plain_http(self):
        with self.assertRaisesRegex(GuardError, "https"):
            check_url("http://data.humdata.org/x.csv", ["data.humdata.org"], PUBLIC)

    def test_rejects_host_not_in_allowlist(self):
        with self.assertRaisesRegex(GuardError, "allowlist"):
            check_url("https://other.example/x", ["data.humdata.org"], PUBLIC)

    def test_rejects_private_loopback_and_metadata_addresses(self):
        for host in ("evil.example", "loop.example", "meta.example", "mixed.example"):
            with self.assertRaisesRegex(GuardError, "non-public", msg=host):
                check_url(f"https://{host}/x", [host], PUBLIC)

    def test_rejects_ip_literals_and_credentials_in_url(self):
        with self.assertRaises(GuardError):
            check_url("https://127.0.0.1/x", ["127.0.0.1"], PUBLIC)
        with self.assertRaisesRegex(GuardError, "credentials"):
            check_url("https://user:pw@data.humdata.org/x", ["data.humdata.org"], PUBLIC)

    def test_wildcard_subdomain_allowlist(self):
        check_url("https://cdn.humdata.org/x", ["*.humdata.org"], PUBLIC)
        with self.assertRaises(GuardError):
            check_url("https://humdata.org.evil.example/x", ["*.humdata.org"], PUBLIC)

    def test_allowed_hosts_come_from_endpoint_and_explicit_list(self):
        src = Source(id="s", name="s", wave=1, adapter="ckan", endpoint="https://data.humdata.org",
                     category="x", license_status="pending_review", publishable=False,
                     raw={"allowed_hosts": ["files.example.org"]})
        self.assertEqual(sorted(allowed_hosts_for(src)), ["data.humdata.org", "files.example.org"])


if __name__ == "__main__":
    unittest.main()
