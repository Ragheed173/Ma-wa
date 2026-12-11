import org.apache.spark.sql.{DataFrame, SparkSession}
import org.apache.spark.sql.functions._
import org.apache.spark.ml.feature.{CountVectorizer, MinHashLSH}
import org.apache.spark.storage.StorageLevel
import org.apache.spark.util.sketch.CountMinSketch
import java.nio.file.{Files, Paths}
import java.nio.charset.StandardCharsets

object MaawaPart5Algorithms {
  def run(spark: SparkSession): Unit = {
    import spark.implicits._
    val root = spark.conf.get("spark.maawa.part5.path")
    val runId = spark.conf.get("spark.maawa.part5.algorithmRunId")
    require(root.matches("/runtime/part5/batch-[0-9a-f]{12}"), "Invalid batch root")
    require(runId.matches("[a-zA-Z0-9-]{1,40}"), "Invalid algorithm run ID")
    val out = s"$root/algorithms-$runId"
    Files.createDirectory(Paths.get(out))
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    val eps = 1e-12
    val threshold = 0.30
    val domain = Seq("demolition","demolished","displaced","structures","house","palestinian","camp","jenin","tulkarm","shams")
    def seconds(start: Long): Double = (System.nanoTime()-start)/1e9
    def cache(df: DataFrame): DataFrame = { val d=df.persist(StorageLevel.MEMORY_AND_DISK); d.count(); d }
    def save(df: DataFrame, name: String): Unit = {
      val n=df.count(); df.write.mode("errorifexists").parquet(s"$out/$name")
      require(spark.read.parquet(s"$out/$name").count()==n, s"Readback count mismatch: $name")
      println(s"[PASS] $name: $n rows")
    }
    def validate(df: DataFrame,id: String,n: Long): Unit = {
      require(df.count()==n && df.select(id).distinct().count()==n, s"Invalid count or duplicate $id")
      require(df.filter(col(id).isNull || length(trim(col(id)))===0 || col("tokens").isNull || size(col("tokens"))<1).count()==0, s"Invalid text: $id")
    }
    def tokenize(df: DataFrame): DataFrame = df.filter(col("description").isNotNull && length(trim(col("description")))>0)
      .withColumn("tokens",array_sort(array_except(split(trim(regexp_replace(lower(col("description")),"""[^\p{L}\p{N}]+"""," ")),"\\s+"),array(lit("")))))
      .filter(size(col("tokens"))>0).drop("description")
    val dRaw=spark.read.schema("incident_id STRING,event_date STRING,governorate STRING,description STRING").option("mode","FAILFAST").json("/data/cleaned/demolitions_clean.jsonl")
    val rRaw=spark.read.schema("report_id STRING,report_date STRING,source_url STRING,description STRING").option("mode","FAILFAST").json("/data/cleaned/ocha_reports_clean.jsonl")
    require(dRaw.count()==1117 && rRaw.count()==129,"Frozen baseline counts changed")
    val extra=spark.read.parquet(s"$root/output/ocha_additional_candidates").select("report_id","report_date","source_url","description")
    require(extra.count()==64,"Expected 64 staged additional candidates")
    val d=cache(tokenize(dRaw)); val r1=cache(tokenize(rRaw).withColumn("report_set",lit("baseline")))
    val r2=cache(r1.unionByName(tokenize(extra).withColumn("report_set",lit("additional"))))
    validate(d,"incident_id",1113L); validate(r1,"report_id",129L); validate(r2,"report_id",193L)
    require(d.filter(to_date(col("event_date")).isNull).count()==0 && r2.filter(to_date(col("report_date")).isNull).count()==0,"Invalid dates")
    println("INPUTS: 1113 demolition descriptions; 129 baseline + 64 additional report candidates")
    val keys=Seq("incident_id","report_id")
    def lsh(scope: String,r: DataFrame): Unit = {
      val possible=d.count()*r.count()
      val start=System.nanoTime()
      val exact=cache(d.crossJoin(broadcast(r.withColumnRenamed("tokens","report_tokens")))
        .withColumn("exact_similarity",size(array_intersect(col("tokens"),col("report_tokens"))).cast("double")/size(array_union(col("tokens"),col("report_tokens"))))
        .filter(col("exact_similarity")>=threshold-eps).select(col("incident_id"),col("report_id"),col("exact_similarity")))
      val exactSeconds=seconds(start)
      val nExact=exact.count()
      if(scope=="v1") require(nExact==13L,"V1 exact threshold count differs from reviewed baseline")
      require(nExact>=13L,"Unexpected exact reference count")
      val prep=System.nanoTime()
      val corpus=d.select("tokens").unionByName(r.select("tokens"))
      val vocab=corpus.select(explode(col("tokens")).as("token")).distinct().count()
      val cv=new CountVectorizer().setInputCol("tokens").setOutputCol("features").setVocabSize(262144).setMinDF(1.0).setMinTF(1.0).setBinary(true).fit(corpus)
      require(cv.vocabulary.length.toLong==vocab,"Vocabulary truncation")
      val dv=cache(cv.transform(d).select("incident_id","features"))
      val rv=cache(cv.transform(r).select("report_id","features"))
      val model=new MinHashLSH().setInputCol("features").setOutputCol("hashes").setNumHashTables(16).setSeed(42L).fit(dv)
      val prepSeconds=seconds(prep)
      val joinStart=System.nanoTime()
      val retrieved=cache(model.approxSimilarityJoin(dv,rv,1.0-threshold+eps,"jaccard_distance")
        .select(col("datasetA.incident_id").as("incident_id"),col("datasetB.report_id").as("report_id"),(lit(1.0)-col("jaccard_distance")).as("jaccard_similarity"))
        .filter(col("jaccard_similarity")>=threshold-eps))
      val joinSeconds=seconds(joinStart)
      require(retrieved.select(keys.map(col):_*).distinct().count()==retrieved.count(),"Duplicate candidate pair")
      val tpFrame=retrieved.join(exact,keys,"inner")
      val missed=exact.join(retrieved,keys,"left_anti")
      val fpFrame=retrieved.join(exact,keys,"left_anti")
      val tp=tpFrame.count(); val fp=fpFrame.count(); val fn=missed.count(); val nRetrieved=retrieved.count()
      require(tp+fp==nRetrieved && tp+fn==nExact && possible>=tp+fp+fn,"Invalid confusion matrix")
      require(tpFrame.filter(abs(col("jaccard_similarity")-col("exact_similarity"))>eps).count()==0,"Similarity mismatch")
      val precision: java.lang.Double=if(nRetrieved==0) null else tp.toDouble/nRetrieved
      val recall=tp.toDouble/nExact
      val f1=2.0*tp/(2.0*tp+fp+fn)
      val matches=retrieved.join(d.select("incident_id","event_date","governorate"),Seq("incident_id"))
        .join(r.select("report_id","report_date","source_url","report_set"),Seq("report_id"))
        .withColumn("publication_lag_days",datediff(to_date(col("report_date")),to_date(col("event_date"))))
        .withColumn("date_plausible",col("publication_lag_days")>=0).withColumn("review_status",lit("unverified"))
      val metrics=Seq((scope,16,42L,threshold,possible,nExact,nRetrieved,tp,fp,fn,possible-tp-fp-fn,precision,recall,f1,vocab,exactSeconds,prepSeconds,joinSeconds)).toDF("scope","hash_tables","seed","similarity_threshold","possible_pairs","exact_pairs","retrieved_pairs","true_positives","false_positives","false_negatives","true_negatives","precision","recall","f1_score","vocabulary_size","exact_seconds","preparation_seconds","join_seconds")
      save(metrics,s"${scope}_minhash_metrics"); save(matches,s"${scope}_minhash_matches"); save(exact,s"${scope}_exact_matches"); save(missed,s"${scope}_minhash_missed"); save(fpFrame,s"${scope}_minhash_false_positives")
      metrics.show(false)
      println(s"MINHASH $scope: possible=$possible exact=$nExact retrieved=$nRetrieved TP=$tp FP=$fp FN=$fn")
      Seq(exact,retrieved,dv,rv).foreach(_.unpersist())
    }
    lsh("v1",r1); lsh("v2",r2)
    val dTokens=cache(d.select(explode(col("tokens")).as("token")))
    val r1Tokens=cache(r1.select(explode(col("tokens")).as("token")))
    val r2Tokens=cache(r2.select(explode(col("tokens")).as("token")))
    require(dTokens.count()==112665L && dTokens.distinct().count()==4496L,"V1 demolition token baseline differs")
    val c1=cache(dTokens.unionByName(r1Tokens)); val c2=cache(dTokens.unionByName(r2Tokens))
    def cms(scope: String,tokens: DataFrame): Unit = {
      val n=tokens.count(); val start=System.nanoTime()
      val exact=tokens.groupBy("token").count().collect().map(r=>(r.getString(0),r.getLong(1)))
      val exactSeconds=seconds(start); require(exact.map(_._2).sum==n)
      val t=System.nanoTime(); val sketch=tokens.stat.countMinSketch("token",0.0015,0.99,42); val buildSeconds=seconds(t)
      val q=System.nanoTime()
      val rows=exact.map{case (k,v)=>val est=sketch.estimateCount(k); (k,v,est,est-v,(est-v).toDouble/v)}
      val querySeconds=seconds(q)
      val bytes=sketch.toByteArray(); val restored=CountMinSketch.readFrom(bytes)
      require(sketch.totalCount()==n && restored.totalCount()==n && rows.forall(r=>r._3>=r._2 && restored.estimateCount(r._1)==r._3),"CMS validation failed")
      val freq=rows.toSeq.toDF("token","exact_count","estimated_count","absolute_error","relative_error")
      val bound=0.0015*n
      val exactBytes=4L+exact.map{case(k,_)=>4L+k.getBytes(StandardCharsets.UTF_8).length+8L}.sum
      val domainRows=rows.filter(r=>domain.contains(r._1)); require(domainRows.length==10,"Missing expected domain terms")
      val metrics=Seq((scope,0.0015,0.99,42,n,exact.length.toLong,sketch.width(),sketch.depth(),rows.map(_._4.toDouble).sum/rows.length,rows.map(_._4).max,rows.map(_._5).sum/rows.length,domainRows.map(_._5).sum/domainRows.length,bound,rows.count(_._4>bound).toLong,exactBytes,bytes.length.toLong,exactSeconds,buildSeconds,querySeconds)).toDF("scope","epsilon","confidence","seed","total_token_entries","unique_tokens","width","depth","mean_absolute_error","max_absolute_error","mean_relative_error","domain_mean_relative_error","error_bound","bound_violations","exact_payload_bytes","cms_serialized_bytes","exact_seconds","cms_seconds","query_seconds")
      save(metrics,s"${scope}_cms_metrics"); save(freq,s"${scope}_cms_frequencies"); save(freq.filter(col("token").isin(domain:_*)),s"${scope}_cms_domain_frequencies")
      save(Seq(Tuple1(bytes)).toDF("sketch_bytes"),s"${scope}_cms_sketch")
      val disk=CountMinSketch.readFrom(spark.read.parquet(s"$out/${scope}_cms_sketch").first().getAs[Array[Byte]](0))
      require(rows.forall(r=>disk.estimateCount(r._1)==r._3),"CMS disk readback mismatch")
      metrics.show(false)
      println(s"CMS $scope: entries=$n distinct=${exact.length} serialized=${bytes.length}")
    }
    cms("demolitions",dTokens); cms("combined_v1",c1); cms("combined_v2",c2)
    def hll(scope: String,tokens: DataFrame,expected: Option[Long]): DataFrame = {
      val n=tokens.count(); val start=System.nanoTime(); val exact=tokens.agg(countDistinct("token")).first().getLong(0); val exactSeconds=seconds(start)
      expected.foreach(v=>require(v==exact,s"HLL exact baseline differs: $scope"))
      val t=System.nanoTime(); val sk=cache(tokens.agg(expr("hll_sketch_agg(token, 14)").as("sketch"))); val row=sk.select(col("sketch"),expr("hll_sketch_estimate(sketch)").as("estimate")).first(); val hllSeconds=seconds(t)
      val bytes=row.getAs[Array[Byte]](0); val est=row.getLong(1); val error=math.abs(est-exact)
      require(est>0 && exact>0 && bytes.nonEmpty,"Invalid HLL output")
      val exactBytes=4L+tokens.distinct().agg(sum(length(encode(col("token"),"UTF-8")).cast("long")+lit(4L))).first().getLong(0)
      val metrics=Seq((scope,14,n,exact,est,error,error.toDouble/exact,exactBytes,bytes.length.toLong,exactSeconds,hllSeconds)).toDF("scope","lg_config_k","token_entries","exact_distinct","estimated_distinct","absolute_error","relative_error","exact_payload_bytes","hll_serialized_bytes","exact_seconds","hll_seconds")
      save(metrics,s"${scope}_hll_metrics"); save(sk,s"${scope}_hll_sketch")
      require(spark.read.parquet(s"$out/${scope}_hll_sketch").selectExpr("hll_sketch_estimate(sketch)").first().getLong(0)==est,"HLL disk readback mismatch")
      metrics.show(false); println(s"HLL $scope: exact=$exact estimate=$est bytes=${bytes.length}")
      sk.unpersist(); spark.read.parquet(s"$out/${scope}_hll_sketch")
    }
    val hd=hll("demolitions",dTokens,Some(4496L)); hll("reports_v1",r1Tokens,Some(1926L)); val hr=hll("reports_v2",r2Tokens,None)
    hll("combined_v1",c1,Some(4981L)); hll("combined_v2",c2,None)
    val merged=hd.unionByName(hr).agg(expr("hll_union_agg(sketch)").as("sketch"))
    save(merged,"combined_v2_hll_merged_sketch")
    val mergedEstimate=merged.selectExpr("hll_sketch_estimate(sketch)").first().getLong(0)
    val combinedExact=c2.agg(countDistinct("token")).first().getLong(0)
    val mergedMetrics=Seq((14,combinedExact,mergedEstimate,math.abs(mergedEstimate-combinedExact),math.abs(mergedEstimate-combinedExact).toDouble/combinedExact)).toDF("lg_config_k","exact_distinct","merged_estimate","absolute_error","relative_error")
    save(mergedMetrics,"combined_v2_hll_merged_metrics"); mergedMetrics.show(false)
    Seq(d,r1,r2,dTokens,r1Tokens,r2Tokens,c1,c2).foreach(_.unpersist())
    Files.write(Paths.get(s"$out/_PART5_ALGORITHMS_PASSED"),"completed\n".getBytes(StandardCharsets.UTF_8))
    println("PART5_ALGORITHMS_PASSED: MinHash exact comparison; CMS and HLL roundtrips; V1/V2 metrics")
    println(s"OUTPUT: $out")
  }
}

MaawaPart5Algorithms.run(spark)
