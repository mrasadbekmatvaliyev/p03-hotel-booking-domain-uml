# Hotel Booking — Design Notes

## Why Design Before Coding?

Jumping straight into code for a reservation system often hides subtle state and concurrency bugs—such as allowing double-bookings under race conditions, leaking inconsistent status transitions after cancellation, or hard-coding infrastructure details into business rules. Designing upfront with lightweight domain models and UML diagrams gives us:

1. **Shared vocabulary & explicit constraints:** Everyone agrees on what a `Room`, `Reservation`, `Unavailable` conflict, and `Cancelled` state mean before writing code.
2. **Early edge-case discovery:** Tracing sequence and activity flows exposes race conditions (two concurrent guests booking `R101` for the same night) and invalid state transitions (cancelling twice) while changes are cheap.
3. **Clear boundaries:** Separating actors, use cases, domain state, and notifications prevents accidental feature creep outside v1 scope (1 room, 1 night, max 1 guest).

---

## P03 — 9-Step Domain & UML Workshop Notes

### Step 1: Clarify Scope, Actors & v1 Boundaries
- **Actors:**
  - **Guest:** Searches available rooms, books a room, views a booking, cancels a booking.
  - **Staff (Front Desk):** Assists guests by viewing or cancelling reservations and inspecting room availability.
- **v1 Scope Constraints:**
  - Rooms seeded: `R7` (`Standard`, 1 guest), `R8` (`Deluxe`, 1 guest), `R101` (`Standard`, 1 guest).
  - Each booking is strictly **1 room, 1 night, max 1 guest**.
  - Out of scope in v1: multi-night stays, group bookings, waitlists, real payment gateways.

### Step 2: Identify Business Rules & Invariants (`R1–R5`)
- Captured in [`requirements.md`](./requirements.md):
  - `R1`: Single room, single night, max 1 guest validation.
  - `R2`: Room must exist and be free for the requested night.
  - `R3`: Conflicting bookings (including concurrent race attempts) are rejected as `Unavailable`.
  - `R4`: View booking by ID; cancel active booking to transition to `Cancelled` and release the room-night slot.
  - `R5`: Send booking confirmation on success.

### Step 3: Extract Domain Nouns & Verbs
- **Nouns (Candidate Types):** `Room`, `RoomType` (`Standard` / `Deluxe`), `Night` (ISO date string), `Reservation`, `ReservationStatus` (`Confirmed` / `Cancelled`), `BookingResult`, `BookingService`, `ReservationStore`, `EmailSender`.
- **Verbs (Operations):** `search_available_rooms(night)`, `book(room_id, night, guest_name, guest_count)`, `view_booking(reservation_id)`, `cancel(reservation_id)`, `send_confirmation(...)`.

### Step 4: Use Case Diagram (`Use cases` page)
- Mapped Guest and Staff interactions with the `Hotel Booking System` boundary:
  - `Search Available Rooms`
  - `Book Room` (includes conflict check)
  - `View Booking`
  - `Cancel Booking`
- External system actor: `Notification / Email Service` (triggered by `Book Room`).

### Step 5: Domain & Service Class Diagram (`Classes` page)
- Modeled `BookingService` holding direct references to concrete `ReservationStore` and `EmailSender` (intentional P03 baseline before P04 refactoring), managing `Room` and `Reservation` entities and returning `BookingResult`.

### Step 6: Sequence Diagram — Book (`Sequence - book` page)
- Traced two paths from `Guest` -> `BookingService`:
  1. **Success path:** Acquire lock -> check room exists & slot free in `ReservationStore` -> save `Confirmed` reservation -> call `EmailSender.send_confirmation` -> return `Confirmed` + `reservation_id`.
  2. **Conflict path (`alt`):** Slot already has `Confirmed` reservation -> release lock -> return `Unavailable` without storing a duplicate or sending confirmation.

### Step 7: Sequence Diagram — Cancel (`Sequence - cancel` page)
- Traced `Guest/Staff` -> `BookingService.cancel(reservation_id)` -> `ReservationStore`:
  - If `Confirmed`: transition status to `Cancelled`, freeing `(room_id, night)` for future searches/bookings.
  - If missing or already `Cancelled`: return explicit error status (`NotFound` / `AlreadyCancelled`).

### Step 8: Activity Diagram — Book (`Activity - book` page)
- Modeled the full decision flow: validate `R1` (1 room, 1 night, `guest_count == 1`) -> acquire synchronization lock -> check `R2/R3` room existence & slot availability -> if free, persist `Confirmed` reservation and send confirmation; if taken, emit `Unavailable` -> release lock -> return result.

### Step 9: Validate Design Against Edge Cases (`--demo` & `--race`)
- Verified how `--demo` exercises search -> book (`R101`) -> conflict (`Unavailable`) -> view -> cancel -> re-book.
- Verified how `--race` spawns concurrent threads trying to book the same `(room_id, night)` simultaneously and guarantees exactly **1** `Confirmed` and **N-1** `Unavailable`.
