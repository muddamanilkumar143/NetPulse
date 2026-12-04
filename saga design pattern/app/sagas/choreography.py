from collections import defaultdict, deque
from datetime import datetime, timezone
import time
from typing import Callable
from uuid import uuid4

from pydantic import BaseModel, Field


class EventEnvelope(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid4()))
    correlation_id: str
    causation_id: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ProbeMarkedOffline(EventEnvelope):
    target_id: str


class IncidentOpened(EventEnvelope):
    incident_id: str
    target_id: str


class EscalationNotified(EventEnvelope):
    incident_id: str
    target_id: str


class EscalationFailed(EventEnvelope):
    incident_id: str
    target_id: str
    reason: str


class InProcessEventBus:
    def __init__(self):
        self._subscribers = defaultdict(list)
        self._seen_event_ids = set()
        self._queue = deque()
        self.events = []

    def subscribe(self, event_type: type[EventEnvelope], handler: Callable):
        self._subscribers[event_type].append(handler)

    def publish(self, event: EventEnvelope):
        if event.event_id in self._seen_event_ids:
            return
        self._seen_event_ids.add(event.event_id)
        self._queue.append(event)
        while self._queue:
            current = self._queue.popleft()
            self.events.append(current)
            for handler in self._subscribers[type(current)]:
                handler(current)


class IncidentService:
    def __init__(self, bus: InProcessEventBus):
        self.bus = bus
        self.incidents = {}
        bus.subscribe(ProbeMarkedOffline, self.open_incident)
        bus.subscribe(EscalationFailed, self.compensate_escalation)

    def open_incident(self, event: ProbeMarkedOffline):
        incident_id = str(uuid4())
        self.incidents[incident_id] = {"target_id": event.target_id, "status": "OPEN"}
        self.bus.publish(
            IncidentOpened(
                correlation_id=event.correlation_id,
                causation_id=event.event_id,
                incident_id=incident_id,
                target_id=event.target_id,
            )
        )

    def compensate_escalation(self, event: EscalationFailed):
        incident = self.incidents.get(event.incident_id)
        if incident is not None:
            incident["status"] = "ESCALATION_UNDELIVERED"


class NotificationService:
    def __init__(
        self,
        bus: InProcessEventBus,
        sender: Callable[[IncidentOpened], None],
        max_attempts: int = 3,
        backoff_base_seconds: float = 0.1,
        sleep_fn: Callable[[float], None] = time.sleep,
    ):
        self.bus = bus
        self.sender = sender
        self.max_attempts = max_attempts
        self.backoff_base_seconds = backoff_base_seconds
        self.sleep_fn = sleep_fn
        bus.subscribe(IncidentOpened, self.notify)

    def notify(self, event: IncidentOpened):
        for attempt in range(1, self.max_attempts + 1):
            try:
                self.sender(event)
                break
            except Exception as error:
                if attempt == self.max_attempts:
                    self.bus.publish(
                        EscalationFailed(
                            correlation_id=event.correlation_id,
                            causation_id=event.event_id,
                            incident_id=event.incident_id,
                            target_id=event.target_id,
                            reason=str(error),
                        )
                    )
                    return
                self.sleep_fn(self.backoff_base_seconds * (2 ** (attempt - 1)))

        self.bus.publish(
            EscalationNotified(
                correlation_id=event.correlation_id,
                causation_id=event.event_id,
                incident_id=event.incident_id,
                target_id=event.target_id,
            )
        )