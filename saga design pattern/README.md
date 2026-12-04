# NetPulse Saga Pattern Lab

This folder is a standalone implementation of the four Saga labs. It does not modify or import the NetPulse application outside this directory. The default database is in-memory SQLite; provide another SQLAlchemy URL to `create_session_factory` when a persistent local database is needed.

## Included workflows

- **Orchestration:** `TargetOnboardingSaga` registers a target, assigns a probe slot, and enables alerting. Each step commits independently; failures trigger LIFO semantic compensations.
- **Idempotency and outbox:** step results, idempotency keys, domain event records, and business mutations commit together. Repeated successful deliveries return the cached result.
- **Choreography:** typed Pydantic events flow through a replaceable in-process bus. Notification retries end in `EscalationFailed`, which marks the incident `ESCALATION_UNDELIVERED`.
- **Recovery:** compensation uses bounded exponential backoff. Exhausted retries persist a dead-letter record and a high-priority `SagaInterventionRequired` outbox event; `resume_failed_compensation` retries the remaining rollback work.

## Install and run

From the repository root:

```bash
python -m pip install -r requirements.txt
python -m pytest tests -v
python -m app.sagas.demo
```

The demo prints JSON output for the completed onboarding workflow, LIFO rollback, idempotent delivery, notification-failure choreography, and dead-letter recovery. The tests cover these behaviors plus no-op compensation and event deduplication.