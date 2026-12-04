import asyncio
import unittest

from trip_saga_lab import (
    IdempotencyRegistry,
    TripContext,
    TripSagaOrchestrator,
    TripEventBus,
    build_choreographed_trip,
    build_steps,
    BookingEvent,
    cannot_refund_concert,
    NonRefundablePivotError,
)


class TripSagaTests(unittest.TestCase):
    def run_async(self, coro):
        return asyncio.run(coro)

    def test_orchestration_cab_failure_rolls_back_lifo(self):
        ctx = TripContext(fail_cab=True)
        orchestrator = TripSagaOrchestrator(build_steps(), IdempotencyRegistry())

        ctx = self.run_async(orchestrator.execute(ctx))

        self.assertEqual(orchestrator.status, "ROLLED_BACK")
        self.assertIsNone(ctx.flight_ref)
        self.assertIsNone(ctx.hotel_ref)
        self.assertIsNone(ctx.concert_ref)
        self.assertIn("No cabs available", ctx.failure_reason)

    def test_full_success_crosses_pivot(self):
        ctx = TripContext(fail_cab=False)
        orchestrator = TripSagaOrchestrator(build_steps(), IdempotencyRegistry())

        ctx = self.run_async(orchestrator.execute(ctx))

        self.assertEqual(orchestrator.status, "COMPLETED")
        self.assertIsNotNone(ctx.flight_ref)
        self.assertIsNotNone(ctx.hotel_ref)
        self.assertIsNotNone(ctx.cab_ref)
        self.assertIsNotNone(ctx.concert_ref)

    def test_duplicate_execution_uses_cached_results(self):
        ctx = TripContext(fail_cab=False)
        registry = IdempotencyRegistry()
        orchestrator = TripSagaOrchestrator(build_steps(), registry)

        first = self.run_async(orchestrator.execute(ctx))
        first_refs = (first.flight_ref, first.hotel_ref, first.cab_ref, first.concert_ref)
        second = self.run_async(orchestrator.execute(ctx))

        self.assertEqual(first_refs, (second.flight_ref, second.hotel_ref, second.cab_ref, second.concert_ref))
        self.assertEqual(orchestrator.status, "COMPLETED")

    def test_choreography_compensates_in_reverse_event_order(self):
        ctx = TripContext(fail_cab=True)
        bus = TripEventBus(IdempotencyRegistry())
        build_choreographed_trip(bus)

        self.run_async(bus.publish(BookingEvent("TripRequested", ctx.correlation_id), ctx))

        self.assertEqual(
            bus.event_log,
            ["TripRequested", "FlightBooked", "HotelBooked", "CabBookingFailed", "HotelCancelled", "FlightCancelled"],
        )
        self.assertIsNone(ctx.flight_ref)
        self.assertIsNone(ctx.hotel_ref)
        self.assertIsNone(ctx.concert_ref)

    def test_pivot_cannot_be_refunded(self):
        ctx = TripContext(fail_cab=False)

        with self.assertRaises(NonRefundablePivotError):
            self.run_async(cannot_refund_concert(ctx))

    def test_misplaced_pivot_leaves_unrecoverable_commit(self):
        steps = build_steps()
        misplaced_pivot = steps.pop()
        ctx = TripContext(fail_cab=True)
        misplaced_steps = [misplaced_pivot, *steps]
        orchestrator = TripSagaOrchestrator(misplaced_steps, IdempotencyRegistry())

        with self.assertRaises(NonRefundablePivotError):
            self.run_async(orchestrator.execute(ctx))

        self.assertIsNotNone(ctx.concert_ref)


if __name__ == "__main__":
    unittest.main()
