import org.apache.spark.sql.{DataFrame, SparkSession}
import org.apache.spark.sql.functions._
import org.apache.spark.sql.expressions.Window
import org.apache.spark.sql.streaming.{StreamingQuery, Trigger}
import org.apache.spark.sql.types._
import java.nio.file.{Files, Paths}

object MaawaPart5Streaming {
  def run(spark: SparkSession): Unit = {
    val batch = spark.conf.get("spark.maawa.part5.path")
    val runId = spark.conf.get("spark.maawa.part5.streamRunId")
    require(batch.matches("/runtime/part5/batch-[0-9a-f]{12}"), "Invalid batch path")
    require(runId.matches("[a-z0-9-]{1,40}"), "Invalid stream run ID")
    val root = s"/runtime/part5/stream-$runId"
    val checkpoint = s"$root/checkpoint"
    val updates = s"$root/updates"
    require(!Files.exists(Paths.get(root)), "Use a fresh streaming run ID")
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    spark.conf.set("spark.sql.streaming.numRecentProgressUpdates", "100")
    val reference = spark.read.parquet(s"$batch/output/ii_additional")
    require(reference.count() == 3028L && reference.select("source_id").distinct().count() == 3028L,
      "Invalid batch reference")
    val topic = s"maawa.v2.thematic.$runId"
    val schema = new StructType().add("event_id", StringType).add("source", StringType)
      .add("source_id", StringType).add("event_date", StringType).add("region", StringType)
      .add("themes", ArrayType(StringType)).add("in_baseline", BooleanType)
      .add("source_row_count", LongType).add("camp_name", StringType).add("has_conflict", BooleanType)
    val incoming = spark.readStream.format("kafka")
      .option("kafka.bootstrap.servers", "kafka:29092").option("subscribe", topic)
      .option("startingOffsets", "earliest").option("maxOffsetsPerTrigger", "250")
      .option("failOnDataLoss", "true").load()
      .select(col("key").cast("string").as("message_key"),
        from_json(col("value").cast("string"), schema, Map("mode" -> "FAILFAST")).as("payload"))
      .select(col("message_key"), col("payload.*"))
      .withColumn("event_time", to_timestamp(col("event_date"), "yyyy-MM-dd"))
    // Fail on malformed payloads rather than silently discarding them.
    val valid = col("source_id").isNotNull && length(trim(col("source_id"))) > 0 &&
      col("message_key") === col("source_id") &&
      col("event_id") === concat(lit("II-"), sha2(col("source_id"), 256)) &&
      col("source") === "insecurity_insight" && col("event_time").isNotNull &&
      col("region").isin("West Bank", "East Jerusalem") &&
      col("in_baseline") === false && col("has_conflict") === false &&
      size(col("themes")) > 0 && size(array_distinct(col("themes"))) === size(col("themes")) &&
      size(array_except(col("themes"), array(lit("food"), lit("water"), lit("health")))) === 0 &&
      col("source_row_count") >= size(col("themes"))
    val checked = incoming.filter(when(coalesce(valid, lit(false)), lit(true))
      .otherwise(expr("raise_error('Invalid Part 5 Kafka payload')").cast("boolean")))
    val daily = checked.withWatermark("event_time", "30 days")
      .groupBy(window(col("event_time"), "1 day"), col("region"))
      .agg(count(lit(1)).as("publisher_records"))
      .select(to_date(col("window.start")).as("event_day"), col("region"), col("publisher_records"))
    def start(): StreamingQuery = daily.writeStream.outputMode("update")
      .option("checkpointLocation", checkpoint).trigger(Trigger.AvailableNow())
      .foreachBatch { (df: DataFrame, batchId: Long) =>
        // One path per batch; retries replace only that batch, never other runs.
        df.withColumn("batch_id", lit(batchId)).write.mode("overwrite")
          .parquet(s"$updates/batch-$batchId")
      }.start()
    def runOnce(): (Long, Long, Int) = {
      val q = start()
      q.awaitTermination()
      val progress = q.recentProgress
      (progress.map(_.numInputRows).sum,
        progress.flatMap(_.stateOperators).map(_.numRowsDroppedByWatermark).sum,
        progress.count(_.numInputRows > 0))
    }
    def latestDaily(): DataFrame = {
      val w = Window.partitionBy("event_day", "region").orderBy(desc("batch_id"))
      spark.read.option("recursiveFileLookup", "true").parquet(updates)
        .withColumn("rn", row_number().over(w)).filter(col("rn") === 1)
        .select("event_day", "region", "publisher_records")
    }
    def equalRows(actual: DataFrame, expected: DataFrame, label: String): Unit = {
      require(actual.exceptAll(expected).count() == 0 && expected.exceptAll(actual).count() == 0,
        s"$label differs from batch reference")
      println(s"[PASS] $label: ${actual.count()} rows")
    }
    val first = runOnce()
    println(s"FIRST RUN: input=${first._1}, watermark_drops=${first._2}, nonempty_batches=${first._3}")
    require(first._1 == 3028L && first._2 == 0L, "Unexpected replay input or watermark drops")
    val expectedDaily = reference.groupBy("event_day", "region").agg(count(lit(1)).as("publisher_records"))
    val latest = latestDaily()
    equalRows(latest, expectedDaily, "Daily Batch vs Streaming")
    val monthly = latest.withColumn("month", date_format(col("event_day"), "yyyy-MM"))
      .groupBy("month", "region").agg(sum("publisher_records").as("distinct_publisher_ids"))
      .select("month", "region", "distinct_publisher_ids")
    val expectedMonthly = spark.read.parquet(s"$batch/output/ii_monthly_region")
      .select("month", "region", "distinct_publisher_ids")
    require(expectedMonthly.count() == 132L, "Unexpected monthly reference count")
    equalRows(monthly, expectedMonthly, "Monthly Batch vs Streaming")
    require(latest.agg(sum("publisher_records")).first().getLong(0) == 3028L, "Total mismatch")
    val restarted = runOnce()
    println(s"RESTART: input=${restarted._1}, watermark_drops=${restarted._2}")
    require(restarted._1 == 0L && restarted._2 == 0L, "Checkpoint restart unexpectedly processed data")
    equalRows(latestDaily(), expectedDaily, "After checkpoint restart")
    println("PART5_STREAMING_PASSED: 3028 input; 0 watermark drops; daily/monthly equality; restart 0")
    println(s"OUTPUT: $root")
  }
}
try { MaawaPart5Streaming.run(spark) } catch { case e: Throwable => e.printStackTrace(); System.exit(1) }
