# FIXPRO Stage 5 — Persistent notifications

Stage 4 accepted by the project owner. Stage 5 adds persistent, account-specific **in-app** notifications for already-implemented booking and complaint workflows. Advertisement and chat notifications will be integrated at Stages 6 and 7. Real-time WebSockets remain Stage 8; this stage polls REST APIs without manual refresh.

## Upgrade (existing Stage 4)

1. Back up the database and media volume as usual. Keep the same project root, .env, Compose project name, and volumes.
2. Extract the Stage 5 upgrade ZIP directly into the existing project root, allowing overwrites. Do not extract it as a nested project.
3. Run from your existing project root:

```powershell
docker compose up -d --build
docker compose ps
docker compose logs --tail=80 backend
docker compose logs --tail=80 notification-worker
docker compose exec backend python manage.py migrate --noinput
```

The new worker starts when backend health succeeds (after migrations). Both applications use the same PostgreSQL database. There are no new secrets or external services. The new container is **notification-worker**, with no exposed port. Do not run docker compose down -v or reset migrations.

Stage 5 also delivers existing **unprocessed** recognized events stored by Stages 2–4. They appear at their original event time; old assignment-removal events may have no accessible link. Already-processed events are not delivered again. This catch-up is intentional, so all previously queued events are accounted for; current active recipients are calculated at processing time. An old booking without an event is not reconstructed. No old event or business record is deleted.

## Architecture and database

- **Notification:** recipient FK, source namespace, UUID event ID, kind, title/message, typed resource target, event timestamp, creation time, nullable read_at. Unique database constraint on (recipient, event_source, event_id). Indexed inbox and unread queries. Target identifiers are positive; target types constrained. Direct arbitrary URL storage is not permitted.
- Existing BookingEvent and ComplaintEvent remain transactional outboxes. Add attempt_count, next_attempt_at, and partial indexes on pending events. These are additive migrations.
- Booking or complaint action writes its event in the same domain transaction. The independent background worker sees only committed events. It locks one event with PostgreSQL SELECT FOR UPDATE SKIP LOCKED, computes authorized recipients, inserts notifications idempotently, and sets processed_at in the same database transaction. A crash or insert/acknowledgement failure rolls back both, leaving the event pending. Multiple workers can run without duplicate notifications.
- Worker checks up to 100 ready events per source every 2 seconds. Failed events retain their pending state, increase attempt_count and retry using exponential backoff capped at five minutes; other ready events can proceed. Unsupported future event kinds are left unprocessed, not silently discarded. Error logs contain event source/ID and exception type, not private payloads. Monitor worker logs and pending events during operation; no production monitoring dashboard is included.
- The frontend polls unread counts and inbox every 10 seconds on visible pages, refreshes on focus, and updates the badge after read actions. Typical delay in foreground is roughly one worker interval plus one frontend polling interval, depending on backlog and load. The inbox is the database source of truth. No WebSockets, SMS, email, browser push, external service or server-side notification for non-registered guests is implemented.

## Recipient matrix (Stage 5)

| Event | Recipients |
|---|---|
| New booking (registered or guest) | Active users with Manager portal permission, including Administrators |
| Booking status changed (including customer cancellation) | Active registered owner with Customer permission, not staff |
| Technician assigned | The affected active Technician |
| Technician unassigned (including cancellation/replacement) | The affected active Technician |
| New complaint | Active Managers/Administrators |
| Customer complaint follow-up | Active Managers/Administrators |
| Staff complaint response | Active registered complaint owner |
| Complaint status changed | Active registered complaint owner |

Delivery follows current portal permissions at processing time; direct Manager permission and group grants are both respected. No blanket notification to all employees. No one receives notifications belonging to other accounts. No booking-status notification for guests; managers still receive new guest-booking notifications. A role change, deactivate, or assignment removal cannot retain access to the target record. Historical notification text is deliberately generic and excludes names, addresses, phone numbers, complaint/review text and arbitrary URLs. The recipient may still see their own historical inbox after a role change, but cannot open an inaccessible linked record. Manager/team scoping beyond the existing global role model can be introduced in later organizational work.

Appointment scheduling, review moderation, complaint archiving and future advertisement/chat actions are not Stage 5 notification triggers. This is intentional; their domain behavior is unchanged.

## API (relative to /api/v1/notifications/)

Cookies + CSRF header for writes. Authenticated active account required. Only its own inbox is queried.

- GET / (optional page, page_size, unread=true): count, next, previous, results, unread_count.
- GET /unread-count/: {"unread_count": 3}.
- POST /12/read/ with {}: returns the notification with read_at set, idempotent. Marks only owned row; others' IDs return 404, including a Manager querying another user's notification.
- POST /read-all/ with {}: {"marked_count": 3, "unread_count": 0}. New concurrently delivered notices may remain unread.
- 403 unauthenticated or missing CSRF; 400 invalid filter/unexpected fields; 404 unknown/non-owned notification.

Each item includes id, kind, title, message, occurred_at, created_at, read_at, target_url. Null read_at means unread. target_url is an internal Next.js route from a closed whitelist (booking/complaint and portal type) or null when currently inaccessible. The target page uses existing domain detail APIs and role/ownership checks; no direct capability is granted by a notification. Opening an inbox item marks it read and navigates to the authorized booking or complaint record; Mark as read is also available without opening. No delete or create endpoint is exposed.

## Automated acceptance gate

```powershell
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend python -m unittest discover -s tests -v
docker compose exec backend python manage.py test apps --settings=config.test_settings -v 2
docker compose exec frontend npm run typecheck
docker compose exec frontend npm run build
```

Expected: 19 standalone tests, 78 Django integration tests (61 previous + 17 notification tests); no migration drift; successful Next.js checks/build. If the worker is not running, inspect `docker compose logs notification-worker`. The admin-only operational command `docker compose exec backend python manage.py process_notifications --once` processes one bounded batch immediately (safe to run while the worker is alive). It never marks recipient inbox items read.

## Manual acceptance checklist

Use separate browser profiles for owner, manager and technician; sign in through /account/ with development OTP. Open /notifications/ or the bell link in the shared navigation. Allow up to roughly 15 seconds for a foreground page to update with a small backlog; click Refresh to check immediately.

1. Existing Stage 4 records, reviews and assignments still work. Confirm db/backend/frontend/notification-worker running. Old pending notices may arrive during catch-up; mark all as read to start the following checks.
2. Submit a registered booking, then a guest booking. Manager receives one new booking notification for each. Open the notification and verify booking details/actions are available. Unrelated customer and technician do not receive new booking notices.
3. Manager changes registered booking to Processing then Finished (or cancel a separate booking). Owner receives each status update. Other customers do not receive it. Opening the notice shows the correct booking, not a generic list.
4. Assign a technician. They receive a new assignment; open it and verify read-only booking detail. Remove/replace assignment; affected technician receives removal notification, old link becomes unavailable if they no longer have a current assignment. New technician receives their assignment.
5. Submit a service-only complaint and a booking-linked complaint. Manager receives each and can open detail, reply and change status. Owner receives replies/status; manager receives customer follow-up. Verify no unrelated users receive the events.
6. View unread filter and count; mark one read, open another (automatically read), then mark all read. Sign out/in and reload; read state persists. Use another account to verify its count is unaffected. Try a different recipient's numeric notification ID with authenticated API; expect 404.
7. Stop the worker: `docker compose stop notification-worker`. Create a booking and change a complaint status. Events should remain pending (no new notices while stopped). Restart with `docker compose start notification-worker`; queued notices arrive once. Run the manual process command again and verify no duplicates. The 2-second worker/10-second UI polling is not WebSocket real time.
8. Log out: no private inbox available. Verify user without relevant role cannot view a target even with the URL. Archived complaints remain accessible to authorized owner/manager because existing Stage 4 rules permit it.
9. Run all automated gate commands. Approve Stage 5 only when both automated and manual checks pass.

Stage 6 — Advertisements — remains intentionally unimplemented.
