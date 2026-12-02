{
  import org.apache.spark.sql.DataFrame
  import org.apache.spark.sql.functions._
  import org.apache.spark.sql.expressions.Window
  import org.apache.spark.storage.StorageLevel
  import com.mongodb.client.MongoClients
  import java.net.URLEncoder

  // Historical snapshot only. Do not run concurrently with a live MongoDB sink.
  spark.conf.set("spark.sql.session.timeZone", "UTC")
  val password = sys.env.getOrElse("MONGO_SPARK_PASSWORD", "")
  require(password.nonEmpty, "MONGO_SPARK_PASSWORD is missing")
  val encoded = URLEncoder.encode(password, "UTF-8").replace("+", "%20")
  val uri = s"mongodb://maawa_spark:$encoded@mongodb:27017/maawa?authSource=maawa"
  val dbName = "maawa"
  val partitioner = "com.mongodb.spark.sql.connector.read.partitioner.SinglePartitionPartitioner"
  case class Spec(name: String, path: String, keys: Seq[String], expected: Long, daily: Boolean = false)
  val f = "/runtime/algorithms/final"
  val a = "/runtime/analytics"
  val specs = Seq(
    Spec("daily_demolitions", "/runtime/demolition_windows", Seq("window_start", "window_end", "governorate"), 863L, true),
    Spec("daily_protection", "/runtime/protection_windows", Seq("window_start", "window_end", "camp_name"), 740L, true),
    Spec("monthly_demolitions", s"$a/monthly_demolitions", Seq("month", "governorate"), 230L),
    Spec("monthly_protection", s"$a/monthly_protection", Seq("month", "camp_name"), 116L),
    Spec("monthly_regional_context", s"$a/monthly_regional_context", Seq("month", "governorate"), 90L),
    Spec("minhash_matches", s"$f/minhash_matches", Seq("incident_id", "report_id"), 13L),
    Spec("minhash_metrics", s"$f/minhash_metrics", Seq("hash_tables", "seed", "similarity_threshold"), 1L),
    Spec("minhash_stability", s"$f/minhash_stability", Seq("hash_tables", "similarity_threshold"), 1L),
    Spec("cms_frequencies", s"$f/cms_frequencies", Seq("token"), 4496L),
    Spec("cms_domain_frequencies", s"$f/cms_domain_frequencies", Seq("token"), 10L),
    Spec("cms_metrics", s"$f/cms_metrics", Seq("epsilon", "confidence", "seed"), 1L),
    Spec("cms_sketch", s"$f/cms_sketch", Seq("epsilon", "confidence", "seed"), 1L),
    Spec("hll_metrics", s"$f/hll_metrics", Seq("scope", "lg_config_k"), 3L),
    Spec("hll_sketches", s"$f/hll_sketches", Seq("scope", "lg_config_k"), 3L),
    Spec("hll_merged", s"$f/hll_merged", Seq("lg_config_k"), 1L),
    Spec("algorithm_manifest", s"$f/manifest", Seq("dataset"), 10L)
  )
  require(specs.size == 16 && specs.map(_.expected).sum == 6579L)
  def source(s: Spec): DataFrame = {
    val raw = spark.read.parquet(s.path)
    require(s.keys.forall(raw.columns.contains), s"Missing source key: ${s.name}")
    if (!s.daily) raw
    else {
      val versionKeys = s.keys :+ "batch_id"
      require(raw.filter(col("batch_id").isNull).take(1).isEmpty, s"Null batch: ${s.name}")
      require(raw.groupBy(versionKeys.map(col): _*).count().filter(col("count") > 1L).take(1).isEmpty,
        s"Duplicate versions: ${s.name}")
      val w = Window.partitionBy(s.keys.map(col): _*).orderBy(col("batch_id").desc)
      raw.withColumn("_latest", row_number().over(w)).filter(col("_latest") === 1).drop("_latest", "batch_id")
    }
  }
  def readMongo(s: Spec, df: DataFrame): DataFrame = {
    spark.read.format("mongodb").schema(df.schema)
      .option("connection.uri", uri).option("database", dbName)
      .option("collection", s.name).option("partitioner", partitioner)
      .load().select(df.columns.map(col): _*)
  }
  def validateSource(s: Spec, df: DataFrame): Unit = {
    require(df.count() == s.expected, s"Source count mismatch: ${s.name}")
    require(df.filter(s.keys.map(k => col(k).isNull).reduce(_ || _)).take(1).isEmpty, s"Null source key: ${s.name}")
    require(df.select(s.keys.map(col): _*).distinct().count() == s.expected, s"Duplicate source key: ${s.name}")
  }
  def checkTotals(df: DataFrame, fields: Seq[String], expected: Seq[Long]): Unit = {
    val row = df.agg(sum(col(fields.head)), fields.tail.map(k => sum(col(k))): _*).first()
    require(fields.indices.forall(i => !row.isNullAt(i) && row.getLong(i) == expected(i)), s"Unexpected totals: ${fields.mkString(",")}")
  }
  val cached = scala.collection.mutable.ArrayBuffer.empty[(Spec, DataFrame)]
  val client = MongoClients.create(uri)
  try {
    val database = client.getDatabase(dbName)
    val existingNames = database.listCollectionNames().into(new java.util.ArrayList[String]())
    // Validate every source and check for stale destination keys before writing anything.
    specs.foreach { s =>
      require(existingNames.contains(s.name), s"Missing initialized collection: ${s.name}")
      val df = source(s).persist(StorageLevel.MEMORY_AND_DISK)
      cached += ((s, df))
      validateSource(s, df)
      val collection = database.getCollection(s.name)
      val indexes = collection.listIndexes().into(new java.util.ArrayList[org.bson.Document]())
      import scala.collection.JavaConverters._
      val index = indexes.asScala.find(_.getString("name") == "uq_business_key")
      require(index.exists(i => java.lang.Boolean.TRUE == i.getBoolean("unique") &&
        i.get("key", classOf[org.bson.Document]).keySet().asScala.toSeq == s.keys), s"Missing or incorrect unique index: ${s.name}")
      val existing = collection.countDocuments()
      require(existing <= s.expected, s"Target contains extra documents: ${s.name}")
      if (existing > 0L) {
        val keyFrame = df.select(s.keys.map(col): _*)
        val targetKeys = readMongo(s, keyFrame)
        require(targetKeys.join(keyFrame, s.keys, "left_anti").take(1).isEmpty,
          s"Unexpected existing destination keys: ${s.name}; stop and inspect")
      }
      println(s"Preflight ${s.name}: ${s.expected} source rows, $existing existing documents, keys OK")
    }
    val sources = cached.map { case (s, df) => s.name -> df }.toMap
    Seq("daily_demolitions", "monthly_demolitions").foreach(n =>
      checkTotals(sources(n), Seq("incident_records", "total_structures", "total_displaced"), Seq(1117L, 3588L, 6384L)))
    checkTotals(sources("daily_protection"), Seq("protection_records", "total_destruction_reports", "total_damage_reports", "unknown_destruction_records"), Seq(1064L, 4L, 403L, 0L))
    checkTotals(sources("monthly_protection"), Seq("protection_records", "destruction_reports", "damage_reports", "unknown_destruction_records"), Seq(1064L, 4L, 403L, 0L))
    println("All source preflight checks PASSED")

    def upsert(s: Spec, df: DataFrame): Unit = {
      df.write.format("mongodb").mode("append")
        .option("connection.uri", uri).option("database", dbName)
        .option("collection", s.name).option("operationType", "replace")
        .option("idFieldList", s.keys.mkString(","))
        .option("upsertDocument", "true").option("ignoreNullValues", "false")
        .save()
    }
    def verify(s: Spec, df: DataFrame): Unit = {
      val n = database.getCollection(s.name).countDocuments()
      require(n == s.expected, s"Mongo count mismatch: ${s.name}: $n")
      val actual = readMongo(s, df).persist(StorageLevel.MEMORY_AND_DISK)
      try {
        require(actual.count() == s.expected, s"Read-back count mismatch: ${s.name}")
        require(df.exceptAll(actual).take(1).isEmpty && actual.exceptAll(df).take(1).isEmpty,
          s"Read-back content mismatch: ${s.name}")
      } finally actual.unpersist()
    }
    cached.foreach { case (s, df) =>
      upsert(s, df)
      verify(s, df)
      println(s"Loaded ${s.name}: ${s.expected} documents; full read-back PASSED")
    }
    // Test idempotence on all compound keys, including dates and binary sketches.
    cached.foreach { case (s, df) =>
      upsert(s, df)
      verify(s, df)
      println(s"Replay ${s.name}: ${s.expected} documents; no duplicates, same content")
    }
    val total = specs.map(s => database.getCollection(s.name).countDocuments()).sum
    require(total == 6579L)
    println(s"Verified collections: ${specs.size}")
    println(s"Verified total documents: $total")
    println("Historical MongoDB Snapshot Loading and Replay PASSED!")
  } finally {
    cached.foreach { case (_, df) => df.unpersist() }
    client.close()
  }
}
