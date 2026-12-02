{
  import org.apache.spark.sql.DataFrame
  import org.apache.spark.sql.functions._
  import org.apache.spark.sql.streaming.{StreamingQuery, Trigger}
  import org.apache.spark.sql.types._
  import org.apache.spark.storage.StorageLevel
  import org.apache.kafka.clients.admin.{AdminClient, NewTopic}
  import org.apache.kafka.clients.producer.{KafkaProducer, ProducerRecord}
  import com.mongodb.client.MongoClients
  import com.mongodb.client.model.{Indexes, IndexOptions}
  import java.net.URLEncoder
  import java.util.{Properties, UUID, Collections}
  import java.util.concurrent.TimeUnit
  import scala.collection.JavaConverters._

  require(spark.streams.active.isEmpty, "Stop other streaming queries before testing")
  spark.conf.set("spark.sql.session.timeZone", "UTC")
  spark.conf.set("spark.sql.streaming.noDataMicroBatches.enabled", "true")
  val password = sys.env.getOrElse("MONGO_SPARK_PASSWORD", "")
  require(password.nonEmpty, "MONGO_SPARK_PASSWORD is missing")
  val encoded = URLEncoder.encode(password, "UTF-8").replace("+", "%20")
  val uri = s"mongodb://maawa_spark:$encoded@mongodb:27017/maawa?authSource=maawa"
  val suffix = UUID.randomUUID().toString.replace("-", "")
  val topic = s"maawa.test.mongo_live.$suffix"
  val collection = s"_test_mongo_live_$suffix"
  val checkpoint = s"/runtime/checkpoints/test_mongo_live_$suffix"
  val broker = "kafka:29092"
  val keys = Seq("window_start", "window_end", "governorate")
  val marker = "SYNTHETIC_TEST_ONLY"
  val props = new Properties()
  props.put("bootstrap.servers", broker)
  val admin = AdminClient.create(props)
  val client = MongoClients.create(uri)
  val database = client.getDatabase("maawa")
  val prodProps = new Properties()
  prodProps.put("bootstrap.servers", broker)
  prodProps.put("key.serializer", "org.apache.kafka.common.serialization.StringSerializer")
  prodProps.put("value.serializer", "org.apache.kafka.common.serialization.StringSerializer")
  prodProps.put("acks", "all")
  prodProps.put("enable.idempotence", "true")
  val producer = new KafkaProducer[String, String](prodProps)
  var active: Option[StreamingQuery] = None
  var sent = 0L
  val schema = "incident_id STRING, source STRING, event_date STRING, governorate STRING, gps_coordinates STRING, structures_count LONG, displaced_count LONG, men_displaced LONG, women_displaced LONG, children_displaced LONG, description STRING"
  val resultSchema = StructType(Seq(
    StructField("window_start", TimestampType), StructField("window_end", TimestampType),
    StructField("governorate", StringType), StructField("incident_records", LongType),
    StructField("total_structures", LongType), StructField("total_displaced", LongType)))
  type Totals = (Long, Long, Long)
  def baseline(): Map[String, Long] = database.listCollectionNames().iterator().asScala
    .filterNot(_ == collection).map(n => n -> database.getCollection(n).countDocuments()).toMap
  def send(id: Int, date: String, structures: Int, displaced: Int): Unit = {
    val payload = s"""{"incident_id":"test-$suffix-$id","source":"SYNTHETIC","event_date":"$date","governorate":"$marker","structures_count":$structures,"displaced_count":$displaced,"description":"Isolated integration test"}"""
    producer.send(new ProducerRecord[String, String](topic, s"test-$id", payload)).get(30, TimeUnit.SECONDS)
    sent += 1L
  }
  def aggregate(): DataFrame = spark.readStream.format("kafka")
    .option("kafka.bootstrap.servers", broker).option("subscribe", topic)
    .option("startingOffsets", "earliest").option("failOnDataLoss", "true").load()
    .select(from_json(col("value").cast("string"), schema, Map("mode" -> "FAILFAST")).alias("payload"))
    .select("payload.*").withColumn("event_time", to_timestamp(col("event_date"), "yyyy-MM-dd"))
    .filter(col("incident_id").isNotNull && col("event_time").isNotNull && col("governorate").isNotNull &&
      col("structures_count").isNotNull && col("displaced_count").isNotNull)
    .withWatermark("event_time", "30 days")
    .groupBy(window(col("event_time"), "1 day"), col("governorate"))
    .agg(count("*").alias("incident_records"), sum("structures_count").alias("total_structures"),
      sum("displaced_count").alias("total_displaced"))
    .select(col("window.start").alias("window_start"), col("window.end").alias("window_end"),
      col("governorate"), col("incident_records"), col("total_structures"), col("total_displaced"))
  def start(trigger: Trigger): StreamingQuery = {
    val q = aggregate().writeStream.queryName(s"mongo_live_test_$suffix").outputMode("update")
      .option("checkpointLocation", checkpoint).trigger(trigger)
      .foreachBatch { (batch: DataFrame, batchId: Long) =>
        batch.persist(StorageLevel.MEMORY_AND_DISK)
        try {
          val n = batch.count()
          if (n > 0L) {
            batch.write.format("mongodb").mode("append")
              .option("connection.uri", uri).option("database", "maawa").option("collection", collection)
              .option("operationtype", "replace").option("idfieldlist", keys.mkString(","))
              .option("upsertdocument", "true").option("ignorenullvalues", "false").save()
          }
          println(s"Test micro-batch $batchId: upserted_windows=$n")
        } finally batch.unpersist()
        ()
      }.start()
    active = Some(q)
    q
  }
  def stats(q: StreamingQuery): (Long, Long) = {
    val p = q.recentProgress
    (p.map(_.numInputRows).sum, p.flatMap(_.stateOperators).map(_.numRowsDroppedByWatermark).sum)
  }
  def once(label: String, input: Long, dropped: Long): Unit = {
    val q = start(Trigger.AvailableNow())
    require(q.awaitTermination(120000L), s"Timed out: $label")
    active = None
    val actual = stats(q)
    require(actual == ((input, dropped)), s"$label expected ($input,$dropped), actual=$actual")
    println(s"$label: input=${actual._1}, watermark_dropped=${actual._2}")
  }
  def verify(label: String, expected: Map[String, Totals]): Unit = {
    val rows = spark.read.format("mongodb").schema(resultSchema).option("connection.uri", uri)
      .option("database", "maawa").option("collection", collection)
      .option("partitioner", "com.mongodb.spark.sql.connector.read.partitioner.SinglePartitionPartitioner")
      .load().withColumn("day", date_format(col("window_start"), "yyyy-MM-dd")).collect()
    require(rows.length == expected.size, s"$label: unexpected document count ${rows.length}")
    require(rows.forall(r => r.getAs[String]("governorate") == marker &&
      r.getAs[java.sql.Timestamp]("window_end").getTime - r.getAs[java.sql.Timestamp]("window_start").getTime == 86400000L),
      s"$label: invalid window or test marker")
    val actual = rows.map(r => r.getAs[String]("day") -> (r.getAs[Long]("incident_records"),
      r.getAs[Long]("total_structures"), r.getAs[Long]("total_displaced"))).toMap
    require(actual == expected, s"$label expected=$expected, actual=$actual")
    println(s"$label: ${rows.length} documents, totals=$actual PASSED")
  }
  try {
    val before = baseline()
    require(before.size == 16 && before.values.sum == 6579L, "Expected frozen historical baseline; stop and inspect database")
    println(s"Isolated topic: $topic; collection: $collection; checkpoint: $checkpoint")
    admin.createTopics(Collections.singletonList(new NewTopic(topic, 1, 1.toShort))).all().get(30, TimeUnit.SECONDS)
    database.createCollection(collection)
    database.getCollection(collection).createIndex(Indexes.ascending(keys: _*), new IndexOptions().unique(true))
    send(1, "2025-01-10", 1, 2)
    once("Phase 1", 1L, 0L)
    val a = Map("2025-01-10" -> (1L,1L,2L))
    verify("Initial insert", a)
    send(2, "2025-03-10", 2, 3)
    send(3, "2025-03-20", 3, 4)
    once("Phase 2", 2L, 0L)
    val b = a ++ Map("2025-03-10" -> (1L,2L,3L), "2025-03-20" -> (1L,3L,4L))
    verify("Watermark advancement", b)
    send(4, "2025-03-10", 4, 5)
    send(5, "2025-01-10", 99, 99)
    once("Phase 3", 2L, 1L)
    val c = b.updated("2025-03-10", (2L,6L,8L))
    verify("Accepted late update and rejected too-late event", c)
    val live = start(Trigger.ProcessingTime("2 seconds"))
    live.processAllAvailable()
    require(live.isActive && stats(live)._1 == 0L, "Live query failed to restart cleanly")
    send(6, "2025-03-20", 5, 6)
    live.processAllAvailable()
    require(stats(live) == ((1L,0L)), s"Unexpected live progress: ${stats(live)}")
    val d = c.updated("2025-03-20", (2L,8L,10L))
    verify("Live update while query is running", d)
    live.stop()
    active = None
    once("Checkpoint restart", 0L, 0L)
    verify("Restart without duplicate updates", d)
    require(sent == 6L && d.values.map(_._1).sum == 5L, "Unexpected total accepted events")
    require(baseline() == before, "Historical collection counts changed")
    database.getCollection(collection).drop()
    require(baseline() == before, "Historical collection counts changed after cleanup")
    println("Sent=6, accepted=5, dropped=1, final_test_documents=3")
    println("Historical collections: 16; historical documents: 6579; counts unchanged")
    println("Temporary MongoDB collection removed; test Kafka topic and checkpoint retained for audit")
    println("Live Kafka-Spark-MongoDB Integration Test PASSED!")
  } finally {
    active.foreach(q => if (q.isActive) q.stop())
    producer.close()
    admin.close()
    client.close()
  }
}
