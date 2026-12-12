"""Deterministic validation and normalization. Uncertain values are quarantined with a reason, never corrected."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field

from .values import AmbiguousDate, parse_date, parse_int, parse_number

TEXT_FIELDS = ("record_id", "governorate", "region", "locality", "camp_name", "location_precision",
               "description", "source_url")
DEFAULT_BOUNDS = {"lat": (29.0, 34.0), "lon": (33.5, 36.0)}


@dataclass
class ValidationResult:
    records: list = field(default_factory=list)
    quarantined: list = field(default_factory=list)
    conflicts: list = field(default_factory=list)
    stats: dict = field(default_factory=dict)


class _Reject(Exception):
    pass


def _text(v):
    if v is None:
        return None
    s = str(v).strip()
    return s or None


def _in(rng, x):
    return rng[0] <= x <= rng[1]


def _normalize_row(row, mapping, cfg):
    fields = {k: None for k in TEXT_FIELDS}
    fields.update({"event_date": None, "latitude": None, "longitude": None, "measures": {}})
    warnings = []
    for col, target in mapping.items():
        if target == "ignore":
            continue
        value = row.get(col)
        if target == "event_date":
            try:
                fields["event_date"] = parse_date(value, cfg.get("date_format"))
            except AmbiguousDate:
                raise _Reject("ambiguous date in event_date; set the source date_format")
            except ValueError:
                raise _Reject("invalid date in event_date")
        elif target in ("latitude", "longitude"):
            try:
                fields[target] = parse_number(value)
            except ValueError:
                raise _Reject(f"invalid {target}")
        elif target.startswith("measure:"):
            name = target.split(":", 1)[1]
            try:
                try:
                    num = parse_int(value)
                except ValueError:
                    num = parse_number(value)
            except ValueError:
                raise _Reject(f"invalid measure {name}")
            if num is not None and num < 0:
                warnings.append(f"negative {name} set to null")
                num = None
            fields["measures"][name] = num
        else:
            fields[target] = _text(value)
    for req in cfg.get("required", ["event_date"]):
        if fields.get(req) in (None, ""):
            raise _Reject(f"missing required field: {req}")
    lat, lon = fields["latitude"], fields["longitude"]
    if (lat is None) != (lon is None):
        raise _Reject("both latitude and longitude are required together")
    if lat is not None:
        bounds = cfg.get("geo_bounds") or DEFAULT_BOUNDS
        lat_r, lon_r = tuple(bounds["lat"]), tuple(bounds["lon"])
        if not (_in(lat_r, lat) and _in(lon_r, lon)):
            if _in(lat_r, lon) and _in(lon_r, lat):
                raise _Reject("latitude/longitude look swapped; not auto-corrected")
            raise _Reject("coordinates outside the configured geographic scope")
    return fields, warnings


def _identity(fields, identity_fields):
    parts = []
    for name in identity_fields:
        v = fields.get(name)
        if v in (None, ""):
            raise _Reject(f"missing identity: {name}")
        parts.append(str(v) if name == "record_id" else str(v).lower())
    return "|".join(parts)


def _hash(fields) -> str:
    return hashlib.sha256(json.dumps(fields, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def validate_table(table, mapping: dict, cfg: dict) -> ValidationResult:
    res = ValidationResult()
    groups: dict[str, list] = {}
    order: list[str] = []
    for i, row in enumerate(table.rows, start=1):
        try:
            fields, warnings = _normalize_row(row, mapping, cfg)
            ident = _identity(fields, cfg["identity_fields"])
        except _Reject as exc:
            res.quarantined.append({"source_row": i, "reason": str(exc)})
            continue
        rec = {"identity": ident, "fields": fields, "hash": _hash(fields), "warnings": warnings, "source_row": i}
        if ident not in groups:
            groups[ident] = []
            order.append(ident)
        groups[ident].append(rec)
    duplicates = conflicting_rows = 0
    for ident in order:
        group = groups[ident]
        if len({r["hash"] for r in group}) == 1:
            res.records.append(group[0])
            duplicates += len(group) - 1
        else:
            conflicting_rows += len(group)
            res.conflicts.append({"identity": ident, "rows": [
                {"source_row": r["source_row"], "hash": r["hash"], "fields": r["fields"]} for r in group]})
    total = len(table.rows)
    res.stats = {"rows": total, "valid": len(res.records), "quarantined": len(res.quarantined),
                 "duplicates": duplicates, "conflicts": len(res.conflicts), "conflicting_rows": conflicting_rows,
                 "valid_share": (len(res.records) / total) if total else 0.0}
    return res
