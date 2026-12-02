{
  import org.apache.spark.sql.DataFrame
  import org.apache.spark.sql.functions._
  import org.apache.spark.sql.expressions.Window
  import org.apache.spark.sql.streaming.Trigger
  import org.apache.spark.storage.StorageLevel
  import java.net.URLEncoder

  // Run one writer at a time. Never delete these checkpoints while the
  // corresponding MongoDB collections contain live aggregates.
  // true: verify the frozen course-project historical dataset and restart.
  // false: process new Kafka offsets with the same state and checkpoints.
  val verifyHistorical = true
  require(spark.streams.active.isEmpty, "Stop other streaming queries first")
  spark.conf.set("spark.sql.session.timeZone", "UTC")
  val password = sys.env.getOrElse("MONGO_SPARK_PASSWORD", "")
  require(password.nonEmpty, "MONGO_SPARK_PASSWORD is missing")
  val encoded = URLEncoder.encode(password, "UTF-8").replace("+", "%20")
  val uri = s"mongodb://maawa_spark:$encoded@mongodb:27017/maawa?authSource=maawa"
  val database = "maawa"
  val broker = "kafka:29092"
  val partitioner = "com.mongodb.spark.sql.connector.read.partitioner.SinglePartitionPartitioner"

  case class SinkSpec(topic: String, collection: String, location: String,
                      parquet: String, rawCount: Long, windowCount: Long) {
    def keys: Seq[String] = Seq("window_start", "window_end", location)
    def checkpoint: String = s"/runtime/checkpoints/mongodb_${collection}_v1"
  }
  val demolitionSpec = SinkSpec("maawa.demolitions", "daily_demolitions", "governorate",
    "/runtime/demolition_windows", 1117L, 863L)
  val protectionSpec = SinkSpec("maawa.protection", "daily_protection", "camp_name",
    "/runtime/protection_windows", 2781L, 740L)
  val specs = Seq(demolitionSpec, protectionSpec)

  def rawStream(s: SinkSpec): DataFrame = spark.readStream.format("kafka")
    .option("kafka.bootstrap.servers", broker).option("subscribe", s.topic)
    .option("startingOffsets", "earliest").option("failOnDataLoss", "true").load()

  def parse(raw: DataFrame, schema: String): DataFrame = raw
    .select(from_json(col("value").cast("string"), schema, Map("mode" -> "FAILFAST")).alias("payload"))
    .select("payload.*")
    .withColumn("event_time", to_timestamp(col("event_date"), "yyyy-MM-dd"))

  def demolitionWindows(raw: DataFrame): DataFrame = {
    val schema = "incident_id STRING, source STRING, event_date STRING, governorate STRING, gps_coordinates STRING, structures_count LONG, displaced_count LONG, men_displaced LONG, women_displaced LONG, children_displaced LONG, description STRING"
    parse(raw, schema)
      .filter(col("incident_id").isNotNull && col("event_time").isNotNull &&
        col("governorate").isNotNull && col("structures_count").isNotNull && col("displaced_count").isNotNull)
      .withWatermark("event_time", "30 days")
      .groupBy(window(col("event_time"), "1 day"), col("governorate"))
      .agg(count("*").alias("incident_records"), sum("structures_count").alias("total_structures"),
        sum("displaced_count").alias("total_displaced"))
      .select(col("window.start").alias("window_start"), col("window.end").alias("window_end"),
        col("governorate"), col("incident_records"), col("total_structures"), col("total_displaced"))
  }

  def protectionWindows(raw: DataFrame): DataFrame = {
    val schema = "incident_id STRING, source STRING, source_id STRING, event_date STRING, region STRING, camp_name STRING, event_context STRING, destruction_reports LONG, damage_reports LONG, is_target_camp BOOLEAN"
    parse(raw, schema)
      .filter(col("incident_id").isNotNull && col("event_time").isNotNull)
      .filter(col("is_target_camp") === true && col("camp_name").isin("Jenin Camp", "Tulkarm Camp", "Nur Shams Camp"))
      .withWatermark("event_time", "30 days")
      .groupBy(window(col("event_time"), "1 day"), col("camp_name"))
      .agg(count("*").alias("protection_records"), sum("destruction_reports").alias("total_destruction_reports"),
        sum("damage_reports").alias("total_damage_reports"),
        (count("*") - count("destruction_reports")).alias("unknown_destruction_records"))
      .select(col("window.start").alias("window_start"), col("window.end").alias("window_end"),
        col("camp_name"), col("protection_records"), col("total_destruction_reports"),
        col("total_damage_reports"), col("unknown_destruction_records"))
  }

  def aggregate(s: SinkSpec): DataFrame = {
    val raw = rawStream(s)
    if (s.collection == demolitionSpec.collection) demolitionWindows(raw) else protectionWindows(raw)
  }

  def upsert(s: SinkSpec, batch: DataFrame): Unit = {
    batch.write.format("mongodb").mode("append")
      .option("connection.uri", uri).option("database", database).option("collection", s.collection)
      .option("operationtype", "replace").option("idfieldlist", s.keys.mkString(","))
      .option("upsertdocument", "true").option("ignorenullvalues", "false").save()
  }

  def runOnce(s: SinkSpec): (Long, Long, Long) = {
    var windowsWritten = 0L
    val query = aggregate(s).writeStream.queryName(s"mongo_${s.collection}")
      .outputMode("update").option("checkpointLocation", s.checkpoint)
      .trigger(Trigger.AvailableNow())
      .foreachBatch { (batch: DataFrame, batchId: Long) =>
        batch.persist(StorageLevel.MEMORY_AND_DISK)
        try {
          // Fully consume every stateful micro-batch, even when empty.
          val rows = batch.count()
          if (rows > 0L) {
            require(batch.filter(s.keys.map(k => col(k).isNull).reduce(_ || _)).take(1).isEmpty,
              s"Null business key in ${s.collection}")
            upsert(s, batch)
            windowsWritten += rows
          }
          println(s"${s.collection}: batch=$batchId upserted_windows=$rows")
        } finally batch.unpersist()
        ()
      }.start()
    query.awaitTermination()
    val progress = query.recentProgress
    val inputRows = progress.map(_.numInputRows).sum
    val dropped = progress.flatMap(_.stateOperators).map(_.numRowsDroppedByWatermark).sum
    progress.foreach { p =>
      println(s"${s.collection}: batch=${p.batchId} input=${p.numInputRows} watermark=${p.eventTime}")
    }
    println(s"${s.collection}: input=$inputRows submitted_windows=$windowsWritten watermark_dropped=$dropped")
    (inputRows, windowsWritten, dropped)
  }

  def latest(s: SinkSpec): DataFrame = {
    val raw = spark.read.parquet(s.parquet)
    val w = Window.partitionBy(s.keys.map(col): _*).orderBy(col("batch_id").desc)
    raw.withColumn("_rn", row_number().over(w)).filter(col("_rn") === 1).drop("_rn", "batch_id")
  }

  def validate(s: SinkSpec, expected: DataFrame): Unit = {
    val actual = spark.read.format("mongodb").schema(expected.schema)
      .option("connection.uri", uri).option("database", database).option("collection", s.collection)
      .option("partitioner", partitioner).load().select(expected.columns.map(col): _*)
      .persist(StorageLevel.MEMORY_AND_DISK)
    try {
      require(actual.count() == s.windowCount, s"Wrong MongoDB row count: ${s.collection}")
      require(actual.select(s.keys.map(col): _*).distinct().count() == s.windowCount,
        s"Duplicate MongoDB keys: ${s.collection}")
      require(expected.exceptAll(actual).take(1).isEmpty && actual.exceptAll(expected).take(1).isEmpty,
        s"MongoDB differs from historical reference: ${s.collection}")
      println(s"${s.collection}: ${s.windowCount} documents; full content equality PASSED")
    } finally actual.unpersist()
  }

  if (verifyHistorical) {
    val references = scala.collection.mutable.ArrayBuffer.empty[(SinkSpec, DataFrame)]
    try {
      // Abort before any write if Kafka or MongoDB is no longer the frozen baseline.
      specs.foreach { s =>
        val rawCount = spark.read.format("kafka").option("kafka.bootstrap.servers", broker)
          .option("subscribe", s.topic).option("startingOffsets", "earliest")
          .option("endingOffsets", "latest").option("failOnDataLoss", "true").load().count()
        require(rawCount == s.rawCount, s"Kafka source changed: ${s.topic}, found $rawCount; do not replay snapshot")
        val ref = latest(s).persist(StorageLevel.MEMORY_AND_DISK)
        references += ((s, ref))
        require(ref.count() == s.windowCount, s"Wrong reference count: ${s.collection}")
        validate(s, ref)
        println(s"Historical baseline OK: ${s.topic}, Kafka records=$rawCount")
      }
      references.foreach { case (s, ref) =>
        val result = runOnce(s)
        require(result._3 == 0L, s"Unexpected dropped historical records: ${s.collection}")
        validate(s, ref)
        println(s"Direct Kafka-to-MongoDB verification PASSED: ${s.collection}")
        val restart = runOnce(s)
        require(restart._1 == 0L && restart._2 == 0L, s"Unexpected new input on restart: ${s.collection}")
        validate(s, ref)
        println(s"Checkpoint restart without new data PASSED: ${s.collection}")
      }
      println("Verified daily MongoDB documents: 1603")
      println("Historical Structured Streaming MongoDB Sink PASSED!")
    } finally references.foreach { case (_, ref) => ref.unpersist() }
  } else {
    // Incremental scheduled runs: retain the checkpoints and MongoDB state.
    // Monthly analytics and algorithm snapshots are refreshed separately.
    specs.foreach(s => runOnce(s))
    println("Incremental Structured Streaming MongoDB Sink completed")
  }
}
