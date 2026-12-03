# FastAPI + MySQL + SQLAlchemy 2.0 Lab

## Project Overview

This lab demonstrates an asynchronous FastAPI application using SQLAlchemy 2.0 and an async MySQL driver. SQLite is used as the default local fallback, while MySQL 8.0 can be enabled through Docker.

The application manages network devices and device alert events.

## Project Structure

```text
Fast Api-My SQl/
├── fastapi_sqlalchemy_lab.py
├── test_fastapi_sqlalchemy.py
├── docker-compose.yml
├── requirements.txt
├── .env.example
├── README.md
└── FASTAPI_MYSQL_SQLALCHEMY_LAB.md
```

## Prerequisites

- Python 3.10 or newer
- Docker and Docker Compose
- VS Code terminal
- Virtual environment support

## Environment Setup

```bash
cd "$(git rev-parse --show-toplevel)"
source .venv/bin/activate
cd "Fast Api-My SQl"
python -m pip install -r requirements.txt
```

## Run with SQLite

SQLite requires no external database server:

```bash
cd "$(git rev-parse --show-toplevel)/Fast Api-My SQl"
python -m uvicorn fastapi_sqlalchemy_lab:app --host 127.0.0.1 --port 8000 --reload
```

Open:

- Swagger UI: http://127.0.0.1:8000/docs
- OpenAPI schema: http://127.0.0.1:8000/openapi.json
- Health endpoint: http://127.0.0.1:8000/health
- Devices: http://127.0.0.1:8000/devices

SQLite health output:

```json
{"status":"ok","database":"sqlite"}
```

## Start MySQL with Docker

```bash
cd "$(git rev-parse --show-toplevel)/Fast Api-My SQl"
docker compose up -d
```

Docker configuration:

- Container: `netpulse-mysql`
- Database: `netpulse_db`
- Application user: `netpulse_user`
- Application password: `netpulse_pass`
- Root password: `rootpass`
- Port: `3306`

Check the container:

```bash
docker compose ps
docker compose logs mysql
```

## Configure the MySQL URL

Linux or macOS:

```bash
export DATABASE_URL="mysql+aiomysql://netpulse_user:netpulse_pass@127.0.0.1:3306/netpulse_db?charset=utf8mb4"
```

Windows PowerShell:

```powershell
$env:DATABASE_URL="mysql+aiomysql://netpulse_user:netpulse_pass@127.0.0.1:3306/netpulse_db?charset=utf8mb4"
```

Start FastAPI:

```bash
python -m uvicorn fastapi_sqlalchemy_lab:app --host 127.0.0.1 --port 8000 --reload
```

MySQL health output:

```json
{"status":"ok","database":"mysql"}
```

## API Endpoints

### Create a Device

```bash
curl -X POST http://127.0.0.1:8000/devices \
  -H "Content-Type: application/json" \
  -d '{"hostname":"edge-sw-01","ip_address":"192.168.10.1"}'
```

Example `201 Created` output:

```json
{
  "id": 1,
  "hostname": "edge-sw-01",
  "ip_address": "192.168.10.1",
  "status": "ACTIVE",
  "created_at": "2026-12-03T05:20:21",
  "alerts": [
    {
      "id": 1,
      "severity": "INFO",
      "message": "Device edge-sw-01 onboarded"
    }
  ]
}
```

### Update Device Status

```bash
curl -X PATCH "http://127.0.0.1:8000/devices/1/status?new_status=MAINTENANCE"
```

Example `200 OK` output:

```json
{
  "id": 1,
  "hostname": "edge-sw-01",
  "ip_address": "192.168.10.1",
  "status": "MAINTENANCE",
  "created_at": "2026-12-03T05:20:21",
  "alerts": [
    {
      "id": 1,
      "severity": "INFO",
      "message": "Device edge-sw-01 onboarded"
    },
    {
      "id": 2,
      "severity": "WARNING",
      "message": "Status changed to MAINTENANCE"
    }
  ]
}
```

### List Devices

```bash
curl http://127.0.0.1:8000/devices
```

### Test Duplicate Hostname

```bash
curl -X POST http://127.0.0.1:8000/devices \
  -H "Content-Type: application/json" \
  -d '{"hostname":"edge-sw-01","ip_address":"192.168.10.1"}'
```

Expected HTTP status:

```text
409 Conflict
```

### Test Missing Device

```bash
curl -X PATCH "http://127.0.0.1:8000/devices/9999/status?new_status=OFFLINE"
```

Expected HTTP status:

```text
404 Not Found
```

## Run Test Cases

```bash
cd "$(git rev-parse --show-toplevel)"
source .venv/bin/activate
cd "Fast Api-My SQl"
python -m pytest test_fastapi_sqlalchemy.py -v
```

Verified test result:

```text
collected 4 items

test_onboard_device_creates_node_and_initial_alert PASSED
test_duplicate_hostname_returns_409_and_rolls_back_atomically PASSED
test_update_status_appends_warning_alert_and_lists_devices PASSED
test_update_nonexistent_device_returns_404 PASSED

4 passed in 1.00s
```

## Run Tests with MySQL

Create the test database:

```bash
docker exec -it netpulse-mysql mysql -uroot -prootpass -e "
CREATE DATABASE IF NOT EXISTS netpulse_test_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
GRANT ALL PRIVILEGES ON netpulse_test_db.* TO 'netpulse_user'@'%';
FLUSH PRIVILEGES;
"
```

Set the test database URL:

```bash
export TEST_DATABASE_URL="mysql+aiomysql://netpulse_user:netpulse_pass@127.0.0.1:3306/netpulse_test_db?charset=utf8mb4"
python -m pytest test_fastapi_sqlalchemy.py -v
```

## Troubleshooting

### Can't connect to MySQL

Check that Docker is running:

```bash
docker compose ps
```

Verify port `3306`:

```bash
ss -ltn | grep ':3306'
```

### Missing cryptography package

```bash
python -m pip install cryptography
```

### Duplicate hostname

The unique constraint on `hostname` returns `409 Conflict` and rolls back the transaction.

### MissingGreenlet

Use `selectinload(DeviceNode.alerts)` when returning devices or serializing relationship data. The session is configured with `expire_on_commit=False`.

### MySQL server has gone away

The MySQL engine uses:

- `pool_pre_ping=True`
- `pool_recycle=1800`

### Swagger JavaScript not loading

If Swagger CDN resources are blocked by the network, open the live schema at:

```text
http://127.0.0.1:8000/openapi.json
```

## Stop the Project

Stop FastAPI with `Ctrl+C`.

Stop MySQL:

```bash
docker compose down
```

Remove MySQL data:

```bash
docker compose down -v
```
