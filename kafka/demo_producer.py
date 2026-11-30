
import argparse
import json
import re
import time

from pathlib import Path
from kafka import KafkaProducer
from replay_guard import ensure_empty_topics

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data/cleaned/demolitions_clean.jsonl"

BOOTSTRAP_SERVER = "127.0.0.1:9092"

LIMIT = 60
RATE = 3


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--run-id",
        required=True,
        help="Unique identifier for the demo run"
    )

    args = parser.parse_args()

    if not re.fullmatch(r"[a-zA-Z0-9-]{1,40}", args.run_id):
        parser.error("Invalid run ID")

    topic = f"maawa.demo.demolitions.{args.run_id}"

    ensure_empty_topics(
        BOOTSTRAP_SERVER,
        [topic]
    )

    with DATA_PATH.open("r", encoding="utf-8") as file:

        records = [
            json.loads(line)
            for line in file
            if line.strip()
        ]

    records.sort(
        key=lambda record: (
            record["event_date"],
            record["incident_id"]
        )
    )

    records = records[:LIMIT]

    producer = KafkaProducer(
        bootstrap_servers=BOOTSTRAP_SERVER,
        acks="all",
        enable_idempotence=True
    )

    print("\nStarting Maawa Live Demo...")
    print(f"Run ID: {args.run_id}")
    print(f"Topic: {topic}")
    print(f"Records: {len(records)}")
    print(f"Target rate: {RATE} records/sec")

    sent = 0

    try:

        for index, record in enumerate(records, start=1):

            producer.send(
                topic,
                key=record["incident_id"].encode("utf-8"),
                value=json.dumps(
                    record,
                    ensure_ascii=False
                ).encode("utf-8")
            ).get(timeout=30)

            sent += 1

            print(
                f"[{index}/{len(records)}] "
                f"{record['event_date']} | "
                f"{record['governorate']} | "
                f"Displaced: {record['displaced_count']}"
            )

            time.sleep(1 / RATE)

    finally:

        producer.close()

    print(f"\nDemo completed: {sent} acknowledged records")


if __name__ == "__main__":
    main()
