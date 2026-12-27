# Stage 8 — Real-time support and notifications

Builds on the accepted Stage 7 system. This stage changes delivery transport, not the approved business workflows. No new database tables or migrations. All messages, attachments/booking links, assignments, read markers, and notifications remain in PostgreSQL.

## Architecture

```
Browser (one session-cookie WebSocket per active tab)
  | HTTPS/HTTP REST requests + WSS/WS /ws/updates/
Next.js same-origin proxy (existing :3000)
  | /api/* and /ws/*
Daphne ASGI (Django REST + Django Channels)
  | transaction commit           ^ ephemeral invalidation
PostgreSQL                      Redis channel layer
  | durable notification outbox  ^
Notification worker ------------+
```

- Django Channels 4.3.2 with Daphne 4.2.1 serves both HTTP and WebSocket requests; channels-redis 4.3.0 uses Redis on the internal Docker network. Redis is not exposed to the host and does not hold durable business data; restarting it does not delete messages or notifications.
- The existing notification worker writes recipient notifications and acknowledges its durable outbox event in a PostgreSQL transaction. Only after commit does it publish recipient-scoped invalidation hints. Support conversation mutations publish after commit as well. A rollback cannot publish an update. A timed-out or unavailable broker does not roll back a successful REST write or mark a durable notification event as failed. Broker publishing is bounded to two seconds per callback; a missed hint is reconciled via REST.
- A successful hint asks the browser to reload authorized REST data; it contains no message text, phone number, customer info, record ID, unread count or direct action URL. Nothing can be sent, edited, linked, assigned or marked read by WebSocket. REST remains the source of validation, authorization, pagination and idempotency. In particular, message sends still require a UUID and are de-duplicated by the Stage 7 database constraint.
- All active authenticated roles may receive their own notification hints. The server derives the account group from the session, never from request-supplied user IDs. Support updates go to the owning customer's group and to a shared support/manager group; technicians and unrelated customers receive no support hints. Staff receive generic inbox invalidations for all conversations as allowed by Stage 7. An agent's assignment is still responsibility, not an exclusive access lock.
- The socket uses the existing Django session cookie and an exact allowed browser Origin. Anonymous, missing-origin and untrusted-origin connections are rejected. Every hint and application heartbeat uses a fresh DB session and fresh permission checks. Expired/revoked sessions close with 4401; changed support permissions close with 4403 and reconnect derives fresh groups. No token, session identifier or secret is stored in browser localStorage.
- A shared client connection is established for mounted authenticated notification/support components; it reconnects with bounded exponential backoff and jitter. On a ready signal it reloads the current REST view; it also reloads after disconnect, focus, visibility restore and browser reconnection. Heartbeats every 20 seconds and 10-second pong deadlines detect stalled connections. Unsupported frames and arbitrary subscribe commands are rejected.
- While connected, visible views periodically reconcile through REST approximately every 30 seconds, in case hints were lost. While disconnected, chat/inbox falls back to the Stage 7 five-second refresh and notifications to ten seconds. Background chat/inbox pauses REST refresh until visible; focus restores it. Support screens show **Live updates connected** or **Automatic refresh active**. Events during a refresh queue a follow-up, and message history merges by sequence, not by appending duplicates.
- WebSocket hints are deliberately best-effort rather than a durable queue; the persistent records and outbox are the guarantee. No new WebSocket typing indicators, presence, file uploads or payment features are introduced.

## WebSocket protocol

Use the same scheme and host as the frontend (ws on local HTTP, wss on HTTPS), path **/ws/updates/**. Browser carries session cookies automatically. Opening the socket does not mark notifications/messages read.

| Direction | JSON frame | Meaning |
|---|---|---|
| Server → client | {"type":"ready"} | Authorized subscription is ready; fetch current REST data. |
| Server → client | {"type":"support.changed"} | Support inbox/chat state may have changed; fetch via REST. |
| Server → client | {"type":"notifications.changed"} | Notification inbox/count may have changed; fetch via REST. |
| Client → server | {"type":"ping"} | Keepalive and session revalidation; max one every 2 seconds. |
| Server → client | {"type":"pong"} | Session is still valid. |

Frames are not a public write API. A malformed, binary, oversized or unsupported message closes the socket (4400); excessive pings close with 4408. Handshake errors may appear as HTTP 403/browser abnormal closure. Transient infrastructure errors may close the socket (1013 or transport error); browser automatic refresh remains available. Do not send arbitrary WebSocket payloads. A notified client should treat duplicate hints as harmless.

## Install upgrade

1. Back up PostgreSQL and media. Extract the upgrade ZIP into the same directory that contains your existing compose.yaml. Overwrite matching source files; keep .env, existing folder/Compose project name, pgdata and media volumes. Do not use docker compose down -v.
2. Build and start using the updated Compose file. It adds one Redis service, changes backend runserver to Daphne, adds Channels packages and configures the same-origin Next.js rewrite.

```powershell
docker compose up -d --build
docker compose ps
docker compose logs --tail=80 backend
docker compose logs --tail=80 redis
docker compose logs --tail=80 notification-worker
docker compose exec backend python manage.py migrate --noinput
```

The existing .env needs no change. Redis has no business-data volume. Backend does not depend on Redis health for HTTP availability; socket attempts and publishing recover when Redis starts. Existing Docker services keep their names, frontend remains at localhost:3000, backend at localhost:8000. Docker needs network access to pull Redis and install the dependencies.

For fresh installation use full project ZIP and existing README setup (python generate_env.py once). Use localhost or 127.0.0.1 consistently for cookies.

## Automated acceptance

```powershell
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend python -m unittest discover -s tests -v
docker compose exec backend python manage.py test apps --settings=config.test_settings -v 2
docker compose exec frontend npm run typecheck
docker compose exec frontend npm run build
```

Expected 22 standalone and 111 Django integration tests (103 Stage 7 + 8 Stage 8); no migrations. Tests create a separate PostgreSQL test database and an in-memory Channels layer; real Redis/ASGI/browser smoke testing is separately recorded in TEST_RESULTS.md.

## Manual acceptance — use two separate browser sessions

1. Verify prior bookings, chat history and notification read state remain intact after upgrade.
2. Sign in as customer and support; open same conversation in both. Confirm both display **Live updates connected**. In browser developer tools → Network → WS, verify a /ws/updates/ connection (HTTP 101) with ready frame. Next.js may additionally have a development hot-reload socket; that is unrelated.
3. Send a customer message. Support should get it without reloading or waiting for the five-second fallback. Reply as support. Customer sees it, and read receipts change after the counterpart opens/views the latest messages. Check history is not duplicated across refresh or reconnect.
4. Open the support inbox on another tab. Start a new customer conversation or link a booking; confirm inbox updates. Set Pending/close/reassign a conversation; confirm both relevant pages update without a manual refresh.
5. Open notifications in another customer tab. Send a support reply or change a booking status. The notification worker normally projects within around two seconds, then the recipient's bell and list refresh without manual reload. Mark one/all read; other tab badge should follow. Inspect WS frames to verify generic hints, not message/private contents.
6. Confirm unrelated customer and technicians do not see private conversation data, and a logged-out guest cannot open the authenticated socket. Support staff still cannot access general manager APIs.
7. Simulate an outage:

```powershell
docker compose stop redis
```

Wait for the UI to show **Automatic refresh active** (heartbeat detection may take around 30 seconds). Send a message; it still commits and the other browser receives via fallback. Notifications still persist through the worker. Restart:

```powershell
docker compose start redis
```

Wait for automatic reconnect (retry delays up to ~30 seconds). Confirm live indicator returns, missing messages/notifications catch up, and no duplicates. Send another message and verify a new support.changed frame.
8. Run previous-stage workflows and automated tests. Only accept Stage 8 when these checks pass.

## Deployment considerations

Local Compose is development configuration, including console OTP and HTTP localhost. Production needs real OTP, HTTPS/WSS, secure cookies, trusted reverse proxy configured to forward WebSocket upgrades, exact WEBSOCKET_ALLOWED_ORIGINS, network-isolated/secured Redis, resource limits and monitoring. For production set WEBSOCKET_ALLOWED_ORIGINS to the real HTTPS frontend origin(s), not a wildcard, and configure the frontend proxy to your ASGI backend. No production deployment is made by this stage.
