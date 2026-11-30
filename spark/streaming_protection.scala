
{
  import org.apache.spark.sql.DataFrame
  import org.apache.spark.sql.functions._
  import org.apache.spark.sql.streaming.Trigger
  import org.apache.spark.sql.expressions.Window

  spark.conf.set("spark.sql.session.timeZone", "UTC")

  val schema = """
    incident_id STRING,
    source STRING,
    source_id STRING,
    event_date STRING,
    region STRING,
    camp_name STRING,
    event_context STRING,
    destruction_reports LONG,
    damage_reports LONG,
    is_target_camp BOOLEAN
  """

  val kafkaStream = spark.readStream
    .format("kafka")
    .option("kafka.bootstrap.servers", "kafka:29092")
    .option("subscribe", "maawa.protection")
    .option("startingOffsets", "earliest")
    .option("failOnDataLoss", "true")
    .load()

  val protection = kafkaStream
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
      col("event_time").isNotNull
    )

  val targetCamps = protection.filter(
    col("is_target_camp") === true &&
    col("camp_name").isin(
      "Jenin Camp",
      "Tulkarm Camp",
      "Nur Shams Camp"
    )
  )

  println("Is streaming: " + targetCamps.isStreaming)

  val aggregated = targetCamps
    .withWatermark("event_time", "30 days")
    .groupBy(
      window(col("event_time"), "1 day"),
      col("camp_name")
    )
    .agg(
      count("*").alias("protection_records"),

      sum("destruction_reports")
        .alias("total_destruction_reports"),

      sum("damage_reports")
        .alias("total_damage_reports"),

      (
        count("*") - count("destruction_reports")
      ).alias("unknown_destruction_records")
    )
    .select(
      col("window.start").alias("window_start"),
      col("window.end").alias("window_end"),
      col("camp_name"),
      col("protection_records"),
      col("total_destruction_reports"),
      col("total_damage_reports"),
      col("unknown_destruction_records")
    )

  val outputPath = "/runtime/protection_windows"

  val checkpointPath =
    "/runtime/checkpoints/protection_windows"

  val query = aggregated.writeStream
    .queryName("maawa_protection_windows")
    .outputMode("update")
    .option("checkpointLocation", checkpointPath)
    .trigger(Trigger.AvailableNow())
    .foreachBatch {

      (batchDF: DataFrame, batchId: Long) =>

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

  println("\nProtection Streaming Progress:")

  query.recentProgress.foreach { progress =>

    println(s"Batch ID: ${progress.batchId}")

    println(s"Input rows: ${progress.numInputRows}")

    println(
      s"Processed rows/sec: ${progress.processedRowsPerSecond}"
    )

    println(s"Event time: ${progress.eventTime}")

    progress.stateOperators.foreach { state =>

      println(s"State rows: ${state.numRowsTotal}")

      println(
        s"State memory bytes: ${state.memoryUsedBytes}"
      )

      println(
        s"Dropped by watermark: ${state.numRowsDroppedByWatermark}"
      )
    }
  }

  val updates = spark.read.parquet(outputPath)

  val latestWindow = Window
    .partitionBy(
      "window_start",
      "window_end",
      "camp_name"
    )
    .orderBy(col("batch_id").desc)

  val latest = updates
    .withColumn(
      "row_number",
      row_number().over(latestWindow)
    )
    .filter(col("row_number") === 1)
    .drop("row_number", "batch_id")

  val summary = latest
    .groupBy("camp_name")
    .agg(
      sum("protection_records")
        .alias("protection_records"),

      sum("total_destruction_reports")
        .alias("destruction_reports"),

      sum("total_damage_reports")
        .alias("damage_reports"),

      sum("unknown_destruction_records")
        .alias("unknown_destruction_records")
    )
    .orderBy(col("protection_records").desc)

  println("\nFinal Camp Statistics:")

  summary.show(false)

  val actual = summary.collect().map { row =>

    row.getAs[String]("camp_name") -> (
      row.getAs[Long]("protection_records"),
      row.getAs[Long]("destruction_reports"),
      row.getAs[Long]("damage_reports")
    )

  }.toMap

  val expected = Map(
    "Jenin Camp" -> (400L, 2L, 155L),
    "Nur Shams Camp" -> (340L, 2L, 136L),
    "Tulkarm Camp" -> (324L, 0L, 112L)
  )

  require(
    actual == expected,
    s"Unexpected camp statistics: $actual"
  )

  println("\nProtection Streaming Test PASSED!")
}
