from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, JSON, String, Text, create_engine
from sqlalchemy.orm import declarative_base, relationship, sessionmaker
from sqlalchemy.pool import StaticPool

Base = declarative_base()


def _new_id() -> str:
    return str(uuid4())


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SagaExecution(Base):
    __tablename__ = "saga_executions"

    saga_id = Column(String(36), primary_key=True, default=_new_id)
    correlation_id = Column(String(36), nullable=False)
    workflow_type = Column(String(100), nullable=False)
    status = Column(String(32), nullable=False, default="PENDING")
    current_step_index = Column(Integer, nullable=False, default=0)
    payload_json = Column(JSON, nullable=False)
    error_reason = Column(Text)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now)
    step_logs = relationship("SagaStepLog", back_populates="execution", cascade="all, delete-orphan")


class SagaStepLog(Base):
    __tablename__ = "saga_step_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    saga_id = Column(String(36), ForeignKey("saga_executions.saga_id"), nullable=False, index=True)
    step_name = Column(String(100), nullable=False)
    direction = Column(String(16), nullable=False)
    status = Column(String(32), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utc_now)
    execution = relationship("SagaExecution", back_populates="step_logs")


class IdempotencyRecord(Base):
    __tablename__ = "saga_idempotency_records"

    idempotency_key = Column(String(200), primary_key=True)
    status = Column(String(32), nullable=False)
    result_json = Column(JSON)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utc_now)


class OutboxEvent(Base):
    __tablename__ = "saga_outbox_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    idempotency_key = Column(String(200), nullable=False, unique=True)
    event_type = Column(String(100), nullable=False)
    payload_json = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utc_now)


class SagaDeadLetter(Base):
    __tablename__ = "saga_dead_letters"

    saga_id = Column(String(36), ForeignKey("saga_executions.saga_id"), primary_key=True)
    failed_step_index = Column(Integer, nullable=False)
    failed_step = Column(String(100), nullable=False)
    attempts = Column(Integer, nullable=False)
    traceback_text = Column(Text, nullable=False)
    payload_json = Column(JSON, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utc_now)


class NetworkTarget(Base):
    __tablename__ = "saga_network_targets"

    target_id = Column(String(36), primary_key=True)
    ip_address = Column(String(64), nullable=False, unique=True)
    status = Column(String(32), nullable=False)
    probe_slot = Column(String(100))
    alert_enabled = Column(Boolean, nullable=False, default=False)


def create_session_factory(database_url: str = "sqlite+pysqlite:///:memory:"):
    engine_options = {"future": True}
    if database_url.endswith(":memory:"):
        engine_options.update(connect_args={"check_same_thread": False}, poolclass=StaticPool)
    engine = create_engine(database_url, **engine_options)
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)