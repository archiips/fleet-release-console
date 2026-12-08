# Recover a rollout after a Kafka consumer crash

Fleet starts two identical simulated rollouts. In one, it processes device
events without interruption. In the other, the consumer exits immediately
after saving the baseline measurement in SQLite and before committing its
Kafka offset. The simulated candidate reports its measurement while the
consumer is down. The restarted worker receives both the redelivered
baseline and the waiting candidate. Fleet counts each measurement once.

Both rollouts must pause for the same regression. The demo then simulates an
operator approving rollback, replays recovery measurements including a
deliberate duplicate, and checks that each rollout verified one recovery
with the original configuration restored.

The [recorded example](../web/src/demo/kafka-recovery-report.json) came from a
real local Apache Kafka 4.1.1 broker with simulated devices. Both rollouts
recovered. The restarted worker committed the two pending offsets in 6.06
seconds, including worker startup and group rejoin.

Open the [browser replay](https://fleet-release-console.vercel.app/#kafka-recovery)
to step through the result.

## Run locally

Start a disposable Apache Kafka broker with Docker. The port is bound to
loopback. Use a dedicated broker for the demo, which creates two uniquely
named topics per run.

```sh
docker run --rm -d --name fleet-kafka-recovery \
  -p 127.0.0.1:9092:9092 apache/kafka:4.1.1
```

Once the broker starts, run from the repository root. Pass a fresh output
directory each time.

```sh
uv run --directory backend --locked --with confluent-kafka==2.12.2 \
  python -m fleet_release.kafka_recovery ../kafka-recovery-run
```

The directory contains both SQLite databases and `report.json`. The
comparison expects six unique events, including four measurements, across
two commands per rollout. In the restart replay, offsets 1 and 2 were
pending, and offset 1 is the redelivery. Catch-up time starts when the
driver launches the replacement worker and ends after it commits the
waiting events and exits. It includes process startup and consumer group
rejoin. Rollout deadlines use simulator time. The measured catch-up interval
uses a wall-clock timer.

Stop the broker if you started it for this demo:

```sh
docker stop fleet-kafka-recovery
```

Kafka carries device acknowledgments and measurements in this experiment.
The existing device simulator produces the records, and the normal SQLite
rollout service checks IDs and applies them. The consumer commits offsets
only after SQLite has stored the resulting state. Delivery is at least once,
with duplicate event IDs ignored by Fleet. The single-broker demo covers
consumer-process failure. The regular web console and MQTT setup can run
independently of it.

[Apache Kafka quickstart](https://kafka.apache.org/44/getting-started/quickstart/) ·
[Python consumer offset management](https://docs.confluent.io/kafka-clients/python/current/index.html)
