
val demoQuery = {

  import org.apache.spark.sql.functions._
  import org.apache.spark.sql.streaming.Trigger

  spark.conf.set("spark.sql.session.timeZone", "UTC")

  val runId = spark.conf.get("maawa.demo.runId")

  require(
    runId.matches("[a-zA-Z0-9-]{1,40}"),
    "Invalid demo run ID"
  )

  val topic = s"maawa.demo.demolitions.$runId"

  val checkpoint =
    s"/runtime/checkpoints/live_demo_$runId"

  println(s"Demo Run ID: $runId")
  println(s"Kafka Topic: $topic")
  println(s"Checkpoint: $checkpoint")

  val schema = """
    incident_id STRING,
    event_date STRING,
    governorate STRING,
    structures_count LONG,
    displaced_count LONG
  """

  val stream = spark.readStream
    .format("kafka")
    .option("kafka.bootstrap.servers", "kafka:29092")
    .option("subscribe", topic)
    .option("startingOffsets", "earliest")
    .option("maxOffsetsPerTrigger", "15")
    .option("failOnDataLoss", "true")
    .load()

  val events = stream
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
      col("governorate").isNotNull
    )

  val results = events
    .withWatermark("event_time", "30 days")
    .groupBy(
      window(col("event_time"), "1 day"),
      col("governorate")
    )
    .agg(
      count("*").alias("incident_records"),
      sum("structures_count").alias("structures"),
      sum("displaced_count").alias("displaced")
    )
    .select(
      col("window.start").alias("window_start"),
      col("governorate"),
      col("incident_records"),
      col("structures"),
      col("displaced")
    )

  results.writeStream
    .queryName(s"maawa_live_demo_$runId")
    .outputMode("update")
    .format("console")
    .option("truncate", "false")
    .option("numRows", "20")
    .option("checkpointLocation", checkpoint)
    .trigger(Trigger.ProcessingTime("5 seconds"))
    .start()
}
