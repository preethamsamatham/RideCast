"""Print one Markdown table comparing yellow-taxi Parquet schemas across years (RC-9)."""
import argparse

import duckdb
from download_tlc import SOURCE_BASE

DEFAULT_MONTHS = ["2010-01", "2015-01", "2019-01", "2024-01"]

def read_schema(month: str) -> dict[str,str]:
    url = f"{SOURCE_BASE}/yellow_tripdata_{month}.parquet"
    rel = duckdb.read_parquet(url)
    return {col: str(typ) for col, typ in zip(rel.columns, rel.types, strict=True)}

def main() -> None:
    p = argparse.ArgumentParser(description="Compare Parquet schemas of TLC yellow months.")
    p.add_argument("--months", nargs="+", default=DEFAULT_MONTHS)
    args = p.parse_args()

    schemas = {m: read_schema(m) for m in args.months}

    all_columns: list[str] = []
    for schema in schemas.values():
        for col in schema:
            if col not in all_columns:
                all_columns.append(col)

    print("| Column | " + " | ".join(args.months) + " |")
    print("|---|" + "---|" * len(args.months))
    for col in all_columns:
        cells = [schemas[m].get(col, "-") for m in args.months]
        print(f"| `{col}` | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()            
