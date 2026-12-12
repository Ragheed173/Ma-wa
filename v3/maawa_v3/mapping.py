"""Column mapping: deterministic suggestions only. A person confirms every mapping for a new schema fingerprint."""
from __future__ import annotations

from .schema import normalize_name

CANONICAL = {"record_id", "event_date", "governorate", "region", "locality", "camp_name", "latitude", "longitude",
             "location_precision", "description", "source_url", "ignore"}

ALIASES = {
    "record_id": {"id", "record_id", "event_id", "source_id", "sind_id", "sind_event_id", "incident_id", "report_id", "المعرف"},
    "event_date": {"date", "event_date", "incident_date", "date_of_event", "date_of_incident", "تاريخ", "التاريخ"},
    "governorate": {"governorate", "gov", "governorate_name", "المحافظة"},
    "region": {"region", "area", "admin1", "admin_1", "المنطقة"},
    "locality": {"locality", "village", "community", "town", "location", "location_names", "locality_name",
                 "الموقع", "القرية", "التجمع"},
    "camp_name": {"camp", "camp_name", "المخيم"},
    "latitude": {"latitude", "lat", "y", "خط_العرض"},
    "longitude": {"longitude", "lon", "lng", "long", "x", "خط_الطول"},
    "location_precision": {"location_accuracy", "location_precision", "geo_precision", "دقة_الموقع"},
    "description": {"description", "notes", "event_description", "details", "summary", "الوصف"},
    "source_url": {"url", "source_url", "link", "الرابط"},
}
_ALIAS_TO_TARGET = {a: t for t, names in ALIASES.items() for a in names}


class MappingError(ValueError):
    pass


def suggest_mapping(profile: dict) -> dict:
    out, used = {}, set()
    for col in profile["columns"]:
        target = _ALIAS_TO_TARGET.get(col["normalized"])
        if target and target not in used:
            used.add(target)
            out[col["name"]] = {"target": target, "confidence": "high", "reason": "known column name"}
    for col in profile["columns"]:
        if col["name"] not in out and col["type"] in ("integer", "number"):
            out[col["name"]] = {"target": f"measure:{col['normalized']}", "confidence": "low", "reason": "numeric column"}
    return out


def _flatten(mapping: dict) -> dict:
    return {c: (v["target"] if isinstance(v, dict) else v) for c, v in mapping.items()}


def validate_mapping(mapping: dict, profile: dict, identity_fields: list) -> dict:
    flat = _flatten(mapping)
    names = {c["name"] for c in profile["columns"]}
    seen = set()
    for col, target in flat.items():
        if col not in names:
            raise MappingError(f"column {col!r} is not in the file")
        if target == "ignore":
            continue
        if not (target in CANONICAL or (target.startswith("measure:") and len(target) > 8)):
            raise MappingError(f"unknown target {target!r}")
        if target in seen:
            raise MappingError(f"target {target!r} is mapped twice")
        seen.add(target)
    missing = [f for f in identity_fields if f not in seen]
    if missing:
        raise MappingError(f"identity field(s) not mapped: {missing}")
    return flat
