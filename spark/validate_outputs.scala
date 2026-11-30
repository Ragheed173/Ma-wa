
{
  import org.apache.spark.sql.functions._
  import org.apache.spark.sql.expressions.Window

  val datasets = Seq(
    (
      "monthly_demolitions",
      230L,
      Seq("month", "governorate")
    ),
    (
      "monthly_protection",
      116L,
      Seq("month", "camp_name")
    ),
    (
      "monthly_regional_context",
      90L,
      Seq("month", "governorate")
    )
  )

  datasets.foreach { case (name, expected, keys) =>

    val path = s"/runtime/analytics/$name"

    val df = spark.read.parquet(path)

    val count = df.count()

    val duplicates = df
      .groupBy(keys.map(col): _*)
      .count()
      .filter(col("count") > 1)
      .count()

    println("\n==============================")
    println(s"Dataset: $name")
    println(s"Rows: $count")
    println(s"Duplicate keys: $duplicates")

    df.printSchema()

    require(count == expected)
    require(duplicates == 0)

    println(s"[PASS] $name")
  }

  val regional = spark.read.parquet(
    "/runtime/analytics/monthly_regional_context"
  )

  val invalidFlags = regional.filter(
    col("has_demolition_data").isNull ||
    col("has_protection_data").isNull ||
    (
      col("has_demolition_data") =!=
      col("incident_records").isNotNull
    ) ||
    (
      col("has_protection_data") =!=
      col("protection_records").isNotNull
    )
  ).count()

  require(invalidFlags == 0L)

  println("\nMissing Data Flags: PASSED")
  println("Data Handoff Validation: PASSED")
}
