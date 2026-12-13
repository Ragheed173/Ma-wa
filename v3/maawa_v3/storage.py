"""Private, content-addressed raw file storage (local folder or S3-compatible bucket such as Cloudflare R2)."""
from __future__ import annotations

import hashlib
import os
import re

SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
KEY_RE = re.compile(r"^raw/([A-Za-z0-9][A-Za-z0-9._-]{0,99})/([0-9a-f]{64})$")


class StorageError(RuntimeError):
    pass


class IntegrityError(StorageError):
    pass


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def make_key(source_id: str, data: bytes) -> str:
    if not SAFE_ID.match(source_id or ""):
        raise StorageError(f"unsafe source id {source_id!r}")
    return f"raw/{source_id}/{sha256_hex(data)}"


def _expected_hash(key: str) -> str:
    m = KEY_RE.match(key)
    if not m:
        raise StorageError(f"invalid storage key {key!r}")
    return m.group(2)


class RawStore:
    def put(self, source_id: str, data: bytes) -> str:
        raise NotImplementedError

    def get(self, key: str) -> bytes:
        raise NotImplementedError

    def exists(self, key: str) -> bool:
        raise NotImplementedError

    def _verify(self, key: str, data: bytes) -> bytes:
        if sha256_hex(data) != _expected_hash(key):
            raise IntegrityError(f"stored object {key} does not match its fingerprint")
        return data


def _inside_git_repo(path: str) -> bool:
    cur = os.path.abspath(path)
    while True:
        if os.path.exists(os.path.join(cur, ".git")):
            return True
        parent = os.path.dirname(cur)
        if parent == cur:
            return False
        cur = parent


class LocalRawStore(RawStore):
    def __init__(self, root: str):
        if _inside_git_repo(root):
            raise StorageError("raw storage must be outside any git repository (it could be committed to a public repo)")
        self.root = os.path.abspath(root)
        os.makedirs(self.root, exist_ok=True)

    def _path(self, key: str) -> str:
        _expected_hash(key)
        return os.path.join(self.root, *key.split("/"))

    def put(self, source_id: str, data: bytes) -> str:
        key = make_key(source_id, data)
        path = self._path(key)
        if os.path.exists(path):
            return key
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".part"
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, path)
        return key

    def get(self, key: str) -> bytes:
        with open(self._path(key), "rb") as fh:
            return self._verify(key, fh.read())

    def exists(self, key: str) -> bool:
        return os.path.exists(self._path(key))


class S3RawStore(RawStore):
    """Works with boto3's S3 client pointed at Cloudflare R2 (endpoint_url) or any S3-compatible service."""

    def __init__(self, client, bucket: str):
        self.client = client
        self.bucket = bucket

    def exists(self, key: str) -> bool:
        _expected_hash(key)
        try:
            self.client.head_object(Bucket=self.bucket, Key=key)
            return True
        except Exception:  # missing key; botocore raises ClientError, the fake raises KeyError
            return False

    def put(self, source_id: str, data: bytes) -> str:
        key = make_key(source_id, data)
        if not self.exists(key):
            self.client.put_object(Bucket=self.bucket, Key=key, Body=data)
        return key

    def get(self, key: str) -> bytes:
        _expected_hash(key)
        body = self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()
        return self._verify(key, body)


def s3_store_from_env(env=os.environ) -> S3RawStore:
    import boto3

    client = boto3.client(
        "s3",
        endpoint_url=env["R2_ENDPOINT_URL"],
        aws_access_key_id=env["R2_ACCESS_KEY_ID"],
        aws_secret_access_key=env["R2_SECRET_ACCESS_KEY"],
        region_name="auto",
    )
    return S3RawStore(client, env["R2_BUCKET"])
