import org.apache.spark.sql.{DataFrame, SparkSession}
import org.apache.spark.sql.functions._
import org.apache.spark.sql.types._

object MaawaPart5Batch {
  def run(spark: SparkSession): Unit = {
    val root = spark.conf.get("spark.maawa.part5.path")
    require(root.matches("/runtime/part5/batch-[0-9a-f]{12}"), "Use a unique Part 5 runtime directory")
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    def check(df: DataFrame, id: String, expected: Long, invalid: org.apache.spark.sql.Column): Unit = {
      require(df.count() == expected, s"Unexpected row count: $id")
      require(df.filter(col(id).isNull || length(trim(col(id))) === 0 || coalesce(invalid, lit(true))).count() == 0, s"Invalid rows: $id")
      require(df.select(col(id)).distinct().count() == expected, s"Duplicate IDs: $id")
    }
    def read(name: String, schema: StructType): DataFrame =
      spark.read.schema(schema).option("mode", "FAILFAST").json(s"$root/$name")
    val iiSchema = new StructType().add("event_id",StringType).add("source",StringType)
      .add("source_id",StringType).add("themes",ArrayType(StringType)).add("in_baseline",BooleanType)
      .add("source_row_count",LongType).add("event_date",StringType).add("region",StringType)
      .add("camp_name",StringType).add("has_conflict",BooleanType)
    val ii = read("ii_events.jsonl",iiSchema).withColumn("event_day",to_date(col("event_date"),"yyyy-MM-dd")).cache()
    check(ii,"source_id",3300, col("event_id").isNull || col("event_day").isNull ||
      col("source") =!= "insecurity_insight" || !col("region").isin("West Bank","East Jerusalem") ||
      col("in_baseline").isNull || col("has_conflict") || size(col("themes")) < 1 ||
      size(array_distinct(col("themes"))) =!= size(col("themes")) ||
      size(array_except(col("themes"),array(lit("food"),lit("water"),lit("health")))) =!= 0 ||
      col("source_row_count") < size(col("themes")))
    require(ii.select("event_id").distinct().count()==3300,"Duplicate event IDs")
    val baseline = spark.read.option("mode","FAILFAST").schema(new StructType().add("source_id",StringType))
      .json("/data/cleaned/protection_clean.jsonl").select(trim(col("source_id")).as("source_id"))
    require(baseline.count()==2781 && baseline.filter(col("source_id").isNull || length(col("source_id"))===0).count()==0 && baseline.distinct().count()==2781,"Protection baseline IDs invalid")
    val actual = ii.join(baseline.withColumn("actual_in_baseline",lit(true)),Seq("source_id"),"left")
      .withColumn("actual_in_baseline",coalesce(col("actual_in_baseline"),lit(false)))
    require(actual.filter(col("in_baseline") =!= col("actual_in_baseline")).count()==0,"Baseline flags disagree with Spark join")
    val additional = ii.join(baseline,Seq("source_id"),"left_anti").cache()
    require(additional.count()==3028 && ii.filter(col("in_baseline")).count()==272,"Unexpected baseline overlap")
    require(ii.filter(size(col("themes"))>1).count()==8,"Unexpected multi-theme count")
    require(ii.filter(col("event_day")>=lit("2026-07-01").cast(DateType)).count()==412,"Unexpected recent count")
    require(ii.agg(sum("source_row_count")).first().getLong(0)==3308,"Unexpected source row total")

    val unSchema = new StructType().add("assessment_id",StringType).add("source",StringType).add("product_id",StringType)
      .add("camp_name",StringType).add("governorate",StringType).add("assessment_date",StringType)
      .add("comparison_image_date",StringType).add("report_date",StringType).add("destroyed_structures",LongType)
      .add("severely_damaged_structures",LongType).add("moderately_damaged_structures",LongType)
      .add("total_affected_structures",LongType).add("affected_share_pct_approx",IntegerType)
      .add("assessment_status",StringType).add("field_validated",BooleanType).add("source_page",IntegerType)
      .add("source_url",StringType).add("source_sha256",StringType).add("extraction_method",StringType)
    val un = read("camp_damage_assessments.jsonl",unSchema).withColumn("assessment_day",to_date(col("assessment_date"))).cache()
    check(un,"assessment_id",3,col("source") =!= "unosat" || col("product_id") =!= "4242" ||
      !col("camp_name").isin("Jenin Camp","Tulkarm Camp","Nur Shams Camp") || col("assessment_day").isNull ||
      col("field_validated") || col("destroyed_structures")<0 || col("severely_damaged_structures")<0 ||
      col("moderately_damaged_structures")<0 || col("total_affected_structures") =!= (col("destroyed_structures")+col("severely_damaged_structures")+col("moderately_damaged_structures")) ||
      !col("affected_share_pct_approx").between(0,100))
    require(un.select("camp_name").distinct().count()==3,"Duplicate camp")
    val totals = un.agg(sum("destroyed_structures"),sum("severely_damaged_structures"),sum("moderately_damaged_structures"),sum("total_affected_structures")).first()
    require((0 until 4).map(totals.getLong).toList==List(637L,207L,677L,1521L),"UNOSAT totals differ")

    val occurrence = new StructType().add("report_date",StringType).add("section",StringType).add("paragraph_index",IntegerType).add("source_url",StringType).add("source_sha256",StringType)
    val ocSchema = new StructType().add("report_id",StringType).add("source",StringType).add("region",StringType)
      .add("description",StringType).add("report_date",StringType).add("section",StringType).add("paragraph_index",IntegerType)
      .add("source_url",StringType).add("source_sha256",StringType).add("exact_text_in_baseline",BooleanType).add("occurrences",ArrayType(occurrence))
    val oc = read("ocha_additional_candidates.jsonl",ocSchema).withColumn("publication_day",to_date(col("report_date"))).cache()
    check(oc,"report_id",64,col("source") =!= "ocha_humanitarian_situation_reports" || col("region") =!= "West Bank" ||
      col("publication_day").isNull || length(trim(col("description")))===0 || col("exact_text_in_baseline") ||
      size(col("occurrences"))<1 || col("paragraph_index")<1)
    require(oc.select("description").distinct().count()==64,"Duplicate report text")
    require(oc.groupBy("report_date").count().collect().map(r=>r.getString(0)->r.getLong(1)).toMap ==
      Map("2026-11-05"->12L,"2026-11-13"->12L,"2026-11-18"->10L,"2026-11-26"->16L,"2026-12-03"->14L),"Unexpected publication counts")

    additional.createOrReplaceTempView("part5_additional_ii")
    val monthly = spark.sql("""SELECT date_format(event_day,'yyyy-MM') AS month, region,
      count(*) AS distinct_publisher_ids FROM part5_additional_ii GROUP BY date_format(event_day,'yyyy-MM'), region""")
    additional.withColumn("theme",explode(col("themes"))).createOrReplaceTempView("part5_themed_ii")
    val monthlyTheme = spark.sql("""SELECT date_format(event_day,'yyyy-MM') AS month, region, theme,
      count(DISTINCT source_id) AS publisher_ids_in_theme FROM part5_themed_ii GROUP BY date_format(event_day,'yyyy-MM'),region,theme""")
    require(monthly.agg(sum("distinct_publisher_ids")).first().getLong(0)==3028,"Monthly reconciliation failed")
    val reportCounts = oc.groupBy("report_date").agg(count(lit(1)).as("candidate_texts"))
    val out = s"$root/output"
    Seq("ii_additional"->additional,"ii_monthly_region"->monthly,"ii_monthly_theme"->monthlyTheme,
      "camp_damage_assessments"->un,"ocha_additional_candidates"->oc,"ocha_publication_counts"->reportCounts).foreach { case (name,df) =>
      df.write.mode("errorifexists").parquet(s"$out/$name")
      require(spark.read.parquet(s"$out/$name").count()==df.count(),s"Parquet readback count failed: $name")
      println(s"[PASS] $name: ${df.count()} rows")
    }
    monthly.orderBy(desc("month"),asc("region")).show(10,false)
    un.select("camp_name","total_affected_structures").show(false)
    reportCounts.orderBy("report_date").show(false)
    println("PART5_BATCH_PASSED: 3028 additional publisher IDs; 3 camp assessments; 64 narrative candidates")
    println(s"OUTPUT: $out")
  }
}

try { MaawaPart5Batch.run(spark) } catch { case e: Throwable => e.printStackTrace(); System.exit(1) }
