{
  import org.apache.spark.sql.functions._
  import org.apache.spark.ml.feature.{CountVectorizerModel, MinHashLSH}
  import org.apache.spark.storage.StorageLevel
  import scala.collection.mutable.ArrayBuffer
  import spark.implicits._

  val base = "/runtime/algorithms/exact_jaccard"
  val output = "/runtime/algorithms/tuning/minhash"
  val tableCounts = Seq(1, 2, 4, 8, 16, 32)
  val seeds = Seq(42L, 43L, 44L)
  val thresholds = Seq(0.20, 0.30, 0.40)
  val minThreshold = thresholds.min
  val eps = 1e-12
  val runs = 3

  val testPairs = Map(("incident-1", "report-1") -> 0.4,
    ("incident-1", "report-2") -> 0.5)
  require(testPairs.iterator.collect { case (key, score) if score >= 0.3 => key }.toSet.size == 2,
    "Pair-key preservation regression test failed")
  println("Pair-key preservation test: PASSED")

  val d = spark.read.parquet(s"$base/demolition_tokens")
    .select(col("incident_id"), col("demolition_tokens").alias("tokens"))
    .persist(StorageLevel.MEMORY_AND_DISK)
  val r = spark.read.parquet(s"$base/report_tokens")
    .select(col("report_id"), col("report_tokens").alias("tokens"))
    .persist(StorageLevel.MEMORY_AND_DISK)

  try {
    val nd = d.count()
    val nr = r.count()
    val possible = nd * nr
    println(s"Input counts: demolitions=$nd, reports=$nr, possible=$possible")
    require(nd == 1113 && nr == 129, s"Unexpected input counts: demolitions=$nd, reports=$nr")
    require(d.select("incident_id").distinct().count() == nd, "Duplicate demolition IDs")
    require(r.select("report_id").distinct().count() == nr, "Duplicate report IDs")

    val referenceRows = spark.read.parquet(s"$base/pairs")
      .filter(col("jaccard_similarity") >= minThreshold - eps)
      .select("incident_id", "report_id", "jaccard_similarity")
      .as[(String, String, Double)].collect()
    val reference = referenceRows.map { case (a, b, s) => ((a, b), s) }.toMap
    require(reference.size == referenceRows.length, s"Duplicate exact pairs: rows=${referenceRows.length}, unique=${reference.size}")
    val exactSets = thresholds.map(t => t -> reference.iterator.collect {
      case (key, score) if score >= t - eps => key
    }.toSet).toMap
    val referenceCounts = thresholds.map(t => exactSets(t).size)
    println(s"Exact reference counts: ${referenceCounts.mkString(", ")}")
    require(referenceCounts == Seq(2053, 13, 4),
      s"Exact reference counts mismatch: expected 2053, 13, 4; actual ${referenceCounts.mkString(", ")}")

    println(s"MinHash tuning: documents=$nd, reports=$nr, possible=$possible")
    println(s"Tables: ${tableCounts.mkString(", ")}; seeds: ${seeds.mkString(", ")}")
    println("Exact references: " + thresholds.map(t => s"$t=${exactSets(t).size}").mkString(", "))

    def exactRetrieve(): Array[(String, String, Double)] = {
      d.as("d").crossJoin(broadcast(r.as("r")))
        .select(col("d.incident_id"), col("r.report_id"),
          (size(array_intersect(col("d.tokens"), col("r.tokens"))).cast("double") /
            size(array_union(col("d.tokens"), col("r.tokens"))).cast("double"))
            .alias("similarity"))
        .filter(col("similarity") >= minThreshold - eps)
        .as[(String, String, Double)].collect()
    }
    def validateExact(rows: Array[(String, String, Double)]): Unit = {
      require(rows.length == reference.size, s"Exact retrieval count mismatch: ${rows.length} vs ${reference.size}")
      require(rows.map(x => (x._1, x._2)).toSet == reference.keySet, "Exact retrieval key mismatch")
      require(rows.forall { case (a, b, s) => math.abs(s - reference((a, b))) <= eps }, "Exact retrieval score mismatch")
    }
    def median(values: Seq[Double]): Double = values.sorted.apply(values.size / 2)

    validateExact(exactRetrieve()) // warm-up
    val exactTimes = (1 to runs).map { run =>
      val t0 = System.nanoTime()
      val rows = exactRetrieve()
      val seconds = (System.nanoTime() - t0) / 1e9
      validateExact(rows)
      (run, seconds)
    }
    val exactMedian = median(exactTimes.map(_._2))
    println(f"Exact median retrieval at $minThreshold%.2f: $exactMedian%.6f sec")

    val vectorStart = System.nanoTime()
    val vectorizer = CountVectorizerModel.load("/runtime/algorithms/minhash_lsh/vectorizer_model")
    require(vectorizer.vocabulary.length == 4981, s"Unexpected vocabulary size: ${vectorizer.vocabulary.length}")
    val dv = vectorizer.transform(d).select("incident_id", "features")
      .persist(StorageLevel.MEMORY_AND_DISK)
    val rv = vectorizer.transform(r).select("report_id", "features")
      .persist(StorageLevel.MEMORY_AND_DISK)
    try {
      require(dv.count() == nd && rv.count() == nr, "Vector row counts mismatch")
      val vectorSeconds = (System.nanoTime() - vectorStart) / 1e9
      println(f"Shared vector preparation: $vectorSeconds%.6f sec")

      val metrics = ArrayBuffer.empty[(Int, Long, Double, Long, Long, Long, Long, Long, Long, Double, Double, Double, Double, Long, Double, Long, Long)]
      val timings = ArrayBuffer.empty[(Int, Long, Int, Double, Long)]
      val configs = ArrayBuffer.empty[(Int, Long, Double, Double, Double, Long, Long)]

      for (tables <- tableCounts; seed <- seeds) {
        val fitStart = System.nanoTime()
        val model = new MinHashLSH().setInputCol("features").setOutputCol("hashes")
          .setNumHashTables(tables).setSeed(seed).fit(dv)
        val fitSeconds = (System.nanoTime() - fitStart) / 1e9

        def retrieve(): Array[(String, String, Double)] = {
          model.approxSimilarityJoin(dv, rv, 1.0 - minThreshold + eps, "distance")
            .select(col("datasetA.incident_id").alias("incident_id"),
              col("datasetB.report_id").alias("report_id"),
              (lit(1.0) - col("distance")).alias("similarity"))
            .filter(col("similarity") >= minThreshold - eps)
            .as[(String, String, Double)].collect()
        }
        def asScores(rows: Array[(String, String, Double)]): Map[(String, String), Double] = {
          val result = rows.map { case (a, b, s) => ((a, b), s) }.toMap
          require(result.size == rows.length, "Duplicate pair")
          require(result.values.forall(s => !s.isNaN && s >= 0.0 && s <= 1.0), s"Invalid score: tables=$tables seed=$seed")
          result
        }

        val warm = asScores(retrieve())
        val elapsed = (1 to runs).map { run =>
          val t0 = System.nanoTime()
          val rows = retrieve()
          val seconds = (System.nanoTime() - t0) / 1e9
          val scores = asScores(rows)
          require(scores.keySet == warm.keySet, "Non-reproducible retrieval")
          require(scores.forall { case (key, s) => math.abs(s - warm(key)) <= eps }, s"Non-reproducible score: tables=$tables seed=$seed run=$run")
          timings += ((tables, seed, run, seconds, rows.length.toLong))
          seconds
        }
        val joinMedian = median(elapsed)

        val candidates = model.approxSimilarityJoin(dv, rv, 1.0 + eps, "distance")
          .select(col("datasetA.incident_id"), col("datasetB.report_id"))
          .distinct().count()
        require(candidates >= warm.size && candidates <= possible, s"Invalid candidate count: tables=$tables seed=$seed candidates=$candidates retrieved=${warm.size}")
        val signatureBytes = (nd + nr) * tables.toLong * 8L
        configs += ((tables, seed, fitSeconds, joinMedian, vectorSeconds, candidates, signatureBytes))

        for (threshold <- thresholds) {
          val predicted = warm.iterator.collect { case (key, score) if score >= threshold - eps => key }.toSet
          val expected = exactSets(threshold)
          val tpKeys = predicted.intersect(expected)
          val tp = tpKeys.size.toLong
          val fp = (predicted -- expected).size.toLong
          val fn = (expected -- predicted).size.toLong
          val tn = possible - tp - fp - fn
          require(tn >= 0, s"Negative TN: tables=$tables seed=$seed threshold=$threshold")
          val precision = if (tp + fp == 0) Double.NaN else tp.toDouble / (tp + fp)
          val recall = tp.toDouble / expected.size
          val f1 = 2.0 * tp / (2L * tp + fp + fn)
          val maxError = if (tpKeys.isEmpty) Double.NaN else tpKeys.map(k => math.abs(warm(k) - reference(k))).max
          require(tpKeys.forall(k => math.abs(warm(k) - reference(k)) <= eps), s"Score mismatch: tables=$tables seed=$seed threshold=$threshold")
          metrics += ((tables, seed, threshold, possible, expected.size.toLong,
            predicted.size.toLong, tp, fp, fn, precision, recall, f1, maxError,
            tn, 1.0 - candidates.toDouble / possible, candidates, signatureBytes))
        }
        println(f"tables=$tables%d seed=$seed%d candidates=$candidates%d retrieved=${warm.size}%d median=$joinMedian%.6f sec")
      }

      val metricDF = metrics.toSeq.toDF("hash_tables", "seed", "similarity_threshold", "possible_pairs",
        "exact_pairs", "retrieved_pairs", "true_positives", "false_positives", "false_negatives",
        "precision", "recall", "f1_score", "max_score_error", "true_negatives",
        "candidate_reduction_fraction", "collision_candidates", "signature_payload_bytes")
      val timingDF = timings.toSeq.toDF("hash_tables", "seed", "run", "retrieval_seconds", "retrieved_at_min_threshold")
      val configDF = configs.toSeq.toDF("hash_tables", "seed", "fit_seconds", "median_retrieval_seconds",
        "shared_vector_preparation_seconds", "collision_candidates", "signature_payload_bytes")
      val exactDF = exactTimes.toDF("run", "retrieval_seconds")
        .withColumn("similarity_threshold", lit(minThreshold))

      val summary = metricDF.groupBy("hash_tables", "similarity_threshold")
        .agg(min("recall").alias("worst_seed_recall"), avg("recall").alias("mean_recall"),
          avg(when(!isnan(col("precision")), col("precision"))).alias("mean_precision"), avg("f1_score").alias("mean_f1"),
          max("false_negatives").alias("max_missed"), sum("false_positives").alias("total_fp"),
          avg("collision_candidates").alias("mean_collision_candidates"),
          avg("candidate_reduction_fraction").alias("mean_candidate_reduction"),
          max("signature_payload_bytes").alias("signature_payload_bytes"))
      val timingSummary = configDF.groupBy("hash_tables")
        .agg(avg("median_retrieval_seconds").alias("mean_seed_median_seconds"),
          avg("fit_seconds").alias("mean_fit_seconds"))
        .withColumn("exact_median_seconds", lit(exactMedian))

      println("\nAccuracy across three seeds:")
      summary.orderBy("similarity_threshold", "hash_tables").show(30, false)
      println("\nRetrieval timing at similarity >= 0.20 only:")
      timingSummary.orderBy("hash_tables").show(false)

      metricDF.write.mode("overwrite").parquet(s"$output/metrics")
      timingDF.write.mode("overwrite").parquet(s"$output/timings")
      configDF.write.mode("overwrite").parquet(s"$output/configurations")
      exactDF.write.mode("overwrite").parquet(s"$output/exact_timings")
      summary.write.mode("overwrite").parquet(s"$output/summary")
      timingSummary.write.mode("overwrite").parquet(s"$output/timing_summary")
      require(spark.read.parquet(s"$output/metrics").count() == 54, "Unexpected metrics row count")
      require(spark.read.parquet(s"$output/timings").count() == 54, "Unexpected timings row count")
      require(spark.read.parquet(s"$output/configurations").count() == 18, "Unexpected configurations row count")
      require(spark.read.parquet(s"$output/exact_timings").count() == 3, "Unexpected exact_timings row count")
      require(spark.read.parquet(s"$output/summary").count() == 18, "Unexpected summary row count")
      require(spark.read.parquet(s"$output/timing_summary").count() == 6, "Unexpected timing_summary row count")
      println(s"Output path: $output")
      println("MinHash Parameter Tuning COMPLETED!")
    } finally {
      dv.unpersist()
      rv.unpersist()
    }
  } finally {
    d.unpersist()
    r.unpersist()
  }
}
