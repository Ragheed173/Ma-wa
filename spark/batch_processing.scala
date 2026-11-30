
{
  import org.apache.spark.sql.DataFrame
  import org.apache.spark.sql.functions._

  spark.conf.set("spark.sql.session.timeZone", "UTC")

  val kafkaData = spark.read
    .format("kafka")
    .option("kafka.bootstrap.servers", "kafka:29092")
    .option(
      "subscribe",
      "maawa.demolitions,maawa.protection,maawa.displacement,maawa.reports"
    )
    .option("startingOffsets", "earliest")
    .option("endingOffsets", "latest")
    .load()

  val messages = kafkaData.selectExpr(
    "CAST(key AS STRING) AS kafka_key",
    "CAST(value AS STRING) AS json_data",
    "topic"
  )

  val demolitionSchema = """
    incident_id STRING,
    source STRING,
    event_date STRING,
    governorate STRING,
    gps_coordinates STRING,
    structures_count LONG,
    displaced_count LONG,
    men_displaced LONG,
    women_displaced LONG,
    children_displaced LONG,
    description STRING
  """

  val protectionSchema = """
    incident_id STRING,
    source STRING,
    source_id STRING,
    event_date STRING,
    region STRING,
    camp_name STRING,
    event_context STRING,
    destruction_reports LONG,
    damage_reports LONG,
    is_target_camp BOOLEAN
  """

  val displacementSchema = """
    incident_id STRING,
    source STRING,
    source_id STRING,
    event_id STRING,
    event_name STRING,
    event_date STRING,
    start_date STRING,
    end_date STRING,
    role STRING,
    qualifier STRING,
    displacement_figure LONG,
    displacement_type STRING,
    combined_type STRING,
    location_names STRING,
    location_accuracy STRING,
    location_type STRING,
    latitude DOUBLE,
    longitude DOUBLE,
    description STRING,
    source_names STRING,
    has_camp_mention BOOLEAN,
    is_target_camp BOOLEAN,
    is_recommended BOOLEAN
  """

  val reportSchema = """
    report_id STRING,
    source STRING,
    report_number STRING,
    report_date STRING,
    source_url STRING,
    paragraph_index INTEGER,
    description STRING
  """

  def parseDataset(
      topicName: String,
      schema: String,
      dateColumn: String,
      idColumn: String,
      expectedCount: Long
  ): DataFrame = {

    val df = messages
      .filter(col("topic") === topicName)
      .select(
        col("kafka_key"),
        from_json(
          col("json_data"),
          schema,
          Map("mode" -> "FAILFAST")
        ).alias("payload")
      )
      .select("kafka_key", "payload.*")
      .withColumn(
        dateColumn,
        to_date(col(dateColumn), "yyyy-MM-dd")
      )

    require(
      df.count() == expectedCount,
      s"Unexpected count for $topicName"
    )

    val invalid = df.filter(
      col(idColumn).isNull ||
      col("kafka_key").isNull ||
      col(dateColumn).isNull ||
      (col(idColumn) =!= col("kafka_key"))
    ).count()

    require(
      invalid == 0,
      s"Invalid records found in $topicName"
    )

    println(s"[PASS] $topicName: $expectedCount records")

    df.drop("kafka_key")
  }

  val demolitions = parseDataset(
    "maawa.demolitions",
    demolitionSchema,
    "event_date",
    "incident_id",
    1117
  )

  val protection = parseDataset(
    "maawa.protection",
    protectionSchema,
    "event_date",
    "incident_id",
    2781
  )

  val displacement = parseDataset(
    "maawa.displacement",
    displacementSchema,
    "event_date",
    "incident_id",
    442
  ).withColumn("start_date", to_date(col("start_date")))
   .withColumn("end_date", to_date(col("end_date")))

  val reports = parseDataset(
    "maawa.reports",
    reportSchema,
    "report_date",
    "report_id",
    129
  )

  demolitions.createOrReplaceTempView("demolitions")
  protection.createOrReplaceTempView("protection")
  displacement.createOrReplaceTempView("displacement")
  reports.createOrReplaceTempView("reports")

  println("\nDemolitions Schema:")
  demolitions.printSchema()

  println("\nOverall Demolition Statistics:")

  spark.sql("""
    SELECT
      COUNT(*) AS incident_records,
      SUM(structures_count) AS total_structures,
      SUM(displaced_count) AS total_displaced
    FROM demolitions
  """).show(false)

  println("\nDisplacement by Governorate:")

  spark.sql("""
    SELECT
      governorate,
      COUNT(*) AS incidents,
      SUM(structures_count) AS structures,
      SUM(displaced_count) AS displaced
    FROM demolitions
    GROUP BY governorate
    ORDER BY displaced DESC
  """).show(false)

  println("\nTarget Camp Analysis:")

  spark.sql("""
    SELECT
      camp_name,
      COUNT(*) AS protection_records,
      SUM(destruction_reports) AS destruction_reports,
      SUM(damage_reports) AS damage_reports
    FROM protection
    WHERE is_target_camp = TRUE
    GROUP BY camp_name
    ORDER BY protection_records DESC
  """).show(false)

  println("\nIDMC Records by Role:")

  spark.sql("""
    SELECT
      role,
      COUNT(*) AS records
    FROM displacement
    GROUP BY role
  """).show(false)

  println("\nBatch processing completed successfully!")
}
