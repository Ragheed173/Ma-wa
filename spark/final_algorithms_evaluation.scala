{
  import org.apache.spark.sql.DataFrame
  import org.apache.spark.sql.functions._
  import org.apache.spark.util.sketch.CountMinSketch
  import org.apache.spark.storage.StorageLevel
  import spark.implicits._

  val base = "/runtime/algorithms"
  val out = s"$base/final"
  val eps = 1e-12
  val keys = Seq("incident_id", "report_id")
  val domain = Seq("demolition", "demolished", "displaced", "structures",
    "house", "palestinian", "camp", "jenin", "tulkarm", "shams")
  def load(path: String): DataFrame = spark.read.parquet(s"$base/$path")
  def save(df: DataFrame, name: String): Unit = {
    df.write.mode("overwrite").parquet(s"$out/$name")
  }
  def checkKeys(df: DataFrame, cols: Seq[String], expected: Long): Unit = {
    require(df.count() == expected, s"Wrong row count: ${cols.mkString(",")}")
    require(df.filter(cols.map(k => col(k).isNull).reduce(_ || _)).count() == 0L,
      "Null key")
    require(df.select(cols.map(col): _*).distinct().count() == expected,
      "Duplicate key")
  }

  val matches = load("minhash_lsh/matches")
  val exact = load("exact_jaccard/pairs")
    .filter(col("jaccard_similarity") >= 0.30 - eps)
    .select(col("incident_id"), col("report_id"),
      col("jaccard_similarity").alias("exact_similarity"))
  checkKeys(matches, keys, 13L)
  checkKeys(exact, keys, 13L)
  require(matches.join(exact, keys, "left_anti").count() == 0L, "Unexpected match")
  require(exact.join(matches, keys, "left_anti").count() == 0L, "Missed match")
  require(matches.join(exact, keys).filter(
    col("jaccard_similarity").isNull || isnan(col("jaccard_similarity")) ||
    abs(col("jaccard_similarity") - col("exact_similarity")) > eps).count() == 0L,
    "Score mismatch")
  require(matches.filter(col("date_plausible") === true).count() == 11L)
  require(matches.filter(col("date_plausible") === false).count() == 2L)
  val lshMetrics = load("tuning/minhash/metrics")
    .filter(col("hash_tables") === 16 && col("seed") === 42L &&
      abs(col("similarity_threshold") - 0.30) < eps)
  require(lshMetrics.count() == 1L)
  require(lshMetrics.filter(col("true_positives") === 13L &&
    col("false_positives") === 0L && col("false_negatives") === 0L).count() == 1L)
  val lshStability = load("tuning/minhash/summary")
    .filter(col("hash_tables") === 16 && abs(col("similarity_threshold") - 0.30) < eps)
  require(lshStability.count() == 1L)
  require(lshStability.filter(col("worst_seed_recall") === 1.0).count() == 1L)
  println("Selected MinHash: 13/13 pairs; 11 nonnegative and 2 negative publication lags")
  println("MinHash exact-threshold validation: PASSED")

  val frequencies = load("tuning/cms/frequencies")
    .filter(abs(col("epsilon") - 0.0015) < eps)
  val cmsMetrics = load("tuning/cms/metrics")
    .filter(abs(col("epsilon") - 0.0015) < eps)
  checkKeys(frequencies, Seq("token"), 4496L)
  require(cmsMetrics.count() == 1L)
  val tokens = load("exact_jaccard/demolition_tokens")
    .select(explode(col("demolition_tokens")).alias("token"))
    .filter(col("token").isNotNull && length(col("token")) > 0)
    .persist(StorageLevel.MEMORY_AND_DISK)
  try {
    require(tokens.count() == 112665L)
    val sketch = tokens.stat.countMinSketch("token", 0.0015, 0.99, 42)
    val bytes = sketch.toByteArray()
    val restored = CountMinSketch.readFrom(bytes)
    require(sketch.width() == 1334 && sketch.depth() == 7)
    require(restored.totalCount() == 112665L && bytes.length == 74780)
    val rows = frequencies.select("token", "exact_count", "estimated_count").collect()
    require(rows.forall(r => restored.estimateCount(r.getString(0)) == r.getLong(2)),
      "Selected CMS differs from tuning")
    val actual = tokens.groupBy("token").count().withColumnRenamed("count", "actual")
    require(actual.count() == 4496L)
    require(actual.join(frequencies, Seq("token"), "full_outer")
      .filter(col("actual").isNull || col("exact_count").isNull ||
        col("actual") =!= col("exact_count")).count() == 0L, "Exact frequency mismatch")
    require(frequencies.filter(col("estimated_count") < col("exact_count")).count() == 0L)
    val domainFreq = frequencies.filter(col("token").isin(domain: _*))
    checkKeys(domainFreq, Seq("token"), 10L)
    save(frequencies, "cms_frequencies")
    save(domainFreq, "cms_domain_frequencies")
    save(cmsMetrics, "cms_metrics")
    save(Seq((0.0015, 0.99, 42, sketch.totalCount(), bytes))
      .toDF("epsilon", "confidence", "seed", "total_count", "sketch_bytes"), "cms_sketch")
    val persisted = load("final/cms_sketch").select("sketch_bytes").first().getAs[Array[Byte]](0)
    val decoded = CountMinSketch.readFrom(persisted)
    require(rows.forall(r => decoded.estimateCount(r.getString(0)) == r.getLong(2)))
    println(s"Selected CMS: ${rows.length} frequencies, ${bytes.length} serialized bytes")
    println("CMS rebuild and round-trip validation: PASSED")
  } finally {
    tokens.unpersist()
  }

  val hllMetrics = load("tuning/hll/metrics").filter(col("lg_config_k") === 14)
  val hllSketches = load("tuning/hll/sketches").filter(col("lg_config_k") === 14)
  val hllMerged = load("tuning/hll/merge_metrics").filter(col("lg_config_k") === 14)
  checkKeys(hllMetrics, Seq("scope"), 3L)
  checkKeys(hllSketches, Seq("scope"), 3L)
  require(hllMerged.count() == 1L)
  val expected = Map("demolitions" -> (4496L, 4512L),
    "ocha_reports" -> (1926L, 1930L), "combined" -> (4981L, 4981L))
  val hllRows = hllMetrics.select("scope", "exact_distinct", "estimated_distinct").collect()
  require(hllRows.forall(r => expected.get(r.getString(0)).contains((r.getLong(1), r.getLong(2)))))
  require(hllSketches.filter(expr("hll_sketch_estimate(sketch)") =!= col("estimated_distinct")).count() == 0L)
  require(hllSketches.join(hllMetrics.select(col("scope"), col("estimated_distinct").alias("metric_estimate")), Seq("scope"), "full_outer")
    .filter(col("estimated_distinct").isNull || col("metric_estimate").isNull ||
      col("estimated_distinct") =!= col("metric_estimate")).count() == 0L)
  require(hllMerged.filter(col("merged_estimate") === 4981L &&
    expr("hll_sketch_estimate(sketch)") === 4981L).count() == 1L)
  println("Selected HLL: combined exact=4981, estimated=4981, merged=4981")
  println("HLL validation: PASSED")

  save(matches, "minhash_matches")
  save(lshMetrics, "minhash_metrics")
  save(lshStability, "minhash_stability")
  save(hllMetrics, "hll_metrics")
  save(hllSketches, "hll_sketches")
  save(hllMerged, "hll_merged")
  val manifest = Seq(("minhash_matches",13L), ("minhash_metrics",1L),
    ("minhash_stability",1L), ("cms_frequencies",4496L), ("cms_domain_frequencies",10L),
    ("cms_metrics",1L), ("cms_sketch",1L), ("hll_metrics",3L),
    ("hll_sketches",3L), ("hll_merged",1L))
  manifest.foreach { case (name, n) =>
    require(load(s"final/$name").count() == n, s"Output validation failed: $name")
    println(s"$name: $n rows")
  }
  save(manifest.toDF("dataset", "row_count"), "manifest")
  println(s"Output path: $out")
  println("Final Algorithms Evaluation PASSED!")
}
