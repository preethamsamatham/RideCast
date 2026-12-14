import argparse

import pyarrow.parquet as pq

from download_tlc import gcs_client


def main() -> None:
    p = argparse.ArgumentParser(description="Print a Markdown table of Parquet files in landing.")
    p.add_argument("--bucket", default="ridecast-dev-landing")
    p.add_argument("--prefix", default="incoming/yellow/")
    p.add_argument("--impersonate", default=None)
    args = p.parse_args()

    client = gcs_client(args.impersonate)
    print("| Month | File | Size (bytes) | Rows | Row groups | Columns |")
    print("|---|---|---:|---:|---:|---:|")
    total_bytes = total_rows = 0
    for blob in client.list_blobs(args.bucket, prefix=args.prefix):
        if not blob.name.endswith(".parquet"):
            continue
        with blob.open("rb", chunk_size=1024 * 1024) as f:
            meta = pq.ParquetFile(f).metadata
        month = blob.name.split("/")[-2]
        file_name = blob.name.split("/")[-1]
        print(f"| {month} | {file_name} | {blob.size:,} | {meta.num_rows:,} | {meta.num_row_groups} | {meta.num_columns} |")
        total_bytes += blob.size
        total_rows += meta.num_rows
    print(f"| **Total** | | {total_bytes:,} | {total_rows:,} | | |")


if __name__ == "__main__":
    main()