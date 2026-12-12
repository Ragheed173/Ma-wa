import json
import re
from urllib.parse import quote

from .base import AdapterError, Found, expect_ok


def discover(source, fetcher):
    dataset_id = source.get("dataset_id")
    if not source.endpoint or not dataset_id:
        raise AdapterError(f"{source.id}: ckan source needs endpoint and dataset_id")
    url = f"{source.endpoint.rstrip('/')}/api/3/action/package_show?id={quote(dataset_id)}"
    body = expect_ok(fetcher.get(url), "ckan package_show").body
    try:
        payload = json.loads(body)
    except ValueError as exc:
        raise AdapterError("ckan: response is not JSON") from exc
    if not payload.get("success"):
        raise AdapterError("ckan: package_show reported failure")
    match = source.get("match") or {}
    wanted = {f.lower() for f in match.get("format", [])}
    name_re = re.compile(match["name"], re.IGNORECASE) if match.get("name") else None
    items = []
    for res in payload["result"].get("resources", []):
        fmt = (res.get("format") or "").lower()
        if wanted and fmt not in wanted:
            continue
        if not res.get("url"):
            continue
        if name_re and not name_re.search(res.get("name") or ""):
            continue
        items.append(Found(url=res["url"], title=res.get("name"), fmt=fmt or None,
                           modified=res.get("last_modified") or res.get("metadata_modified"),
                           external_id=res.get("id")))
    return items
