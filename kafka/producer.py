
import argparse
import json
import time
import math

from pathlib import Path
from datetime import date
from collections import Counter
from kafka import KafkaProducer
from replay_guard import ensure_empty_topics

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data/cleaned"

BOOTSTRAP_SERVER = "127.0.0.1:9092"

DATASETS = {
    "maawa.demolitions": "demolitions_clean.jsonl",
    "maawa.protection": "protection_clean.jsonl",
    "maawa.displacement": "idmc_clean.jsonl",
    "maawa.reports": "ocha_reports_clean.jsonl"
}


def load_events():

    events = []

    for topic, filename in DATASETS.items():

        file_path = DATA_DIR / filename
        count = 0

        with file_path.open("r", encoding="utf-8") as file:

            for line in file:

                if not line.strip():
                    continue

                record = json.loads(line)

                if topic == "maawa.reports":
                    event_date = record["report_date"]
                    record_id = record["report_id"]
                else:
                    event_date = record["event_date"]
                    record_id = record["incident_id"]

                events.append({
                    "topic": topic,
                    "date": date.fromisoformat(event_date),
                    "key": record_id,
                    "value": record
                })

                count += 1

        print(f"Loaded {count} records from {filename}")

    events.sort(
        key=lambda event: (
            event["date"],
            event["topic"],
            event["key"]
        )
    )

    return events


def replay_events(events, days_per_second):

    if not events:
        raise ValueError("No events to replay")

    producer = KafkaProducer(
        bootstrap_servers=BOOTSTRAP_SERVER,
        acks="all",
        enable_idempotence=True,
        linger_ms=10
    )

    first_date = events[0]["date"]
    start_time = time.monotonic()

    counters = Counter()
    pending = []

    print("\nStarting historical replay...")
    print("First date:", first_date)
    print("Last date:", events[-1]["date"])
    print("Total records:", len(events))
    print("Days per second:", days_per_second)

    try:

        for event in events:

            elapsed_days = (
                event["date"] - first_date
            ).days

            scheduled_time = (
                start_time
                + elapsed_days / days_per_second
            )

            wait = scheduled_time - time.monotonic()

            if wait > 0:
                time.sleep(wait)

            future = producer.send(
                topic=event["topic"],
                key=event["key"].encode("utf-8"),
                value=json.dumps(
                    event["value"],
                    ensure_ascii=False
                ).encode("utf-8"),
                timestamp_ms=int(time.time() * 1000)
            )

            pending.append((event["topic"], future))

        producer.flush(timeout=60)

        for topic, future in pending:

            future.get(timeout=30)
            counters[topic] += 1

    finally:

        producer.close(timeout=60)

    duration = time.monotonic() - start_time

    print("\nReplay completed successfully!")

    for topic, count in sorted(counters.items()):
        print(f"{topic}: {count} messages")

    print("\nTotal acknowledged:", sum(counters.values()))
    print(f"Duration: {duration:.2f} seconds")
    print(
        f"Throughput: "
        f"{sum(counters.values()) / duration:.2f} messages/sec"
    )


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--days-per-second",
        type=float,
        default=1.0,
        help="Number of historical days replayed per second"
    )

    args = parser.parse_args()

    if (
        not math.isfinite(args.days_per_second)
        or args.days_per_second <= 0
    ):
        parser.error(
            "--days-per-second must be positive and finite"
        )

    ensure_empty_topics(
        BOOTSTRAP_SERVER,
        DATASETS.keys()
    )

    events = load_events()

    replay_events(events, args.days_per_second)


if __name__ == "__main__":
    main()
