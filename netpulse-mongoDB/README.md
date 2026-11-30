# NetPulse MongoDB

MongoDB-only FastAPI version of the NetPulse network-device monitoring API.
This project stores devices and alerts in MongoDB; it does not include the
MySQL or in-memory backends.

## Setup

From this directory, create and activate a virtual environment, then install
the dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Edit `.env` if MongoDB is not available at `mongodb://localhost:27017`. Start a
MongoDB server, then run the API:

```bash
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs for the API. Startup creates the device and
alert collection indexes, including a unique index on `device_id`.
The backend allows browser requests from the React development server at
`http://localhost:5173` and `http://127.0.0.1:5173`.

## Endpoints

- `GET /health`
- `POST /devices`
- `GET /devices`
- `GET /devices/{device_id}`
- `PATCH /devices/{device_id}/status`
- `GET /alerts`

Changing a device from `online` to `offline` creates an alert. Repeating the
offline update does not create another alert.

## Tests

```bash
python -m pytest -q
```
