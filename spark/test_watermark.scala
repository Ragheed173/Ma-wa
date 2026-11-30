
{
  import java.util.Properties
  import java.util.UUID
  import java.util.Collections

  import org.apache.kafka.clients.admin.{AdminClient, NewTopic}
  import org.apache.kafka.clients.producer.{KafkaProducer, ProducerRecord}

  import org.apache.spark.sql.DataFrame
  import org.apache.spark.sql.functions._
  import org.apache.spark.sql.streaming.Trigger

  spark.conf.set("spark.sql.session.timeZone", "UTC")

  val runId = UUID.randomUUID().toString.take(8)

  val topic = s"maawa.watermark-test-$runId"

  val checkpoint =
    s"/runtime/checkpoints/watermark_test_$runId"

  val bootstrapServer = "kafka:29092"

  val adminProps = new Properties()

  adminProps.put("bootstrap.servers", bootstrapServer)

  val admin = AdminClient.create(adminProps)

  try {
    admin.createTopics(
      Collections.singletonList(
        new NewTopic(topic, 1, 1.toShort)
      )
    ).all().get()
  } finally {
    admin.close()
  }

  println(s"Test topic: $topic")

  val producerProps = new Properties()

  producerProps.put("bootstrap.servers", bootstrapServer)
  producerProps.put("acks", "all")
  producerProps.put(
    "key.serializer",
    "org.apache.kafka.common.serialization.StringSerializer"
  )
  producerProps.put(
    "value.serializer",
    "org.apache.kafka.common.serialization.StringSerializer"
  )

  val producer =
    new KafkaProducer[String, String](producerProps)

  def send(id: String, eventDate: String): Unit = {

    val json =
      s"""{"incident_id":"$id","event_date":"$eventDate"}"""

    producer.send(
      new ProducerRecord[String, String](topic, id, json)
    ).get()

    println(s"Sent: $id | $eventDate")
  }

  val events = spark.readStream
    .format("kafka")
    .option("kafka.bootstrap.servers", bootstrapServer)
    .option("subscribe", topic)
    .option("startingOffsets", "earliest")
    .load()
    .selectExpr("CAST(value AS STRING) AS json_data")
    .select(
      from_json(
  col("json_data"),
  "incident_id STRING, event_date STRING",
  Map("mode" -> "FAILFAST")
).alias("payload")
    )
    .select("payload.*")
    .withColumn(
      "event_time",
      to_timestamp(col("event_date"), "yyyy-MM-dd")
    )

  val aggregated = events
    .withWatermark("event_time", "30 days")
    .groupBy(window(col("event_time"), "1 day"))
    .count()
    .select(
      date_format(
        col("window.start"), "yyyy-MM-dd"
      ).alias("window_date"),
      col("count").alias("event_count")
    )

  def processPhase(
      phase: String
  ): (Long, Long, Map[String, Long]) = {

    println(s"\n========== $phase ==========")

    val updates =
      scala.collection.mutable.Map.empty[String, Long]

    val query = aggregated.writeStream
      .outputMode("update")
      .option("checkpointLocation", checkpoint)
      .trigger(Trigger.AvailableNow())
      .foreachBatch { (batch: DataFrame, batchId: Long) =>

        batch.collect().foreach { row =>

          val day = row.getAs[String]("window_date")

          val count = row.getAs[Long]("event_count")

          updates(day) = count

          println(s"Batch $batchId: $day -> $count")
        }

        ()
      }
      .start()

    query.awaitTermination()

    val progress = query.recentProgress

    val inputRows = progress.map(_.numInputRows).sum

    val dropped = progress.flatMap(_.stateOperators)
      .map(_.numRowsDroppedByWatermark)
      .sum

    progress.foreach { p =>
      println(s"Watermark progress: ${p.eventTime}")
    }

    println(s"Input rows: $inputRows")
    println(s"Dropped by watermark: $dropped")

    (inputRows, dropped, updates.toMap)
  }

  try {

    send("TEST-001", "2025-01-10")

    val phase1 = processPhase("INITIAL EVENT")

    require(phase1._1 == 1L)
    require(phase1._3.get("2025-01-10").contains(1L))

    send("TEST-002", "2025-03-10")
    send("TEST-003", "2025-03-20")

    val phase2 = processPhase("ADVANCE WATERMARK")

    require(phase2._1 == 2L)
    require(phase2._3.get("2025-03-10").contains(1L))
    require(phase2._3.get("2025-03-20").contains(1L))

    send("TEST-004", "2025-03-10")
    send("TEST-005", "2025-01-10")

    val phase3 = processPhase("LATE EVENTS")

    require(phase3._1 == 2L)
    require(phase3._2 == 1L)
    require(phase3._3.get("2025-03-10").contains(2L))
    require(!phase3._3.contains("2025-01-10"))

    val phase4 = processPhase("CHECKPOINT RECOVERY")

    require(
      phase4._1 == 0L,
      "Previously processed records were read again"
    )

    println("\n==============================")
    println("Watermark Test: PASSED")
    println("Checkpoint Recovery: PASSED")
    println("Synthetic events sent: 5")
    println("Accepted events: 4")
    println("Dropped events: 1")
    println("==============================")

  } finally {
    producer.close()
  }
}
