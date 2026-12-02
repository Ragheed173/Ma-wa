{
  import org.apache.spark.sql.DataFrame
  import org.apache.spark.sql.functions._
  import org.apache.spark.storage.StorageLevel
  import spark.implicits._

  val inputPath = "/runtime/algorithms/exact_jaccard"
  val outputPath = "/runtime/algorithms/hyperloglog"
  val lgK = 12

  def loadTokens(path: String, column: String): DataFrame = {
    spark.read.parquet(path)
      .select(explode(col(column)).alias("token"))
      .filter(col("token").isNotNull && length(col("token")) > 0)
  }

  val demolitions = loadTokens(s"$inputPath/demolition_tokens", "demolition_tokens")
  val reports = loadTokens(s"$inputPath/report_tokens", "report_tokens")

  val scopes = Seq(
    ("demolitions", demolitions, 4496L),
    ("ocha_reports", reports, -1L),
    ("combined", demolitions.unionByName(reports), 4981L)
  )

  println(s"HLL configuration: lgConfigK=$lgK, K=${1 << lgK}")

  val sample = Seq("jenin", "jenin", "tulkarm", "shams").toDF("token")
    .agg(expr(s"hll_sketch_agg(token, $lgK)").alias("sketch"))
    .select(expr("hll_sketch_estimate(sketch)").alias("estimate"))
    .first().getLong(0)
  require(sample == 3L, "Small HLL known-answer test failed")
  println("Small HLL known-answer test: PASSED")

  val results = scopes.map { case (scope, source, expected) =>
    val tokens = source.persist(StorageLevel.MEMORY_AND_DISK)
    try {
      val entries = tokens.count()
      require(entries > 0L)
      if (scope == "demolitions") require(entries == 112665L)

      val exactStart = System.nanoTime()
      val exact = tokens.agg(countDistinct("token").alias("exact"))
        .first().getLong(0)
      val exactSeconds = (System.nanoTime() - exactStart) / 1e9
      if (expected >= 0L) require(exact == expected, s"Unexpected exact count: $scope")
      require(exact > 0L && exact <= entries)

      val hllStart = System.nanoTime()
      val row = tokens.agg(expr(s"hll_sketch_agg(token, $lgK)").alias("sketch"))
        .select(col("sketch"), expr("hll_sketch_estimate(sketch)").alias("estimate"))
        .first()
      val hllSeconds = (System.nanoTime() - hllStart) / 1e9
      val bytes = row.getAs[Array[Byte]]("sketch")
      val estimate = row.getAs[Long]("estimate")
      require(bytes.nonEmpty && estimate > 0L)

      val keyBytes = tokens.distinct()
        .agg(sum(length(encode(col("token"), "UTF-8")).cast("long") + lit(4L)))
        .first().getLong(0)
      val exactPayloadBytes = 4L + keyBytes
      val absError = math.abs(estimate - exact)
      val relError = absError.toDouble / exact.toDouble
      val ratio = exactPayloadBytes.toDouble / bytes.length.toDouble
      println(s"\nScope: $scope")
      println(s"Entries=$entries, exact=$exact, estimate=$estimate, absolute error=$absError")
      println(f"Relative error=${relError * 100.0}%.4f%%, exact time=$exactSeconds%.4f sec, HLL time=$hllSeconds%.4f sec")
      println(f"Exact payload=$exactPayloadBytes%d bytes, HLL=${bytes.length}%d bytes, ratio=$ratio%.4f")

      (scope, lgK, entries, exact, estimate, absError, relError,
        exactSeconds, hllSeconds, exactPayloadBytes, bytes.length.toLong, ratio, bytes)
    } finally {
      tokens.unpersist()
    }
  }

  val all = results.toDF(
    "scope", "lg_config_k", "token_entries", "exact_distinct", "estimated_distinct",
    "absolute_error", "relative_error", "exact_seconds", "hll_seconds",
    "exact_payload_bytes", "hll_serialized_bytes", "storage_ratio", "sketch"
  )
  val metrics = all.drop("sketch")
  val sketches = all.select("scope", "lg_config_k", "sketch")

  val merged = sketches.filter(col("scope").isin("demolitions", "ocha_reports"))
    .agg(expr("hll_union_agg(sketch)").alias("sketch"))
    .select(col("sketch"), expr("hll_sketch_estimate(sketch)").alias("estimate"))
    .first()
  val mergedBytes = merged.getAs[Array[Byte]]("sketch")
  val mergedEstimate = merged.getAs[Long]("estimate")
  val combinedExact = results.find(_._1 == "combined").get._4
  val mergedError = math.abs(mergedEstimate - combinedExact)
  require(mergedBytes.nonEmpty && mergedEstimate > 0L)
  println(s"\nMerged HLL: exact=$combinedExact, estimate=$mergedEstimate, absolute error=$mergedError")

  val mergeMetrics = Seq((lgK, combinedExact, mergedEstimate, mergedError,
    mergedError.toDouble / combinedExact.toDouble, mergedBytes.length.toLong))
    .toDF("lg_config_k", "exact_distinct", "estimated_distinct", "absolute_error",
      "relative_error", "hll_serialized_bytes")

  metrics.show(false)
  metrics.write.mode("overwrite").parquet(s"$outputPath/metrics")
  sketches.write.mode("overwrite").parquet(s"$outputPath/sketches")
  mergeMetrics.write.mode("overwrite").parquet(s"$outputPath/merge_metrics")
  Seq(Tuple1(mergedBytes)).toDF("sketch").write.mode("overwrite")
    .parquet(s"$outputPath/merged_sketch")

  val restored = spark.read.parquet(s"$outputPath/sketches")
    .select(col("scope"), expr("hll_sketch_estimate(sketch)").alias("restored_estimate"))
  val checked = restored.join(metrics.select("scope", "estimated_distinct"), Seq("scope"))
  require(checked.count() == 3L)
  require(checked.filter(col("restored_estimate") =!= col("estimated_distinct")).count() == 0L)
  val restoredMerged = spark.read.parquet(s"$outputPath/merged_sketch")
    .select(expr("hll_sketch_estimate(sketch)")).first().getLong(0)
  require(restoredMerged == mergedEstimate)
  println("HLL Parquet round-trip: PASSED")
  println(s"Output path: $outputPath")
  println("HyperLogLog Evaluation COMPLETED!")
}
