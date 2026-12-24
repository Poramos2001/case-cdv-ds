"""Incremental, crash-safe extraction of public ONS COFF Parquet objects.`"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse

import boto3
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from botocore import UNSIGNED
from botocore.config import Config
from botocore.exceptions import ClientError
from constants import (
    AWS_REGION,
    COFF_DETAIL_URL_TEMPLATE,
    COFF_URL_TEMPLATE,
    MISSING_OBJECT_CODES,
)

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class ObjectMetadata:
    etag: str
    last_modified: str
    size: int
    version_id: str | None = None

    @classmethod
    def from_head(cls, response: dict) -> ObjectMetadata:
        return cls(
            etag=response["ETag"].strip('"'),
            last_modified=response["LastModified"].isoformat(),
            size=response["ContentLength"],
            version_id=response.get("VersionId"),
        )

    def as_dict(self) -> dict:
        return {
            "etag": self.etag,
            "last_modified": self.last_modified,
            "size": self.size,
            "version_id": self.version_id,
        }


def _object_from_url(url: str) -> tuple[str, str]:
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("Expected an HTTPS S3 object URL")
    suffix = ".s3.amazonaws.com"
    if not parsed.hostname.endswith(suffix):
        raise ValueError("Expected a virtual-hosted S3 URL")
    bucket = parsed.hostname[: -len(suffix)]
    key = parsed.path.lstrip("/")
    if not bucket or not key or parsed.query or parsed.fragment:
        raise ValueError("Invalid S3 object URL")
    return bucket, key


def _safe_key(key: str) -> Path:
    """Prevents path traversal and other unsafe S3 keys from being used to write
    to the local filesystem."""
    parts = PurePosixPath(key).parts
    if (
        not parts
        or any(part in (".", "..", "") for part in key.split("/"))
        or key.startswith("/")
        or "\\" in key
    ):
        raise ValueError(f"Unsafe S3 key: {key!r}")
    return Path(*parts)


class ONSExtractor:
    """Cache public S3 objects locally, keyed by full bucket/key.

    A successful extraction updates the manifest only after a complete,
    metadata-consistent download has been atomically installed.
    """

    def __init__(
        self, output_dir: str | Path = "data/raw", max_attempts: int = 3
    ):
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.manifest_path = self.output_dir / ".ons_manifest.json"
        self.max_attempts = max_attempts
        self.s3 = boto3.client(
            "s3",
            region_name=AWS_REGION,
            config=Config(
                signature_version=UNSIGNED,
                retries={"mode": "standard", "max_attempts": 4},
            ),
        )
        self.manifest = self._load_manifest()

    def _load_manifest(self) -> dict:
        if not self.manifest_path.exists():
            return {}
        data = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Manifest must contain a JSON object")
        return data

    def _write_manifest(self) -> None:
        with open(self.manifest_path, "w", encoding="utf-8") as stream:
            json.dump(self.manifest, stream, indent=2, sort_keys=True)

    def _head(self, bucket: str, key: str) -> ObjectMetadata:
        return ObjectMetadata.from_head(
            self.s3.head_object(Bucket=bucket, Key=key)
        )

    def extract_url(self, url: str, *, as_table: bool = False):
        """Return a Pandas DataFrame (or Arrow Table if as_table is True) from
        a cached object, downloading it first if the cache is stale."""
        bucket, key = _object_from_url(url)
        path = self.sync_object(bucket, key)
        table = pq.read_table(path)
        return table if as_table else table.to_pandas()

    def sync_object(self, bucket: str, key: str) -> Path:
        """Return local Parquet path, downloading only when remote metadata changes."""
        relative = _safe_key(key)
        path = self.output_dir / bucket / relative
        identifier = f"{bucket}/{key}"
        current = self._head(bucket, key)
        previous = self.manifest.get(identifier)

        if (
            path.is_file()
            and previous == current.as_dict()
            and path.stat().st_size == current.size
        ):
            LOGGER.info("Unchanged, using local copy: %s", identifier)
            return path

        path.parent.mkdir(parents=True, exist_ok=True)
        for attempt in range(1, self.max_attempts + 1):
            # Recheck immediately before transfer to reduce HEAD/GET race window.
            before = self._head(bucket, key)
            fd, temp_name = tempfile.mkstemp(
                prefix=f".{path.name}.", suffix=".part", dir=path.parent
            )
            os.close(fd)
            try:
                # Conditional GET ensures a replacement between HEAD and GET is rejected.
                # A single GET also avoids multipart transfers combining different versions.
                response = self.s3.get_object(
                    Bucket=bucket, Key=key, IfMatch=before.etag
                )
                body = response["Body"]
                try:
                    with open(temp_name, "wb") as stream:
                        for chunk in body.iter_chunks(chunk_size=1024 * 1024):
                            if chunk:
                                stream.write(chunk)
                finally:
                    body.close()

                after = self._head(bucket, key)
                if (
                    before != after
                    or os.path.getsize(temp_name) != before.size
                ):
                    LOGGER.warning(
                        "Object changed during download: %s (attempt %s)",
                        identifier,
                        attempt,
                    )
                    continue

                # Validate the complete Parquet file before replacing the cached copy.
                pq.read_metadata(temp_name)
                os.replace(temp_name, path)
                self.manifest[identifier] = after.as_dict()
                self._write_manifest()
                LOGGER.info("Downloaded: %s", identifier)
                return path
            except ClientError as exc:
                code = exc.response.get("Error", {}).get("Code", "")
                if (
                    code not in ("PreconditionFailed", "412")
                    or attempt == self.max_attempts
                ):
                    raise
                LOGGER.warning(
                    "Conditional GET failed for %s; retrying", identifier
                )
            finally:
                if os.path.exists(temp_name):
                    os.unlink(temp_name)

        raise RuntimeError(
            f"S3 object changed during all {self.max_attempts} attempts: {identifier}"
        )

    def extract_month(
        self,
        year: int,
        month: int,
        detailed: bool = False,
        as_table: bool = False,
    ):
        """Extract one monthly ONS COFF file using constants.py templates."""
        if not isinstance(month, int) or not 1 <= month <= 12:
            raise ValueError("month must be an integer from 1 to 12")
        template = COFF_DETAIL_URL_TEMPLATE if detailed else COFF_URL_TEMPLATE
        return self.extract_url(
            template.format(YYYY=year, MM=f"{month:02d}"), as_table=as_table
        )

    def extract_range(
        self,
        months: Iterable[tuple[int, int]],
        as_table: bool = False,
    ):
        """Extract every (year, month) pair in `months`, both the regular and
        the detailed files, and concatenate each kind separately, preserving
        the order of `months`.

        Returns a `(complex, spe)` tuple: the concatenated regular (not
        detailed) data and the concatenated detailed data, as Pandas
        DataFrames (or Arrow Tables if as_table is True).

        A file missing from the bucket is logged as a warning and skipped.
        Raises FileNotFoundError if no file at all was found for either kind."""
        months = list(months)
        if not months:
            raise ValueError("months must not be empty")

        complex_parts = []
        spe_parts = []
        for year, month in months:
            for detailed, parts in ((False, complex_parts), (True, spe_parts)):
                try:
                    parts.append(
                        self.extract_month(
                            year, month, detailed=detailed, as_table=as_table
                        )
                    )
                except ClientError as exc:
                    code = exc.response.get("Error", {}).get("Code", "")
                    if code not in MISSING_OBJECT_CODES:
                        raise
                    LOGGER.warning(
                        "Missing %s file for %d-%02d, skipping",
                        "detailed" if detailed else "regular",
                        year,
                        month,
                    )

        for kind, parts in (
            ("regular", complex_parts),
            ("detailed", spe_parts),
        ):
            if not parts:
                raise FileNotFoundError(
                    f"No {kind} files found for any requested month"
                )

        if as_table:
            return (
                pa.concat_tables(complex_parts, promote_options="default"),
                pa.concat_tables(spe_parts, promote_options="default"),
            )
        return (
            pd.concat(complex_parts, ignore_index=True),
            pd.concat(spe_parts, ignore_index=True),
        )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    extractor = ONSExtractor()
    frame = extractor.extract_month(2026, 11)
    print(frame.shape)  # noqa: T201
