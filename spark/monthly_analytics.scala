
{
  import org.apache.spark.sql.DataFrame
  import org.apache.spark.sql.functions._
  import org.apache.spark.sql.expressions.Window

  spark.conf.set("spark.sql.session.timeZone", "UTC")

  def readLatestWindows(
      path: String,
      locationColumn: String
  ): DataFrame = {

    val updates = spark.read.parquet(path)

    val latestWindow = Window
      .partitionBy(
        "window_start",
        "window_end",
        locationColumn
      )
      .orderBy(col("batch_id").desc)

    updates
      .withColumn(
        "row_number",
        row_number().over(latestWindow)
      )
      .filter(col("row_number") === 1)
      .drop("row_number", "batch_id")
  }

  val demolitions = readLatestWindows(
    "/runtime/demolition_windows",
    "governorate"
  )

  val protection = readLatestWindows(
    "/runtime/protection_windows",
    "camp_name"
  )

  println("Demolition daily windows: " + demolitions.count())
  println("Protection daily windows: " + protection.count())

  demolitions.createOrReplaceTempView(
    "daily_demolitions"
  )

  protection.createOrReplaceTempView(
    "daily_protection"
  )

  val monthlyDemolitions = spark.sql("""
    SELECT
      DATE_FORMAT(window_start, 'yyyy-MM') AS month,
      governorate,
      SUM(incident_records) AS incident_records,
      SUM(total_structures) AS total_structures,
      SUM(total_displaced) AS total_displaced
    FROM daily_demolitions
    GROUP BY
      DATE_FORMAT(window_start, 'yyyy-MM'),
      governorate
    ORDER BY month, governorate
  """)

  println("\nMonthly Demolition Statistics:")

  monthlyDemolitions.show(20, false)

  val monthlyProtection = spark.sql("""
    SELECT
      DATE_FORMAT(window_start, 'yyyy-MM') AS month,
      camp_name,
      SUM(protection_records) AS protection_records,
      SUM(total_destruction_reports) AS destruction_reports,
      SUM(total_damage_reports) AS damage_reports,
      SUM(unknown_destruction_records)
        AS unknown_destruction_records
    FROM daily_protection
    GROUP BY
      DATE_FORMAT(window_start, 'yyyy-MM'),
      camp_name
    ORDER BY month, camp_name
  """)

  println("\nMonthly Protection Statistics:")

  monthlyProtection.show(20, false)

  monthlyDemolitions.createOrReplaceTempView(
    "monthly_demolitions"
  )

  monthlyProtection.createOrReplaceTempView(
    "monthly_protection"
  )

  import spark.implicits._

  val campMapping = Seq(
    ("Jenin Camp", "Jenin"),
    ("Tulkarm Camp", "Tulkarm"),
    ("Nur Shams Camp", "Tulkarm")
  ).toDF("camp_name", "governorate")

  campMapping.createOrReplaceTempView("camp_mapping")

  val governorateProtection = spark.sql("""
    SELECT
      p.month,
      m.governorate,
      SUM(p.protection_records) AS protection_records,
      SUM(p.destruction_reports) AS destruction_reports,
      SUM(p.damage_reports) AS damage_reports
    FROM monthly_protection p
    INNER JOIN camp_mapping m
      ON p.camp_name = m.camp_name
    GROUP BY p.month, m.governorate
  """)

  governorateProtection.createOrReplaceTempView(
    "governorate_protection"
  )

  val monthlyRegionalContext = spark.sql("""
    SELECT
      COALESCE(d.month, p.month) AS month,
      COALESCE(d.governorate, p.governorate)
        AS governorate,

      d.incident_records,
      d.total_structures,
      d.total_displaced,

      p.protection_records,
      p.destruction_reports,
      p.damage_reports,

      d.month IS NOT NULL AS has_demolition_data,
      p.month IS NOT NULL AS has_protection_data

    FROM (
      SELECT *
      FROM monthly_demolitions
      WHERE governorate IN ('Jenin', 'Tulkarm')
    ) d

    FULL OUTER JOIN governorate_protection p
      ON d.month = p.month
      AND d.governorate = p.governorate

    ORDER BY month, governorate
  """)

  println("\nMonthly Regional Context:")

  monthlyRegionalContext.show(30, false)

  println("\nTop 10 Governorate-Months by Displacement:")

  spark.sql("""
    SELECT
      month,
      governorate,
      total_displaced,
      total_structures,
      incident_records
    FROM monthly_demolitions
    WHERE governorate IN ('Jenin', 'Tulkarm')
    ORDER BY total_displaced DESC
    LIMIT 10
  """).show(false)

  val demolitionTotals = monthlyDemolitions.agg(
    sum("incident_records").alias("incidents"),
    sum("total_structures").alias("structures"),
    sum("total_displaced").alias("displaced")
  )

  println("\nMonthly Demolition Totals:")

  demolitionTotals.show(false)

  val d = demolitionTotals.first()

  require(d.getAs[Long]("incidents") == 1117L)
  require(d.getAs[Long]("structures") == 3588L)
  require(d.getAs[Long]("displaced") == 6384L)

  val protectionTotals = monthlyProtection.agg(
    sum("protection_records").alias("records"),
    sum("destruction_reports").alias("destruction"),
    sum("damage_reports").alias("damage")
  )

  println("\nMonthly Protection Totals:")

  protectionTotals.show(false)

  val p = protectionTotals.first()

  require(p.getAs[Long]("records") == 1064L)
  require(p.getAs[Long]("destruction") == 4L)
  require(p.getAs[Long]("damage") == 403L)

  monthlyDemolitions.write
    .mode("overwrite")
    .parquet("/runtime/analytics/monthly_demolitions")

  monthlyProtection.write
    .mode("overwrite")
    .parquet("/runtime/analytics/monthly_protection")

  monthlyRegionalContext.write
    .mode("overwrite")
    .parquet("/runtime/analytics/monthly_regional_context")

  println("\nMonthly Demolition Rows: " +
    monthlyDemolitions.count())

  println("Monthly Protection Rows: " +
    monthlyProtection.count())

  println("Monthly Regional Context Rows: " +
    monthlyRegionalContext.count())

  println("\nMonthly Analytics Test PASSED!")
}
