"""Replay simulated rollout events across a Kafka consumer crash."""

import argparse
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic
from uuid import uuid4

from . import simulator
from .rollouts import Rollouts


def connection_options(broker):
    return {"bootstrap.servers": broker, "broker.address.family": "v4"}


def consume(broker, topic, database, count, crash):
    from confluent_kafka import Consumer, KafkaException

    fleet = Rollouts(database)
    offsets = []
    deadline = monotonic() + 45
    with closing(Consumer({
        **connection_options(broker),
        "group.id": topic,
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,
        "enable.auto.offset.store": False,
        "session.timeout.ms": 6000,
        "socket.timeout.ms": 5000,
    })) as consumer:
        consumer.subscribe([topic])
        while len(offsets) < count and monotonic() < deadline:
            message = consumer.poll(0.5)
            if message is None:
                continue
            if message.error():
                raise KafkaException(message.error())
            record = json.loads(message.value())
            fleet.receive(record["event"], record["at"])
            if crash and len(offsets) == count - 1:
                # Fleet committed the event to SQLite. Kafka still owes this offset.
                os._exit(75)
            partitions = consumer.commit(message=message, asynchronous=False)
            for partition in partitions:
                if partition.error:
                    raise KafkaException(partition.error)
            offsets.append(message.offset())
    require(len(offsets) == count, "Timed out waiting for Kafka events")
    return offsets


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def worker(broker, topic, db, count, *, crash=False):
    cmd = [sys.executable, "-m", __spec__.name, str(db), "--port",
           broker.rsplit(":", 1)[1], "--worker-topic", topic, "--count", str(count)]
    if crash:
        cmd.append("--crash")
    result = subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=65)
    if crash:
        require(result.returncode == 75, f"Expected injected crash: {result.stderr}")
        return None
    require(result.returncode == 0, f"Kafka worker failed: {result.stderr.strip()}")
    return json.loads(result.stdout)


def publish(producer, topic, rollout_id, records):
    delivered = []

    def on_delivery(error, message):
        delivered.append(error if error else message.offset())

    for stamp, event in records:
        producer.produce(topic, key=rollout_id, value=json.dumps({"at": stamp, "event": event}),
                         on_delivery=on_delivery)
    require(producer.flush(15) == 0, "Kafka delivery timed out")
    require(len(delivered) == len(records) and all(isinstance(item, int) for item in delivered),
            f"Kafka failed to acknowledge delivery: {delivered}")
    return delivered


def run(broker, directory, *, crash):
    from confluent_kafka import Producer
    from confluent_kafka.admin import AdminClient, NewTopic

    db = directory / ("restart.sqlite3" if crash else "uninterrupted.sqlite3")
    topic = f"fleet-recovery-{uuid4().hex}"
    admin = AdminClient(connection_options(broker))
    admin.create_topics([NewTopic(topic, num_partitions=1, replication_factor=1)],
                        request_timeout=15)[topic].result()
    producer = Producer({**connection_options(broker), "enable.idempotence": True})
    fleet = Rollouts(db)
    state = fleet.start("regression", now=0)
    active = state["active"]
    rollout_id = active["id"]
    command = state["commands"][-1]
    ack = simulator.response(command, active, 1, state["devices"])
    measurements = simulator.comparison({**active, "observing_since": 1}, command, 2, state["devices"])
    baseline, candidate = measurements
    initial = [(1, ack), (2, baseline)]

    if crash:
        publish(producer, topic, rollout_id, initial)
        worker(broker, topic, db, 2, crash=True)
        stored = fleet.snapshot()["events"]
        require([item["event_id"] for item in stored] == [ack["event_id"], baseline["event_id"]],
                "Crash did not occur after the baseline result reached SQLite")
        require(fleet.snapshot()["active"]["status"] == "observing", "Rollout advanced during outage")
        backlog = publish(producer, topic, rollout_id, [(2, candidate)])
        resume = monotonic()
        offsets = worker(broker, topic, db, 2)
        require(offsets == [1, *backlog], "Restart did not replay the uncommitted result and backlog")
        catch_up_ms = round((monotonic() - resume) * 1000, 1)
    else:
        publish(producer, topic, rollout_id, [*initial, (2, candidate)])
        require(worker(broker, topic, db, 3) == [0, 1, 2], "Unexpected uninterrupted Kafka offsets")
        catch_up_ms = None

    state = fleet.tick(2, simulate=False)
    require((state["active"]["status"], state["active"]["reason"]) == ("paused", "deadline_regression"),
            "Expected Fleet to pause for a deadline regression")
    paused = state["active"]["reason"]

    # The driver explicitly approves rollback. The consumer only applies device events.
    state = fleet.rollback(rollout_id, now=3)
    command = state["commands"][-1]
    ack = simulator.response(command, state["active"], 4, state["devices"])
    restored = {**state["active"], "observing_since": 4}
    baseline_recovery, candidate_recovery = simulator.comparison(
        restored, command, 5, state["devices"], recovery=True,
    )
    events = [(4, ack), (5, baseline_recovery), (5, candidate_recovery), (5, candidate_recovery)]
    publish(producer, topic, rollout_id, events)
    require(worker(broker, topic, db, len(events)) == [3, 4, 5, 6],
            "Unexpected recovery offsets")
    final = fleet.tick(5, simulate=False)
    unique = [item["event_id"] for item in final["events"]]
    expected = [initial[0][1], baseline, candidate, ack, baseline_recovery, candidate_recovery]
    require(unique == [event["event_id"] for event in expected], "Fleet lost or double-counted an event")
    require(all(item["accepted"] for item in final["events"]), "Fleet rejected expected evidence")
    require(final["active"]["status"] == "recovered" and len(final["commands"]) == 2
            and final["devices"]["pico-01"]["confirmed_version"] == "v1",
            "Expected one rollback and verified recovery on v1")
    return {"status": final["active"]["status"], "pause_reason": paused,
            "unique_events": len(unique), "measurements": sum(e["kind"] == "measurement" for e in final["events"]),
            "commands": len(final["commands"]), "topic": topic, "catch_up_ms": catch_up_ms,
            "pending_offsets_at_restart": offsets if crash else [],
            "redelivered_offsets": [1] if crash else []}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="A new directory for SQLite and the JSON report")
    parser.add_argument("--port", type=int, default=9092)
    parser.add_argument("--worker-topic", help=argparse.SUPPRESS)
    parser.add_argument("--count", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--crash", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    broker = f"127.0.0.1:{args.port}"
    if args.worker_topic:
        print(json.dumps(consume(broker, args.worker_topic, args.path, args.count, args.crash)))
        return
    args.path.mkdir()
    control = run(broker, args.path, crash=False)
    restart = run(broker, args.path, crash=True)
    keys = ("status", "pause_reason", "unique_events", "measurements", "commands")
    require(all(control[key] == restart[key] for key in keys), "Restart changed the rollout result")
    report = json.dumps({"source": "simulated_devices", "uninterrupted": control, "restarted": restart}, indent=2)
    (args.path / "report.json").write_text(report + "\n")
    print(report)


if __name__ == "__main__":
    main()
