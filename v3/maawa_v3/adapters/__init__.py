from __future__ import annotations

import os

from .base import AdapterError, Found
from . import ckan, file_url, page_watch, reliefweb


def discover_items(source, fetcher, env=os.environ) -> list[Found]:
    kind = source.adapter
    if kind == "file_url":
        return file_url.discover(source, fetcher)
    if kind == "ckan":
        return ckan.discover(source, fetcher)
    if kind == "reliefweb":
        return reliefweb.discover(source, fetcher, env)
    if kind == "page_watch":
        return page_watch.discover(source, fetcher)
    if kind == "manual":
        return []  # manual files are ingested through the admin/CLI upload path
    raise AdapterError(f"unknown adapter {kind}")
