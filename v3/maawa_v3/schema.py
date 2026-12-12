"""Schema profiling and fingerprinting. The fingerprint changes when column names or inferred types change."""
from __future__ import annotations

import hashlib
import re

from .values import parse_date, parse_int, parse_number

_NON_WORD = re.compile(r"[^\w]+", re.UNICODE)


def normalize_name(name: str) -> str:
    return _NON_WORD.sub("_", str(name).strip().lower()).strip("_")


def _present(values):
    return [v for v in values if v is not None and str(v).strip() != ""]


def infer_type(values) -> str:
    vals = _present(values)
    if not vals:
        return "empty"
    for kind, fn in (("date", lambda v: parse_date(v) is not None), ("integer", lambda v: parse_int(v) is not None),
                     ("number", lambda v: parse_number(v) is not None)):
        try:
            if all(fn(v) for v in vals):
                return kind
        except ValueError:
            continue
    return "text"


def profile_table(table, sample_size: int = 3) -> dict:
    cols = []
    for name in table.columns:
        values = [r.get(name) for r in table.rows]
        present = _present(values)
        samples = []
        for v in present:
            s = str(v)
            if s not in samples:
                samples.append(s)
            if len(samples) >= sample_size:
                break
        cols.append({"name": name, "normalized": normalize_name(name), "type": infer_type(values),
                     "null_rate": (1 - len(present) / len(values)) if values else 1.0, "samples": samples})
    sig = "|".join(sorted(f"{c['normalized']}:{c['type']}" for c in cols))
    return {"columns": cols, "row_count": len(table.rows),
            "fingerprint": hashlib.sha256(sig.encode("utf-8")).hexdigest()}
