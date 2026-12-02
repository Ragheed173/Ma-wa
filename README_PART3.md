# Part 3 — Probabilistic algorithms and MongoDB

Part 3 implementation and local acceptance passed on 2 December 2026. The frozen snapshot contains 16 analytical collections and 6,579 documents. All three probabilistic algorithms have exact baselines, parameter tuning and synthetic scalability comparisons. The Kafka-to-Spark-to-MongoDB sink was verified for historical input, restart and isolated live/late events. The backend has a read-only account.

- [Algorithm evaluation and limitations](docs/probabilistic_algorithms.md)
- [MongoDB storage, streaming and acceptance](docs/mongodb_storage.md)
- [Reproduction and operation](docs/part3_runbook.md)
- [Backend and dashboard handoff](docs/backend_handoff.md)

Backend/dashboard implementation, fresh-clone reproduction, sample/input distribution, final report/video and team review remain outstanding. The backend routes in the handoff are proposals, not deployed endpoints. Keep runtime data, credentials and generated sketches out of Git. See root README for Parts 1–2 prerequisites.
