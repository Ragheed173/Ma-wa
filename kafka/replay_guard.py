
from kafka import KafkaConsumer, TopicPartition


def ensure_empty_topics(bootstrap_server, topics):

    consumer = KafkaConsumer(
        bootstrap_servers=bootstrap_server,
        group_id=None,
        enable_auto_commit=False,
        allow_auto_create_topics=False
    )

    try:

        partitions = []

        for topic in topics:

            partition_ids = consumer.partitions_for_topic(topic)

            if not partition_ids:
                raise RuntimeError(
                    f"Topic does not exist or is unavailable: {topic}"
                )

            partitions.extend(
                TopicPartition(topic, partition_id)
                for partition_id in sorted(partition_ids)
            )

        offsets = consumer.end_offsets(partitions)

        existing = {
            f"{tp.topic}:{tp.partition}": offset
            for tp, offset in offsets.items()
            if offset != 0
        }

        if existing:

            print("\nReplay blocked!")

            for partition, offset in sorted(existing.items()):
                print(f"{partition}: offset={offset}")

            raise SystemExit(
                "Target topics already contain replay history. "
                "Replay cancelled to prevent duplicate records."
            )

        print("Replay safety check: PASSED")

    finally:

        consumer.close()
