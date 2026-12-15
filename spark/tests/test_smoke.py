def test_spark_writes_and_reads_parquet(spark, tmp_path):
    df = spark.createDataFrame([(1, "a"), (2, "b")], ["id", "letter"])
    out = str(tmp_path / "smoke")
    df.write.parquet(out)
    assert spark.read.parquet(out).count() == 2