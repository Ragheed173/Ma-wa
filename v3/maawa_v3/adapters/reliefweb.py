"""ReliefWeb API adapter.

NOTE: request parameters follow ReliefWeb's published API conventions but have NOT been verified against the live
API from this environment (network blocked). ReliefWeb requires a registered `appname`; set RELIEFWEB_APPNAME.
"""
import json
from urllib.parse import urlencode

from .base import AdapterError, Found, expect_ok

DEFAULT_ENDPOINT = "https://api.reliefweb.int"


def discover(source, fetcher, env):
    appname = env.get("RELIEFWEB_APPNAME")
    if not appname:
        raise AdapterError(f"{source.id}: RELIEFWEB_APPNAME (registered appname) is not set")
    query = source.get("query") or {}
    params = [("appname", appname), ("limit", str(query.get("limit", 50))),
              ("sort[]", "date.original:desc"),
              ("filter[field]", "country.iso3"), ("filter[value]", query.get("country_iso3", "PSE"))]
    for field_name in ("title", "url", "date.original", "file"):
        params.append(("fields[include][]", field_name))
    base = (source.endpoint or DEFAULT_ENDPOINT).rstrip("/")
    resp = expect_ok(fetcher.get(f"{base}/v2/reports?{urlencode(params)}"), "reliefweb reports")
    try:
        payload = json.loads(resp.body)
    except ValueError as exc:
        raise AdapterError("reliefweb: response is not JSON") from exc
    items = []
    for row in payload.get("data", []):
        fields = row.get("fields", {})
        published = ((fields.get("date") or {}).get("original") or "")[:10] or None
        for f in fields.get("file", []) or []:
            if f.get("url"):
                items.append(Found(url=f["url"], title=fields.get("title"), fmt=(f.get("mimetype") or "").split("/")[-1] or None,
                                   published=published, external_id=f"{row.get('id')}:{f.get('filename', '')}"))
    return items
