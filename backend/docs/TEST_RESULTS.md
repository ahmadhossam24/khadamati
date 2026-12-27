# Stage 8 verification

Executed in the authoring environment with Python 3.12, Django 5.2.19, DRF 3.17.2, real PostgreSQL 16.2, Django Channels 4.3.2, channels-redis 4.3.0, Daphne 4.2.1, Redis 6.2.14 (temporary real broker), and Next.js 16.4.6 / TypeScript 5.9.3.

- 22/22 standalone unit tests passed.
- 111/111 Django integration tests passed (103 prior + 8 Stage 8). The new cases verify exact-origin and session handshake, anonymous rejection, recipient and support-role isolation, idempotent message sends, multi-tab updates, status/assignment/read-state invalidations, worker notifications and mark-all read updates, transaction rollback, session and role revocation, forbidden client subscribe commands, and durable REST/outbox behavior when publish fails.
- Django system check: no issues. Migration autodetector: no changes.
- Next.js typecheck and optimized production build passed.
- Stage 7 database upgrade verification: applied original Stage 7 migrations in a real PostgreSQL database, seeded booking, conversation, message and read notifications; Stage 8 reported no migrations to apply and verified the records remained.
- Headless Chromium end-to-end test with actual Next.js development server, Daphne ASGI and separate notification worker using a real Redis broker and PostgreSQL, through the same-origin Next.js proxy. Verified ready and support.changed/notifications.changed frames, one updates socket per active tab, customer receipt of a staff reply, worker delivery and cross-tab mark-read synchronization, history preservation, real Redis shutdown with successful message write and REST fallback, restart/reconnect, catch-up with no duplicate message, and subsequent live delivery. The test used isolated seeded sessions, not a new OTP login test.
- Docker Desktop is not available in the authoring environment. The user's Docker/Python 3.13/PostgreSQL 17/Redis 7.4 startup and full manual acceptance remain to be verified. WebSocket hints are ephemeral and REST remains authoritative; production infrastructure and OTP delivery are deferred.

---

# Stage 7 verification

Executed in the authoring environment with Python 3.12, Django 5.2.19 / DRF 3.17.2, real temporary PostgreSQL 16.2, Next.js 16.4.6 / TypeScript 5.9.3.

- 22/22 standalone tests passed (unchanged).
- 103/103 Django integration tests passed (96 previous + 7 Stage 7). Covers one-active-conversation DB constraint, concurrent starts/sends, ordered sequence, duplicate message retry, validation, owner/role/CSRF boundaries, explicitly linked booking access, shared inbox filters and agent claims/reassignments, pending/open/closed lifecycle, per-user monotonic read state and read receipts, pagination, transactional notification delivery and authorization-checked links.
- Django system check: no issues. Migration autodetector: no changes.
- Next.js TypeScript check and production build succeeded, including /support, /support/start/[bookingId] and /support/conversations/[id].
- Real Stage 6 database migration check: original Stage 6 migrations applied, existing booking and read notification seeded, Stage 7 migrations applied and records/read state preserved.
- Local headless Chromium browser smoke passed through the Next.js same-origin proxy and actual Django/PostgreSQL backend: customer booking link and message; support inbox/claim/linked booking detail/reply/pending; polling without reload; customer message returns pending to open; manager closure; history persists after reload; technician conversation access denied. Test sessions were seeded into the isolated database; this was not a new OTP end-to-end test.
- Docker Desktop startup (Python 3.13 / PostgreSQL 17) and the complete manual acceptance checklist on the user's installation remain pending. No WebSockets, production SMS, chat files or production deployment implemented.

---

# Stage 6 verification

Executed in the authoring environment with Python 3.12, pinned Django 5.2.19 / DRF 3.17.2, real temporary PostgreSQL 16.2, and Next.js 16.4.6 / TypeScript 5.9.3.

- 22/22 standalone tests passed (19 prior + 3 Stage 6 workflow tests).
- 96/96 Django integration tests passed (78 prior + 18 Stage 6). Covers guest/registered submissions, request approval versus campaign publication, private images/CV, validated dynamic service or Other field, application status and role protection, CSRF, invalid dates/links, active/expired image visibility, schedule activation, one-time notifications, stale ad suppression, rollback, database constraints and concurrent activation workers.
- Django system check: no issues. Migration autodetector: no changes.
- Next.js TypeScript check and production build succeeded: /join-us, /advertise, /advertisements, existing staff and notification target pages.
- Separate real PostgreSQL upgrade test applied original Stage 5 migrations, created a booking and a read notification, then applied Stage 6 migrations. Existing booking, notification and read state survived. A separate continuous worker delivered notifications for new guest advertisement request, technician application and scheduled advertisement first availability.
- Actual Docker startup (Python 3.13 / PostgreSQL 17) and browser manual acceptance are pending user verification. No malware scanning of CVs, production SMS, payment, chat or WebSockets implemented.

---

# Stage 5 verification

Executed in the authoring environment with Python 3.12, the project's pinned Django 5.2.19 / DRF 3.17.2, a temporary real PostgreSQL 16.2 cluster, and pinned Next.js 16.4.6 / TypeScript 5.9.3.

- 19/19 standalone unit tests passed (unchanged Stage 4 suite).
- 78/78 Django integration tests passed (61 earlier + 17 Stage 5). The new tests cover registered and guest booking recipients, status event snapshots, manager/direct/superuser grants, inactive/changed roles, technician assignment/replacement/revocation, complaint reply and status routing, owner-only listing/read actions, CSRF, pagination, unread persistence, privacy, idempotency, rollback, retry backoff, unknown future events, command batches, concurrent workers and uncommitted event isolation.
- Django check: no issues. Migration autodetector: no changes detected.
- Next.js TypeScript and production build passed, including /notifications and the typed notification target detail route.
- Separate Stage 4-to-5 upgrade test applied the original Stage 4 migrations and created a booking, technician assignment, complaint and staff reply with five pending events. The Stage 5 migrations preserved all records. A real command processed five events into five notices; a second run processed zero. A separate continuous worker process independently delivered a newly committed booking event.
- Compose YAML parsed and the shared environment alias / backend health dependency were checked. Docker was not available in the authoring environment; actual Compose startup and browser-based manual acceptance must be tested locally.
- First integration run showed that calling the worker management command inside Django TestCase closed its atomic test connection. The command test was moved to TransactionTestCase, the appropriate test type for code managing its own connection lifecycle. The full suite was rerun successfully. Worker logic itself was exercised independently in the live upgrade test.

Stage 5 is a tested candidate awaiting the owner's local Docker (PostgreSQL 17 / Python 3.13) and manual browser approval. Stage 6 is not implemented. No WebSockets, SMS/email or browser push are included.

---

# Stage 4 verification

Executed in the authoring environment on Python 3.12, pinned Django 5.2.19/DRF 3.17.2, temporary real PostgreSQL 16.2, and pinned Next.js 16.4.6/TypeScript 5.9.3.

- 19/19 standalone unit tests passed (16 prior + 3 Stage 4).
- 61/61 Django integration tests passed (48 prior + 13 Stage 4), including prior concurrent assignment tests, review eligibility, moderation and revision conflicts, report attribution, complaint lifecycle, private images, permissions, and CSRF.
- Django system check: no issues. Migration autodetector: no changes detected.
- Separate PostgreSQL upgrade test applied the Stage 3 schema, created a user, service and booking, then applied feedback.0001_initial. All existing rows remained and both new Review/Complaint tables were empty and accessible.
- Next.js TypeScript check and production build passed; /complaints, /staff, /dashboard and service routes included.
- During the initial integration run, unexpected-field validation returned an exception instead of HTTP 400. Fixed the serializer error shape and reran the full suite: all 61 passed.
- Existing Stage 3 ZIP had duplicate catalog/bookings app registrations; normalized the app list to one entry each and added feedback. The Stage 3 streaming attachment-test hotfix is included.

The authoring environment uses PostgreSQL 16.2 and Python 3.12 rather than Compose's PostgreSQL 17 and Python 3.13. Docker/browser manual acceptance on the user's installed project is still pending; do not start Stage 5 until completed. No production notification delivery, provider integration or real-time behavior is claimed.

---

# Stage 3 verification

## Executed in the authoring environment

- 16/16 local tests passed: 5 OTP, 3 booking workflow, 6 image sanitation, 2 assignment workflow tests.
- Python compilation of backend apps, config and tests succeeded.
- Stage 2 archive and reference assets verified before modification; additive migration and unchanged accounts source verified during packaging.

## Blocked / awaiting verification

- Django dependency installation timed out contacting files.pythonhosted.org; Django, Docker and PostgreSQL are not installed here. Running complete suite failed at import (ModuleNotFoundError: No module named django). There are 48 Django tests (31 earlier + 17 Stage 3), including two concurrency cases, not executed here.
- New migration manually authored; migration application/drift checks must be run on user's PostgreSQL instance.
- Next.js dependencies unavailable; npm offline install returned ENOTCACHED. TypeScript compiler is unavailable in this environment. Full frontend typecheck/build/browser checks pending, not claimed passed.
- Earlier Stage 2 tests passed according to user's explicit acceptance, not independently rerun here.

Stage 3 candidate: not yet accepted. See STAGE_3.md for gate commands.
