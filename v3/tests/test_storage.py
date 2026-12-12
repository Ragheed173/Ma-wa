import io
import os
import tempfile
import unittest
import zipfile

from maawa_v3.filetypes import FileTypeError, detect_type
from maawa_v3.storage import IntegrityError, LocalRawStore, S3RawStore, StorageError, sha256_hex


class FakeS3:
    """Minimal in-memory stand-in for the boto3 S3 client methods the store uses."""

    def __init__(self):
        self.objects = {}

    def put_object(self, Bucket, Key, Body, **kw):
        self.objects[(Bucket, Key)] = bytes(Body)

    def get_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise KeyError(Key)
        return {"Body": io.BytesIO(self.objects[(Bucket, Key)])}

    def head_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise KeyError(Key)
        return {}


def xlsx_bytes():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<x/>")
        z.writestr("xl/workbook.xml", "<x/>")
    return buf.getvalue()


class StoreContract:
    def make(self):
        raise NotImplementedError

    def test_put_is_content_addressed_and_idempotent(self):
        store = self.make()
        k1 = store.put("src-a", b"hello")
        k2 = store.put("src-a", b"hello")
        self.assertEqual(k1, k2)
        self.assertEqual(k1, f"raw/src-a/{sha256_hex(b'hello')}")
        self.assertEqual(store.get(k1), b"hello")
        self.assertTrue(store.exists(k1))
        self.assertFalse(store.exists("raw/src-a/" + "0" * 64))

    def test_get_detects_tampered_object(self):
        store = self.make()
        key = store.put("src-a", b"original")
        self.tamper(store, key, b"changed!")
        with self.assertRaises(IntegrityError):
            store.get(key)

    def test_rejects_unsafe_source_ids(self):
        store = self.make()
        for bad in ("../x", "a/b", "", "a b"):
            with self.assertRaises(StorageError, msg=bad):
                store.put(bad, b"x")


class LocalStoreTest(StoreContract, unittest.TestCase):
    def make(self):
        self.tmp = tempfile.mkdtemp(prefix="maawa-raw-")
        return LocalRawStore(self.tmp)

    def tamper(self, store, key, data):
        with open(os.path.join(self.tmp, key), "wb") as fh:
            fh.write(data)

    def test_refuses_folder_inside_a_git_repository(self):
        repo = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
        with self.assertRaisesRegex(StorageError, "git"):
            LocalRawStore(os.path.join(repo, "v3-raw-should-not-exist"))


class S3StoreTest(StoreContract, unittest.TestCase):
    def make(self):
        self.client = FakeS3()
        return S3RawStore(self.client, "bucket")

    def tamper(self, store, key, data):
        self.client.objects[("bucket", key)] = data

    def test_does_not_overwrite_existing_object(self):
        store = self.make()
        key = store.put("s", b"abc")
        self.client.objects[("bucket", key)] = b"sentinel"
        store.put("s", b"abc")
        self.assertEqual(self.client.objects[("bucket", key)], b"sentinel")


class FileTypeTest(unittest.TestCase):
    def test_detects_by_content_not_extension(self):
        self.assertEqual(detect_type(xlsx_bytes(), "data.csv"), "xlsx")
        self.assertEqual(detect_type(b"%PDF-1.7\n...", "x.xlsx"), "pdf")
        self.assertEqual(detect_type(b'[{"a": 1}]', "x.bin"), "json")
        self.assertEqual(detect_type("a,b\n1,2\n".encode(), "x.dat"), "csv")
        self.assertEqual(detect_type("﻿تاريخ,عدد\n1,2\n".encode("utf-8"), "x.csv"), "csv")

    def test_accepts_windows_1256_arabic_csv(self):
        data = "التاريخ,المحافظة\n2024-01-01,جنين\n".encode("cp1256")
        self.assertEqual(detect_type(data, "x.csv"), "csv")

    def test_accepts_utf8_csv_cut_mid_character_at_probe_boundary(self):
        data = ("xa,b\n" + "ج" * 40000 + "\n").encode("utf-8")  # > 65536 bytes, boundary lands mid-character
        self.assertEqual(detect_type(data, "x.csv"), "csv")

    def test_rejects_executables_archives_and_binary_garbage(self):
        for blob in (b"MZ\x90\x00" + b"\x00" * 50, b"\x7fELF" + b"\x00" * 50, b"\x00\x01\x02\x03" * 40):
            with self.assertRaises(FileTypeError):
                detect_type(blob, "x.csv")

    def test_rejects_plain_zip_that_is_not_a_workbook(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("a.txt", "x")
        with self.assertRaises(FileTypeError):
            detect_type(buf.getvalue(), "x.xlsx")

    def test_html_is_rejected_unless_explicitly_allowed(self):
        page = b"<!DOCTYPE html><html><body>Report</body></html>"
        with self.assertRaises(FileTypeError):
            detect_type(page, "x.html")
        self.assertEqual(detect_type(page, "x.html", allow_html=True), "html")
        with self.assertRaises(FileTypeError):
            detect_type(b"<script>alert(1)</script>", "x.html", allow_html=True)

    def test_enforces_size_limit(self):
        with self.assertRaisesRegex(FileTypeError, "size"):
            detect_type(b"a,b\n" * 10, "x.csv", max_bytes=5)


if __name__ == "__main__":
    unittest.main()
