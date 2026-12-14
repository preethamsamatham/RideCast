-- RC-9: count rows breaking each candidate DQ rule in one month (one scan).
-- Rule G joins to the TLC zone lookup instead of hard-coding 1-263.
WITH trips AS (
    SELECT *
    FROM read_parquet('https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2024-01.parquet')
),
zones AS (
    SELECT LocationID, Borough
    FROM read_csv('https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv', header = true)
)
UNPIVOT (
    SELECT
        count(*)                                                        AS total_rows,
        count_if(t.fare_amount < 0)                                     AS a_negative_fare,
        count_if(t.tpep_dropoff_datetime <= t.tpep_pickup_datetime
                 OR t.tpep_dropoff_datetime - t.tpep_pickup_datetime > INTERVAL 24 HOUR)
                                                                        AS b_bad_duration,
        count_if(t.tpep_pickup_datetime <  TIMESTAMP '2024-01-01'
                 OR t.tpep_pickup_datetime >= TIMESTAMP '2024-02-01')   AS c_outside_month,
        count_if(t.passenger_count = 0 OR t.passenger_count IS NULL)   AS d_no_passengers,
        count_if(t.trip_distance = 0 OR t.trip_distance > 100)          AS e_bad_distance,
        count_if(abs(t.total_amount - (t.fare_amount + t.extra + t.mta_tax + t.tip_amount
                     + t.tolls_amount + t.improvement_surcharge
                     + coalesce(t.congestion_surcharge, 0) + coalesce(t.Airport_fee, 0))) > 0.01)
                                                                        AS f_total_mismatch,
        count_if(z.LocationID IS NULL OR z.Borough IN ('Unknown', 'N/A'))
                                                                        AS g_unknown_zone,
        count_if(t.fare_amount IS NULL OR t.extra IS NULL OR t.mta_tax IS NULL
                 OR t.tip_amount IS NULL OR t.tolls_amount IS NULL
                 OR t.improvement_surcharge IS NULL OR t.total_amount IS NULL)
                                                                        AS f_not_checkable
    FROM trips AS t
    LEFT JOIN zones AS z ON t.PULocationID = z.LocationID
)
ON COLUMNS(*) INTO NAME rule VALUE rows_breaking;