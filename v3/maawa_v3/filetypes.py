"""Content-based file type detection and size limits for downloaded or uploaded files."""
from __future__ import annotations

import codecs
import io
import json
import zipfile

DEFAULT_MAX_BYTES = 50 * 1024 * 1024


class FileTypeError(ValueError):
    pass


def _looks_like_text(data: bytes) -> str | None:
    head = data[:65536]
    if b"\x00" in head:
        return None
    try:
        # A probe cut in the middle of a multi-byte character is still valid UTF-8 text.
        return codecs.getincrementaldecoder("utf-8-sig")().decode(head, final=False)
    except UnicodeDecodeError:
        pass
    text = head.decode("cp1256", errors="replace")  # common legacy Arabic encoding
    printable = sum(ch.isprintable() or ch in "\r\n\t" for ch in text)
    return text if printable / max(len(text), 1) > 0.95 else None


def detect_type(data: bytes, filename: str = "", max_bytes: int = DEFAULT_MAX_BYTES, allow_html: bool = False) -> str:
    if len(data) > max_bytes:
        raise FileTypeError(f"size {len(data)} exceeds limit {max_bytes}")
    if not data:
        raise FileTypeError("empty file")
    if data[:5] == b"%PDF-":
        return "pdf"
    if data[:2] == b"PK":
        try:
            names = set(zipfile.ZipFile(io.BytesIO(data)).namelist())
        except zipfile.BadZipFile as exc:
            raise FileTypeError("corrupt zip container") from exc
        if "[Content_Types].xml" in names and any(n.startswith("xl/") for n in names):
            return "xlsx"
        raise FileTypeError("zip archives other than xlsx workbooks are not accepted")
    if data[:2] == b"MZ" or data[:4] == b"\x7fELF" or data[:4] in (b"\xca\xfe\xba\xbe", b"\xcf\xfa\xed\xfe"):
        raise FileTypeError("executable content is not accepted")
    text = _looks_like_text(data)
    if text is None:
        raise FileTypeError("unrecognized binary content")
    stripped = text.lstrip("﻿ \t\r\n")
    if stripped[:1] in "[{":
        try:
            json.loads(data.decode("utf-8-sig"))
            return "json"
        except (ValueError, UnicodeDecodeError):
            pass
    low = stripped.lower()
    if low.startswith(("<script", "<?php")):
        raise FileTypeError("script content is not accepted")
    if low.startswith(("<!doctype html", "<html")):
        if allow_html:
            return "html"  # publisher pages kept as private raw snapshots for text extraction
        raise FileTypeError("markup content is not accepted as a dataset")
    return "csv"
