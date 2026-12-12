"""Source registry: loads config/sources.yaml and enforces the rights rules."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import yaml

ADAPTERS = {"ckan", "reliefweb", "file_url", "page_watch", "manual"}
LICENSE_STATUSES = {"pending_review", "cleared", "cleared_aggregates_only", "private_only", "blocked"}
PUBLISHABLE_STATUSES = {"cleared", "cleared_aggregates_only"}


class RegistryError(ValueError):
    pass


@dataclass(frozen=True)
class Source:
    id: str
    name: str
    wave: int
    adapter: str
    endpoint: str | None
    category: Any
    license_status: str
    publishable: bool
    reviewed_by: str | None = None
    reviewed_on: str | None = None
    raw: dict = field(default_factory=dict, compare=False, hash=False)

    def get(self, key, default=None):
        return self.raw.get(key, default)


def _build(entry: dict) -> Source:
    sid = entry.get("id")
    if not sid:
        raise RegistryError("source without id")
    for key in ("name", "wave", "adapter", "category", "license"):
        if key not in entry:
            raise RegistryError(f"{sid}: missing {key}")
    if entry["adapter"] not in ADAPTERS:
        raise RegistryError(f"{sid}: unknown adapter {entry['adapter']!r}")
    lic = entry["license"] or {}
    status = lic.get("status")
    if status not in LICENSE_STATUSES:
        raise RegistryError(f"{sid}: invalid license.status {status!r}")
    publishable = bool(entry.get("publishable", False))
    if publishable:
        if status not in PUBLISHABLE_STATUSES:
            raise RegistryError(f"{sid}: publishable requires a cleared license, got {status}")
        if not lic.get("reviewed_by") or not lic.get("reviewed_on"):
            raise RegistryError(f"{sid}: publishable requires license.reviewed_by and reviewed_on")
    return Source(
        id=sid,
        name=entry["name"],
        wave=int(entry["wave"]),
        adapter=entry["adapter"],
        endpoint=entry.get("endpoint"),
        category=entry["category"],
        license_status=status,
        publishable=publishable,
        reviewed_by=lic.get("reviewed_by"),
        reviewed_on=str(lic["reviewed_on"]) if lic.get("reviewed_on") else None,
        raw=entry,
    )


def load_registry(path: str) -> list[Source]:
    with open(path, encoding="utf-8") as fh:
        doc = yaml.safe_load(fh)
    if not isinstance(doc, dict) or "sources" not in doc:
        raise RegistryError("registry must contain a 'sources' list")
    seen: set[str] = set()
    out = []
    for entry in doc["sources"]:
        src = _build(entry)
        if src.id in seen:
            raise RegistryError(f"duplicate source id {src.id}")
        seen.add(src.id)
        out.append(src)
    return out


def can_publish(source: Source, aggregate: bool = False) -> bool:
    """Record-level output needs `cleared`; aggregate output also accepts `cleared_aggregates_only`."""
    if not source.publishable:
        return False
    if source.license_status == "cleared":
        return True
    return aggregate and source.license_status == "cleared_aggregates_only"


def can_send_to_llm(source: Source) -> bool:
    """Only fully cleared sources may be sent to an external LLM provider."""
    return source.license_status == "cleared"
