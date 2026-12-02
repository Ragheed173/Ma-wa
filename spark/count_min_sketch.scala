{
  import org.apache.spark.sql.functions._
  import org.apache.spark.storage.StorageLevel
  import org.apache.spark.util.sketch.CountMinSketch
  import java.nio.charset.StandardCharsets
  import spark.implicits._

  val inputPath = "/runtime/algorithms/exact_jaccard/demolition_tokens"
  val outputPath = "/runtime/algorithms/count_min_sketch"
  val epsilon = 0.01
  val confidence = 0.99
  val seed = 42
  val startTime = System.nanoTime()

  println(s"\nCMS configuration: epsilon=$epsilon, confidence=$confidence, seed=$seed")
  val documents = spark.read.parquet(inputPath)
  val documentCount = documents.count()
  require(documentCount == 1113, "Unexpected document count")

  val tokens = documents
    .select(explode(col("demolition_tokens")).alias("token"))
    .filter(col("token").isNotNull && length(col("token")) > 0)
    .persist(StorageLevel.MEMORY_AND_DISK)

  try {
    val totalTokens = tokens.count()
    require(totalTokens > 0)
    println(s"Documents: $documentCount")
    println(s"Total token entries: $totalTokens")

    val exactStart = System.nanoTime()
    val exactRows = tokens.groupBy("token").agg(count("*").alias("exact_count")).collect()
    val exactSeconds = (System.nanoTime() - exactStart) / 1e9
    val exactCounts = exactRows.map(r => (r.getAs[String]("token"), r.getAs[Long]("exact_count")))
    val uniqueTokens = exactCounts.length
    require(exactCounts.map(_._2).sum == totalTokens)
    println(s"Unique tokens: $uniqueTokens")

    val cmsStart = System.nanoTime()
    val sketch = tokens.stat.countMinSketch("token", epsilon, confidence, seed)
    val cmsSeconds = (System.nanoTime() - cmsStart) / 1e9
    require(sketch.totalCount() == totalTokens)
    println(s"Width: ${sketch.width()}")
    println(s"Depth: ${sketch.depth()}")
    println(s"Total count: ${sketch.totalCount()}")
    println(s"Configured relative error: ${sketch.relativeError()}")
    println(s"Configured confidence: ${sketch.confidence()}")

    val errorBound = epsilon * totalTokens.toDouble
    val queryStart = System.nanoTime()
    val comparisonRows = exactCounts.map { case (token, exactCount) =>
      val estimatedCount = sketch.estimateCount(token)
      val absoluteError = math.abs(estimatedCount - exactCount)
      val relativeError = absoluteError.toDouble / exactCount.toDouble
      (token, exactCount, estimatedCount, absoluteError, relativeError,
        estimatedCount < exactCount, absoluteError.toDouble <= errorBound)
    }
    val querySeconds = (System.nanoTime() - queryStart) / 1e9
    val comparison = comparisonRows.toSeq.toDF(
      "token", "exact_count", "estimated_count", "absolute_error",
      "relative_error", "underestimated", "within_error_bound"
    )

    val underestimated = comparisonRows.count(_._6).toLong
    val exactEstimates = comparisonRows.count(_._4 == 0L).toLong
    val overestimated = comparisonRows.count(r => r._3 > r._2).toLong
    val boundViolations = comparisonRows.count(r => !r._7).toLong
    require(underestimated == 0L, "CMS underestimated a positive count")
    require(exactEstimates + overestimated == uniqueTokens.toLong)

    val errorSummary = comparison.agg(
      avg("absolute_error").alias("mean_absolute_error"),
      max("absolute_error").alias("max_absolute_error"),
      avg("relative_error").alias("mean_relative_error"),
      max("relative_error").alias("max_relative_error"),
      sqrt(avg(pow(col("absolute_error").cast("double"), 2.0))).alias("rmse")
    )
    println("\nError evaluation:")
    println(s"Exact estimates: $exactEstimates")
    println(s"Overestimated: $overestimated")
    println(s"Underestimated: $underestimated")
    println(s"Error bound violations: $boundViolations")
    println(f"Theoretical error bound: $errorBound%.4f")
    errorSummary.show(false)

    println("\nTop 20 exact document frequencies:")
    comparison.select("token", "exact_count", "estimated_count", "absolute_error")
      .orderBy(col("exact_count").desc, col("token")).show(20, false)
    println("\nDomain-specific token estimates:")
    comparison.filter(col("token").isin("jenin", "tulkarm", "demolition", "demolished",
      "displaced", "structures", "camp", "house", "palestinian", "shams"))
      .orderBy(col("exact_count").desc, col("token")).show(20, false)

    val sketchBytes = sketch.toByteArray()
    val serializedSketchBytes = sketchBytes.length.toLong
    val counterTableBytes = sketch.width().toLong * sketch.depth().toLong * 8L
    val exactPayloadBytes = 4L + exactCounts.map { case (token, _) =>
      4L + token.getBytes(StandardCharsets.UTF_8).length.toLong + 8L
    }.sum
    val storageRatio = exactPayloadBytes.toDouble / serializedSketchBytes.toDouble
    println("\nStorage comparison (not JVM heap measurement):")
    println(s"Exact binary payload bytes: $exactPayloadBytes")
    println(s"CMS counter table bytes: $counterTableBytes")
    println(s"CMS serialized bytes: $serializedSketchBytes")
    println(f"Exact/CMS storage ratio: $storageRatio%.4f")

    val restoredSketch = CountMinSketch.readFrom(sketchBytes)
    require(restoredSketch.totalCount() == totalTokens)
    require(exactCounts.forall { case (token, _) =>
      restoredSketch.estimateCount(token) == sketch.estimateCount(token)
    })
    println("Sketch serialization test: PASSED")

    comparison.write.mode("overwrite").parquet(s"$outputPath/frequencies")
    errorSummary.write.mode("overwrite").parquet(s"$outputPath/error_summary")
    Seq((epsilon, confidence, seed, documentCount, totalTokens, uniqueTokens,
      sketch.width(), sketch.depth(), exactEstimates, overestimated, underestimated,
      boundViolations, exactSeconds, cmsSeconds, querySeconds, exactPayloadBytes,
      serializedSketchBytes, storageRatio)).toDF(
      "epsilon", "confidence", "seed", "document_count", "total_token_entries",
      "unique_tokens", "width", "depth", "exact_estimates", "overestimated",
      "underestimated", "bound_violations", "exact_seconds", "cms_seconds",
      "query_seconds", "exact_payload_bytes", "cms_serialized_bytes", "storage_ratio"
    ).write.mode("overwrite").parquet(s"$outputPath/metrics")
    Seq(Tuple1(sketchBytes)).toDF("sketch_bytes")
      .write.mode("overwrite").parquet(s"$outputPath/sketch")

    require(spark.read.parquet(s"$outputPath/frequencies").count() == uniqueTokens.toLong)
    require(spark.read.parquet(s"$outputPath/metrics").count() == 1L)
    require(spark.read.parquet(s"$outputPath/sketch").count() == 1L)
    val totalSeconds = (System.nanoTime() - startTime) / 1e9
    println("\nPerformance summary:")
    println(f"Exact counting: $exactSeconds%.4f sec")
    println(f"CMS construction: $cmsSeconds%.4f sec")
    println(f"CMS queries: $querySeconds%.4f sec")
    println(f"Total runtime: $totalSeconds%.4f sec")
    println(s"Output path: $outputPath")
    println("\nCount-Min Sketch Evaluation COMPLETED!")
  } finally {
    tokens.unpersist()
  }
}
