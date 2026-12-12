"""Read CSV / XLSX / JSON bytes into a simple table. Ambiguous structure raises rather than being guessed."""
from __future__ import annotations

import codecs
import csv
import io
import json
from dataclasses import dataclass

MAX_ROWS = 500_000


class TabularError(ValueError):
    pass


@dataclass
class Table:
    columns: list
    rows: list


def _decode(data: bytes) -> str:
    try:
        return codecs.decode(data, "utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1256")


def _check_header(cols):
    cleaned = [("" if c is None else str(c).strip()) for c in cols]
    while cleaned and cleaned[-1] == "":
        cleaned.pop()
    if not cleaned or any(c == "" for c in cleaned):
        raise TabularError("header row has empty column names")
    if len(set(cleaned)) != len(cleaned):
        raise TabularError("duplicate column names in header")
    return cleaned


def _is_hxl_row(values) -> bool:
    """HXL files carry a row of #hashtags right under the header; it is metadata, not a record."""
    cells = [str(v).strip() for v in values if v is not None and str(v).strip() != ""]
    return bool(cells) and all(c.startswith("#") for c in cells)


def _read_csv(data: bytes, max_rows: int) -> Table:
    text = _decode(data)
    try:
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.reader(io.StringIO(text), dialect)
    header = None
    rows = []
    seen_data = False
    for rec in reader:
        if header is None:
            if not any((c or "").strip() for c in rec):
                continue
            header = _check_header(rec)
            continue
        if not any((c or "").strip() for c in rec):
            continue
        if not rows and not seen_data and _is_hxl_row(rec):
            seen_data = True
            continue
        seen_data = True
        if len(rows) >= max_rows:
            raise TabularError(f"file has more than {max_rows} rows")
        rows.append({h: (rec[i].strip() if i < len(rec) else "") for i, h in enumerate(header)})
    if header is None:
        raise TabularError("no header row found")
    return Table(header, rows)


def _read_xlsx(data: bytes, max_rows: int) -> Table:
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    ws = wb.worksheets[0]
    header = None
    rows = []
    seen_data = False
    for rec in ws.iter_rows(values_only=True):
        if not any(c is not None and str(c).strip() != "" for c in rec):
            continue
        if header is None:
            header = _check_header(rec)
            width = len(header)
            continue
        if not seen_data:
            seen_data = True
            if _is_hxl_row(rec):
                continue
        if len(rows) >= max_rows:
            raise TabularError(f"file has more than {max_rows} rows")
        rows.append({h: (rec[i] if i < len(rec) else None) for i, h in enumerate(header)})
    wb.close()
    if header is None:
        raise TabularError("no header row found")
    return Table(header, rows)


def _read_json(data: bytes, max_rows: int) -> Table:
    try:
        payload = json.loads(_decode(data))
    except ValueError as exc:
        raise TabularError("invalid JSON") from exc
    if isinstance(payload, dict):
        payload = payload.get("data", payload.get("records"))
    if not isinstance(payload, list) or not all(isinstance(r, dict) for r in payload):
        raise TabularError("JSON must be a list of objects (or an object with a 'data' list)")
    if len(payload) > max_rows:
        raise TabularError(f"file has more than {max_rows} rows")
    cols = []
    for r in payload:
        for k in r:
            if k not in cols:
                cols.append(k)
    return Table(cols, [{c: r.get(c) for c in cols} for r in payload])


def read_table(data: bytes, file_type: str, max_rows: int = MAX_ROWS) -> Table:
    if file_type == "csv":
        return _read_csv(data, max_rows)
    if file_type == "xlsx":
        return _read_xlsx(data, max_rows)
    if file_type == "json":
        return _read_json(data, max_rows)
    raise TabularError(f"{file_type} files are not tabular")
