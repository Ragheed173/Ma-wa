{
  import org.apache.spark.sql.DataFrame
  import org.apache.spark.sql.functions._
  import org.apache.spark.storage.StorageLevel
  import spark.implicits._

  val input = "/runtime/algorithms/exact_jaccard"
  val output = "/runtime/algorithms/tuning/hll"
  val configs = Seq(8, 10, 12, 14, 16)
  val repetitions = 3

  def load(path: String, field: String): DataFrame = {
    spark.read.parquet(s"$input/$path")
      .select(explode(col(field)).alias("token"))
      .filter(col("token").isNotNull && length(col("token")) > 0)
  }

  def timed[A](job: => A): (A, Double) = {
    val start = System.nanoTime()
    val result = job
    (result, (System.nanoTime() - start) / 1e9)
  }

  def median(values: Seq[Double]): Double = values.sorted.apply(values.size / 2)

  def exactCount(df: DataFrame): Long = {
    df.agg(countDistinct("token")).first().getLong(0)
  }

  def build(df: DataFrame, lgK: Int): (Long, Array[Byte]) = {
    val row = df.agg(expr(s"hll_sketch_agg(token, $lgK)").alias("sketch"))
      .select(expr("hll_sketch_estimate(sketch)").alias("estimate"), col("sketch"))
      .first()
    (row.getLong(0), row.getAs[Array[Byte]](1))
  }

  val d = load("demolition_tokens", "demolition_tokens")
  val r = load("report_tokens", "report_tokens")
  val scopes = Seq(
    ("demolitions", d, 112665L, 4496L),
    ("ocha_reports", r, 9307L, 1926L),
    ("combined", d.unionByName(r), 121972L, 4981L)
  )

  val metrics = scala.collection.mutable.ArrayBuffer.empty[(String, Int, Int, Long, Long, Long, Long, Double, Double, Long, Long, Double, Double, Double)]
  val timings = scala.collection.mutable.ArrayBuffer.empty[(String, Int, Int, Long, Double, Long)]
  val exactTimings = scala.collection.mutable.ArrayBuffer.empty[(String, Int, Long, Double)]
  val sketches = scala.collection.mutable.ArrayBuffer.empty[(String, Int, Long, Array[Byte])]

  println(s"HLL tuning: lgConfigK=${configs.mkString(", ")}; measured runs=$repetitions per scope/configuration")

  scopes.foreach { case (scope, source, expectedEntries, expectedDistinct) =>
    val tokens = source.persist(StorageLevel.MEMORY_AND_DISK)
    try {
      val entries = tokens.count()
      require(entries == expectedEntries, s"Unexpected token entries: $scope")
      require(exactCount(tokens) == expectedDistinct, s"Exact warm-up mismatch: $scope")
      val exactRuns = (1 to repetitions).map { run =>
        val (exact, seconds) = timed(exactCount(tokens))
        require(exact == expectedDistinct)
        exactTimings += ((scope, run, exact, seconds))
        seconds
      }
      val exactMedian = median(exactRuns)
      val exactBytes = 4L + tokens.distinct()
        .agg(sum(length(encode(col("token"), "UTF-8")).cast("long") + lit(4L)))
        .first().getLong(0)
      println(f"Scope: $scope, entries=$entries%d, exact=$expectedDistinct%d, exact median=$exactMedian%.6f sec")

      configs.foreach { lgK =>
        build(tokens, lgK) // Warm-up; excluded from measurements.
        val runs = (1 to repetitions).map { run =>
          val ((estimate, bytes), seconds) = timed(build(tokens, lgK))
          require(estimate > 0L && bytes.nonEmpty)
          timings += ((scope, lgK, run, estimate, seconds, bytes.length.toLong))
          (estimate, bytes, seconds)
        }
        val representative = runs.sortBy(_._1).apply(repetitions / 2)
        val (estimate, bytes, _) = representative
        val absError = math.abs(estimate - expectedDistinct)
        val relativeError = absError.toDouble / expectedDistinct.toDouble
        val meanRunError = runs.map(x => math.abs(x._1 - expectedDistinct).toDouble / expectedDistinct.toDouble).sum / repetitions
        val hllMedian = median(runs.map(_._3))
        val ratio = exactBytes.toDouble / bytes.length.toDouble
        metrics += ((scope, lgK, 1 << lgK, entries, expectedDistinct, estimate, absError,
          relativeError, meanRunError, exactBytes, bytes.length.toLong, ratio, exactMedian, hllMedian))
        sketches += ((scope, lgK, estimate, bytes))
      }
    } finally {
      tokens.unpersist()
    }
  }

  val summary = metrics.toSeq.toDF("scope", "lg_config_k", "k", "token_entries",
    "exact_distinct", "estimated_distinct", "absolute_error", "relative_error",
    "mean_run_relative_error", "exact_payload_bytes", "hll_serialized_bytes",
    "storage_ratio", "exact_median_seconds", "hll_median_seconds")
  val runDF = timings.toSeq.toDF("scope", "lg_config_k", "run", "estimated_distinct", "seconds", "serialized_bytes")
  val exactDF = exactTimings.toSeq.toDF("scope", "run", "exact_distinct", "seconds")
  val sketchDF = sketches.toSeq.toDF("scope", "lg_config_k", "estimated_distinct", "sketch")

  val merged = sketchDF.filter(col("scope").isin("demolitions", "ocha_reports"))
    .groupBy("lg_config_k")
    .agg(expr("hll_union_agg(sketch)").alias("sketch"))
    .withColumn("merged_estimate", expr("hll_sketch_estimate(sketch)"))
    .withColumn("exact_distinct", lit(4981L))
    .withColumn("absolute_error", abs(col("merged_estimate") - col("exact_distinct")))
    .withColumn("relative_error", col("absolute_error").cast("double") / col("exact_distinct"))
    .withColumn("serialized_bytes", length(col("sketch")).cast("long"))
    .join(summary.filter(col("scope") === "combined")
      .select(col("lg_config_k"), col("estimated_distinct").alias("direct_estimate")), Seq("lg_config_k"))

  require(summary.count() == 15L)
  require(runDF.count() == 45L)
  require(exactDF.count() == 9L)
  require(merged.count() == 5L)

  println("\nHLL accuracy and storage (error of representative sketch):")
  summary.select(col("scope"), col("lg_config_k"), col("exact_distinct"), col("estimated_distinct"),
    col("absolute_error"), round(col("relative_error") * 100, 4).alias("error_pct"),
    round(col("mean_run_relative_error") * 100, 4).alias("mean_run_error_pct"),
    col("hll_serialized_bytes"), round(col("storage_ratio"), 4).alias("exact_to_hll_ratio"))
    .orderBy("scope", "lg_config_k").show(15, false)

  println("\nMedian timings (seconds):")
  summary.select("scope", "lg_config_k", "exact_median_seconds", "hll_median_seconds")
    .orderBy("scope", "lg_config_k").show(15, false)

  println("\nSource sketch merging:")
  merged.select(col("lg_config_k"), col("exact_distinct"), col("direct_estimate"), col("merged_estimate"),
    round(col("relative_error") * 100, 4).alias("merged_error_pct"), col("serialized_bytes"))
    .orderBy("lg_config_k").show(5, false)

  summary.write.mode("overwrite").parquet(s"$output/metrics")
  runDF.write.mode("overwrite").parquet(s"$output/timings")
  exactDF.write.mode("overwrite").parquet(s"$output/exact_timings")
  sketchDF.write.mode("overwrite").parquet(s"$output/sketches")
  merged.write.mode("overwrite").parquet(s"$output/merge_metrics")

  val restored = spark.read.parquet(s"$output/sketches")
    .withColumn("restored_estimate", expr("hll_sketch_estimate(sketch)"))
  require(restored.count() == 15L)
  require(restored.filter(col("restored_estimate") =!= col("estimated_distinct")).count() == 0L)
  val restoredMerged = spark.read.parquet(s"$output/merge_metrics")
  require(restoredMerged.count() == 5L)
  require(restoredMerged.filter(expr("hll_sketch_estimate(sketch)") =!= col("merged_estimate")).count() == 0L)
  println("HLL tuning Parquet round-trip: PASSED")
  println(s"Output path: $output")
  println("HLL Parameter Tuning COMPLETED!")
}
