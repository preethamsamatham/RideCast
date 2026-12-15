"""RC-18 tests: a few hand-made rows per schema era (RC-9 drift table)."""
from datetime import datetime as dt

import clean_trips as ct
import pytest
from pyspark.sql import types as T

# ---------- fixtures: tiny DataFrames shaped like each era ----------
 
@pytest.fixture(scope="module")
def zones(spark):
    rows = [(132, "Queens", "JFK Airport", "Airports"),
            (230, "Manhattan", "Times Sq/Theatre District", "Yellow Zone")]
    return spark.createDataFrame(rows, ct.ZONE_SCHEMA)
 
 
ERA_2010 = (
    "vendor_id string, pickup_datetime string, dropoff_datetime string, "
    "passenger_count long, trip_distance double, pickup_longitude double, "
    "pickup_latitude double, rate_code string, store_and_fwd_flag string, "
    "dropoff_longitude double, dropoff_latitude double, payment_type string, "
    "fare_amount double, surcharge double, mta_tax double, tip_amount double, "
    "tolls_amount double, total_amount double"
)
 
 
def row_2010(vendor="CMT", pickup="2010-01-26 07:41:00", payment="Cre", lon=-73.98):
    return (vendor, pickup, "2010-01-26 07:50:00", 1, 2.0, lon, 40.75, "1", None,
            -73.95, 40.77, payment, 12.5, 0.5, 0.5, 2.0, 0.0, 15.5)
 
 
ERA_2015 = (
    "VendorID long, tpep_pickup_datetime timestamp_ntz, tpep_dropoff_datetime timestamp_ntz, "
    "passenger_count long, trip_distance double, RatecodeID long, store_and_fwd_flag string, "
    "PULocationID long, DOLocationID long, payment_type long, fare_amount double, extra double, "
    "mta_tax double, tip_amount double, tolls_amount double, improvement_surcharge double, "
    "total_amount double, congestion_surcharge void, airport_fee void"
)
 
ERA_2019 = ERA_2015.replace("passenger_count long", "passenger_count double").replace(
    "congestion_surcharge void", "congestion_surcharge double")
 
ERA_2024 = (
    ERA_2015.replace("VendorID long", "VendorID int")
    .replace("PULocationID long", "PULocationID int")
    .replace("DOLocationID long", "DOLocationID int")
    .replace("congestion_surcharge void, airport_fee void",
             "congestion_surcharge double, Airport_fee double")
)
 
 
def row_modern(pickup=dt(2024, 1, 15, 8, 0), pu=132, passengers=1, fees=(2.5, 1.75)):
    return (2, pickup, dt(2024, 1, 15, 8, 20), passengers, 3.2, 1, "N", pu, 230, 1,
            30.5, 1.0, 0.5, 6.0, 0.0, 1.0, 41.3, *fees)
 
 
def run(spark, zones, rows, schema, month):
    return ct.transform(spark.createDataFrame(rows, schema), zones, month)
 
 
# ---------- every era leaves the job in the same shape ----------
 
@pytest.mark.parametrize("schema, rows, month", [
    (ERA_2010, [row_2010()], "2010-01"),
    (ERA_2015, [row_modern(pickup=dt(2015, 6, 3, 9, 0), fees=(None, None))], "2015-06"),
    (ERA_2019, [row_modern(pickup=dt(2019, 1, 3, 9, 0), passengers=1.0, fees=(2.5, None))], "2019-01"),
    (ERA_2024, [row_modern()], "2024-01"),
])
def test_every_era_matches_contract(spark, zones, schema, rows, month):
    out = run(spark, zones, rows, schema, month)
    contract = out.select(*ct.TARGET_SCHEMA.fieldNames()).schema
    assert [(f.name, f.dataType) for f in contract] == \
           [(f.name, f.dataType) for f in ct.TARGET_SCHEMA]
    assert out.count() == 1
 
 
# ---------- Block 3: rename + cast ----------
 
def test_unmapped_column_fails_loudly(spark):
    df = spark.createDataFrame([(1.0,)], "cbd_congestion_fee double")
    with pytest.raises(ct.UnmappedColumnError, match="cbd_congestion_fee"):
        ct.rename_columns(df)
 
 
def test_two_sources_for_one_target_fail(spark):
    df = spark.createDataFrame([(1.0, 2.0)], "extra double, surcharge double")
    with pytest.raises(ct.UnmappedColumnError, match="extra"):
        ct.rename_columns(df)
 
 
def test_nan_passenger_count_becomes_null(spark):
    df = spark.createDataFrame([(float("nan"),), (1.0,)], "passenger_count double")
    got = [r.passenger_count for r in ct.to_target_types(df).collect()]
    assert got == [None, 1]
 
 
# ---------- Block 4: 2010 codes ----------
 
def test_2010_codes_decoded(spark, zones):
    rows = [row_2010("CMT", payment="Cre"), row_2010("DDS", payment="No ")]
    out = run(spark, zones, rows, ERA_2010, "2010-01").orderBy("vendor_id").collect()
    assert [(r.vendor_id, r.payment_type) for r in out] == [(None, 3), (1, 1)]
 
 
def test_unparseable_2010_pickup_is_dropped(spark, zones):
    out = run(spark, zones, [row_2010(pickup="26/01/2010")], ERA_2010, "2010-01")
    assert out.count() == 0
 
 
# ---------- Block 5: zones ----------
 
def test_zone_source_per_era(spark, zones):
    era_2010 = run(spark, zones, [row_2010(), row_2010(lon=None)], ERA_2010, "2010-01")
    assert sorted(r.zone_source for r in era_2010.collect()) == ["gps_only", "none"]
 
    era_2024 = run(spark, zones, [row_modern(pu=132), row_modern(pu=999)], ERA_2024, "2024-01")
    got = {r.pu_location_id: (r.pu_zone, r.zone_source) for r in era_2024.collect()}
    assert got == {132: ("JFK Airport", "zone_id"), 999: (None, "zone_id")}
 
 
# ---------- Block 6: month guard + idempotent write ----------
 
def test_keep_month_bounds(spark, zones):
    rows = [row_modern(pickup=dt(2024, 1, 31, 23, 59, 59)),   # kept
            row_modern(pickup=dt(2024, 2, 1, 0, 0)),          # next month
            row_modern(pickup=dt(2023, 12, 31, 23, 50)),      # previous month
            row_modern(pickup=None)]                          # no pickup
    out = run(spark, zones, rows, ERA_2024, "2024-01")
    assert [r.pickup_ts for r in out.collect()] == [dt(2024, 1, 31, 23, 59, 59)]
 
 
def test_rerun_rewrites_only_its_own_month(spark, zones, tmp_path):
    path = str(tmp_path / "curated")
    jan = run(spark, zones, [row_modern(pickup=dt(2024, 1, 15, 8))], ERA_2024, "2024-01")
    feb = run(spark, zones, [row_modern(pickup=dt(2024, 2, 15, 8))], ERA_2024, "2024-02")
    for df in (jan, feb, jan):                     # January runs twice
        df.write.mode("overwrite").partitionBy("pickup_date").parquet(path)
    days = sorted(str(r.pickup_date) for r in spark.read.parquet(path).collect())
    assert days == ["2024-01-15", "2024-02-15"]
 