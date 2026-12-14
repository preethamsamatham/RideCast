import argparse
import logging
import sys
import time
import tracemalloc
from datetime import date, datetime, timezone

import google.auth
import requests
import urllib3
from google.api_core.exceptions import PreconditionFailed
from google.auth import impersonated_credentials
from google.cloud import storage

SOURCE_BASE = "https://d37ci6vzurychx.cloudfront.net/trip-data"
CHUNK = 8 * 1024 * 1024  # 8 MiB
log = logging.getLogger("download_tlc")


def months_between(start: date, end: date):
    current = start
    while current <= end:
        yield current
        if current.month == 12:
            current = date(current.year + 1, 1, 1)
        else:
            current = date(current.year, current.month + 1, 1)


def source_url(trip_type: str, m: date) -> str:
    return f"{SOURCE_BASE}/{trip_type}_tripdata_{m:%Y-%m}.parquet"


def landing_path(trip_type: str, m: date) -> str:
    return f"incoming/{trip_type}/{m:%Y-%m}/{trip_type}_tripdata_{m:%Y-%m}.parquet"


def gcs_client(impersonate: str | None) -> storage.Client:
    source, _ = google.auth.default()
    if impersonate:
        creds = impersonated_credentials.Credentials(
            source_credentials=source,
            target_principal=impersonate,
            target_scopes=["https://www.googleapis.com/auth/devstorage.read_write"],
        )
        return storage.Client(project="ridecast-dev", credentials=creds)
    return storage.Client(project="ridecast-dev", credentials=source)


def source_size(url: str) -> int | None:
    r = requests.head(url, timeout=30, allow_redirects=True)
    if r.status_code in (403, 404):
        return None
    r.raise_for_status()
    return int(r.headers["Content-Length"])


def decide(bucket: storage.Bucket, path: str, src_size: int) -> str:
    blob = bucket.get_blob(path)
    if blob is None:
        return "upload"
    if blob.size == src_size:
        return "skip"
    return "mismatch"


def stream_upload(bucket: storage.Bucket, url: str, path: str, size: int) -> None:
    blob = bucket.blob(path, chunk_size=CHUNK)
    blob.metadata = {
        "source_url": url,
        "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        blob.upload_from_file(
            r.raw,
            size=size,
            content_type="application/vnd.apache.parquet",
            checksum="crc32c",
            if_generation_match=0,
        )


def is_retryable(e: Exception) -> bool:
    if isinstance(e, (requests.ConnectionError, requests.Timeout,
                      urllib3.exceptions.ProtocolError, urllib3.exceptions.ReadTimeoutError)):
        return True
    if isinstance(e, requests.HTTPError) and e.response is not None:
        return e.response.status_code >= 500
    return False


def with_retries(fn, what: str, attempts: int = 4):
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except Exception as e:
            if attempt == attempts or not is_retryable(e):
                raise
            wait = 2 ** attempt
            log.warning("%s failed (%s); retry %d/%d in %ds", what, e, attempt, attempts - 1, wait)
            time.sleep(wait)


def month(value: str) -> date:
    """Turn '2024-03' into date(2024, 3, 1); argparse calls this for us."""
    try:
        y, m = value.split("-")
        return date(int(y), int(m), 1)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected YYYY-MM, got {value!r}")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Copy NYC TLC monthly Parquet files into GCS landing.")
    p.add_argument("--trip-type", default="yellow", choices=["yellow", "green", "fhv", "fhvhv"])
    p.add_argument("--start", type=month, required=True, help="first month, YYYY-MM")
    p.add_argument("--end", type=month, required=True, help="last month, YYYY-MM (inclusive)")
    p.add_argument("--bucket", default="ridecast-dev-landing")
    p.add_argument("--impersonate", default=None, help="service account email to run as")
    args = p.parse_args()
    if args.start > args.end:
        p.error(f"--start {args.start:%Y-%m} is after --end {args.end:%Y-%m}")
    return args


if __name__ == "__main__":
    args = parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    client = gcs_client(args.impersonate)
    bucket = client.bucket(args.bucket)
    tracemalloc.start()
    failures = 0
    for m in months_between(args.start, args.end):
        ym = f"{m:%Y-%m}"
        url = source_url(args.trip_type, m)
        path = landing_path(args.trip_type, m)
        try:
            size = with_retries(lambda: source_size(url), f"HEAD {ym}")
            if size is None:
                log.warning("%s not published yet, skipping: %s", ym, url)
                continue
            verdict = decide(bucket, path, size)
            log.info("%s %s (%d bytes) -> gs://%s/%s", verdict, ym, size, args.bucket, path)
            if verdict == "mismatch":
                log.error("%s exists with a different size; not overwriting, needs a human", ym)
                failures += 1
            elif verdict == "upload":
                with_retries(lambda: stream_upload(bucket, url, path, size), f"upload {ym}")
                log.info("%s uploaded", ym)
        except PreconditionFailed:
            log.info("%s was created by another run meanwhile; skipping", ym)
        except Exception:
            log.exception("%s failed after retries", ym)
            failures += 1
    _, peak = tracemalloc.get_traced_memory()
    log.info("done: %d failure(s), peak Python memory %.1f MiB", failures, peak / 2**20)
    sys.exit(1 if failures else 0)