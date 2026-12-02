# Part 3 reproduction and local operation

## Existing verified environment

Do not replay the producer or delete any volume/checkpoint to repeat the acceptance tests. `docker compose stop` preserves local state. The commands below use Windows Git Bash; remove MSYS_NO_PATHCONV on other platforms. From repository root, set `.env` (ignored by Git) with the existing root credentials; create `.env.example` with empty password placeholders and usernames `maawa_admin`, `maawa_spark`, `maawa_backend`, database `maawa`. Do not change root credentials on an existing initialized volume by editing `.env` alone. Run `docker compose config -q`, `docker compose up -d`, `docker compose ps`.

## Fresh environment

Follow root README Part 1/2 instructions for exact historical data, topic creation, replay and processing. Raw/cleaned datasets and runtime files are not committed. Access to frozen source inputs is a prerequisite; a refreshed dataset may fail baseline assertions. Run Part 2 with two cores and eight shuffle partitions for consistency. For an empty MongoDB volume, initialize the schema using the administrator account:

```bash
docker compose cp mongodb/init_maawa_mongodb.js mongodb:/tmp/init_maawa_mongodb.js
docker compose exec mongodb sh -c 'mongosh --quiet --username "$MONGO_INITDB_ROOT_USERNAME" --password "$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin --file /tmp/init_maawa_mongodb.js'
docker compose exec mongodb sh -c 'mongosh --quiet --username "$MONGO_INITDB_ROOT_USERNAME" --password "$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin'
```

At mongosh prompt, execute separately:

```js
use maawa
db.createUser({user:'maawa_spark',pwd:passwordPrompt(),roles:[{role:'readWrite',db:'maawa'}]})
db.createUser({user:'maawa_backend',pwd:passwordPrompt(),roles:[{role:'read',db:'maawa'}]})
exit
```

Do not recreate existing users. Keep both passwords securely; add actual values to local `.env`, not `.env.example`.

## Start Spark shell

```bash
for script in spark/*.scala; do
  docker compose cp "$script" "spark-master:/tmp/$(basename "$script")"
done
read -r -s -p 'MongoDB Spark password: ' MONGO_SPARK_PASSWORD
printf '\n'
MSYS_NO_PATHCONV=1 docker compose exec \
  -e "MONGO_SPARK_PASSWORD=$MONGO_SPARK_PASSWORD" spark-master \
  /opt/spark/bin/spark-shell --master spark://spark-master:7077 \
  --packages org.apache.spark:spark-sql-kafka-0-10_2.12:3.5.10,org.mongodb.spark:mongo-spark-connector_2.12:10.7.0 \
  --driver-memory 1g --executor-memory 1g --executor-cores 2 --total-executor-cores 2 \
  --conf spark.driver.host=spark-master --conf spark.driver.bindAddress=0.0.0.0 \
  --conf spark.sql.shuffle.partitions=8 --conf spark.jars.ivy=/tmp/maawa-ivy \
  --conf 'spark.redaction.regex=(?i)secret|password|token|access[.]?key|connection[.]uri' \
  --conf 'spark.sql.redaction.options.regex=(?i)url|uri|password|secret|token'
unset MONGO_SPARK_PASSWORD
```

At `scala>`, run each command individually and check results before continuing. For initial build, after Part 2 Parquet results exist:

```scala
:load /tmp/exact_jaccard.scala
:load /tmp/minhash_lsh.scala
:load /tmp/count_min_sketch.scala
:load /tmp/hyperloglog.scala
:load /tmp/cms_parameter_tuning.scala
:load /tmp/hll_parameter_tuning.scala
:load /tmp/minhash_parameter_tuning.scala
:load /tmp/final_algorithms_evaluation.scala
:load /tmp/algorithms_scalability.scala
:load /tmp/mongodb_connector_test.scala
:load /tmp/load_mongodb_snapshot.scala
:load /tmp/streaming_mongodb_sink.scala
:load /tmp/test_live_mongodb_streaming.scala
:quit
```

The MinHash tuning file must be the corrected version (iterator-based pair preservation). Snapshot loader is for frozen baseline only; no concurrent writers. No need to rerun algorithms or replay history on an already verified environment. Do not use `docker compose down -v`. Incremental sink mode requires retained checkpoints and reconciliation of downstream monthly snapshots. Do not switch it on casually. Scripts contain historical assertions, not general-purpose arbitrary-data jobs.

## Read-only analytical and acceptance checks

```bash
for script in mongodb/*.js; do
  docker compose cp "$script" "mongodb:/tmp/$(basename "$script")"
done
MSYS_NO_PATHCONV=1 docker compose exec mongodb mongosh --quiet --username maawa_backend --authenticationDatabase maawa --file /tmp/maawa_analytical_queries.js --password
MSYS_NO_PATHCONV=1 docker compose exec mongodb mongosh --quiet --username maawa_spark --authenticationDatabase maawa --file /tmp/verify_maawa_integration.js --password
MSYS_NO_PATHCONV=1 docker compose exec mongodb mongosh --quiet --username maawa_backend --authenticationDatabase maawa --file /tmp/verify_maawa_integration.js --password
```

All three passed on 2026-12-02. Expected 16 historical collections and 6579 documents. If a script fails, inspect the actual error and preserve existing state. Test topics/checkpoints may remain from isolated live tests; temporary MongoDB collections were removed on successful tests.

## References

- Apache Spark 3.5 documentation: https://spark.apache.org/docs/3.5.10/structured-streaming-programming-guide.html
- Spark ML features (MinHash LSH): https://spark.apache.org/docs/3.5.10/ml-features.html#minhash-for-jaccard-distance
- Spark SQL built-in functions: https://spark.apache.org/docs/3.5.10/api/sql/
- MongoDB Spark Connector documentation: https://www.mongodb.com/docs/spark-connector/
- MongoDB schema validation: https://www.mongodb.com/docs/manual/core/schema-validation/
- MongoDB indexes: https://www.mongodb.com/docs/manual/indexes/

These are reference entry points; observed results are from project execution logs, not documentation. AI-assisted coding and documentation should be acknowledged in the course report, and contributions should reflect actual work and review by each member.
