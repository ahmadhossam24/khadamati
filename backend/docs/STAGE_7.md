# Stage 7 — Persistent customer support chat

Builds on accepted Stage 6. No changes to booking status rules, technician permissions, reviews, complaints, advertisements, applications or the existing OTP model. Stage 8 (WebSockets and real-time transport) is not implemented.

## Architecture decisions

- Registered customers only; guests retain phone-based booking assistance, not authenticated chat.
- One active conversation (Open or Pending) per customer. Closed conversations are permanent, read-only message history. A customer can create a new conversation after closure.
- Support and manager roles share the inbox. Optional assignment is responsibility, not an exclusive access lock. Support staff claim an unassigned conversation and release their own responsibility; managers assign/reassign an active support employee or clear it. Managers can reply and change status. Technicians have no access.
- Pending means waiting for customer response; the next customer message returns it to Open. Staff may set Open, Pending or Closed; Closed cannot reopen. The customer can send and link their own bookings while active.
- Text only (1–4,000 characters after trimming); messages never interpreted as HTML. No deletion or editing of sent messages. No file uploads in chat. Use a client-generated UUID with each send; retry with the same UUID and text to avoid duplicates.
- Booking card link is exactly **Talk to support** and underlined. It opens or creates an active conversation and associates that booking. Linking from another owned booking reuses the active conversation. Staff see only explicitly linked booking details within support, never unrestricted booking APIs.
- Read state is per user, per conversation. Unread counts reflect messages from the opposite side. The read cursor only advances, and cannot point into the future. A customer message is Seen after any support/manager participant has read through it; a staff message is Seen when the customer has read through it. REST reads do not implicitly mark messages. UI sends read markers through loaded messages when focused and at the latest end of the history.
- Inbox and conversation refresh every five seconds on visible pages and on focus. Cursor-paginated history loads the latest 50 messages and can load older messages; incremental polling fetches new messages by sequence. Stage 8 will introduce WebSocket transport; no WebSocket/Redis dependency yet.
- Staff notices: new conversation, customer message, or new booking linked route to the currently assigned active support agent; otherwise all active support agents and active managers. Manager assignments notify the newly assigned agent (unless self-assigned). Staff reply/status change notifies the owning active customer. The existing notification worker delivers generic notices and authorized conversation links asynchronously. Assignment and message alerts are evaluated using the current assignment when processed; a separate notice may appear for opening a conversation and sending its first message. No personal message text or booking details in notices.

## Database

| Entity | Important fields and constraints |
|---|---|
| Conversation | customer FK, assigned_to optional FK, status, last_message_sequence, created_at, updated_at, closed_at; partial unique active conversation per customer, lifecycle check |
| ConversationBooking | conversation FK, booking FK, created_at; unique pair |
| Message | conversation FK, sender FK, sender_side, sequence, client_id UUID, text, created_at; unique conversation/sequence and conversation/sender/client_id |
| ReadState | conversation FK, user FK, side, last_read_sequence, updated_at; unique conversation/user |
| SupportEvent | UUID PK, conversation FK, kind, payload, processing and retry metadata; indexed pending events |

The existing User/Booking/Notification rows are not replaced. Support uses protected foreign keys and application-level ownership checks. A customer row lock serializes simultaneous starts, and conversation row locks serialize message sequence allocation, assignment, closure, linking and read updates. A conditional database constraint independently enforces one active conversation. Domain events are written inside the same transaction as the change; existing worker transaction deduplicates delivery per event/recipient. Notification migration expands the existing target-type check. The optional agent FK does not expand privileges.

## Upgrade existing Stage 6 installation

1. Back up the database and media. Extract **FIXPRO_Stage_7_Upgrade.zip** directly into the existing project root containing compose.yaml, overwriting matching files. Keep the same project folder, .env, Compose project name and data volumes. Never use docker compose down -v.
2. Run:

```powershell
docker compose up -d --build
docker compose ps
docker compose logs --tail=80 backend
docker compose logs --tail=80 notification-worker
docker compose exec backend python manage.py migrate --noinput
```

3. If no support account exists, provision one using your own test phone number:

```powershell
docker compose exec backend python manage.py provision_staff +12025550125 Support --first-name Support
```

Development OTP is in backend logs. Do not provision a real customer phone as staff. No new environment variables or services. For a new installation use full ZIP, run python generate_env.py once and then the existing README setup.

## API (base /api/v1/support/)

| Method and path | Action |
|---|---|
| GET conversations/ | Own history for customer, shared inbox for staff; page/page_size, status, staff assignment=all/mine/unassigned and search |
| POST conversations/start/ | Customer; {} or {booking_id: integer}; 201 new, 200 reused |
| GET conversations/{pk}/ | Conversation metadata, read marker, opposite read marker and linked booking summaries |
| POST conversations/{pk}/bookings/ | Customer; {booking_id: integer}, active and owned only |
| GET conversations/{pk}/bookings/{booking_id}/ | Explicitly linked booking details, including problem and schedule; no unrestricted attachments or mutation |
| GET conversations/{pk}/messages/ | Latest messages or before/after sequence, limit 1–100; chronological results and has_more |
| POST conversations/{pk}/messages/ | {text: string, client_id: UUID}; 201 new, 200 retry, 409 conflicting ID or closed |
| POST conversations/{pk}/read/ | {through_sequence: integer}; monotonic read cursor |
| POST conversations/{pk}/status/ | Staff; {status: open/pending/closed} |
| POST conversations/{pk}/assignment/ | Staff; {agent_id: integer or null}; manager reassignment, self claim/release |
| GET agents/ | Manager; paginated active support-agent IDs and names |

All require session authentication and role/ownership authorization. POSTs require same-origin CSRF. 400 validation, 403 forbidden/CSRF, 404 missing/not owned, 409 closed/conflict. All support responses are non-cacheable. See openapi.json for schemas.

Example message body:
```json
{"text":"Could you confirm my appointment?","client_id":"bdbd8840-a190-4a70-beb7-5fcd29c934a7"}
```

## Automated acceptance

```powershell
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend python -m unittest discover -s tests -v
docker compose exec backend python manage.py test apps --settings=config.test_settings -v 2
docker compose exec frontend npm run typecheck
docker compose exec frontend npm run build
```

Expected 22 standalone tests and 103 Django integration tests (96 previous + 7 new). No migration drift. Use Django's test runner for database integration tests, not unittest discovery over apps. It creates a separate test DB.

## Manual acceptance (two browsers or normal + incognito)

1. Confirm existing bookings, ratings, notices and technician applications work after upgrade.
2. Sign in as customer A. Dashboard → **Talk to support** on one booking. Conversation opens with its correct reference. Send a message.
3. From A's second booking, click Talk to support. The same active conversation opens; both booking references visible once each. Refresh, sign out and back in; history remains.
4. Sign in as support in another browser. Open Support inbox. Locate the new conversation and unread count, view linked booking details, claim conversation and reply. Verify customer receives message via polling without refresh and notification via worker. Unread decreases after viewing; Seen appears on the other side. Check second support account has independent unread state.
5. Set Pending; customer sends a follow-up; it becomes Open. Manager assigns a different support agent, filters inbox by status/assignment, searches by customer or booking reference. Support can release own claim, but not transfer someone else's.
6. Close as manager or support. History remains accessible and no new messages/links can be added. Customer chooses Talk to support again: a new conversation is created; closed conversation remains unchanged.
7. Verify unrelated customer cannot access private links even with guessed IDs or link another customer's booking. Guests and technicians cannot use chat; support cannot access general manager booking APIs. Manager can oversee all conversations.
8. Run automated commands. Verify notification worker still delivers previous-stage notifications. Accept Stage 7 before proceeding to Stage 8.

## Limits

Development-only console OTP remains. No email/SMS push, WebSockets, typing indicators, message attachments, message editing, live presence, general staff booking access, payments or production deployment changes. Shared staff inbox is an explicit implementation choice; assignment is optional responsibility, not visibility restriction. Production hardening (shared throttling, operational monitoring, retention policy) remains future work.
