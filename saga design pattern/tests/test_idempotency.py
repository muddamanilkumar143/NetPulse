from sqlalchemy import func, select

from app.sagas.models import NetworkTarget, OutboxEvent
from app.sagas.steps import TargetOnboardingSteps


def test_duplicate_step_delivery_creates_one_slot_and_one_outbox_event(session_factory):
    steps = TargetOnboardingSteps(session_factory)
    payload = {"target_id": "target-idem", "ip_address": "192.0.2.20"}
    steps.register_node("saga-idem", payload)

    first = steps.assign_probe_slot("saga-idem", payload)
    second = steps.assign_probe_slot("saga-idem", payload)

    assert first == second
    with session_factory() as session:
        target = session.get(NetworkTarget, "target-idem")
        event_count = session.scalar(
            select(func.count()).select_from(OutboxEvent).where(
                OutboxEvent.payload_json["event_type"].as_string() == "ProbeSlotAssigned"
            )
        )
        assert target.probe_slot == "worker-slot-1"
        assert event_count == 1


def test_compensation_of_unstarted_step_is_a_recorded_no_op(session_factory):
    steps = TargetOnboardingSteps(session_factory)
    result = steps.release_probe_slot(
        "saga-no-op", {"target_id": "missing-target", "ip_address": "192.0.2.21"}
    )

    assert result["no_op"] is True
    with session_factory() as session:
        outbox_count = session.scalar(select(func.count()).select_from(OutboxEvent))
        assert outbox_count == 1