{
  import org.apache.spark.sql.functions._
  import java.net.URLEncoder
  import java.util.UUID
  import com.mongodb.client.MongoClients

  val password = sys.env.getOrElse("MONGO_SPARK_PASSWORD", "")
  require(password.nonEmpty, "MONGO_SPARK_PASSWORD is missing")
  val encoded = URLEncoder.encode(password, "UTF-8").replace("+", "%20")
  val uri = s"mongodb://maawa_spark:$encoded@mongodb:27017/maawa?authSource=maawa"
  val collection = "_spark_connector_test_" + UUID.randomUUID().toString.replace("-", "")
  println(s"Temporary test collection: $collection")

  def probe(value: Int) = spark.range(1).select(lit("probe-1").as("_id"), lit(value).as("value"))
  def writeProbe(value: Int): Unit = {
    probe(value).write.format("mongodb").mode("append")
      .option("connection.uri", uri).option("database", "maawa")
      .option("collection", collection).option("operationType", "replace")
      .option("idFieldList", "_id").option("upsertDocument", "true")
      .save()
  }
  def verify(value: Int): Unit = {
    val rows = spark.read.format("mongodb").schema(probe(value).schema)
      .option("connection.uri", uri).option("database", "maawa")
      .option("collection", collection)
      .option("partitioner", "com.mongodb.spark.sql.connector.read.partitioner.SinglePartitionPartitioner")
      .load().collect()
    require(rows.length == 1 && rows.head.getAs[String]("_id") == "probe-1" &&
      rows.head.getAs[Int]("value") == value, s"Unexpected probe result for value=$value")
    println(s"Read-back: count=1, value=$value")
  }
  writeProbe(1)
  verify(1)
  writeProbe(2)
  verify(2)
  println("Upsert and duplicate prevention: PASSED")
  val client = MongoClients.create(uri)
  try client.getDatabase("maawa").getCollection(collection).drop()
  finally client.close()
  println("Temporary collection removed")
  println("Spark MongoDB Connector Test PASSED!")
}
