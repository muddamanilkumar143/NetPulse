# NetPulse React UI

React + TypeScript frontend for the MongoDB-backed NetPulse FastAPI project.

## Run locally

1. Start MongoDB using your local installation or MongoDB Atlas.
2. In `netpulse-mongoDB/`, configure `.env` using its `.env.example`, then start the backend:

   ```bash
   cd ../netpulse-mongoDB
   source .venv/bin/activate
   uvicorn app.main:app --reload
   ```

3. In `react-ui/`, configure the frontend API URL and start Vite:

   ```bash
   cp .env.example .env
   npm install
   npm run dev
   ```

4. Open http://localhost:5173.

The UI reads devices, alerts, and API health from the backend. It supports
device registration, status changes, device search, and alert viewing. The
backend enables CORS for `localhost:5173` and `127.0.0.1:5173`.

## Build

```bash
npm run build
```
