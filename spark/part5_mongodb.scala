import org.apache.spark.sql.{DataFrame,SparkSession}
import org.apache.spark.sql.functions._
import org.apache.spark.sql.types.DateType
import org.apache.spark.storage.StorageLevel
import com.mongodb.client.MongoClients
import java.net.URLEncoder
import org.bson.Document
import scala.collection.JavaConverters._

object MaawaPart5Mongo {
  case class Spec(name:String, keys:Seq[String], expected:Long)
  val specs = Seq(
    Spec("ii_additional",Seq("source_id"),3028L),
    Spec("ii_monthly_region",Seq("month","region"),132L),
    Spec("ii_monthly_theme",Seq("month","region","theme"),234L),
    Spec("camp_damage_assessments",Seq("assessment_id"),3L),
    Spec("ocha_additional_candidates",Seq("report_id"),64L),
    Spec("ocha_publication_counts",Seq("report_date"),5L))
  def run(spark:SparkSession):Unit = {
    val root = spark.conf.get("spark.maawa.part5.path")
    require(root.matches("/runtime/part5/batch-[0-9a-f]{12}"),"Invalid Part 5 batch path")
    spark.conf.set("spark.sql.session.timeZone","UTC")
    val password = sys.env.getOrElse("MONGO_V2_PASSWORD","")
    require(password.nonEmpty,"MONGO_V2_PASSWORD missing")
    val encoded = URLEncoder.encode(password,"UTF-8").replace("+","%20")
    val uri = s"mongodb://maawa_v2_spark:$encoded@mongodb:27017/maawa_v2?authSource=maawa_v2"
    val dbName = "maawa_v2"
    val client = MongoClients.create(uri)
    val cached = scala.collection.mutable.ArrayBuffer.empty[(Spec,DataFrame)]
    try {
      val database = client.getDatabase(dbName)
      def readMongo(s:Spec,df:DataFrame):DataFrame = spark.read.format("mongodb").schema(df.schema)
        .option("connection.uri",uri).option("database",dbName).option("collection",s.name)
        .option("partitioner","com.mongodb.spark.sql.connector.read.partitioner.SinglePartitionPartitioner")
        .load().select(df.columns.map(col):_*)
      def checkEqual(expected:DataFrame,actual:DataFrame,label:String):Unit = {
        require(expected.exceptAll(actual).take(1).isEmpty && actual.exceptAll(expected).take(1).isEmpty,s"Content mismatch: $label")
      }
      // All source and destination checks before the first write.
      val existing = database.listCollectionNames().into(new java.util.ArrayList[String]()).asScala.toSet
      require(existing == specs.map(_.name).toSet,"Expected only the six initialized V2 collections")
      specs.foreach { s =>
        val raw = spark.read.parquet(s"$root/output/${s.name}")
        // Store date-only values as ISO strings to avoid BSON timezone conversion ambiguity.
        val df = raw.schema.fields.filter(_.dataType==DateType).foldLeft(raw)((d,f)=>d.withColumn(f.name,date_format(col(f.name),"yyyy-MM-dd")))
          .persist(StorageLevel.MEMORY_AND_DISK)
        cached += ((s,df))
        require(s.keys.forall(df.columns.contains),s"Missing key: ${s.name}")
        require(df.count()==s.expected,s"Wrong count: ${s.name}")
        require(df.filter(s.keys.map(k=>col(k).isNull || length(trim(col(k).cast("string")))===0).reduce(_||_)).take(1).isEmpty,s"Invalid key: ${s.name}")
        require(df.select(s.keys.map(col):_*).distinct().count()==s.expected,s"Duplicate key: ${s.name}")
        val c = database.getCollection(s.name)
        val ix = c.listIndexes().into(new java.util.ArrayList[Document]()).asScala.find(_.getString("name")=="uq_business_key")
        require(ix.exists(i=>java.lang.Boolean.TRUE==i.getBoolean("unique") && i.get("key",classOf[Document]).keySet().asScala.toSeq==s.keys),s"Missing unique index: ${s.name}")
        require(c.countDocuments()<=s.expected,s"Unexpected destination count: ${s.name}")
        if(c.countDocuments()>0) {
          val keyFrame = df.select(s.keys.map(col):_*)
          require(readMongo(s,keyFrame).join(keyFrame,s.keys,"left_anti").take(1).isEmpty,s"Unexpected destination keys: ${s.name}")
        }
        println(s"[PREFLIGHT] ${s.name}: ${s.expected}")
      }
      val sources = cached.map{case(s,d)=>s.name->d}.toMap
      require(sources("ii_additional").filter(coalesce(col("in_baseline"),lit(true))).take(1).isEmpty,"Baseline overlap")
      require(sources("ii_monthly_region").agg(sum("distinct_publisher_ids")).first().getLong(0)==3028L,"Monthly count mismatch")
      require(sources("camp_damage_assessments").agg(sum("total_affected_structures")).first().getLong(0)==1521L,"Damage total mismatch")
      require(sources("ocha_publication_counts").agg(sum("candidate_texts")).first().getLong(0)==64L,"Text count mismatch")
      // Reconcile month-region, month-theme and publication aggregations independently.
      val ii = sources("ii_additional").withColumn("month",substring(col("event_date"),1,7))
      val region = ii.groupBy("month","region").agg(count(lit(1)).as("distinct_publisher_ids"))
      val theme = ii.withColumn("theme",explode(col("themes"))).groupBy("month","region","theme").agg(countDistinct("source_id").as("publisher_ids_in_theme"))
      val oc = sources("ocha_additional_candidates").groupBy("report_date").agg(count(lit(1)).as("candidate_texts"))
      Seq("ii_monthly_region"->region,"ii_monthly_theme"->theme,"ocha_publication_counts"->oc).foreach{case(n,d)=>checkEqual(sources(n),d.select(sources(n).columns.map(col):_*),n)}
      def writeVerify(s:Spec,d:DataFrame):Unit = {
        d.write.format("mongodb").mode("append").option("connection.uri",uri).option("database",dbName)
          .option("collection",s.name).option("operationType","replace").option("idFieldList",s.keys.mkString(","))
          .option("upsertDocument","true").option("ignoreNullValues","false").save()
        require(database.getCollection(s.name).countDocuments()==s.expected,s"Mongo count mismatch: ${s.name}")
        val actual=readMongo(s,d).persist(StorageLevel.MEMORY_AND_DISK)
        try { require(actual.count()==s.expected,s"Readback count mismatch: ${s.name}"); checkEqual(d,actual,s.name) }
        finally actual.unpersist()
      }
      cached.foreach{case(s,d)=>writeVerify(s,d);println(s"[PASS] ${s.name}: ${s.expected} documents; full readback")}
      cached.foreach{case(s,d)=>writeVerify(s,d);println(s"[REPLAY PASS] ${s.name}: ${s.expected} documents; unchanged")}
      require(specs.map(s=>database.getCollection(s.name).countDocuments()).sum==3466L)
      println("PART5_MONGODB_PASSED: 6 collections; 3466 documents; full readback; replay unchanged")
    } finally { cached.foreach{case(_,d)=>d.unpersist()};client.close() }
  }
}
try { MaawaPart5Mongo.run(spark) } catch {case e:Throwable=>e.printStackTrace();System.exit(1)}
