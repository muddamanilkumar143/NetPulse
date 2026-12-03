# FastAPI + MySQL + SQLAlchemy Guide

This guide explains how to run the NetPulse FastAPI application with MySQL.
It follows the project's existing **synchronous SQLAlchemy 2.x** setup and
does not replace the current API with a separate async demo application.

## Stack and project files

- FastAPI serves the API at `http://127.0.0.1:8000`.
- SQLAlchemy uses the synchronous `mysql+pymysql` driver.
- Alembic applies database schema migrations.
- Pydantic validates API request and response data.

Relevant files:

- `app/main.py` — FastAPI application and lifespan.
- `app/config.py` — MySQL and storage configuration.
- `app/db/session.py` — SQLAlchemy engine, session factory, and dependency.
- `app/db/models.py` — device and alert ORM models.
- `app/repositories/mysql_device_repository.py` — MySQL persistence.
- `app/routes/devices.py` — REST endpoints.
- `alembic/versions/` — database migrations.

## 1. Install dependencies

From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Windows PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## 2. Create a MySQL database and user

Connect as a MySQL administrator and create a database and application user.
Replace the example password with a strong local secret:

```sql
CREATE DATABASE netpulse_db
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

CREATE USER 'netpulse_user'@'localhost'
    IDENTIFIED BY 'REPLACE_WITH_A_STRONG_PASSWORD';

GRANT ALL PRIVILEGES ON netpulse_db.* TO 'netpulse_user'@'localhost';
```

For connections from a different host, create a database account with an
appropriately restricted host pattern and configure MySQL networking and
firewall rules accordingly. Do not expose MySQL publicly or commit passwords.

## 3. Configure the application

Copy the example environment file and edit `.env`:

```bash
cp .env.example .env
```

Set the MySQL storage backend and credentials:

```dotenv
NETPULSE_STORAGE=mysql
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_DB=netpulse_db
MYSQL_USER=netpulse_user
MYSQL_PASSWORD=REPLACE_WITH_A_STRONG_PASSWORD
```

`app.config` builds a `mysql+pymysql` SQLAlchemy URL from these values. You
can instead supply `DATABASE_URL` directly:

```dotenv
DATABASE_URL=mysql+pymysql://netpulse_user:URL_ENCODED_PASSWORD@localhost:3306/netpulse_db?charset=utf8mb4
```

If the password contains URL-reserved characters, URL-encode it or use the
separate `MYSQL_*` settings. Keep `.env` local; the repository ignores it.

## 4. Apply migrations and run FastAPI

The application does not create MySQL tables automatically. Apply the checked
in Alembic migrations:

```bash
alembic history
alembic upgrade head
alembic current
```

Start the API:

```bash
uvicorn app.main:app --reload
```

Browse the interactive API documentation at
[`http://127.0.0.1:8000/docs`](http://127.0.0.1:8000/docs). The health check
is `GET /health`.

The migration history creates the device and alert tables, adds the device
location column.

## 5. Try the device API

Register a device:

```bash
curl -X POST http://127.0.0.1:8000/devices \
  -H "Content-Type: application/json" \
  -d '{
    "device_id": "RTR-201",
    "name": "Branch Router",
    "device_type": "router",
    "ip_address": "192.168.10.201",
    "status": "online",
    "location": "Branch Office"
  }'
```

Expected response: HTTP `201 Created` with the registered device. A duplicate
`device_id` returns HTTP `409 Conflict`.

List devices, or fetch one by ID:

```bash
curl http://127.0.0.1:8000/devices
curl http://127.0.0.1:8000/devices/RTR-201
```

Set a device offline. A transition from online to offline creates one alert;
repeating the same status does not add another alert:

```bash
curl -X PATCH http://127.0.0.1:8000/devices/RTR-201/status \
  -H "Content-Type: application/json" \
  -d '{"status":"offline"}'

curl http://127.0.0.1:8000/alerts
```

Valid device types are `router`, `switch`, and `server`. The REST API device
statuses are `online` and `offline`.

## 6. SQLAlchemy 2.x session and query examples

NetPulse uses regular synchronous SQLAlchemy sessions:

```python
from sqlalchemy import select

from app.db.models import DeviceModel
from app.db.session import SessionLocal

with SessionLocal() as session:
    device = session.get(DeviceModel, "RTR-201")
    devices = session.scalars(
        select(DeviceModel).order_by(DeviceModel.device_id)
    ).all()
    print(device, devices)
```

The FastAPI database dependency creates a session for MySQL-backed requests
and closes it when the request finishes. Repositories commit successful
mutations and roll back failed database operations.

## 7. Verify tests

Run the complete project test suite:

```bash
python -m pytest -q
```

Most tests use isolated SQLite databases or in-memory repositories; they do
not require a running MySQL server. To validate the MySQL connection itself,
apply the migrations and make an API request while MySQL is running.

### Test cases included

| Test area | Cases covered | Expected result |
|---|---|---|
| Device service | Register, reject duplicate, return not-found for missing IDs | Correct device response or service error |
| Offline alerts | Initial offline registration, online-to-offline transition, repeated offline update | Alert only on the online-to-offline transition |
| Mongo document mapping | Legacy documents and IP/location serialization | Location defaults to `None`; serialized fields are preserved |

### Verified test output

The full repository suite was run in the project environment:

```text
$ python -m pytest -q
..........                                                               [100%]
10 passed in 0.31s
```

The MySQL schema migrations were also applied, downgraded, and reapplied
against a temporary SQLite database. Alembic's metadata check reported:

```text
No new upgrade operations detected.
```

These are automated test and migration results. A live MySQL server was not
available for this verification, so use your MySQL instance to confirm its
credentials, connectivity, and migration permissions.

## 8. Example API outputs

The following are representative response bodies for the `RTR-201` requests
above. Timestamps are generated at request time.

![Illustrative FastAPI device registration, status update, and alert response output](docs/images/device-api-response.svg)

Successful device registration (`POST /devices`, HTTP `201`):

```json
{
  "device_id": "RTR-201",
  "name": "Branch Router",
  "device_type": "router",
  "ip_address": "192.168.10.201",
  "status": "online",
  "location": "Branch Office"
}
```

Listing devices (`GET /devices`, HTTP `200`) returns an array:

```json
[
  {
    "device_id": "RTR-201",
    "name": "Branch Router",
    "device_type": "router",
    "ip_address": "192.168.10.201",
    "status": "online",
    "location": "Branch Office"
  }
]
```

Updating status (`PATCH /devices/RTR-201/status`, HTTP `200`) returns:

```json
{
  "device_id": "RTR-201",
  "name": "Branch Router",
  "device_type": "router",
  "ip_address": "192.168.10.201",
  "status": "offline",
  "location": "Branch Office"
}
```

After the first online-to-offline transition, `GET /alerts` returns an alert
like:

```json
[
  {
    "device_id": "RTR-201",
    "message": "Device RTR-201 changed from online to offline.",
    "timestamp": "2026-12-03T04:30:00Z"
  }
]
```

Registering the same device ID again returns HTTP `409`:

```json
{
  "detail": "Device 'RTR-201' already exists."
}
```

Updating a device that does not exist returns HTTP `404`:

```json
{
  "detail": "Device 'MISSING' was not found."
}
```

Invalid request fields, such as an unsupported device type, are rejected by
FastAPI/Pydantic with HTTP `422 Unprocessable Entity`.

## Troubleshooting

- **Connection refused:** confirm the MySQL server is running and
  `MYSQL_HOST`/`MYSQL_PORT` are correct.
- **Access denied:** verify the user password and that the user is allowed to
  connect from the configured host.
- **Unknown database:** create `netpulse_db` before running migrations.
- **Missing tables:** run `alembic upgrade head` using the same `.env` as the
  API.
- **Driver import error:** activate the project virtual environment and
  reinstall with `python -m pip install -r requirements.txt`.
- **API using memory storage:** check that `.env` contains
  `NETPULSE_STORAGE=mysql` and that the process is started from the repository
  root.
