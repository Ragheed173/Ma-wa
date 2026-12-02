{
  import org.apache.spark.sql.DataFrame
  import org.apache.spark.sql.functions._
  import org.apache.spark.ml.feature.{CountVectorizer, MinHashLSH}
  import org.apache.spark.storage.StorageLevel
  import org.apache.spark.util.sketch.CountMinSketch
  import java.nio.charset.StandardCharsets.UTF_8
  import scala.collection.mutable.ArrayBuffer
  import spark.implicits._

  val output = "/runtime/algorithms/scalability"
  val repetitions = 3
  val cmsEpsilon = 0.0015
  val cmsConfidence = 0.99
  val seed = 42
  val lgK = 14
  val tables = 16
  val threshold = 0.30
  val tolerance = 1e-12
  def timed[A](job: => A): (A, Double) = {
    val t = System.nanoTime()
    val result = job
    (result, (System.nanoTime() - t) / 1e9)
  }
  def median(xs: Seq[Double]): Double = xs.sorted.apply(xs.size / 2)
  val timings = ArrayBuffer.empty[(String, Long, Int, Double)]
  val cmsRows = ArrayBuffer.empty[(Long, Long, Double, Double, Long, Long, Long, Double, Long, Long, Double, Double, Double)]
  val hllRows = ArrayBuffer.empty[(Long, Long, Long, Long, Double, Long, Long, Double, Double)]
  val lshRows = ArrayBuffer.empty[(Long, Long, Long, Long, Long, Long, Double, Double, Long, Double, Long, Double, Double, Double, Double)]

  println("SYNTHETIC scalability benchmark; no real incident records are used")
  println("One warm-up and three measured runs; cached inputs, local cluster")

  for (k <- Seq(1000L, 10000L, 50000L)) {
    val entries = 10L * k
    val tokens = spark.range(0L, entries, 1L, 8)
      .select(concat(lit("synthetic_"), when(col("id") < 5L * k,
        pmod(col("id"), lit(k))).otherwise(pmod(col("id"), lit(k / 10L)))
        .cast("string")).alias("token"))
      .persist(StorageLevel.MEMORY_AND_DISK)
    try {
      require(tokens.count() == entries)
      def exactFrequency(): Map[String, Long] = tokens.groupBy("token").count()
        .as[(String, Long)].collect().toMap
      def buildCMS(): CountMinSketch = tokens.stat.countMinSketch("token", cmsEpsilon, cmsConfidence, seed)
      def exactDistinct(): Long = tokens.agg(countDistinct("token")).first().getLong(0)
      def buildHLL(): (Long, Array[Byte]) = {
        val row = tokens.agg(expr(s"hll_sketch_agg(token, $lgK)").alias("sketch"))
          .select(expr("hll_sketch_estimate(sketch)"), col("sketch")).first()
        (row.getLong(0), row.getAs[Array[Byte]](1))
      }
      val exact = exactFrequency()
      require(exact.size.toLong == k && exact.values.sum == entries, "Synthetic exact frequency mismatch")
      require(exact.values.count(_ == 55L).toLong == k / 10L)
      require(exact.values.count(_ == 5L).toLong == k - k / 10L)
      val keys = exact.keys.toSeq.sorted
      val keyBytes = keys.map(_.getBytes(UTF_8).length.toLong + 4L).sum
      val exactFreqBytes = 4L + keyBytes + 8L * k
      val exactDistinctBytes = 4L + keyBytes
      val warm = buildCMS()
      require(warm.totalCount() == entries)
      val expectedEstimates = keys.map(key => warm.estimateCount(key))
      val freqTimes = ArrayBuffer.empty[Double]
      val cmsTimes = ArrayBuffer.empty[Double]
      val queryTimes = ArrayBuffer.empty[Double]
      var sketchSize = 0L
      for (run <- 1 to repetitions) {
        val (current, exactTime) = timed(exactFrequency())
        require(current == exact)
        val (sketch, buildTime) = timed(buildCMS())
        require(sketch.totalCount() == entries)
        val (estimates, queryTime) = timed(keys.map(key => sketch.estimateCount(key)))
        require(estimates == expectedEstimates, "CMS fixed-seed result changed")
        sketchSize = sketch.toByteArray().length.toLong
        freqTimes += exactTime; cmsTimes += buildTime; queryTimes += queryTime
        timings += (("cms_exact_frequency", k, run, exactTime))
        timings += (("cms_build", k, run, buildTime))
        timings += (("cms_query_all", k, run, queryTime))
      }
      val errors = keys.zip(expectedEstimates).map { case (key, estimate) =>
        val actual = exact(key)
        (estimate - actual, actual)
      }
      require(errors.forall(_._1 >= 0L), "CMS underestimated a positive frequency")
      val mae = errors.map(_._1.toDouble).sum / k
      val mre = errors.map { case (err, actual) => err.toDouble / actual }.sum / k
      val violations = errors.count(_._1.toDouble > warm.relativeError() * entries).toLong
      val exactEstimates = errors.count(_._1 == 0L).toLong
      cmsRows += ((entries, k, mae, mre, errors.map(_._1).max, exactEstimates,
        violations, warm.relativeError() * entries, exactFreqBytes, sketchSize,
        median(freqTimes.toSeq), median(cmsTimes.toSeq), median(queryTimes.toSeq)))

      require(exactDistinct() == k)
      buildHLL()
      val distinctTimes = ArrayBuffer.empty[Double]
      val hllTimes = ArrayBuffer.empty[Double]
      val sketches = ArrayBuffer.empty[(Long, Long)]
      for (run <- 1 to repetitions) {
        val (actual, exactTime) = timed(exactDistinct())
        require(actual == k)
        val ((estimate, bytes), hllTime) = timed(buildHLL())
        require(estimate > 0L && bytes.nonEmpty)
        distinctTimes += exactTime; hllTimes += hllTime
        sketches += ((estimate, bytes.length.toLong))
        timings += (("hll_exact_distinct", k, run, exactTime))
        timings += (("hll_build_and_estimate", k, run, hllTime))
      }
      val (estimate, hllBytes) = sketches.sortBy(_._1).apply(repetitions / 2)
      val error = math.abs(estimate - k)
      hllRows += ((entries, k, estimate, error, error.toDouble / k,
        exactDistinctBytes, hllBytes, median(distinctTimes.toSeq), median(hllTimes.toSeq)))
      println(f"Tokens=$entries%d distinct=$k%d CMS MAE=$mae%.3f HLL estimate=$estimate%d")
    } finally { tokens.unpersist() }
  }

  for (n <- Seq(100L, 300L, 1000L)) {
    def documents(right: Boolean): DataFrame = {
      val offsets = if (right) "array(0,1,2,3,4,5,8,9)" else "sequence(0,7)"
      spark.range(0L, n, 1L, 8).select(col("id"),
        expr(s"concat(array('global_a','global_b'), transform($offsets, x -> concat('key_', cast(id * 10 + x as string))))").alias("tokens"))
    }
    val left = documents(false).persist(StorageLevel.MEMORY_AND_DISK)
    val right = documents(true).persist(StorageLevel.MEMORY_AND_DISK)
    try {
      require(left.count() == n && right.count() == n)
      def exactPairs(): Array[(Long, Long, Double)] = left.as("a").crossJoin(broadcast(right.as("b")))
        .select(col("a.id").alias("a_id"), col("b.id").alias("b_id"),
          (size(array_intersect(col("a.tokens"), col("b.tokens"))).cast("double") /
            size(array_union(col("a.tokens"), col("b.tokens"))).cast("double")).alias("similarity"))
        .filter(col("similarity") >= threshold - tolerance)
        .as[(Long, Long, Double)].collect()
      def scores(rows: Array[(Long, Long, Double)]): Map[(Long, Long), Double] = {
        val result = rows.map { case (a, b, score) => ((a, b), score) }.toMap
        require(result.size == rows.length, "Duplicate similarity pair")
        result
      }
      val reference = scores(exactPairs())
      require(reference.size.toLong == n && reference.forall { case ((a,b),s) => a == b && math.abs(s - 2.0/3.0) < tolerance }, "Synthetic reference mismatch")
      val exactTimes = (1 to repetitions).map { run =>
        val (rows, seconds) = timed(exactPairs())
        require(scores(rows) == reference)
        timings += (("minhash_exact_retrieve", n, run, seconds))
        seconds
      }
      val vectorStart = System.nanoTime()
      val cv = new CountVectorizer().setInputCol("tokens").setOutputCol("features")
        .setBinary(true).setMinDF(1.0).setVocabSize(262144)
        .fit(left.select("tokens").unionByName(right.select("tokens")))
      require(cv.vocabulary.length.toLong == 10L * n + 2L)
      val lv = cv.transform(left).select("id", "features").persist(StorageLevel.MEMORY_AND_DISK)
      val rv = cv.transform(right).select("id", "features").persist(StorageLevel.MEMORY_AND_DISK)
      try {
        require(lv.count() == n && rv.count() == n)
        val vectorSeconds = (System.nanoTime() - vectorStart) / 1e9
        val (model, fitSeconds) = timed(new MinHashLSH().setInputCol("features").setOutputCol("hashes")
          .setNumHashTables(tables).setSeed(seed.toLong).fit(lv))
        def retrieve(): Array[(Long, Long, Double)] = model.approxSimilarityJoin(lv, rv, 1.0-threshold+tolerance, "distance")
          .select(col("datasetA.id").alias("a_id"), col("datasetB.id").alias("b_id"),
            (lit(1.0)-col("distance")).alias("similarity"))
          .filter(col("similarity") >= threshold - tolerance).as[(Long, Long, Double)].collect()
        val warmMatches = scores(retrieve())
        val lshTimes = (1 to repetitions).map { run =>
          val (rows, seconds) = timed(retrieve())
          require(scores(rows) == warmMatches, "Fixed-seed LSH results changed")
          timings += (("minhash_lsh_retrieve", n, run, seconds))
          seconds
        }
        val tpKeys = reference.keySet.intersect(warmMatches.keySet)
        val tp = tpKeys.size.toLong
        val fp = warmMatches.size.toLong - tp
        val fn = reference.size.toLong - tp
        require(fp == 0L && tpKeys.forall(key => math.abs(reference(key)-warmMatches(key)) < tolerance))
        val precision = if (tp + fp == 0L) Double.NaN else tp.toDouble / (tp + fp)
        val recall = tp.toDouble / n
        val possible = n*n
        val candidates = model.approxSimilarityJoin(lv, rv, 1.0+tolerance, "distance")
          .select(col("datasetA.id"), col("datasetB.id")).distinct().count()
        require(candidates >= warmMatches.size.toLong && candidates <= possible)
        val reduction = 1.0 - candidates.toDouble / possible
        val signatureBytes = 2L * n * tables * 8L
        lshRows += ((n, possible, n, tp, fp, fn, precision, recall, candidates,
          reduction, signatureBytes, median(exactTimes), median(lshTimes), vectorSeconds, fitSeconds))
        println(f"Documents per side=$n%d possible=$possible%d recall=$recall%.4f candidate reduction=$reduction%.4f")
      } finally { lv.unpersist(); rv.unpersist() }
    } finally { left.unpersist(); right.unpersist() }
  }

  val cms = cmsRows.toSeq.toDF("entries", "distinct_keys", "mae", "mean_relative_error", "max_error",
    "exact_estimates", "bound_violations", "error_bound", "exact_payload_bytes", "cms_serialized_bytes",
    "exact_median_seconds", "cms_build_median_seconds", "cms_query_median_seconds")
  val hll = hllRows.toSeq.toDF("entries", "exact_distinct", "estimated_distinct", "absolute_error", "relative_error",
    "exact_payload_bytes", "hll_serialized_bytes", "exact_median_seconds", "hll_median_seconds")
  val lsh = lshRows.toSeq.toDF("documents_per_side", "possible_pairs", "exact_pairs", "tp", "fp", "fn", "precision", "recall",
    "collision_candidates", "candidate_reduction", "signature_payload_bytes", "exact_median_seconds", "lsh_median_seconds",
    "vector_preparation_seconds", "model_fit_seconds")
  val runs = timings.toSeq.toDF("operation", "size_parameter", "run", "seconds")
  println("\nCMS synthetic scalability:")
  cms.orderBy("entries").show(false)
  println("\nHLL synthetic scalability:")
  hll.orderBy("entries").show(false)
  println("\nMinHash synthetic scalability:")
  lsh.orderBy("documents_per_side").show(false)
  val outputs = Seq(("cms", cms, 3L), ("hll", hll, 3L), ("minhash", lsh, 3L), ("timings", runs, 63L))
  outputs.foreach { case (name, df, expected) =>
    require(df.count() == expected, s"Unexpected $name count")
    df.write.mode("overwrite").parquet(s"$output/$name")
    require(spark.read.parquet(s"$output/$name").count() == expected, s"Read-back failed: $name")
  }
  println(s"Output path: $output")
  println("Synthetic Algorithms Scalability Benchmark PASSED!")
}
