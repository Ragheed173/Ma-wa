
{
  import org.apache.spark.sql.DataFrame
  import org.apache.spark.sql.functions._
  import org.apache.spark.storage.StorageLevel

  spark.conf.set("spark.sql.session.timeZone", "UTC")

  val dataPath = "/data/cleaned"

  val outputPath =
    "/runtime/algorithms/exact_jaccard"

  val startTime = System.nanoTime()

  val demolitionRaw = spark.read
    .schema("""
      incident_id STRING,
      event_date STRING,
      governorate STRING,
      description STRING
    """)
    .json(s"$dataPath/demolitions_clean.jsonl")

  val reportRaw = spark.read
    .schema("""
      report_id STRING,
      report_number STRING,
      report_date STRING,
      source_url STRING,
      description STRING
    """)
    .json(s"$dataPath/ocha_reports_clean.jsonl")

  val demolitionCount = demolitionRaw.count()
  val reportCount = reportRaw.count()

  println("\nOriginal datasets:")

  println(s"Demolition records: $demolitionCount")
  println(s"OCHA paragraphs: $reportCount")

  require(demolitionCount == 1117)
  require(reportCount == 129)

  def prepareText(df: DataFrame): DataFrame = {

    df.filter(
        col("description").isNotNull &&
        length(trim(col("description"))) > 0
      )
      .withColumn(
        "normalized_text",
        trim(
          regexp_replace(
            lower(col("description")),
            """[^\p{L}\p{N}]+""",
            " "
          )
        )
      )
      .withColumn(
        "tokens",
        array_sort(
          array_except(
            split(col("normalized_text"), "\\s+"),
            array(lit(""))
          )
        )
      )
      .filter(size(col("tokens")) > 0)
      .drop("normalized_text")
  }

  val demolitions = prepareText(demolitionRaw)
    .select(
      col("incident_id"),
      col("event_date"),
      col("governorate"),
      col("tokens").alias("demolition_tokens")
    )
    .cache()

  val reports = prepareText(reportRaw)
    .select(
      col("report_id"),
      col("report_number"),
      col("report_date"),
      col("source_url"),
      col("tokens").alias("report_tokens")
    )
    .cache()

  val validDemolitions = demolitions.count()
  val validReports = reports.count()

  println("\nValid text records:")

  println(s"Valid demolitions: $validDemolitions")
  println(s"Valid reports: $validReports")

  println(
    s"Excluded demolitions: " +
    s"${demolitionCount - validDemolitions}"
  )

  println(
    s"Excluded reports: " +
    s"${reportCount - validReports}"
  )

  require(validDemolitions > 0)
  require(validReports > 0)

  val comparisonStart = System.nanoTime()

  val similarities = demolitions
    .crossJoin(broadcast(reports))
    .withColumn(
      "intersection_size",
      size(
        array_intersect(
          col("demolition_tokens"),
          col("report_tokens")
        )
      )
    )
    .withColumn(
      "union_size",
      size(
        array_union(
          col("demolition_tokens"),
          col("report_tokens")
        )
      )
    )
    .withColumn(
      "jaccard_similarity",
      col("intersection_size").cast("double") /
      col("union_size").cast("double")
    )
    .drop(
      "demolition_tokens",
      "report_tokens"
    )
    .persist(StorageLevel.MEMORY_AND_DISK)

  val totalPairs = similarities.count()

  val comparisonSeconds =
    (System.nanoTime() - comparisonStart) / 1e9

  val expectedPairs =
    validDemolitions * validReports

  println("\nExact comparison results:")

  println(s"Expected pairs: $expectedPairs")
  println(s"Actual pairs: $totalPairs")

  require(totalPairs == expectedPairs)

  val invalidScores = similarities
    .filter(
      col("jaccard_similarity").isNull ||
      isnan(col("jaccard_similarity")) ||
      col("jaccard_similarity") < 0.0 ||
      col("jaccard_similarity") > 1.0
    )
    .count()

  require(invalidScores == 0)

  println(s"Invalid scores: $invalidScores")

  println("\nSimilarity statistics:")

  similarities.agg(
    min("jaccard_similarity").alias("minimum"),
    max("jaccard_similarity").alias("maximum"),
    avg("jaccard_similarity").alias("average"),
    stddev("jaccard_similarity").alias("stddev")
  ).show(false)

  val thresholds = Seq(
    0.10,
    0.20,
    0.30,
    0.40,
    0.50,
    0.60
  )

  println("\nThreshold analysis:")

  similarities.agg(
    thresholds.map { threshold =>
      sum(
        when(
          col("jaccard_similarity") >= threshold,
          lit(1L)
        ).otherwise(lit(0L))
      ).alias(s"gte_$threshold")
    }.head,
    thresholds.tail.map { threshold =>
      sum(
        when(
          col("jaccard_similarity") >= threshold,
          lit(1L)
        ).otherwise(lit(0L))
      ).alias(s"gte_$threshold")
    }: _*
  ).show(false)

  println("\nTop 15 similar pairs:")

  similarities
    .orderBy(
      col("jaccard_similarity").desc,
      col("incident_id"),
      col("report_id")
    )
    .select(
      col("event_date"),
      col("governorate"),
      col("report_number"),
      col("report_date"),
      round(
        col("jaccard_similarity"),
        4
      ).alias("similarity")
    )
    .show(15, false)

  similarities.write
    .mode("overwrite")
    .parquet(s"$outputPath/pairs")

  demolitions.write
    .mode("overwrite")
    .parquet(s"$outputPath/demolition_tokens")

  reports.write
    .mode("overwrite")
    .parquet(s"$outputPath/report_tokens")

  val totalSeconds =
    (System.nanoTime() - startTime) / 1e9

  println("\nPerformance summary:")

  println(s"Pairs compared: $totalPairs")

  println(
    f"Comparison time: $comparisonSeconds%.4f seconds"
  )

  println(
    f"Total runtime: $totalSeconds%.4f seconds"
  )

  println(
    f"Throughput: ${totalPairs / comparisonSeconds}%.2f pairs/sec"
  )

  println(s"Output path: $outputPath")

  similarities.unpersist()
  demolitions.unpersist()
  reports.unpersist()

  println("\nExact Jaccard Baseline Test PASSED!")
}
