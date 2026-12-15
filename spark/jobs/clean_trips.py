"""RC-18: conform one month of NYC yellow taxi trips (2010-2024) to one schema."""
import argparse
import logging
 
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
 
 
def keep_month(df: DataFrame, month: str) -> DataFrame:
    """Keep trips that start inside --month, so a re-run never touches other months."""
    start = F.to_date(F.lit(f"{month}-01"))
    return df.where(
        (F.col("pickup_date") >= start) & (F.col("pickup_date") < F.add_months(start, 1))
    )
 
 
def transform(raw: DataFrame, zones: DataFrame, month: str) -> DataFrame:
    """All the logic, no I/O: raw month in, curated rows out."""
    df = to_target_types(decode_2010_codes(rename_columns(raw)))
    df = add_zones(df, zones)
    df = df.withColumn("pickup_date", F.to_date("pickup_ts"))
    df = keep_month(df, month)
    return df.select(*TARGET_SCHEMA.fieldNames(), *ZONE_COLUMNS, "pickup_date")
 
 
def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    p = argparse.ArgumentParser(description="Conform one month of TLC trips to the RideCast schema.")
    p.add_argument("--trip-type", required=True, choices=["yellow"])
    p.add_argument("--month", required=True, help="YYYY-MM")
    p.add_argument("--input", required=True, help="that month's Parquet file")
    p.add_argument("--output", required=True, help="curated folder for this trip type")
    p.add_argument("--zones", required=True, help="taxi_zone_lookup.csv")
    args = p.parse_args()
 
    spark = (
        SparkSession.builder.appName(f"clean_trips_{args.trip_type}_{args.month}")
        .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
        .getOrCreate()
    )
    raw = spark.read.parquet(args.input)
    zones = spark.read.csv(args.zones, header=True, schema=ZONE_SCHEMA)
    out = transform(raw, zones, args.month)
    out.write.mode("overwrite").partitionBy("pickup_date").parquet(args.output)
 
    rows_in = raw.count()
    rows_out = keep_month(spark.read.parquet(args.output), args.month).count()
    log.info("month=%s rows_in=%d rows_out=%d dropped=%d",
             args.month, rows_in, rows_out, rows_in - rows_out)
    spark.stop()
 
 
if __name__ == "__main__":
    main()
 