import os
from contextlib import asynccontextmanager, contextmanager
from datetime import datetime, timezone
from typing import Any

import psycopg2
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://netpulse:netpulse@postgres:5432/netpulse",
)
AI_EXPLAINER_URL = os.getenv("AI_EXPLAINER_URL", "").strip()


class DeviceCreate(BaseModel):
    device_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    device_type: str = "router"
    ip_address: str
    status: str = "online"
    location: str | None = None


def connect() -> Any:
    return psycopg2.connect(DATABASE_URL)


@contextmanager
def db_connection():
    connection = connect()
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def initialize_database() -> None:
    with db_connection() as connection, connection.cursor() as cursor:
        cursor.execute(
            """CREATE TABLE IF NOT EXISTS devices (
                device_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                device_type TEXT NOT NULL,
                ip_address INET NOT NULL,
                status TEXT NOT NULL DEFAULT 'online',
                location TEXT,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )"""
        )
        cursor.execute(
            """CREATE TABLE IF NOT EXISTS alerts (
                id BIGSERIAL PRIMARY KEY,
                device_id TEXT NOT NULL,
                message TEXT NOT NULL,
                timestamp TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )"""
        )


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    yield


app = FastAPI(title="NetPulse Kubernetes Lab API", lifespan=lifespan)


def device_record(row: tuple[Any, ...]) -> dict[str, Any]:
    return {
        "device_id": row[0],
        "name": row[1],
        "device_type": row[2],
        "ip_address": str(row[3]),
        "status": row[4],
        "location": row[5],
    }


@app.get("/health")
def health() -> dict[str, str]:
    try:
        with db_connection() as connection, connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except psycopg2.Error as error:
        raise HTTPException(status_code=503, detail="database unavailable") from error
    return {"status": "ok"}


@app.get("/devices")
def list_devices() -> list[dict[str, Any]]:
    with db_connection() as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT device_id, name, device_type, ip_address, status, location "
            "FROM devices ORDER BY device_id"
        )
        return [device_record(row) for row in cursor.fetchall()]


@app.post("/devices", status_code=201)
def register_device(device: DeviceCreate) -> dict[str, Any]:
    try:
        with db_connection() as connection, connection.cursor() as cursor:
            cursor.execute(
                """INSERT INTO devices
                   (device_id, name, device_type, ip_address, status, location)
                   VALUES (%s, %s, %s, %s, %s, %s)
                   RETURNING device_id, name, device_type, ip_address, status, location""",
                (
                    device.device_id,
                    device.name,
                    device.device_type,
                    device.ip_address,
                    device.status,
                    device.location,
                ),
            )
            return device_record(cursor.fetchone())
    except psycopg2.errors.UniqueViolation as error:
        raise HTTPException(status_code=409, detail="device already exists") from error
    except psycopg2.errors.InvalidTextRepresentation as error:
        raise HTTPException(status_code=422, detail="invalid IP address") from error


@app.get("/alerts")
def list_alerts() -> list[dict[str, Any]]:
    with db_connection() as connection, connection.cursor() as cursor:
        cursor.execute(
            "SELECT device_id, message, timestamp FROM alerts ORDER BY timestamp DESC LIMIT 100"
        )
        return [
            {"device_id": row[0], "message": row[1], "timestamp": row[2].isoformat()}
            for row in cursor.fetchall()
        ]


@app.post("/alerts", status_code=201)
def create_alert(alert: dict[str, str]) -> dict[str, Any]:
    device_id = alert.get("device_id", "").strip()
    message = alert.get("message", "").strip()
    if not device_id or not message:
        raise HTTPException(status_code=422, detail="device_id and message are required")
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO alerts (device_id, message) VALUES (%s, %s) RETURNING timestamp",
            (device_id, message),
        )
        timestamp = cursor.fetchone()[0]
    return {"device_id": device_id, "message": message, "timestamp": timestamp.isoformat()}


@app.post("/ai-explainer")
def explain_alert(alert: dict[str, str]) -> dict[str, str]:
    message = alert.get("message", "").strip()
    if not message:
        raise HTTPException(status_code=422, detail="message is required")
    if AI_EXPLAINER_URL:
        import requests

        try:
            response = requests.post(
                AI_EXPLAINER_URL,
                json={"message": message, "device_id": alert.get("device_id", "")},
                timeout=10,
            )
            response.raise_for_status()
            result = response.json()
            return {"explanation": str(result.get("explanation", result))}
        except (requests.RequestException, ValueError) as error:
            raise HTTPException(status_code=502, detail="AI explainer service unavailable") from error
    return {
        "explanation": f"Alert received at {datetime.now(timezone.utc).isoformat()}: {message}. "
        "Check device reachability, interface status, and recent configuration changes."
    }
