import sys
from pathlib import Path
 
import pytest
from pyspark.sql import SparkSession
 
# Make spark/jobs importable, so tests can `import clean_trips`.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "jobs"))
 
 
@pytest.fixture(scope="session")
def spark():
    session = (
        SparkSession.builder
        .master("local[2]")
        .appName("rc18-tests")
        .config("spark.sql.shuffle.partitions", "2")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.sources.partitionOverwriteMode", "dynamic")
        .getOrCreate()
    )
    yield session
    session.stop()
 