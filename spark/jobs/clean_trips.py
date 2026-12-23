"""RC-18: conform one month of NYC yellow taxi trips (2010-2024) to one schema."""
import argparse
import logging
import uuid
from datetime import datetime, timezone

from pyspark.sql import Column, DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql import types as T

log = logging.getLogger("clean_trips")

MONEY = T.DecimalType(10, 2)

TARGET_SCHEMA = T.StructType([
    T.StructField("vendor_id", T.IntegerType()),
    T.StructField("pickup_ts", T.TimestampNTZType()),
    T.StructField("dropoff_ts", T.TimestampNTZType()),
    T.StructField("passenger_count", T.IntegerType()),
    T.StructField("trip_distance", T.DoubleType()),
    T.StructField("ratecode_id", T.IntegerType()),
    T.StructField("store_and_fwd_flag", T.StringType()),
    T.StructField("pu_location_id", T.IntegerType()),
    T.StructField("do_location_id", T.IntegerType()),
    T.StructField("payment_type", T.IntegerType()),
    T.StructField("fare_amount", MONEY),
    T.StructField("extra", MONEY),
    T.StructField("mta_tax", MONEY),
    T.StructField("tip_amount", MONEY),
    T.StructField("tolls_amount", MONEY),
    T.StructField("improvement_surcharge", MONEY),
    T.StructField("total_amount", MONEY),
    T.StructField("congestion_surcharge", MONEY),
    T.StructField("airport_fee", MONEY),
    T.StructField("pickup_longitude", T.DoubleType()),
    T.StructField("pickup_latitude", T.DoubleType()),
    T.StructField("dropoff_longitude", T.DoubleType()),
    T.StructField("dropoff_latitude", T.DoubleType()),
])

# Lower-cased source name -> target name. One entry per name ever seen (RC-9).
COLUMN_MAP = {
    "vendorid": "vendor_id",
    "vendor_id": "vendor_id",                    # 2010
    "tpep_pickup_datetime": "pickup_ts",
    "pickup_datetime": "pickup_ts",              # 2010
    "tpep_dropoff_datetime": "dropoff_ts",
    "dropoff_datetime": "dropoff_ts",            # 2010
    "passenger_count": "passenger_count",
    "trip_distance": "trip_distance",
    "ratecodeid": "ratecode_id",
    "rate_code": "ratecode_id",                  # 2010
    "store_and_fwd_flag": "store_and_fwd_flag",
    "pulocationid": "pu_location_id",
    "dolocationid": "do_location_id",
    "payment_type": "payment_type",
    "fare_amount": "fare_amount",
    "extra": "extra",
    "surcharge": "extra",                        # 2010, GUESS from RC-9
    "mta_tax": "mta_tax",
    "tip_amount": "tip_amount",
    "tolls_amount": "tolls_amount",
    "improvement_surcharge": "improvement_surcharge",
    "total_amount": "total_amount",
    "congestion_surcharge": "congestion_surcharge",
    "airport_fee": "airport_fee",                # 2024 writes Airport_fee
    "pickup_longitude": "pickup_longitude",      # 2010 only
    "pickup_latitude": "pickup_latitude",
    "dropoff_longitude": "dropoff_longitude",
    "dropoff_latitude": "dropoff_latitude",
}

# 2010 text codes -> TLC's integer codes (1 card, 2 cash, 3 no charge, 4 dispute).
VENDOR_CODES_2010 = {"CMT": 1, "VTS": 2}  # DDS has no modern code -> NULL (D-011)
PAYMENT_CODES_2010 = {"CRE": 1, "CAS": 2, "NO": 3, "DIS": 4}

ZONE_SCHEMA = T.StructType([
    T.StructField("LocationID", T.IntegerType()),
    T.StructField("Borough", T.StringType()),
    T.StructField("Zone", T.StringType()),
    T.StructField("service_zone", T.StringType()),
])

ZONE_COLUMNS = ["pu_borough", "pu_zone", "do_borough", "do_zone", "zone_source"]

# Max share of a month's rows one rule may reject before the job fails (RC-19, GUESS:
# RC-9's worst real rule on 2024-01 was negative fares at about 1.3%).
DQ_THRESHOLD = 0.05

# Serverless runtime 4.0 defaults to a committer that ADDS files on a dynamic overwrite
# instead of replacing the day (RC-21, proven with scripts/check_overwrite.py).
# Pin Spark's own committer so a re-run replaces its days wherever the job runs.
WRITE_SETTINGS = {
    "spark.sql.sources.partitionOverwriteMode": "dynamic",
    "spark.sql.sources.commitProtocolClass":
        "org.apache.spark.sql.execution.datasources.SQLHadoopMapReduceCommitProtocol",
    "spark.sql.parquet.output.committer.class":
        "org.apache.parquet.hadoop.ParquetOutputCommitter",
}


class DQThresholdError(RuntimeError):
    """A rule rejected more rows than DQ_THRESHOLD allows: probably a bad file, not dirty rows."""

class RowCountError(RuntimeError):
    """Rows in curated don't add up: the write lost rows or duplicated them."""



class UnmappedColumnError(ValueError):
    """A source file has a column the contract doesn't know about."""


def rename_columns(df: DataFrame) -> DataFrame:
    """Rename every era's source columns to target names. Fail on anything unknown."""
    renames = {}
    for source in df.columns:
        target = COLUMN_MAP.get(source.lower())
        if target is None:
            raise UnmappedColumnError(f"Unmapped source column: {source}")
        if target in renames.values():
            raise UnmappedColumnError(f"Two source columns map to {target}")
        renames[source] = target
    return df.withColumnsRenamed(renames)


def _lookup(col_name: str, codes: dict[str, int]) -> Column:
    """Map a messy text code to an int via a dict. Unknown codes become NULL."""
    pairs = [F.lit(x) for kv in codes.items() for x in kv]
    key = F.upper(F.trim(F.col(col_name)))
    return F.element_at(F.create_map(*pairs), key)


def decode_2010_codes(df: DataFrame) -> DataFrame:
    """2010 stores vendor and payment as text; later eras already use TLC's ints."""
    if dict(df.dtypes).get("vendor_id") != "string":
        return df
    return df.withColumns({
        "vendor_id": _lookup("vendor_id", VENDOR_CODES_2010),
        "payment_type": _lookup("payment_type", PAYMENT_CODES_2010),
    })


def to_target_types(df: DataFrame) -> DataFrame:
    """One projection: every target column, in order, cast; missing ones as typed NULL."""
    present = set(df.columns)
    return df.select([
        (F.col(f.name) if f.name in present else F.lit(None))
        .try_cast(f.dataType)
        .alias(f.name)
        for f in TARGET_SCHEMA.fields
    ])


def add_zones(trips: DataFrame, zones: DataFrame) -> DataFrame:
    """Attach pickup/dropoff borough and zone; flag eras that only have GPS."""
    pu = zones.select(
        F.col("LocationID").alias("pu_location_id"),
        F.col("Borough").alias("pu_borough"),
        F.col("Zone").alias("pu_zone"),
    )
    do = zones.select(
        F.col("LocationID").alias("do_location_id"),
        F.col("Borough").alias("do_borough"),
        F.col("Zone").alias("do_zone"),
    )
    zone_source = (
        F.when(F.col("pu_location_id").isNotNull(), "zone_id")
        .when(F.col("pickup_longitude").isNotNull(), "gps_only")
        .otherwise("none")
    )
    return (
        trips
        .join(F.broadcast(pu), on="pu_location_id", how="left")
        .join(F.broadcast(do), on="do_location_id", how="left")
        .withColumn("zone_source", zone_source)
    )


def in_month(month: str) -> Column:
    """True when pickup_date falls inside --month (YYYY-MM)."""
    start = F.to_date(F.lit(f"{month}-01"))
    return (F.col("pickup_date") >= start) & (F.col("pickup_date") < F.add_months(start, 1))


def keep_month(df: DataFrame, month: str) -> DataFrame:
    """Keep trips that start inside --month, so a re-run never touches other months."""
    return df.where(in_month(month))


def dq_rules(month: str) -> list[tuple[str, Column]]:
    """(rule name, condition that is True when a row BREAKS the rule), checked in order."""
    pickup, dropoff = F.col("pickup_ts"), F.col("dropoff_ts")
    return [
        ("null_pickup_ts", pickup.isNull()),
        ("outside_month", ~in_month(month)),
        ("dropoff_before_pickup", dropoff < pickup),
        ("duration_over_24h", dropoff > pickup + F.expr("INTERVAL 24 HOURS")),
        ("negative_fare", F.col("fare_amount") < 0),
        ("distance_over_200mi", F.col("trip_distance") > 200),
    ]


def tag_rules(df: DataFrame, month: str) -> DataFrame:
    """Add dq_rule: the FIRST rule a row breaks, or NULL if it passes them all."""
    checks = [F.when(broken, name) for name, broken in dq_rules(month)]
    return df.withColumn("dq_rule", F.coalesce(*checks))


def transform(raw: DataFrame, zones: DataFrame, month: str) -> DataFrame:
    """All the logic, no I/O: raw month in, every row out, tagged with dq_rule."""
    df = to_target_types(decode_2010_codes(rename_columns(raw)))
    df = add_zones(df, zones)
    df = df.withColumn("pickup_date", F.to_date("pickup_ts"))
    df = df.select(*TARGET_SCHEMA.fieldNames(), *ZONE_COLUMNS, "pickup_date")
    return tag_rules(df, month)


def split_rejected(tagged: DataFrame) -> tuple[DataFrame, DataFrame]:
    """Good rows (dq_rule dropped) and rejected rows (dq_rule kept)."""
    good = tagged.where(F.col("dq_rule").isNull()).drop("dq_rule")
    rejected = tagged.where(F.col("dq_rule").isNotNull())
    return good, rejected


def rejected_path(output: str, month: str) -> str:
    """One folder per month. The leading _ hides it from readers of `output`."""
    return f"{output}/_rejected/month={month}"


def write_outputs(tagged: DataFrame, output: str, month: str) -> None:
    """Good rows by pickup_date (dynamic overwrite); rejected rows replace their month folder."""
    good, rejected = split_rejected(tagged)
    good.write.mode("overwrite").partitionBy("pickup_date").parquet(output)
    rejected.write.mode("overwrite").parquet(rejected_path(output, month))


def dq_counts(tagged: DataFrame, month: str, run_id: str) -> list[dict]:
    """One result per rule, from ONE groupBy pass. Only ~7 tiny rows reach the driver."""
    per_rule = {r["dq_rule"]: r["count"] for r in tagged.groupBy("dq_rule").count().collect()}
    rows_checked = sum(per_rule.values())
    return [
        {"run_id": run_id, "month": month, "rule": name,
         "rows_checked": rows_checked, "rows_failed": per_rule.get(name, 0)}
        for name, _ in dq_rules(month)
    ]


def check_thresholds(results: list[dict], threshold: float = DQ_THRESHOLD) -> None:
    """Raise if any rule rejected more than `threshold` of the rows checked."""
    over = [r for r in results if r["rows_failed"] > threshold * r["rows_checked"]]
    if over:
        detail = ", ".join(f"{r['rule']}={r['rows_failed']}/{r['rows_checked']}" for r in over)
        raise DQThresholdError(f"Rules over {threshold:.0%}: {detail}")

def check_row_counts(rows_in: int, rejected: int, rows_out: int) -> None:
    """Every row read must be either in curated or rejected. Raise if not."""
    expected = rows_in - rejected
    if rows_out != expected:
        raise RowCountError(f"curated has {rows_out} rows, expected {expected} "
                            f"({rows_in} in - {rejected} rejected)")




def to_bq_rows(results: list[dict], loaded_at: datetime) -> list[dict]:
    """The rows for ops.dq_results: each result plus when it was written (JSON-ready)."""
    return [{**r, "loaded_at": loaded_at.isoformat()} for r in results]


def write_dq_results(results: list[dict], project: str, table: str = "ops.dq_results") -> None:
    """Append this run's results with a batch load job (free), not streaming inserts."""
    from google.cloud import bigquery  # only needed when --bq-project is given

    client = bigquery.Client(project=project)
    rows = to_bq_rows(results, datetime.now(timezone.utc))
    config = bigquery.LoadJobConfig(write_disposition="WRITE_APPEND")
    client.load_table_from_json(rows, f"{project}.{table}", job_config=config).result()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    p = argparse.ArgumentParser(
        description="Conform one month of TLC trips to the RideCast schema."
    )
    p.add_argument("--trip-type", required=True, choices=["yellow"])
    p.add_argument("--month", required=True, help="YYYY-MM")
    p.add_argument("--input", required=True, help="that month's Parquet file")
    p.add_argument("--output", required=True, help="curated folder for this trip type")
    p.add_argument("--zones", required=True, help="taxi_zone_lookup.csv")
    p.add_argument("--run-id", default=None, help="defaults to a random id")
    p.add_argument("--bq-project", default=None, help="write DQ results to <project>.ops")
    args = p.parse_args()

    spark = (
        SparkSession.builder.appName(f"clean_trips_{args.trip_type}_{args.month}")
        .config(map=WRITE_SETTINGS)
        .getOrCreate()
    )
    raw = spark.read.parquet(args.input)
    zones = spark.read.csv(args.zones, header=True, schema=ZONE_SCHEMA)
    run_id = args.run_id or uuid.uuid4().hex[:12]

    tagged = transform(raw, zones, args.month).cache()   # used by 3 actions below
    results = dq_counts(tagged, args.month, run_id)        # action 1
    for r in results:
        log.info("dq run_id=%s month=%s rule=%s failed=%d of %d",
                 run_id, args.month, r["rule"], r["rows_failed"], r["rows_checked"])
    if args.bq_project:
        write_dq_results(results, args.bq_project)   # before the check, so failed runs show too
    check_thresholds(results)          # raises -> exit code 1, nothing written to curated
    write_outputs(tagged, args.output, args.month)         # actions 2 and 3
    tagged.unpersist()

    rows_in = results[0]["rows_checked"]
    rejected = sum(r["rows_failed"] for r in results)
    rows_out = keep_month(spark.read.parquet(args.output), args.month).count()
    log.info("month=%s rows_in=%d rows_out=%d rejected=%d",
             args.month, rows_in, rows_out, rejected)
    check_row_counts(rows_in, rejected, rows_out)      # raises -> exit code 1
    spark.stop()


if __name__ == "__main__":
    main()
