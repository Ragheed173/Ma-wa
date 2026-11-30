
{
  import org.apache.spark.sql.functions._

  val kafkaData = spark.read
    .format("kafka")
    .option("kafka.bootstrap.servers", "kafka:29092")
    .option(
      "subscribe",
      "maawa.demolitions,maawa.protection,maawa.displacement,maawa.reports"
    )
    .option("startingOffsets", "earliest")
    .option("endingOffsets", "latest")
    .load()

  val messages = kafkaData.selectExpr(
    "CAST(key AS STRING) AS record_id",
    "CAST(value AS STRING) AS json_data",
    "topic",
    "partition",
    "offset",
    "timestamp"
  )

  println("\nKafka DataFrame Schema:")

  messages.printSchema()

  println("\nMessages by Topic:")

  val summary = messages.groupBy("topic")
    .agg(
      count("*").alias("messages"),
      countDistinct("record_id").alias("unique_records")
    )
    .orderBy("topic")

  summary.show(false)

  val total = messages.count()

  println("Total messages: " + total)
  println("Spark Master: " + spark.sparkContext.master)

  require(total == 4469, "Unexpected total message count")

  require(
    summary.filter(col("messages") =!= col("unique_records")).count() == 0,
    "Duplicate record IDs detected"
  )

  println("\nKafka and Spark integration test PASSED!")
}
