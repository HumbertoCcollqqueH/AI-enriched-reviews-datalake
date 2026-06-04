from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

try:
    from dotenv import load_dotenv
except Exception:  # pragma: no cover
    load_dotenv = None

from minio import Minio
from minio.error import S3Error


def parse_endpoint(raw: str) -> tuple[str, bool]:
    raw = raw.strip()
    if raw.startswith("http://") or raw.startswith("https://"):
        parsed = urlparse(raw)
        return parsed.netloc, parsed.scheme == "https"
    return raw, False


def read_json(path: Path):
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def upload_json(client: Minio, bucket: str, object_name: str, data: Any) -> None:
    import io
    payload = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
    client.put_object(
        bucket_name=bucket,
        object_name=object_name,
        data=io.BytesIO(payload),
        length=len(payload),
        content_type="application/json",
    )


def ensure_bucket(client: Minio, bucket: str) -> None:
    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)
        print(f"[OK] Bucket creado: {bucket}")
    else:
        print(f"[OK] Bucket existe: {bucket}")


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    if load_dotenv:
        load_dotenv(root / ".env")

    endpoint_raw = os.getenv("MINIO_ENDPOINT", "http://localhost:9100")
    access_key = os.getenv("MINIO_ACCESS_KEY", "minioadmin")
    secret_key = os.getenv("MINIO_SECRET_KEY", "minioadmin")
    raw_bucket = os.getenv("RAW_BUCKET", "raw-reviews")
    enriched_bucket = os.getenv("ENRICHED_BUCKET", "enriched-reviews")

    endpoint, secure = parse_endpoint(endpoint_raw)
    client = Minio(endpoint, access_key=access_key, secret_key=secret_key, secure=secure)

    raw_path = root / "data" / "reviews" / "reviews.json"
    enriched_path = root / "data" / "reviews" / "enriched_reviews.json"
    raw_reviews = read_json(raw_path)
    enriched_reviews = read_json(enriched_path)

    ensure_bucket(client, raw_bucket)
    ensure_bucket(client, enriched_bucket)

    upload_json(client, raw_bucket, "batch/reviews.json", raw_reviews)
    upload_json(client, enriched_bucket, "batch/enriched_reviews.json", enriched_reviews)

    for row in raw_reviews:
        upload_json(client, raw_bucket, f"reviews/{row['review_id']}.json", row)
    for row in enriched_reviews:
        upload_json(client, enriched_bucket, f"reviews/{row['review_id']}.json", row)

    print(f"[OK] Raw reviews subidas a MinIO: {raw_bucket} ({len(raw_reviews)} objetos + batch)")
    print(f"[OK] Enriched reviews subidas a MinIO: {enriched_bucket} ({len(enriched_reviews)} objetos + batch)")


if __name__ == "__main__":
    try:
        main()
    except S3Error as exc:
        raise SystemExit(f"[FAIL] Error MinIO/S3: {exc}")