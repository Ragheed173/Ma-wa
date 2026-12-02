
{
  import org.apache.spark.sql.functions._
  import org.apache.spark.ml.feature.CountVectorizer
  import org.apache.spark.ml.feature.MinHashLSH
  import org.apache.spark.storage.StorageLevel

  import spark.implicits._

  val baselinePath =
    "/runtime/algorithms/exact_jaccard"

  val outputPath =
    "/runtime/algorithms/minhash_lsh"

  val similarityThreshold = 0.30
  val distanceThreshold = 1.0 - similarityThreshold

  val numHashTables = 16
  val seed = 42L
  val epsilon = 1e-12

  val keys = Seq("incident_id", "report_id")

  val startTime = System.nanoTime()

  println("\nMinHash LSH Configuration:")

  println(s"Similarity threshold: $similarityThreshold")
  println(s"Distance threshold: $distanceThreshold")
  println(s"Hash tables: $numHashTables")
  println(s"Random seed: $seed")

  val demolitions = spark.read
    .parquet(s"$baselinePath/demolition_tokens")
    .withColumnRenamed("demolition_tokens", "tokens")
    .cache()

  val reports = spark.read
    .parquet(s"$baselinePath/report_tokens")
    .withColumnRenamed("report_tokens", "tokens")
    .cache()

  val demolitionCount = demolitions.count()
  val reportCount = reports.count()

  require(demolitionCount == 1113)
  require(reportCount == 129)

  val totalPossiblePairs =
    demolitionCount * reportCount

  println("\nInput datasets:")

  println(s"Demolitions: $demolitionCount")
  println(s"Reports: $reportCount")
  println(s"Possible pairs: $totalPossiblePairs")

  val corpus = demolitions
    .select("tokens")
    .unionByName(
      reports.select("tokens")
    )

  val uniqueTokenCount = corpus
    .select(
      explode(col("tokens")).alias("token")
    )
    .distinct()
    .count()

  val vectorizer = new CountVectorizer()
    .setInputCol("tokens")
    .setOutputCol("features")
    .setVocabSize(262144)
    .setMinDF(1.0)
    .setMinTF(1.0)
    .setBinary(true)

  val vectorizerModel = vectorizer.fit(corpus)

  val vocabularySize =
    vectorizerModel.vocabulary.length

  require(
    vocabularySize.toLong == uniqueTokenCount,
    "Vocabulary lost tokens"
  )

  println("\nVocabulary statistics:")

  println(s"Unique tokens: $uniqueTokenCount")
  println(s"Vocabulary size: $vocabularySize")

  val demolitionVectors = vectorizerModel
    .transform(demolitions)
    .select("incident_id", "features")
    .cache()

  val reportVectors = vectorizerModel
    .transform(reports)
    .select("report_id", "features")
    .cache()

  require(demolitionVectors.count() == demolitionCount)
  require(reportVectors.count() == reportCount)

  println("\nExample demolition vector:")

  demolitionVectors.show(1, false)

  val minHash = new MinHashLSH()
    .setInputCol("features")
    .setOutputCol("hashes")
    .setNumHashTables(numHashTables)
    .setSeed(seed)

  val model = minHash.fit(
    demolitionVectors
  )

  println("\nMinHash LSH model created")

  println("\nExample MinHash signatures:")

  model.transform(demolitionVectors)
    .select("incident_id", "hashes")
    .show(1, false)

  val preparationSeconds =
    (System.nanoTime() - startTime) / 1e9

  val joinStart = System.nanoTime()

  val matches = model.approxSimilarityJoin(
      demolitionVectors,
      reportVectors,
      distanceThreshold + epsilon,
      "jaccard_distance"
    )
    .select(
      col("datasetA.incident_id").alias("incident_id"),
      col("datasetB.report_id").alias("report_id"),
      col("jaccard_distance")
    )
    .withColumn(
      "jaccard_similarity",
      lit(1.0) - col("jaccard_distance")
    )
    .filter(
      col("jaccard_similarity") >=
      similarityThreshold - epsilon
    )
    .persist(StorageLevel.MEMORY_AND_DISK)

  val retrievedCount = matches.count()

  val joinSeconds =
    (System.nanoTime() - joinStart) / 1e9

  val duplicatePairs =
    retrievedCount -
    matches.select(keys.map(col): _*)
      .distinct()
      .count()

  require(duplicatePairs == 0)

  println("\nMinHash LSH results:")

  println(s"Retrieved pairs: $retrievedCount")
  println(s"Duplicate pairs: $duplicatePairs")

  val exactMatches = spark.read
    .parquet(s"$baselinePath/pairs")
    .filter(
      col("jaccard_similarity") >=
      similarityThreshold - epsilon
    )
    .select(
      col("incident_id"),
      col("report_id"),
      col("jaccard_similarity")
        .alias("exact_similarity")
    )
    .cache()

  val exactCount = exactMatches.count()

  require(exactCount == 13)

  println(s"Exact reference pairs: $exactCount")

  val trueMatches = matches.join(
    exactMatches,
    keys,
    "inner"
  ).cache()

  val falsePositives = matches.join(
    exactMatches,
    keys,
    "left_anti"
  )

  val falseNegatives = exactMatches.join(
    matches,
    keys,
    "left_anti"
  )

  val tp = trueMatches.count()
  val fp = falsePositives.count()
  val fn = falseNegatives.count()

  val tn =
    totalPossiblePairs - tp - fp - fn

  require(tp + fp == retrievedCount)
  require(tp + fn == exactCount)
  require(tn >= 0)

  val precision =
    if (tp + fp > 0)
      tp.toDouble / (tp + fp)
    else Double.NaN

  val recall =
    if (tp + fn > 0)
      tp.toDouble / (tp + fn)
    else Double.NaN

  val f1 =
    if (2L * tp + fp + fn > 0)
      2.0 * tp / (2L * tp + fp + fn)
    else Double.NaN

  println("\nEvaluation metrics:")

  println(s"True positives: $tp")
  println(s"False positives: $fp")
  println(s"False negatives: $fn")
  println(s"True negatives: $tn")

  println(f"Precision: $precision%.6f")
  println(f"Recall: $recall%.6f")
  println(f"F1 Score: $f1%.6f")

  val errors = trueMatches.withColumn(
    "absolute_error",
    abs(
      col("jaccard_similarity") -
      col("exact_similarity")
    )
  )

  println("\nSimilarity score errors:")

  errors.agg(
    avg("absolute_error").alias("mean_absolute_error"),
    max("absolute_error").alias("max_absolute_error")
  ).show(false)

  require(
    errors.filter(
      col("absolute_error") > epsilon
    ).count() == 0,
    "Unexpected similarity score difference"
  )

  val enrichedMatches = matches
    .join(
      demolitions.select(
        "incident_id",
        "event_date",
        "governorate"
      ),
      Seq("incident_id")
    )
    .join(
      reports.select(
        "report_id",
        "report_number",
        "report_date",
        "source_url"
      ),
      Seq("report_id")
    )
    .withColumn(
      "publication_lag_days",
      datediff(
        to_date(col("report_date")),
        to_date(col("event_date"))
      )
    )
    .withColumn(
      "date_plausible",
      col("publication_lag_days") >= 0
    )
    .withColumn(
      "review_status",
      lit("unverified")
    )

  println("\nRetrieved candidate pairs:")

  enrichedMatches.orderBy(
    col("jaccard_similarity").desc,
    col("incident_id"),
    col("report_id")
  ).select(
    col("event_date"),
    col("governorate"),
    col("report_number"),
    col("report_date"),
    round(
      col("jaccard_similarity"),
      4
    ).alias("similarity"),
    col("publication_lag_days"),
    col("date_plausible")
  ).show(30, false)

  println("\nMissed exact reference pairs:")

  falseNegatives
    .orderBy(col("exact_similarity").desc)
    .show(30, false)


  enrichedMatches.write
    .mode("overwrite")
    .parquet(s"$outputPath/matches")

  falsePositives.write
    .mode("overwrite")
    .parquet(s"$outputPath/false_positives")

  falseNegatives.write
    .mode("overwrite")
    .parquet(s"$outputPath/false_negatives")

  vectorizerModel.write
    .overwrite()
    .save(s"$outputPath/vectorizer_model")

  model.write
    .overwrite()
    .save(s"$outputPath/minhash_model")

  Seq((
    numHashTables,
    seed,
    similarityThreshold,
    totalPossiblePairs,
    exactCount,
    retrievedCount,
    tp,
    fp,
    fn,
    tn,
    precision,
    recall,
    f1,
    preparationSeconds,
    joinSeconds
  )).toDF(
    "hash_tables",
    "seed",
    "similarity_threshold",
    "possible_pairs",
    "exact_pairs",
    "retrieved_pairs",
    "true_positives",
    "false_positives",
    "false_negatives",
    "true_negatives",
    "precision",
    "recall",
    "f1_score",
    "preparation_seconds",
    "join_seconds"
  ).write
    .mode("overwrite")
    .parquet(s"$outputPath/metrics")

  val totalSeconds =
    (System.nanoTime() - startTime) / 1e9

  println("\nPerformance summary:")

  println(f"Preparation: $preparationSeconds%.4f sec")
  println(f"Similarity join: $joinSeconds%.4f sec")
  println(f"Total runtime: $totalSeconds%.4f sec")

  println(s"Output path: $outputPath")

  trueMatches.unpersist()
  exactMatches.unpersist()
  matches.unpersist()
  demolitionVectors.unpersist()
  reportVectors.unpersist()
  demolitions.unpersist()
  reports.unpersist()

  println("\nMinHash LSH Evaluation COMPLETED!")
}
