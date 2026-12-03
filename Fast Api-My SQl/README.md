# NetPulse FastAPI + SQLAlchemy Lab

This lab demonstrates FastAPI with SQLAlchemy 2.0 async sessions.

## Verify prerequisites

```bash
cd "$(git rev-parse --show-toplevel)"
source .venv/bin/activate
cd "Fast Api-My SQl"
python -m pip install -r requirements.txt
```

## Run with SQLite

```bash
cd "Fast Api-My SQl"
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn fastapi_sqlalchemy_lab:app --host 0.0.0.0 --port 8000 --reload
```

Open:

- API: http://127.0.0.1:8000
- Swagger: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc

## Run tests

```bash
pytest test_fastapi_sqlalchemy.py -v
```

The tests use an isolated SQLite database by default. Set `TEST_DATABASE_URL` to a MySQL URL to test against MySQL.

## Run MySQL with Docker

```bash
cd "$(git rev-parse --show-toplevel)/Fast Api-My SQl"
docker compose up -d

export DATABASE_URL="mysql+aiomysql://netpulse_user:netpulse_pass@127.0.0.1:3306/netpulse_db?charset=utf8mb4"
python -m uvicorn fastapi_sqlalchemy_lab:app --host 0.0.0.0 --port 8000 --reload
```

Docker Compose creates:

- Database: `netpulse_db`
- Application user: `netpulse_user`
- Application password: `netpulse_pass`
- Root password: `rootpass`

Create the dedicated test database:

```bash
mysql -h 127.0.0.1 -u root -prootpass -e "CREATE DATABASE IF NOT EXISTS netpulse_test_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci; GRANT ALL PRIVILEGES ON netpulse_test_db.* TO 'netpulse_user'@'%'; FLUSH PRIVILEGES;"

export TEST_DATABASE_URL="mysql+aiomysql://netpulse_user:netpulse_pass@127.0.0.1:3306/netpulse_test_db?charset=utf8mb4"
python -m pytest test_fastapi_sqlalchemy.py -v
```

## Live endpoints

```bash
curl http://127.0.0.1:8000/health
curl -X POST http://127.0.0.1:8000/devices \
  -H "Content-Type: application/json" \
  -d '{"hostname":"edge-sw-01","ip_address":"192.168.10.1"}'
curl -X PATCH "http://127.0.0.1:8000/devices/1/status?new_status=MAINTENANCE"
curl http://127.0.0.1:8000/devices
```
