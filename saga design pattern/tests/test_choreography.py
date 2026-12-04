from app.sagas.choreography import (
    EscalationFailed,
    IncidentService,
    InProcessEventBus,
    NotificationService,
    ProbeMarkedOffline,
)


def test_notification_failure_compensates_once_and_propagates_trace_ids():
    bus = InProcessEventBus()
    incidents = IncidentService(bus)
    attempts = {"count": 0}

    def failing_sender(_event):
        attempts["count"] += 1
        raise RuntimeError("webhook gateway unavailable")

    NotificationService(bus, failing_sender, sleep_fn=lambda _delay: None)
    bus.publish(ProbeMarkedOffline(target_id="target-1", correlation_id="corr-1"))

    failed_event = next(event for event in bus.events if isinstance(event, EscalationFailed))
    assert attempts["count"] == 3
    assert incidents.incidents[failed_event.incident_id]["status"] == "ESCALATION_UNDELIVERED"
    assert {event.correlation_id for event in bus.events} == {"corr-1"}
    assert bus.events[1].causation_id == bus.events[0].event_id
    assert failed_event.causation_id == bus.events[1].event_id

    bus.publish(failed_event)
    assert len(bus.events) == 3
    assert incidents.incidents[failed_event.incident_id]["status"] == "ESCALATION_UNDELIVERED"


def test_notification_success_emits_escalation_notified():
    from app.sagas.choreography import EscalationNotified

    bus = InProcessEventBus()
    IncidentService(bus)
    NotificationService(bus, lambda _event: None, sleep_fn=lambda _delay: None)
    bus.publish(ProbeMarkedOffline(target_id="target-2", correlation_id="corr-2"))

    assert any(isinstance(event, EscalationNotified) for event in bus.events)
    assert {event.correlation_id for event in bus.events} == {"corr-2"}