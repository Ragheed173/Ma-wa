import org.apache.spark.sql.{DataFrame,SparkSession}
import org.apache.spark.sql.functions._
import org.apache.spark.storage.StorageLevel
import org.apache.spark.util.sketch.CountMinSketch
import com.mongodb.client.MongoClients
import org.bson.Document
import java.net.URLEncoder
import java.nio.file.{Files,Paths}
import scala.collection.JavaConverters._

object MaawaPart5PdsStorage {
  case class Spec(name:String,keys:Seq[String],expected:Long,frame:DataFrame)
  def run(spark:SparkSession):Unit = {
    val root=spark.conf.get("spark.maawa.part5.path")
    val runId=spark.conf.get("spark.maawa.part5.algorithmRunId")
    require(root.matches("/runtime/part5/batch-[0-9a-f]{12}") && runId.matches("[a-zA-Z0-9-]{1,40}"),"Invalid snapshot path")
    val path=s"$root/algorithms-$runId"
    require(Files.isRegularFile(Paths.get(s"$path/_PART5_ALGORITHMS_PASSED")),"Algorithm acceptance marker missing")
    spark.conf.set("spark.sql.session.timeZone","UTC")
    val mh=Seq("v1","v2")
    val cms=Seq("demolitions","combined_v1","combined_v2")
    val hll=Seq("demolitions","reports_v1","reports_v2","combined_v1","combined_v2")
    val domain=Seq("demolition","demolished","displaced","structures","house","palestinian","camp","jenin","tulkarm","shams")
    def load(name:String):DataFrame=spark.read.parquet(s"$path/$name")
    def scoped(scopes:Seq[String],suffix:String):DataFrame=scopes.map{s=>
      val d=load(s"${s}_$suffix")
      if(d.columns.contains("scope")) require(d.filter(col("scope").isNull || col("scope")=!=s).take(1).isEmpty,s"Wrong scope: $s $suffix")
      d.withColumn("scope",lit(s))
    }.reduce((a,b)=>a.unionByName(b))
    def equal(a:DataFrame,b:DataFrame,label:String):Unit={
      val aligned=b.select(a.columns.map(col):_*)
      require(a.exceptAll(aligned).take(1).isEmpty && aligned.exceptAll(a).take(1).isEmpty,s"Content differs: $label")
    }
    mh.foreach{s=>
      require(load(s"${s}_minhash_missed").count()==0 && load(s"${s}_minhash_false_positives").count()==0,s"Unexpected discrepancy: $s")
    }
    val mm=scoped(mh,"minhash_metrics")
    val matches=scoped(mh,"minhash_matches")
    val exact=scoped(mh,"exact_matches")
    require(mm.filter(col("exact_pairs")===13L && col("retrieved_pairs")===13L && col("true_positives")===13L && col("false_positives")===0L && col("false_negatives")===0L && col("precision")===1.0 && col("recall")===1.0 && col("f1_score")===1.0).count()==2L,"Unexpected MinHash evaluation")
    require(mm.select("scope","possible_pairs").collect().map(r=>r.getString(0)->r.getLong(1)).toMap==Map("v1"->143577L,"v2"->214809L),"Wrong pair counts")
    val mk=Seq("scope","incident_id","report_id")
    require(matches.join(exact,mk,"left_anti").take(1).isEmpty && exact.join(matches,mk,"left_anti").take(1).isEmpty,"Exact keys differ")
    require(matches.join(exact,mk).filter(coalesce(abs(col("jaccard_similarity")-col("exact_similarity"))>1e-12,lit(true))).take(1).isEmpty,"Score mismatch")
    val cm=scoped(cms,"cms_metrics")
    val cf=scoped(cms,"cms_frequencies").withColumn("is_domain_term",col("token").isin(domain:_*))
    val cs=scoped(cms,"cms_sketch")
    val hm=scoped(hll,"hll_metrics")
    val hs=scoped(hll,"hll_sketch")
    val merged=load("combined_v2_hll_merged_metrics").crossJoin(load("combined_v2_hll_merged_sketch")).withColumn("scope",lit("combined_v2"))
    val expectedCms=Map("demolitions"->(112665L,4496L),"combined_v1"->(121972L,4981L),"combined_v2"->(126514L,5173L))
    val expectedHll=Map("demolitions"->(4496L,4512L),"reports_v1"->(1926L,1930L),"reports_v2"->(2350L,2356L),"combined_v1"->(4981L,4981L),"combined_v2"->(5173L,5167L))
    def checkSketches(metrics:DataFrame,freq:DataFrame,sketches:DataFrame,hMetrics:DataFrame,hSketches:DataFrame,merge:DataFrame):Unit={
      require(metrics.select("scope","total_token_entries","unique_tokens").collect().map(r=>r.getString(0)->(r.getLong(1),r.getLong(2))).toMap==expectedCms,"Unexpected CMS metrics")
      require(metrics.filter(col("bound_violations")===0L && col("cms_serialized_bytes")===74780L).count()==3L,"Unexpected CMS bound or size")
      cms.foreach{s=>
        val bytes=sketches.filter(col("scope")===s).select("sketch_bytes").first().getAs[Array[Byte]](0)
        val sk=CountMinSketch.readFrom(bytes)
        val rows=freq.filter(col("scope")===s).select("token","exact_count","estimated_count").collect()
        val (entries,unique)=expectedCms(s)
        require(bytes.length==74780 && sk.totalCount()==entries && rows.length.toLong==unique && rows.map(_.getLong(1)).sum==entries,s"CMS count mismatch: $s")
        require(rows.forall(r=>r.getLong(2)>=r.getLong(1) && sk.estimateCount(r.getString(0))==r.getLong(2)),s"CMS estimates differ: $s")
        require(freq.filter(col("scope")===s && col("is_domain_term")).count()==10L,s"Domain count differs: $s")
      }
      require(hMetrics.select("scope","exact_distinct","estimated_distinct").collect().map(r=>r.getString(0)->(r.getLong(1),r.getLong(2))).toMap==expectedHll,"Unexpected HLL metrics")
      require(hSketches.select(col("scope"),expr("hll_sketch_estimate(sketch)").as("estimate")).collect().forall(r=>expectedHll(r.getString(0))._2==r.getLong(1)),"HLL sketch estimate differs")
      require(merge.filter(col("exact_distinct")===5173L && col("merged_estimate")===5167L && expr("hll_sketch_estimate(sketch)")===5167L).count()==1L,"Merged sketch differs")
    }
    checkSketches(cm,cf,cs,hm,hs,merged)
    val specs=Seq(
      Spec("pds_minhash_metrics",Seq("scope"),2L,mm),Spec("pds_minhash_matches",mk,26L,matches),Spec("pds_minhash_exact",mk,26L,exact),
      Spec("pds_cms_metrics",Seq("scope"),3L,cm),Spec("pds_cms_frequencies",Seq("scope","token"),14650L,cf),Spec("pds_cms_sketches",Seq("scope"),3L,cs),
      Spec("pds_hll_metrics",Seq("scope"),5L,hm),Spec("pds_hll_sketches",Seq("scope"),5L,hs),Spec("pds_hll_merged",Seq("scope"),1L,merged))
    val base=Map("ii_additional"->3028L,"ii_monthly_region"->132L,"ii_monthly_theme"->234L,"camp_damage_assessments"->3L,"ocha_additional_candidates"->64L,"ocha_publication_counts"->5L)
    val password=sys.env.getOrElse("MONGO_V2_PASSWORD","")
    require(password.nonEmpty,"MONGO_V2_PASSWORD missing")
    val encoded=URLEncoder.encode(password,"UTF-8").replace("+","%20")
    val dbName="maawa_v2"
    val uri=s"mongodb://maawa_v2_spark:$encoded@mongodb:27017/$dbName?authSource=$dbName"
    val client=MongoClients.create(uri)
    val cached=scala.collection.mutable.ArrayBuffer.empty[(Spec,DataFrame)]
    try {
      val database=client.getDatabase(dbName)
      def read(s:Spec,d:DataFrame):DataFrame=spark.read.format("mongodb").schema(d.schema).option("connection.uri",uri).option("database",dbName).option("collection",s.name).option("partitioner","com.mongodb.spark.sql.connector.read.partitioner.SinglePartitionPartitioner").load().select(d.columns.map(col):_*)
      require(database.listCollectionNames().into(new java.util.ArrayList[String]()).asScala.toSet==(base.keySet++specs.map(_.name)),"Unexpected V2 collections")
      def verifyBase():Unit=base.foreach{case(n,c)=>require(database.getCollection(n).countDocuments()==c,s"Base count differs: $n")}
      verifyBase()
      specs.foreach{s=>
        val d=s.frame.persist(StorageLevel.MEMORY_AND_DISK); cached+=((s,d))
        require(d.count()==s.expected && d.select(s.keys.map(col):_*).distinct().count()==s.expected,s"Wrong rows or duplicate keys: ${s.name}")
        require(d.filter(s.keys.map(k=>col(k).isNull || length(trim(col(k).cast("string")))===0).reduce(_||_)).take(1).isEmpty,s"Invalid key: ${s.name}")
        val c=database.getCollection(s.name)
        val ix=c.listIndexes().into(new java.util.ArrayList[Document]()).asScala.find(_.getString("name")=="uq_business_key")
        require(ix.exists(i=>java.lang.Boolean.TRUE==i.getBoolean("unique") && i.get("key",classOf[Document]).keySet().asScala.toSeq==s.keys),s"Missing index: ${s.name}")
        require(c.countDocuments()<=s.expected,s"Extra documents: ${s.name}")
        if(c.countDocuments()>0){val k=d.select(s.keys.map(col):_*);require(read(s,k).join(k,s.keys,"left_anti").take(1).isEmpty,s"Extra destination keys: ${s.name}")}
        println(s"[PREFLIGHT] ${s.name}: ${s.expected}")
      }
      def writeVerify(s:Spec,d:DataFrame):Unit={
        d.write.format("mongodb").mode("append").option("connection.uri",uri).option("database",dbName).option("collection",s.name).option("operationType","replace").option("idFieldList",s.keys.mkString(",")).option("upsertDocument","true").option("ignoreNullValues","false").save()
        require(database.getCollection(s.name).countDocuments()==s.expected,s"Mongo count mismatch: ${s.name}")
        val a=read(s,d).persist(StorageLevel.MEMORY_AND_DISK)
        try{require(a.count()==s.expected,s"Readback count mismatch: ${s.name}");equal(d,a,s.name)}finally a.unpersist()
      }
      for(pass<-Seq("PASS","REPLAY PASS");(s,d)<-cached){writeVerify(s,d);println(s"[$pass] ${s.name}: ${s.expected} documents; full readback")}
      val sources=cached.map{case(s,d)=>s.name->(s,d)}.toMap
      def actual(name:String):DataFrame={val(s,d)=sources(name);read(s,d)}
      checkSketches(actual("pds_cms_metrics"),actual("pds_cms_frequencies"),actual("pds_cms_sketches"),actual("pds_hll_metrics"),actual("pds_hll_sketches"),actual("pds_hll_merged"))
      verifyBase()
      val total=specs.map(s=>database.getCollection(s.name).countDocuments()).sum
      require(total==14721L)
      println(s"PART5_PDS_STORAGE_PASSED: 9 collections; $total algorithm documents; 18187 V2 documents; full readback; replay unchanged; sketches verified")
    }finally{cached.foreach{case(_,d)=>d.unpersist()};client.close()}
  }
}
MaawaPart5PdsStorage.run(spark)
