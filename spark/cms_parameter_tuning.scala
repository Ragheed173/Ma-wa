{
  import org.apache.spark.sql.functions._
  import org.apache.spark.storage.StorageLevel
  import org.apache.spark.util.sketch.CountMinSketch
  import java.nio.charset.StandardCharsets
  import spark.implicits._

  val inputPath = "/runtime/algorithms/exact_jaccard/demolition_tokens"
  val outputPath = "/runtime/algorithms/tuning/cms"
  val epsilons = Seq(0.01, 0.005, 0.0025, 0.002, 0.0015, 0.001, 0.0005, 0.0001)
  val confidence = 0.99
  val seed = 42
  val repeats = 3
  val domainTerms = Seq("demolition", "demolished", "displaced", "structures",
    "house", "palestinian", "camp", "jenin", "tulkarm", "shams")

  val tokens = spark.read.parquet(inputPath)
    .select(explode(col("demolition_tokens")).alias("token"))
    .filter(col("token").isNotNull && length(col("token")) > 0)
    .persist(StorageLevel.MEMORY_AND_DISK)

  try {
    val totalTokens = tokens.count()
    require(totalTokens == 112665L, "Unexpected token count")

    def exactCount(): Map[String, Long] = {
      tokens.groupBy("token").agg(count("*").alias("n")).collect()
        .map(r => (r.getString(0), r.getLong(1))).toMap
    }

    def build(epsilon: Double): CountMinSketch = {
      tokens.stat.countMinSketch("token", epsilon, confidence, seed)
    }

    def secondsSince(start: Long): Double = (System.nanoTime() - start) / 1e9
    def median(values: Seq[Double]): Double = values.sorted.apply(values.size / 2)

    val exact = exactCount()
    require(exact.size == 4496 && exact.values.sum == totalTokens)
    val exactTimes = (1 to repeats).map { run =>
      val start = System.nanoTime()
      val current = exactCount()
      val seconds = secondsSince(start)
      require(current == exact)
      (run, seconds)
    }
    val exactMedian = median(exactTimes.map(_._2))
    val exactBytes = 4L + exact.keys.toSeq.map(k =>
      12L + k.getBytes(StandardCharsets.UTF_8).length.toLong).sum
    require(exactBytes == 83956L, "Unexpected exact binary payload size")

    println(s"CMS tuning: tokens=$totalTokens, unique=${exact.size}, seed=$seed")
    println(f"Exact median=$exactMedian%.6f sec; exact binary payload=$exactBytes bytes")

    val exactEntries = exact.toSeq.sortBy(_._1)
    val evaluations = epsilons.map { epsilon =>
      val warm = build(epsilon)
      require(warm.totalCount() == totalTokens)
      val trials = (1 to repeats).map { run =>
        val buildStart = System.nanoTime()
        val sketch = build(epsilon)
        val buildSeconds = secondsSince(buildStart)
        require(sketch.totalCount() == totalTokens)
        val queryStart = System.nanoTime()
        val estimates = exactEntries.map { case (token, actual) =>
          sketch.estimateCount(token)
        }
        val querySeconds = secondsSince(queryStart)
        (run, buildSeconds, querySeconds, sketch, estimates)
      }
      val sketch = trials.head._4
      val estimates = trials.head._5
      require(trials.forall(_._5 == estimates), "Fixed-seed estimates changed across runs")
      val bound = sketch.relativeError() * totalTokens.toDouble
      val rows = exactEntries.zip(estimates).map { case ((token, actual), estimated) =>
        val error = estimated - actual
        require(error >= 0L, "Unexpected underestimate")
        (epsilon, token, actual, estimated, error,
          error.toDouble / actual.toDouble, error.toDouble <= bound)
      }
      val mae = rows.map(_._5.toDouble).sum / rows.size
      val maxError = rows.map(_._5).max
      val mre = rows.map(_._6).sum / rows.size
      val rmse = math.sqrt(rows.map(r => math.pow(r._5.toDouble, 2)).sum / rows.size)
      val exactEstimates = rows.count(_._5 == 0L).toLong
      val violations = rows.count(r => !r._7).toLong
      val size = sketch.toByteArray().length.toLong
      val ratio = exactBytes.toDouble / size
      val domain = rows.filter(r => domainTerms.contains(r._2))
      require(domain.size == domainTerms.size)
      val domainMre = domain.map(_._6).sum / domain.size
      val buildMedian = median(trials.map(_._2))
      val queryMedian = median(trials.map(_._3))
      val metrics = (epsilon, confidence, seed, sketch.width(), sketch.depth(),
        bound, exactEstimates, violations, mae, maxError, mre, rmse,
        domainMre, size, exactBytes, ratio, buildMedian, queryMedian, exactMedian)
      val timings = trials.map(t => (epsilon, t._1, t._2, t._3))
      (metrics, rows, timings)
    }

    val metrics = evaluations.map(_._1).toDF(
      "epsilon", "confidence", "seed", "width", "depth", "error_bound",
      "exact_estimates", "bound_violations", "mae", "max_error", "mean_relative_error",
      "rmse", "domain_mean_relative_error", "cms_serialized_bytes", "exact_payload_bytes",
      "storage_ratio", "cms_median_build_seconds", "cms_median_query_seconds",
      "exact_median_seconds")
    val frequencies = evaluations.flatMap(_._2).toDF(
      "epsilon", "token", "exact_count", "estimated_count", "absolute_error",
      "relative_error", "within_error_bound")
    val timings = evaluations.flatMap(_._3).toDF(
      "epsilon", "run", "build_seconds", "query_seconds")

    println("\nAccuracy and storage (relative errors displayed as percentages):")
    metrics.select(col("epsilon"), col("width"), col("depth"), col("exact_estimates"),
      round(col("mae"), 3).alias("mae"), col("max_error"),
      round(col("mean_relative_error") * 100, 2).alias("mean_error_pct"),
      round(col("domain_mean_relative_error") * 100, 2).alias("domain_error_pct"),
      col("bound_violations"), col("cms_serialized_bytes"),
      round(col("storage_ratio"), 3).alias("exact_to_cms_ratio"))
      .orderBy(col("epsilon").desc).show(20, false)

    println("\nDomain estimates by epsilon:")
    frequencies.filter(col("token").isin(domainTerms: _*))
      .groupBy("token", "exact_count")
      .pivot("epsilon", epsilons.map(e => e.asInstanceOf[Any]))
      .agg(first("estimated_count"))
      .orderBy(col("exact_count").desc, col("token")).show(20, false)

    println("\nMedian timings (seconds):")
    metrics.select("epsilon", "cms_median_build_seconds", "cms_median_query_seconds",
      "exact_median_seconds").orderBy(col("epsilon").desc).show(20, false)

    metrics.write.mode("overwrite").parquet(s"$outputPath/metrics")
    frequencies.write.mode("overwrite").parquet(s"$outputPath/frequencies")
    timings.write.mode("overwrite").parquet(s"$outputPath/timings")
    exactTimes.toDF("run", "exact_seconds").write.mode("overwrite")
      .parquet(s"$outputPath/exact_timings")

    require(spark.read.parquet(s"$outputPath/metrics").count() == epsilons.size.toLong)
    require(spark.read.parquet(s"$outputPath/frequencies").count() == epsilons.size.toLong * exact.size)
    require(spark.read.parquet(s"$outputPath/timings").count() == epsilons.size.toLong * repeats)
    require(spark.read.parquet(s"$outputPath/exact_timings").count() == repeats.toLong)
    println(s"Output path: $outputPath")
    println("CMS Parameter Tuning COMPLETED!")
  } finally {
    tokens.unpersist()
  }
}
