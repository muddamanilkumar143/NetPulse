# NetPulse Project Guide

## Architecture
- The MongoDB-backed FastAPI API is in `netpulse-mongoDB/` and runs at `http://localhost:8000`.
- The React + TypeScript + Vite frontend is in `react-ui/` and runs at `http://localhost:5173`.
- The original root-level FastAPI application is separate from these projects.

## Frontend conventions
- Centralize HTTP calls in `react-ui/src/api/` and configure the base URL with `VITE_API_BASE_URL`.
- Match API payloads to the Pydantic models in `netpulse-mongoDB/app/models.py`.
- Use functional React components and explicit loading and error states for API requests.
- Do not hardcode the API URL in UI components.
- Never commit `.env` files; keep `.env.example` in sync with required variables.
