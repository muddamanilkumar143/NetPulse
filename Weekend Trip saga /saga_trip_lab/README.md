# Weekend Trip Saga Lab

A dependency-free Python lab comparing orchestrated and choreographed sagas. It demonstrates compensatable transactions, a non-refundable pivot transaction, idempotency, and event compensation.

## Run

```bash
cd "saga_trip_lab"
python3 trip_saga_lab.py
```

## Test

```bash
python3 -m unittest -v test_trip_saga.py
```

Python 3.10 or newer is sufficient; Python 3.12+ is recommended.

## Scenarios

- **A - Orchestration:** Cab failure rolls back Hotel and Airline in LIFO order.
- **B - Choreography:** Event handlers publish compensating events from Hotel to Airline.
- **C - Happy path:** Flight, Hotel, Cab, and Concert complete; the Concert pivot is crossed last.

## Hands-on Challenges

1. Move `book_concert` to the first position to demonstrate an irreversible misplaced pivot.
2. Execute the same orchestrator twice with the same context and registry to verify cached forward actions.
3. Rename the four service steps to `register_node`, `assign_probe_slot`, `enable_alert_rule`, and `page_oncall_sre`.
