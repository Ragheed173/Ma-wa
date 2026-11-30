
{
  import org.apache.spark.sql.DataFrame
  import org.apache.spark.sql.functions._
  import org.apache.spark.sql.streaming.Trigger
  import org.apache.spark.sql.expressions.Window

  spark.conf.set("spark.sql.session.timeZone", "UTC")

  val schema = """
    incident_id STRING,
    source STRING,
    event_date STRING,
    governorate STRING,
    gps_coordinates STRING,
    structures_count LONG,
    displaced_count LONG,
    men_displaced LONG,
    women_displaced LONG,
    children_displaced LONG,
    description STRING
  """

  val kafkaStream = spark.readStream
    .format("kafka")
    .option("kafka.bootstrap.servers", "kafka:29092")
    .option("subscribe", "maawa.demolitions")
    .option("startingOffsets", "earliest")
    .option("failOnDataLoss", "true")
    .load()

  val demolitions = kafkaStream
    .selectExpr("CAST(value AS STRING) AS json_data")
    .select(
      from_json(
        col("json_data"),
        schema,
        Map("mode" -> "FAILFAST")
      ).alias("payload")
    )
    .select("payload.*")
    .withColumn(
      "event_time",
      to_timestamp(col("event_date"), "yyyy-MM-dd")
    )
    .filter(
      col("incident_id").isNotNull &&
      col("event_time").isNotNull &&
      col("governorate").isNotNull &&
      col("structures_count").isNotNull &&
      col("displaced_count").isNotNull
    )

  println("Is streaming: " + demolitions.isStreaming)

  val aggregated = demolitions
    .withWatermark("event_time", "30 days")
    .groupBy(
      window(col("event_time"), "1 day"),
      col("governorate")
    )
    .agg(
      count("*").alias("incident_records"),
      sum("structures_count").alias("total_structures"),
      sum("displaced_count").alias("total_displaced")
    )
    .select(
      col("window.start").alias("window_start"),
      col("window.end").alias("window_end"),
      col("governorate"),
      col("incident_records"),
      col("total_structures"),
      col("total_displaced")
    )

  val outputPath = "/runtime/demolition_windows"

  val checkpointPath =
    "/runtime/checkpoints/demolition_windows"

  val query = aggregated.writeStream
    .queryName("maawa_demolition_windows")
    .outputMode("update")
    .option("checkpointLocation", checkpointPath)
    .trigger(Trigger.AvailableNow())
    .foreachBatch { (batchDF: DataFrame, batchId: Long) =>

      batchDF.persist()

      try {
        val rows = batchDF.count()

        println(s"\nMicro-batch: $batchId")
        println(s"Updated windows: $rows")

        if (rows > 0) {

          batchDF.show(10, false)

          batchDF.write
            .mode("overwrite")
            .parquet(s"$outputPath/batch_id=$batchId")
        }
      } finally {
        batchDF.unpersist()
      }

      ()
    }
    .start()

  query.awaitTermination()

  println("\nStreaming Progress:")

  query.recentProgress.foreach { progress =>

    println(s"Batch ID: ${progress.batchId}")
    println(s"Input rows: ${progress.numInputRows}")
    println(s"Processed rows/sec: ${progress.processedRowsPerSecond}")
    println(s"Event time: ${progress.eventTime}")

    progress.stateOperators.foreach { state =>
      println(s"State rows: ${state.numRowsTotal}")
      println(s"State memory bytes: ${state.memoryUsedBytes}")
      println(s"Dropped by watermark: ${state.numRowsDroppedByWatermark}")
    }
  }

  val updates = spark.read.parquet(outputPath)

  val latestWindow = Window
    .partitionBy(
      "window_start",
      "window_end",
      "governorate"
    )
    .orderBy(col("batch_id").desc)

  val latest = updates
    .withColumn(
      "row_number",
      row_number().over(latestWindow)
    )
    .filter(col("row_number") === 1)
    .drop("row_number", "batch_id")

  println("\nFinal Streaming Totals:")

  val totals = latest.agg(
    sum("incident_records").alias("incidents"),
    sum("total_structures").alias("structures"),
    sum("total_displaced").alias("displaced")
  )

  totals.show(false)

  val result = totals.first()

  require(result.getAs[Long]("incidents") == 1117)
  require(result.getAs[Long]("structures") == 3588)
  require(result.getAs[Long]("displaced") == 6384)

  println("\nStructured Streaming Test PASSED!")
}
