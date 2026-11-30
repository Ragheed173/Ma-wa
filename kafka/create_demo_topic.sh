
#!/usr/bin/env bash

set -euo pipefail

export MSYS_NO_PATHCONV=1

RUN_ID="${1:-}"

if [[ ! "$RUN_ID" =~ ^[a-zA-Z0-9-]{1,40}$ ]]; then
    echo "Usage: bash kafka/create_demo_topic.sh <run-id>"
    exit 1
fi

TOPIC="maawa.demo.demolitions.$RUN_ID"

docker compose exec -T kafka \
    /opt/kafka/bin/kafka-topics.sh \
    --bootstrap-server kafka:29092 \
    --create \
    --topic "$TOPIC" \
    --partitions 1 \
    --replication-factor 1

echo "Demo topic created: $TOPIC"
echo "Run ID: $RUN_ID"
