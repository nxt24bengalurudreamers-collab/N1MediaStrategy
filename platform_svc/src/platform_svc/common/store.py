"""Object store: local folder or S3, chosen by OBJECT_STORE_BASE_URI (12 section 3.1).

Keys are <environment_id>/<service>/<input|output>/<relative path>.
URIs are local://<key> or s3://<bucket>/<prefix>/<key>.
"""
from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

from platform_svc.common.helpers import ApiError
from platform_svc.common.settings import Settings


class ObjectStore:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._s3 = None
        if settings.store_is_s3:
            parsed = urlparse(settings.object_store_base_uri)
            self.bucket = parsed.netloc
            self.prefix = parsed.path.strip("/")
        else:
            self.root: Path = settings.local_store_root
            self.root.mkdir(parents=True, exist_ok=True)

    def _client(self):
        if self._s3 is None:
            import boto3  # imported lazily: only needed in s3 mode
            self._s3 = boto3.client("s3", endpoint_url=self.settings.object_store_endpoint,
                                    region_name=self.settings.aws_region)
        return self._s3

    @staticmethod
    def key(environment_id: str, service: str, kind: str, relative: str) -> str:
        if kind not in ("input", "output"):
            raise ValueError("kind must be input or output")
        relative = relative.replace("\\", "/").lstrip("/")
        if ".." in relative.split("/"):
            raise ValueError("path traversal is not allowed")
        return f"{environment_id}/{service}/{kind}/{relative}"

    def put(self, environment_id: str, service: str, kind: str, relative: str, data: bytes) -> str:
        key = self.key(environment_id, service, kind, relative)
        if self.settings.store_is_s3:
            full_key = f"{self.prefix}/{key}".strip("/")
            self._client().put_object(Bucket=self.bucket, Key=full_key, Body=data, ServerSideEncryption="AES256")
            return f"s3://{self.bucket}/{full_key}"
        target = self.root / key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return f"local://{key}"

    def get(self, uri: str) -> bytes:
        if uri.startswith("local://"):
            target = (self.root / uri[len("local://"):]).resolve()
            if self.root.resolve() not in target.parents:
                raise ApiError(400, "VALIDATION_FAILED", "invalid storage uri")
            if not target.exists():
                raise ApiError(404, "NOT_FOUND", "stored object not found")
            return target.read_bytes()
        if uri.startswith("s3://"):
            parsed = urlparse(uri)
            obj = self._client().get_object(Bucket=parsed.netloc, Key=parsed.path.lstrip("/"))
            return obj["Body"].read()
        raise ApiError(400, "VALIDATION_FAILED", "unknown storage uri scheme")
