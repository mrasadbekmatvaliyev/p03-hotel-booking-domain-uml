#!/usr/bin/env python3
"""P03 Hotel Booking v1 baseline (single-module before P04 SOLID refactoring)."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from enum import Enum
import threading


class RoomType(str, Enum):
    STANDARD = "Standard"
    DELUXE = "Deluxe"


class ReservationStatus(str, Enum):
    CONFIRMED = "Confirmed"
    CANCELLED = "Cancelled"


@dataclass(frozen=True)
class Room:
    room_id: str
    room_type: RoomType
    max_guests: int = 1


@dataclass
class Reservation:
    reservation_id: str
    room_id: str
    night: str
    guest_name: str
    status: ReservationStatus = ReservationStatus.CONFIRMED


@dataclass(frozen=True)
class BookingResult:
    status: str
    reservation: Reservation | None = None
    message: str = ""


class ReservationStore:
    """In-memory store for rooms and reservations."""

    def __init__(self) -> None:
        self._rooms: dict[str, Room] = {
            "R7": Room("R7", RoomType.STANDARD, max_guests=1),
            "R8": Room("R8", RoomType.DELUXE, max_guests=1),
            "R101": Room("R101", RoomType.STANDARD, max_guests=1),
        }
        self._reservations: dict[str, Reservation] = {}
        self._seq = 0

    def list_rooms(self) -> list[Room]:
        return list(self._rooms.values())

    def get_room(self, room_id: str) -> Room | None:
        return self._rooms.get(room_id)

    def has_active_booking(self, room_id: str, night: str) -> bool:
        return any(
            r.room_id == room_id and r.night == night and r.status == ReservationStatus.CONFIRMED
            for r in self._reservations.values()
        )

    def next_id(self) -> str:
        self._seq += 1
        return f"RES-{self._seq:03d}"

    def save(self, reservation: Reservation) -> None:
        self._reservations[reservation.reservation_id] = reservation

    def get(self, reservation_id: str) -> Reservation | None:
        return self._reservations.get(reservation_id)


class EmailSender:
    """Concrete email notification sender (tightly coupled in P03 baseline)."""

    def __init__(self) -> None:
        self.sent_messages: list[str] = []

    def send_confirmation(self, reservation: Reservation) -> None:
        self.sent_messages.append(
            f"[EMAIL] Confirmed {reservation.reservation_id}: "
            f"Room {reservation.room_id} on {reservation.night} for {reservation.guest_name}"
        )


class BookingService:
    """v1 Hotel Booking service implementing R1-R5 with lock-based concurrency safety."""

    def __init__(self) -> None:
        self.store = ReservationStore()
        self.email_sender = EmailSender()
        self._lock = threading.Lock()

    def search_available_rooms(self, night: str) -> list[Room]:
        if not night or not night.strip():
            return []
        with self._lock:
            return [
                room
                for room in self.store.list_rooms()
                if not self.store.has_active_booking(room.room_id, night)
            ]

    def book(
        self,
        room_id: str,
        night: str,
        guest_name: str,
        guest_count: int = 1,
    ) -> BookingResult:
        if not room_id or not night or not guest_name.strip() or guest_count != 1:
            return BookingResult(
                status="InvalidRequest",
                message="v1 allows 1 room, 1 night, non-empty guest name, and max 1 guest.",
            )

        clean_guest = guest_name.strip()
        with self._lock:
            if self.store.get_room(room_id) is None:
                return BookingResult(status="RoomNotFound", message=f"Unknown room {room_id}.")
            if self.store.has_active_booking(room_id, night):
                return BookingResult(
                    status="Unavailable",
                    message=f"Room {room_id} is already booked for {night}.",
                )

            reservation = Reservation(
                reservation_id=self.store.next_id(),
                room_id=room_id,
                night=night,
                guest_name=clean_guest,
                status=ReservationStatus.CONFIRMED,
            )
            self.store.save(reservation)
            self.email_sender.send_confirmation(reservation)
            return BookingResult(
                status="Confirmed",
                reservation=reservation,
                message=f"Booked {room_id} for {night}.",
            )

    def view_booking(self, reservation_id: str) -> Reservation | None:
        with self._lock:
            return self.store.get(reservation_id)

    def cancel(self, reservation_id: str) -> BookingResult:
        with self._lock:
            reservation = self.store.get(reservation_id)
            if reservation is None:
                return BookingResult(status="NotFound", message=f"Reservation {reservation_id} not found.")
            if reservation.status == ReservationStatus.CANCELLED:
                return BookingResult(
                    status="AlreadyCancelled",
                    reservation=reservation,
                    message=f"Reservation {reservation_id} is already cancelled.",
                )
            reservation.status = ReservationStatus.CANCELLED
            self.store.save(reservation)
            return BookingResult(
                status="Cancelled",
                reservation=reservation,
                message=f"Cancelled reservation {reservation_id}.",
            )


def run_demo() -> int:
    service = BookingService()
    night = "2026-12-10"
    print("=== P03 Hotel Booking v1 Baseline Demo ===")
    print("Available:", [r.room_id for r in service.search_available_rooms(night)])
    res1 = service.book("R101", night, "Ada Lovelace", guest_count=1)
    print("Book R101:", res1.status, res1.reservation.reservation_id if res1.reservation else "")
    conflict = service.book("R101", night, "Grace Hopper", guest_count=1)
    print("Conflict R101:", conflict.status, "-", conflict.message)
    viewed = service.view_booking(res1.reservation.reservation_id) if res1.reservation else None
    print("View:", viewed)
    cancelled = service.cancel(res1.reservation.reservation_id) if res1.reservation else None
    print("Cancel:", cancelled.status if cancelled else None)
    print("Available after cancel:", [r.room_id for r in service.search_available_rooms(night)])
    print("Sent emails:", service.email_sender.sent_messages)
    return 0


def run_race(threads: int = 10) -> int:
    service = BookingService()
    night = "2026-12-11"
    barrier = threading.Barrier(threads)

    def attempt(idx: int) -> BookingResult:
        barrier.wait()
        return service.book("R101", night, f"Guest-{idx}", guest_count=1)

    with ThreadPoolExecutor(max_workers=threads) as pool:
        results = list(pool.map(attempt, range(threads)))

    confirmed = [r for r in results if r.status == "Confirmed"]
    unavailable = [r for r in results if r.status == "Unavailable"]
    assert len(confirmed) == 1
    assert len(unavailable) == threads - 1
    assert len(service.email_sender.sent_messages) == 1
    print(f"Race invariant PASSED: {len(confirmed)} Confirmed, {len(unavailable)} Unavailable.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="P03 Hotel Booking v1 Baseline")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--race", action="store_true")
    args = parser.parse_args()
    if not args.demo and not args.race:
        parser.print_help()
        return 0
    if args.demo:
        run_demo()
    if args.race:
        run_race()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
