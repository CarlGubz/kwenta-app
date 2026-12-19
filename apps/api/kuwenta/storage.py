"""Where original documents live. Local disk for development, Azure Blob in production."""

import mimetypes
import uuid
from pathlib import Path
from typing import Protocol

from .config import get_settings


class Storage(Protocol):
    def put(self, data: bytes, filename: str, prefix: str) -> str: ...
    def get(self, path: str) -> bytes: ...


class LocalStorage:
    def __init__(self, root: str):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def put(self, data: bytes, filename: str, prefix: str) -> str:
        ext = Path(filename).suffix.lower()[:10] or mimetypes.guess_extension("application/octet-stream") or ""
        rel = f"{prefix}/{uuid.uuid4().hex}{ext}"
        target = self._resolve(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return rel

    def get(self, path: str) -> bytes:
        return self._resolve(path).read_bytes()

    def _resolve(self, rel: str) -> Path:
        p = (self.root / rel).resolve()
        if self.root not in p.parents:
            raise ValueError("Invalid storage path")
        return p


class AzureBlobStorage:
    def __init__(self, connection_string: str, container: str):
        from azure.storage.blob import BlobServiceClient

        self.service = BlobServiceClient.from_connection_string(connection_string)
        self.container = self.service.get_container_client(container)
        try:
            self.container.create_container()
        except Exception:
            pass  # already exists

    def put(self, data: bytes, filename: str, prefix: str) -> str:
        ext = Path(filename).suffix.lower()[:10]
        rel = f"{prefix}/{uuid.uuid4().hex}{ext}"
        self.container.upload_blob(rel, data, overwrite=False)
        return rel

    def get(self, path: str) -> bytes:
        return self.container.download_blob(path).readall()


_storage: Storage | None = None


def get_storage() -> Storage:
    global _storage
    if _storage is None:
        s = get_settings()
        if s.storage_backend == "azure":
            _storage = AzureBlobStorage(s.blob_connection_string, s.blob_container)
        else:
            _storage = LocalStorage(s.local_storage_dir)
    return _storage
