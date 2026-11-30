
#!/usr/bin/env bash

set -euo pipefail

export MSYS_NO_PATHCONV=1

BOOTSTRAP_SERVER="kafka:29092"
PARTITIONS=3
REPLICATION_FACTOR=1

TOPICS=(
    "maawa.demolitions"
    "maawa.protection"
    "maawa.displacement"
    "maawa.reports"
)

echo "Creating Maawa Kafka topics..."

for TOPIC in "${TOPICS[@]}"; do

    docker compose exec -T kafka \
        /opt/kafka/bin/kafka-topics.sh \
        --bootstrap-server "$BOOTSTRAP_SERVER" \
        --create \
        --if-not-exists \
        --topic "$TOPIC" \
        --partitions "$PARTITIONS" \
        --replication-factor "$REPLICATION_FACTOR"

    echo "Topic ready: $TOPIC"

done

echo ""
echo "Available Kafka topics:"

docker compose exec -T kafka \
    /opt/kafka/bin/kafka-topics.sh \
    --bootstrap-server "$BOOTSTRAP_SERVER" \
    --list

echo ""
echo "Kafka topic setup completed successfully!"
