from collections.abc import Callable
from typing import Any

from sqlalchemy import select

from .models import IdempotencyRecord, NetworkTarget, OutboxEvent


class SagaStepError(RuntimeError):
    def __init__(self, step_name: str, message: str):
        super().__init__(f"{step_name}: {message}")
        self.step_name = step_name


FailureHook = Callable[[str, str], None]


class TargetOnboardingSteps:
    def __init__(self, session_factory, failure_hook: FailureHook | None = None):
        self.session_factory = session_factory
        self.failure_hook = failure_hook or (lambda _step, _direction: None)

    def register_node(self, saga_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._execute(saga_id, "register_node", "FORWARD", payload, "NodeRegistered", self._register)

    def assign_probe_slot(self, saga_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._execute(
            saga_id, "assign_probe_slot", "FORWARD", payload, "ProbeSlotAssigned", self._assign_slot
        )

    def enable_alert_rule(self, saga_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._execute(
            saga_id, "enable_alert_rule", "FORWARD", payload, "AlertRuleEnabled", self._enable_alert
        )

    def disable_alert_rule(self, saga_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._execute(
            saga_id,
            "disable_alert_rule",
            "COMPENSATE",
            payload,
            "AlertRuleDisabled",
            self._disable_alert,
        )

    def release_probe_slot(self, saga_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._execute(
            saga_id,
            "release_probe_slot",
            "COMPENSATE",
            payload,
            "ProbeSlotReleased",
            self._release_slot,
        )

    def deactivate_node(self, saga_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._execute(
            saga_id, "deactivate_node", "COMPENSATE", payload, "NodeDeactivated", self._deactivate
        )

    def _execute(self, saga_id, step_name, direction, payload, event_type, mutation):
        key = f"{saga_id}:{step_name}:{direction}"
        with self.session_factory() as session:
            cached = session.get(IdempotencyRecord, key)
            if cached is not None and cached.status == "SUCCEEDED":
                return cached.result_json or {}

            record = IdempotencyRecord(idempotency_key=key, status="STARTED")
            session.add(record)
            try:
                session.flush()
                self.failure_hook(step_name, direction)
                result = mutation(session, payload)
                record.status = "SUCCEEDED"
                record.result_json = result
                session.add(
                    OutboxEvent(
                        idempotency_key=key,
                        event_type="StepCompleted" if direction == "FORWARD" else "StepCompensated",
                        payload_json={
                            "saga_id": saga_id,
                            "step_name": step_name,
                            "direction": direction,
                            "event_type": event_type,
                            "result": result,
                        },
                    )
                )
                session.commit()
                return result
            except Exception as error:
                session.rollback()
                if isinstance(error, SagaStepError):
                    raise
                raise SagaStepError(step_name, str(error)) from error

    @staticmethod
    def _target(session, payload):
        return session.get(NetworkTarget, payload["target_id"])

    @classmethod
    def _register(cls, session, payload):
        target = cls._target(session, payload)
        if target is None:
            target = NetworkTarget(
                target_id=payload["target_id"],
                ip_address=payload["ip_address"],
                status="PROVISIONING",
                alert_enabled=False,
            )
            session.add(target)
        return {"target_id": target.target_id, "status": target.status}

    @classmethod
    def _assign_slot(cls, session, payload):
        target = cls._target(session, payload)
        if target is None:
            raise SagaStepError("assign_probe_slot", "target has not been registered")
        target.probe_slot = target.probe_slot or "worker-slot-1"
        return {"target_id": target.target_id, "probe_slot": target.probe_slot}

    @classmethod
    def _enable_alert(cls, session, payload):
        target = cls._target(session, payload)
        if target is None:
            raise SagaStepError("enable_alert_rule", "target has not been registered")
        target.alert_enabled = True
        target.status = "ACTIVE"
        return {"target_id": target.target_id, "alert_enabled": True}

    @classmethod
    def _disable_alert(cls, session, payload):
        target = cls._target(session, payload)
        if target is None or not target.alert_enabled:
            return {"target_id": payload["target_id"], "no_op": True}
        target.alert_enabled = False
        if target.status == "ACTIVE":
            target.status = "PROVISIONING"
        return {"target_id": target.target_id, "alert_enabled": False}

    @classmethod
    def _release_slot(cls, session, payload):
        target = cls._target(session, payload)
        if target is None or target.probe_slot is None:
            return {"target_id": payload["target_id"], "no_op": True}
        target.probe_slot = None
        return {"target_id": target.target_id, "probe_slot": None}

    @classmethod
    def _deactivate(cls, session, payload):
        target = cls._target(session, payload)
        if target is None or target.status == "DEPROVISIONED":
            return {"target_id": payload["target_id"], "no_op": True}
        target.status = "DEPROVISIONED"
        target.alert_enabled = False
        target.probe_slot = None
        return {"target_id": target.target_id, "status": target.status}