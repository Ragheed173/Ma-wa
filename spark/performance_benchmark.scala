
{
  import org.apache.spark.sql.functions._

  spark.conf.set("spark.sql.session.timeZone", "UTC")
  spark.conf.set("spark.sql.adaptive.enabled", "false")

  val cores = sc.getConf
    .get("spark.cores.max")
    .toInt

  val partitions = Seq(2, 4, 8)
  val repetitions = 3

  val schema = """
    incident_id STRING,
    event_date STRING,
    governorate STRING,
    structures_count LONG,
    displaced_count LONG
  """

  def executeQuery(partitionCount: Int): Double = {

    spark.conf.set(
      "spark.sql.shuffle.partitions",
      partitionCount.toString
    )

    val startTime = System.nanoTime()

    val messages = spark.read
      .format("kafka")
      .option(
        "kafka.bootstrap.servers",
        "kafka:29092"
      )
      .option("subscribe", "maawa.demolitions")
      .option("startingOffsets", "earliest")
      .option("endingOffsets", "latest")
      .load()

    val demolitions = messages
      .selectExpr("CAST(value AS STRING) AS json_data")
      .select(
        from_json(
          col("json_data"),
          schema,
          Map("mode" -> "FAILFAST")
        ).alias("payload")
      )
      .select("payload.*")

    val result = demolitions
      .withColumn(
        "month",
        date_format(
          to_date(col("event_date")),
          "yyyy-MM"
        )
      )
      .groupBy("month", "governorate")
      .agg(
        count("*").alias("incidents"),
        sum("structures_count").alias("structures"),
        sum("displaced_count").alias("displaced")
      )
      .collect()

    val endTime = System.nanoTime()

    val duration =
      (endTime - startTime) / 1000000000.0

    require(result.length == 230)

    require(
      result.map(_.getAs[Long]("incidents")).sum == 1117L
    )

    require(
      result.map(_.getAs[Long]("structures")).sum == 3588L
    )

    require(
      result.map(_.getAs[Long]("displaced")).sum == 6384L
    )

    duration
  }

  import spark.implicits._

  val results = partitions.map { partitionCount =>

    println("\n================================")

    println(s"Executor cores: $cores")

    println(s"Shuffle partitions: $partitionCount")

    println("Warm-up run...")

    executeQuery(partitionCount)

    val durations = (1 to repetitions).map { run =>

      val duration = executeQuery(partitionCount)

      println(f"Run $run: $duration%.4f seconds")

      duration
    }

    val average = durations.sum / repetitions

    val median = durations.sorted.apply(
      repetitions / 2
    )

    val throughput = 1117.0 / median

    (
      cores,
      partitionCount,
      durations(0),
      durations(1),
      durations(2),
      average,
      median,
      throughput
    )
  }

  val benchmarkResults = results.toDF(
    "executor_cores",
    "shuffle_partitions",
    "run_1_seconds",
    "run_2_seconds",
    "run_3_seconds",
    "average_seconds",
    "median_seconds",
    "records_per_second"
  )

  println("\nPerformance Benchmark Results:")

  benchmarkResults.show(false)

  benchmarkResults
    .coalesce(1)
    .write
    .mode("overwrite")
    .option("header", "true")
    .csv(s"/runtime/benchmark/cores_$cores")

  println("\nPerformance Benchmark PASSED!")
}
