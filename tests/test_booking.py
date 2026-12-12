"""Unit and concurrency tests for P03 Hotel Booking v1 baseline (R1-R5)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from booking_app import BookingService, ReservationStatus


class P03BookingBaselineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.service = BookingService()

    def test_search_available_returns_seeded_rooms(self) -> None:
        rooms = self.service.search_available_rooms("2026-12-10")
        self.assertEqual({r.room_id for r in rooms}, {"R7", "R8", "R101"})

    def test_valid_booking_updates_availability_and_sends_email(self) -> None:
        res = self.service.book("R101", "2026-12-10", "Ada Lovelace", guest_count=1)
        self.assertEqual(res.status, "Confirmed")
        self.assertEqual(len(self.service.email_sender.sent_messages), 1)
        available = {r.room_id for r in self.service.search_available_rooms("2026-12-10")}
        self.assertEqual(available, {"R7", "R8"})

    def test_reject_invalid_request(self) -> None:
        res = self.service.book("R7", "2026-12-10", "Ada", guest_count=2)
        self.assertEqual(res.status, "InvalidRequest")
        self.assertEqual(len(self.service.email_sender.sent_messages), 0)

    def test_reject_conflict_as_unavailable(self) -> None:
        self.assertEqual(self.service.book("R101", "2026-12-10", "Ada", 1).status, "Confirmed")
        self.assertEqual(self.service.book("R101", "2026-12-10", "Bob", 1).status, "Unavailable")
        self.assertEqual(len(self.service.email_sender.sent_messages), 1)

    def test_view_and_cancel_frees_room(self) -> None:
        booked = self.service.book("R8", "2026-12-10", "Alan", 1)
        assert booked.reservation is not None
        res_id = booked.reservation.reservation_id
        self.assertEqual(self.service.view_booking(res_id).status, ReservationStatus.CONFIRMED)
        self.assertEqual(self.service.cancel(res_id).status, "Cancelled")
        self.assertEqual(self.service.cancel(res_id).status, "AlreadyCancelled")
        self.assertEqual(self.service.book("R8", "2026-12-10", "Grace", 1).status, "Confirmed")

    def test_concurrent_race_allows_only_one_booking(self) -> None:
        threads = 10
        barrier = threading.Barrier(threads)

        def attempt(i: int) -> str:
            barrier.wait()
            return self.service.book("R7", "2026-12-15", f"Guest-{i}", 1).status

        with ThreadPoolExecutor(max_workers=threads) as pool:
            statuses = list(pool.map(attempt, range(threads)))

        self.assertEqual(statuses.count("Confirmed"), 1)
        self.assertEqual(statuses.count("Unavailable"), threads - 1)


if __name__ == "__main__":
    unittest.main()
