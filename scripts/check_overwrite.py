"""RC-21: does a second dynamic overwrite REPLACE a partition or ADD to it on this runtime?"""
import argparse

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

ROWS = 1000
PROTOCOL = "spark.sql.sources.commitProtocolClass"
PARQUET_COMMITTER = "spark.sql.parquet.output.committer.class"
SETTINGS = [
    "spark.sql.sources.partitionOverwriteMode",
    PROTOCOL,
    PARQUET_COMMITTER,
]


def write_twice(spark, path, options):
    """Write the same 1000 rows two times, then count what is in the folder."""
    df = spark.range(ROWS).withColumn("day", F.col("id") % 3)
    for _ in range(2):
        df.write.mode("overwrite").options(**options).partitionBy("day").parquet(path)
    rows = spark.read.parquet(path).count()
    return f"{rows} rows -> " + ("REPLACED (good)" if rows == ROWS else "ADDED (bad)")


p = argparse.ArgumentParser()
p.add_argument("--output", required=True, help="an empty scratch folder")
out = p.parse_args().output

spark = (
    SparkSession.builder.appName("check_overwrite")
    .config("spark.sql.sources.partitionOverwriteMode", "dynamic")   # same as clean_trips.py
    .getOrCreate()
)
for name in SETTINGS:
    print("CHECK setting", name, "=", spark.conf.get(name))

# Test 1: exactly what clean_trips.py does today
print("CHECK 1 as clean_trips.py does it:", write_twice(spark, f"{out}/t1", {}))

# Test 2: ask for dynamic on the write itself, not on the session
print("CHECK 2 dynamic set on the write: ",
      write_twice(spark, f"{out}/t2", {"partitionOverwriteMode": "dynamic"}))

# Test 3: Spark's own default committer instead of the runtime's
spark.conf.set(PROTOCOL,
               "org.apache.spark.sql.execution.datasources.SQLHadoopMapReduceCommitProtocol")
spark.conf.set(PARQUET_COMMITTER, "org.apache.parquet.hadoop.ParquetOutputCommitter")
print("CHECK 3 Spark's default committer:", write_twice(spark, f"{out}/t3", {}))
spark.stop()