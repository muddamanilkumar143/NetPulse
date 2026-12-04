import random
import time
import traceback
from collections.abc import Callable
from uuid import uuid4

from sqlalchemy import select

from .models import OutboxEvent, SagaDeadLetter, SagaExecution, SagaStepLog
from .steps import SagaStepError, TargetOnboardingSteps


class TargetOnboardingSaga:
    FORWARD_STEPS = ("register_node", "assign_probe_slot", "enable_alert_rule")
    COMPENSATIONS = {
        "register_node": "deactivate_node",
        "assign_probe_slot": "release_probe_slot",
        "enable_alert_rule": "disable_alert_rule",
    }

    def __init__(
        self,
        session_factory,
        steps: TargetOnboardingSteps | None = None,
        max_compensation_attempts: int = 3,
        backoff_base_seconds: float = 0.1,
        sleep_fn: Callable[[float], None] = time.sleep,
        jitter_fn: Callable[[], float] | None = None,
    ):
        self.session_factory = session_factory
        self.steps = steps or TargetOnboardingSteps(session_factory)
        self.max_compensation_attempts = max_compensation_attempts
        self.backoff_base_seconds = backoff_base_seconds
        self.sleep_fn = sleep_fn
        self.jitter_fn = jitter_fn or (lambda: random.uniform(0, 0.1))

    def run(self, payload: dict, correlation_id: str | None = None, saga_id: str | None = None) -> str:
        saga_id = saga_id or str(uuid4())
        correlation_id = correlation_id or str(uuid4())
        saga_payload = dict(payload)
        saga_payload.setdefault("target_id", str(uuid4()))
        self._create_execution(saga_id, correlation_id, saga_payload)
        completed = []

        for index, step_name in enumerate(self.FORWARD_STEPS):
            self._set_execution(saga_id, "RUNNING", index)
            try:
                getattr(self.steps, step_name)(saga_id, saga_payload)
            except Exception as error:
                self._set_execution(saga_id, "COMPENSATING", index, str(error))
                self._compensate(saga_id, saga_payload, completed)
                return saga_id
            self._log_step(saga_id, step_name, "FORWARD", "SUCCEEDED")
            completed.append((index, step_name))

        self._set_execution(saga_id, "COMPLETED", len(self.FORWARD_STEPS))
        return saga_id

    def get_execution(self, saga_id: str):
        with self.session_factory() as session:
            return session.get(SagaExecution, saga_id)

    def resume_failed_compensation(self, saga_id: str) -> bool:
        with self.session_factory() as session:
            dead_letter = session.get(SagaDeadLetter, saga_id)
            execution = session.get(SagaExecution, saga_id)
            if dead_letter is None or execution is None:
                return False
            payload = dict(dead_letter.payload_json)
            failed_index = dead_letter.failed_step_index

        self._set_execution(saga_id, "COMPENSATING", failed_index)
        completed = [(i, name) for i, name in enumerate(self.FORWARD_STEPS) if i <= failed_index]
        return self._compensate(saga_id, payload, completed)

    def _create_execution(self, saga_id, correlation_id, payload):
        with self.session_factory() as session:
            session.add(
                SagaExecution(
                    saga_id=saga_id,
                    correlation_id=correlation_id,
                    workflow_type="TARGET_ONBOARDING",
                    status="PENDING",
                    current_step_index=0,
                    payload_json=payload,
                )
            )
            session.commit()

    def _set_execution(self, saga_id, status, step_index, error_reason=None):
        with self.session_factory() as session:
            execution = session.get(SagaExecution, saga_id)
            execution.status = status
            execution.current_step_index = step_index
            if error_reason is not None:
                execution.error_reason = error_reason
            session.commit()

    def _log_step(self, saga_id, step_name, direction, status):
        with self.session_factory() as session:
            session.add(
                SagaStepLog(saga_id=saga_id, step_name=step_name, direction=direction, status=status)
            )
            session.commit()

    def _compensate(self, saga_id, payload, completed):
        with self.session_factory() as session:
            already_compensated = set(
                session.scalars(
                    select(SagaStepLog.step_name).where(
                        SagaStepLog.saga_id == saga_id,
                        SagaStepLog.direction == "COMPENSATE",
                        SagaStepLog.status.in_(["SUCCEEDED", "NO_OP_COMPENSATED"]),
                    )
                )
            )

        for index, forward_name in reversed(completed):
            compensation_name = self.COMPENSATIONS[forward_name]
            if compensation_name in already_compensated:
                continue
            for attempt in range(1, self.max_compensation_attempts + 1):
                try:
                    result = getattr(self.steps, compensation_name)(saga_id, payload)
                    status = "NO_OP_COMPENSATED" if result.get("no_op") else "SUCCEEDED"
                    self._log_step(saga_id, compensation_name, "COMPENSATE", status)
                    break
                except Exception as error:
                    if attempt == self.max_compensation_attempts:
                        self._dead_letter(saga_id, index, compensation_name, attempt, payload)
                        self._set_execution(saga_id, "COMPENSATION_FAILED", index, str(error))
                        return False
                    delay = self.backoff_base_seconds * (2 ** (attempt - 1)) + self.jitter_fn()
                    self.sleep_fn(delay)

        with self.session_factory() as session:
            execution = session.get(SagaExecution, saga_id)
            execution.status = "ROLLED_BACK"
            dead_letter = session.get(SagaDeadLetter, saga_id)
            if dead_letter is not None:
                session.delete(dead_letter)
            session.commit()
        return True

    def _dead_letter(self, saga_id, index, step_name, attempts, payload):
        with self.session_factory() as session:
            dead_letter = session.get(SagaDeadLetter, saga_id)
            if dead_letter is None:
                dead_letter = SagaDeadLetter(saga_id=saga_id)
                session.add(dead_letter)
            dead_letter.failed_step_index = index
            dead_letter.failed_step = step_name
            dead_letter.attempts = attempts
            dead_letter.traceback_text = traceback.format_exc()
            dead_letter.payload_json = payload
            intervention_key = f"{saga_id}:intervention:{step_name}"
            if session.get(OutboxEvent, intervention_key) is None:
                session.add(
                    OutboxEvent(
                        idempotency_key=intervention_key,
                        event_type="SagaInterventionRequired",
                        payload_json={
                            "saga_id": saga_id,
                            "failed_step": step_name,
                            "attempts": attempts,
                            "priority": "HIGH",
                            "traceback": dead_letter.traceback_text,
                        },
                    )
                )
            session.commit()