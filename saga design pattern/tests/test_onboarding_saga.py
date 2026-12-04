from sqlalchemy import func, select

from app.sagas.models import NetworkTarget, OutboxEvent, SagaDeadLetter, SagaStepLog
from app.sagas.orchestrator import TargetOnboardingSaga
from app.sagas.steps import TargetOnboardingSteps


def test_happy_path_completes_target_onboarding(session_factory):
    saga = TargetOnboardingSaga(session_factory, backoff_base_seconds=0)
    saga_id = saga.run({"ip_address": "192.0.2.10"}, correlation_id="corr-happy")

    assert saga.get_execution(saga_id).status == "COMPLETED"
    with session_factory() as session:
        target = session.scalar(select(NetworkTarget))
        assert target.status == "ACTIVE"
        assert target.probe_slot == "worker-slot-1"
        assert target.alert_enabled is True


def test_step_failure_rolls_back_in_lifo_order(session_factory):
    def fail_alert(step_name, direction):
        if step_name == "enable_alert_rule" and direction == "FORWARD":
            raise RuntimeError("alert service unavailable")

    steps = TargetOnboardingSteps(session_factory, failure_hook=fail_alert)
    saga = TargetOnboardingSaga(session_factory, steps=steps, backoff_base_seconds=0)
    saga_id = saga.run({"ip_address": "192.0.2.11"})

    assert saga.get_execution(saga_id).status == "ROLLED_BACK"
    with session_factory() as session:
        target = session.scalar(select(NetworkTarget))
        compensations = session.scalars(
            select(SagaStepLog.step_name)
            .where(SagaStepLog.saga_id == saga_id, SagaStepLog.direction == "COMPENSATE")
            .order_by(SagaStepLog.id)
        ).all()
        assert target.status == "DEPROVISIONED"
        assert target.probe_slot is None
        assert compensations == ["release_probe_slot", "deactivate_node"]


def test_transient_compensation_failure_retries_then_rolls_back(session_factory):
    failures_left = {"release_probe_slot": 2}

    def fail_twice(step_name, direction):
        if step_name == "enable_alert_rule" and direction == "FORWARD":
            raise RuntimeError("alert service unavailable")
        if step_name == "release_probe_slot" and direction == "COMPENSATE":
            if failures_left[step_name]:
                failures_left[step_name] -= 1
                raise RuntimeError("simulated database deadlock")

    steps = TargetOnboardingSteps(session_factory, failure_hook=fail_twice)
    saga = TargetOnboardingSaga(
        session_factory,
        steps=steps,
        backoff_base_seconds=0,
        sleep_fn=lambda _delay: None,
        jitter_fn=lambda: 0,
    )
    saga_id = saga.run({"ip_address": "192.0.2.12"})

    assert saga.get_execution(saga_id).status == "ROLLED_BACK"
    assert failures_left["release_probe_slot"] == 0


def test_dead_letter_can_resume_after_dependency_recovers(session_factory):
    dependency = {"release_available": False}

    def fail_release_until_recovered(step_name, direction):
        if step_name == "enable_alert_rule" and direction == "FORWARD":
            raise RuntimeError("alert service unavailable")
        if (
            step_name == "release_probe_slot"
            and direction == "COMPENSATE"
            and not dependency["release_available"]
        ):
            raise RuntimeError("probe allocator unavailable")

    steps = TargetOnboardingSteps(session_factory, failure_hook=fail_release_until_recovered)
    saga = TargetOnboardingSaga(
        session_factory,
        steps=steps,
        backoff_base_seconds=0,
        sleep_fn=lambda _delay: None,
        jitter_fn=lambda: 0,
    )
    saga_id = saga.run({"ip_address": "192.0.2.13"})

    assert saga.get_execution(saga_id).status == "COMPENSATION_FAILED"
    with session_factory() as session:
        dead_letter = session.get(SagaDeadLetter, saga_id)
        assert dead_letter.failed_step == "release_probe_slot"
        assert dead_letter.attempts == 3
        intervention_count = session.scalar(
            select(func.count()).select_from(OutboxEvent).where(
                OutboxEvent.event_type == "SagaInterventionRequired",
                OutboxEvent.payload_json["priority"].as_string() == "HIGH",
            )
        )
        assert intervention_count == 1

    dependency["release_available"] = True
    assert saga.resume_failed_compensation(saga_id) is True
    assert saga.get_execution(saga_id).status == "ROLLED_BACK"
    with session_factory() as session:
        assert session.get(SagaDeadLetter, saga_id) is None