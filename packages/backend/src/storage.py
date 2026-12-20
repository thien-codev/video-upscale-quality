"""Job file storage: local disk for development, S3-compatible object storage
(AWS S3, MinIO, Cloudflare R2, ...) when the API and workers run on different
machines.

Files are addressed by keys that start with the job id:
    jobs/<job_id>/input/<filename>
    jobs/<job_id>/output/<filename>

The database stores these keys in ProcessingJob.input_file_path and
output_file_path. Rows written before this module existed hold absolute local
paths; the local backend still resolves those.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import tempfile
from abc import ABC, abstractmethod
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from typing import BinaryIO, Iterator, Optional

from .config import get_settings

logger = logging.getLogger(__name__)

CHUNK_SIZE = 1024 * 1024


def safe_filename(name: str) -> str:
    """Keep the user's filename readable but safe as a path/key segment."""
    base = Path(name or "file").name
    base = re.sub(r"[^\w.\- ]", "_", base).strip() or "file"
    return base[:200]


def input_key(job_id, filename: str) -> str:
    """The stored name is fixed ("source" + the file's extension): no user text is in it.
    The original filename lives only in the database (ProcessingJob.input_filename)."""
    ext = re.sub(r"[^a-z0-9]", "", Path(filename or "").suffix.lower())[:8]
    return f"jobs/{job_id}/input/source{'.' + ext if ext else ''}"


def output_key(job_id, filename: str) -> str:
    return f"jobs/{job_id}/output/{safe_filename(filename)}"


def job_prefix(job_id) -> str:
    return f"jobs/{job_id}/"


class Storage(ABC):
    name: str

    @abstractmethod
    def save_fileobj(self, fileobj: BinaryIO, key: str) -> None:
        """Write a readable binary stream to key."""

    @abstractmethod
    def put_file(self, local_path: Path, key: str) -> None:
        """Upload a local file to key."""

    @abstractmethod
    def exists(self, key: str) -> bool:
        ...

    @abstractmethod
    def size(self, key: str) -> int:
        ...

    @abstractmethod
    def iter_bytes(self, key: str) -> Iterator[bytes]:
        ...

    @abstractmethod
    def delete(self, key: str) -> None:
        ...

    @abstractmethod
    def delete_prefix(self, prefix: str) -> int:
        """Delete every object under prefix. Returns how many were deleted."""

    def local_path(self, key: str) -> Optional[Path]:
        """A path the current process can read directly, or None for remote storage."""
        return None

    @contextmanager
    def local_copy(self, key: str) -> Iterator[Path]:
        """Yield a local file with the object's content (downloaded if remote)."""
        path = self.local_path(key)
        if path is not None:
            yield path
            return
        tmpdir = Path(tempfile.mkdtemp(prefix="upscale-in-", dir=get_settings().worker_scratch_dir or None))
        try:
            dest = tmpdir / Path(key).name
            with open(dest, "wb") as f:
                for chunk in self.iter_bytes(key):
                    f.write(chunk)
            yield dest
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)

    @contextmanager
    def output_dir(self, job_id) -> Iterator[Path]:
        """Yield a local directory the processor writes results into."""
        tmpdir = Path(tempfile.mkdtemp(prefix=f"upscale-out-{job_id}-", dir=get_settings().worker_scratch_dir or None))
        try:
            yield tmpdir
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)


class LocalStorage(Storage):
    name = "local"

    def __init__(self, root: str):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        if os.path.isabs(key):  # legacy rows store absolute paths
            return Path(key)
        path = (self.root / key).resolve()
        if self.root.resolve() not in path.parents and path != self.root.resolve():
            raise ValueError(f"key escapes storage root: {key}")
        return path

    def local_path(self, key: str) -> Optional[Path]:
        return self._path(key)

    def save_fileobj(self, fileobj: BinaryIO, key: str) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as f:
            shutil.copyfileobj(fileobj, f, CHUNK_SIZE)

    def put_file(self, local_path: Path, key: str) -> None:
        dest = self._path(key)
        if Path(local_path).resolve() == dest:
            return
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(local_path, dest)

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def size(self, key: str) -> int:
        return self._path(key).stat().st_size

    def iter_bytes(self, key: str) -> Iterator[bytes]:
        with open(self._path(key), "rb") as f:
            while chunk := f.read(CHUNK_SIZE):
                yield chunk

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def delete_prefix(self, prefix: str) -> int:
        path = self._path(prefix)
        if not path.exists():
            return 0
        count = sum(1 for p in path.rglob("*") if p.is_file())
        shutil.rmtree(path, ignore_errors=True)
        return count


class S3Storage(Storage):
    name = "s3"

    def __init__(self, bucket: str, prefix: str = "", endpoint_url: Optional[str] = None,
                 region: Optional[str] = None, access_key_id: Optional[str] = None,
                 secret_access_key: Optional[str] = None, client=None):
        if client is None:
            import boto3
            from botocore.config import Config

            client = boto3.client(
                "s3",
                endpoint_url=endpoint_url or None,
                region_name=region or None,
                aws_access_key_id=access_key_id or None,
                aws_secret_access_key=secret_access_key or None,
                config=Config(signature_version="s3v4", s3={"addressing_style": "path"}),
            )
        self.client = client
        self.bucket = bucket
        self.prefix = prefix.strip("/") + "/" if prefix.strip("/") else ""

    def _k(self, key: str) -> str:
        return self.prefix + key.lstrip("/")

    def save_fileobj(self, fileobj: BinaryIO, key: str) -> None:
        self.client.upload_fileobj(fileobj, self.bucket, self._k(key))

    def put_file(self, local_path: Path, key: str) -> None:
        self.client.upload_file(str(local_path), self.bucket, self._k(key))

    def exists(self, key: str) -> bool:
        from botocore.exceptions import ClientError

        try:
            self.client.head_object(Bucket=self.bucket, Key=self._k(key))
            return True
        except ClientError:
            return False

    def size(self, key: str) -> int:
        return int(self.client.head_object(Bucket=self.bucket, Key=self._k(key))["ContentLength"])

    def iter_bytes(self, key: str) -> Iterator[bytes]:
        body = self.client.get_object(Bucket=self.bucket, Key=self._k(key))["Body"]
        try:
            for chunk in body.iter_chunks(CHUNK_SIZE):
                yield chunk
        finally:
            body.close()

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket, Key=self._k(key))

    def delete_prefix(self, prefix: str) -> int:
        count = 0
        paginator = self.client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=self._k(prefix)):
            objects = [{"Key": o["Key"]} for o in page.get("Contents", [])]
            if objects:
                self.client.delete_objects(Bucket=self.bucket, Delete={"Objects": objects})
                count += len(objects)
        return count


def build_storage(settings=None) -> Storage:
    settings = settings or get_settings()
    backend = settings.storage_backend.lower()
    if backend == "s3":
        if not settings.s3_bucket:
            raise RuntimeError("STORAGE_BACKEND=s3 needs S3_BUCKET")
        return S3Storage(
            bucket=settings.s3_bucket,
            prefix=settings.s3_prefix,
            endpoint_url=settings.s3_endpoint_url,
            region=settings.s3_region,
            access_key_id=settings.s3_access_key_id,
            secret_access_key=settings.s3_secret_access_key,
        )
    if backend != "local":
        raise RuntimeError(f"Unknown STORAGE_BACKEND: {settings.storage_backend}")
    return LocalStorage(settings.temp_dir)


@lru_cache()
def get_storage() -> Storage:
    storage = build_storage()
    logger.info("Job storage backend: %s", storage.name)
    return storage
