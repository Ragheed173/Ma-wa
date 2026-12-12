from __future__ import annotations

from dataclasses import dataclass


class AdapterError(RuntimeError):
    """Listing could not be read (configuration problem, refusal, or malformed payload)."""


@dataclass(frozen=True)
class Found:
    url: str
    title: str | None = None
    fmt: str | None = None
    modified: str | None = None      # publisher-reported modification time, if any
    published: str | None = None     # publisher-reported publication date (YYYY-MM-DD), if any
    external_id: str | None = None


def expect_ok(resp, what: str):
    if resp.status != 200:
        raise AdapterError(f"{what}: HTTP {resp.status}")
    return resp
