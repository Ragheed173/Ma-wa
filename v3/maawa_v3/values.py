"""Strict value parsing. Anything not clearly parseable raises; callers quarantine instead of guessing."""
from __future__ import annotations

import datetime
import math
import re

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_INT_RE = re.compile(r"^[+-]?\d{1,3}(,\d{3})+$|^[+-]?\d+$")
_NUM_RE = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)$")
_ISO_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(?:[T ].*)?$")
_SLASH_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")


class AmbiguousDate(ValueError):
    pass


def _clean(v) -> str | None:
    if v is None:
        return None
    s = str(v).strip().translate(_AR_DIGITS).replace("٫", ".").replace("٬", ",")
    return s or None


def parse_int(v):
    if isinstance(v, bool):
        raise ValueError("boolean is not an integer")
    if isinstance(v, float):
        if not math.isfinite(v) or v != int(v):
            raise ValueError(f"not an integer: {v}")
        return int(v)
    s = _clean(v)
    if s is None:
        return None
    if _INT_RE.match(s):
        return int(s.replace(",", ""))
    if _NUM_RE.match(s) and float(s) == int(float(s)):
        return int(float(s))
    raise ValueError(f"not an integer: {v!r}")


def parse_number(v):
    if isinstance(v, bool):
        raise ValueError("boolean is not a number")
    if isinstance(v, (int, float)):
        if not math.isfinite(v):
            raise ValueError("not finite")
        return float(v)
    s = _clean(v)
    if s is None:
        return None
    if _NUM_RE.match(s):
        return float(s)
    raise ValueError(f"not a number: {v!r}")


def _iso(y, m, d) -> str:
    return datetime.date(int(y), int(m), int(d)).isoformat()  # raises ValueError on impossible dates


def parse_date(v, fmt: str | None = None):
    """Return YYYY-MM-DD or None for blank. `fmt` is 'dmy' or 'mdy' for slash dates; otherwise ambiguity raises."""
    if isinstance(v, datetime.datetime):
        return v.date().isoformat()
    if isinstance(v, datetime.date):
        return v.isoformat()
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        raise ValueError("numeric dates (spreadsheet serials) are not guessed")
    s = _clean(v)
    if s is None:
        return None
    m = _ISO_RE.match(s)
    if m:
        return _iso(*m.groups())
    m = _SLASH_RE.match(s)
    if m:
        a, b, y = (int(x) for x in m.groups())
        if fmt == "dmy":
            return _iso(y, b, a)
        if fmt == "mdy":
            return _iso(y, a, b)
        if a > 12 and b <= 12:
            return _iso(y, b, a)
        if b > 12 and a <= 12:
            return _iso(y, a, b)
        if a == b:
            return _iso(y, a, b)
        if a > 12 and b > 12:
            raise ValueError(f"impossible date: {v!r}")
        raise AmbiguousDate(f"ambiguous day/month order: {v!r}")
    raise ValueError(f"unrecognized date: {v!r}")
