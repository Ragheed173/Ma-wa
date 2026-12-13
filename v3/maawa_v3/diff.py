"""Compare two versions of one source by record identity. `missing` is NOT a confirmed deletion."""
from __future__ import annotations


def diff_records(previous: dict, current: dict, conflicting=None) -> dict:
    conflicting = set(conflicting or ())
    prev = {k: v for k, v in previous.items() if k not in conflicting}
    cur = {k: v for k, v in current.items() if k not in conflicting}
    return {
        "added": sorted(k for k in cur if k not in prev),
        "changed": sorted(k for k in cur if k in prev and prev[k] != cur[k]),
        "missing": sorted(k for k in prev if k not in cur),
        "unchanged": sorted(k for k in cur if k in prev and prev[k] == cur[k]),
        "conflicting": sorted(conflicting),
    }
