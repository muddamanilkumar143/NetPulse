import json

from sqlalchemy import select

from .choreography import (
    EscalationFailed,
    IncidentService,
    InProcessEventBus,
    NotificationService,
    ProbeMarkedOffline,
)
from .models import (
    NetworkTarget,
    OutboxEvent,
    SagaDeadLetter,
    SagaStepLog,
    create_session_factory,
)
from .orchestrator import TargetOnboardingSaga
from .steps import TargetOnboardingSteps


def _happy_path():
    session_factory = create_session_factory()
    saga = TargetOnboardingSaga(session_factory, backoff_base_seconds=0)
    saga_id = saga.run({"ip_address": "192.0.2.10"}, correlation_id="demo-happy")
    with session_factory() as session:
        target = session.scalar(select(NetworkTarget))
    return {
        "saga_status": saga.get_execution(saga_id).status,
        "target_status": target.status,
        "probe_slot": target.probe_slot,
        "alert_enabled": target.alert_enabled,
    }


def _rollback():
    def fail_alert(step_name, direction):
        if step_name == "enable_alert_rule" and direction == "FORWARD":
            raise RuntimeError("simulated alert service outage")

    session_factory = create_session_factory()
    steps = TargetOnboardingSteps(session_factory, failure_hook=fail_alert)
    saga = TargetOnboardingSaga(session_factory, steps=steps, backoff_base_seconds=0)
    saga_id = saga.run({"ip_address": "192.0.2.11"}, correlation_id="demo-rollback")
    with session_factory() as session:
        target = session.scalar(select(NetworkTarget))
        compensation_order = session.scalars(
            select(SagaStepLog.step_name)
            .where(SagaStepLog.saga_id == saga_id, SagaStepLog.direction == "COMPENSATE")
            .order_by(SagaStepLog.id)
        ).all()
    return {
        "saga_status": saga.get_execution(saga_id).status,
        "target_status": target.status,
        "probe_slot": target.probe_slot,
        "compensation_order": compensation_order,
    }


def _idempotency():
    session_factory = create_session_factory()
    steps = TargetOnboardingSteps(session_factory)
    payload = {"target_id": "demo-idempotent-target", "ip_address": "192.0.2.12"}
    steps.register_node("demo-idempotency", payload)
    first = steps.assign_probe_slot("demo-idempotency", payload)
    duplicate = steps.assign_probe_slot("demo-idempotency", payload)
    with session_factory() as session:
        events = session.scalars(select(OutboxEvent)).all()
        assigned_count = sum(
            event.payload_json.get("event_type") == "ProbeSlotAssigned" for event in events
        )
    return {
        "duplicate_result_matches": first == duplicate,
        "probe_slot": first["probe_slot"],
        "probe_slot_assigned_events": assigned_count,
    }


def _choreography():
    bus = InProcessEventBus()
    incidents = IncidentService(bus)
    attempts = {"count": 0}

    def fail_notification(_event):
        attempts["count"] += 1
        raise RuntimeError("simulated webhook outage")

    NotificationService(bus, fail_notification, sleep_fn=lambda _delay: None)
    bus.publish(ProbeMarkedOffline(target_id="demo-target", correlation_id="demo-choreography"))
    failed_event = next(event for event in bus.events if isinstance(event, EscalationFailed))
    return {
        "event_chain": [type(event).__name__ for event in bus.events],
        "notification_attempts": attempts["count"],
        "incident_status": incidents.incidents[failed_event.incident_id]["status"],
        "correlation_ids_consistent": len({event.correlation_id for event in bus.events}) == 1,
    }


def _dead_letter_recovery():
    dependency = {"available": False}

    def fail_release_until_recovered(step_name, direction):
        if step_name == "enable_alert_rule" and direction == "FORWARD":
            raise RuntimeError("simulated alert service outage")
        if (
            step_name == "release_probe_slot"
            and direction == "COMPENSATE"
            and not dependency["available"]
        ):
            raise RuntimeError("simulated probe allocator outage")

    session_factory = create_session_factory()
    steps = TargetOnboardingSteps(session_factory, failure_hook=fail_release_until_recovered)
    saga = TargetOnboardingSaga(
        session_factory,
        steps=steps,
        backoff_base_seconds=0,
        sleep_fn=lambda _delay: None,
        jitter_fn=lambda: 0,
    )
    saga_id = saga.run({"ip_address": "192.0.2.13"}, correlation_id="demo-recovery")
    status_after_retry_exhaustion = saga.get_execution(saga_id).status
    with session_factory() as session:
        dead_letter = session.get(SagaDeadLetter, saga_id)
        attempts = dead_letter.attempts
        failed_step = dead_letter.failed_step
    dependency["available"] = True
    recovered = saga.resume_failed_compensation(saga_id)
    return {
        "status_after_retry_exhaustion": status_after_retry_exhaustion,
        "failed_step": failed_step,
        "compensation_attempts": attempts,
        "recovery_succeeded": recovered,
        "final_status": saga.get_execution(saga_id).status,
    }


def main():
    output = {
        "orchestration_happy_path": _happy_path(),
        "orchestration_rollback": _rollback(),
        "idempotent_delivery": _idempotency(),
        "event_choreography": _choreography(),
        "dead_letter_recovery": _dead_letter_recovery(),
    }
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()