# Stage 1 API contract

Base `/api/v1/`. JSON except Django's default CSRF error page. GET requests are read-only. POST/PATCH require session's CSRF cookie and `X-CSRFToken` header, even before authentication. `GET auth/csrf/` returns the masked token; verification rotates it. Session-based requests use credentials. No JWT or localStorage.

| Method and path | Body / response | Access |
|---|---|---|
| GET health/ | 200 `{ "status": "ok" }` (liveness, not DB readiness) | Anyone |
| GET auth/csrf/ | 200 `{ "csrf_token": "..." }` | Anyone |
| POST auth/request-otp/ | `{ "phone_number": "+12025550123" }` → 202 `{ "challenge_id": "uuid", "expires_in": 300, "resend_after": 60 }` | Anonymous + CSRF |
| POST auth/verify-otp/ | phone_number, challenge_id UUID, code **string** → 200 user and rotated csrf_token | Anonymous + CSRF |
| GET auth/me/ | 200 profile with roles and permissions | Authenticated |
| PATCH auth/me/ | first_name, last_name, email, default_address only | Authenticated + CSRF |
| POST auth/logout/ | `{}` → 200 detail | Authenticated + CSRF |
| GET auth/access/customer/ | 200 `{ "role": "Customer", "access": true }` | Customer permission |
| GET auth/access/technician/ | same structure | Technician permission |
| GET auth/access/support/ | same structure | Support permission |
| GET auth/access/manager/ | same structure | Manager permission |

Superusers can pass all permission checks. 400 validation/invalid or expired code, 403 access/CSRF denied, 409 already signed in, 429 rate/cooldown, 503 OTP provider unavailable. Malformed fields can have field-level errors. `auth/me/` never exposes a password or OTP digest. Staff roles are not accepted as request parameters. OTP issue doesn't create an account; verify does so only after a valid code. The API does not support phone changes at this stage.


## Stage 2 endpoints (base `/api/v1/`)

| Method | Path | Access / response |
|---|---|---|
| GET | `/services/` | Public published services, paginated |
| GET | `/services/{slug}/` | Public published service |
| GET | `/services/{slug}/cover/` | Published JPEG cover |
| POST | `/bookings/` | Guest or customer; 201, requires CSRF |
| GET | `/bookings/` | Customer's own bookings, paginated |
| GET | `/bookings/{id}/` | Owner only |
| GET | `/bookings/{id}/history/` | Owner only |
| POST | `/bookings/{id}/cancel/` | Owner, Under Review only |
| GET | `/bookings/attachments/{id}/` | Owner or manager; private JPEG download |
| GET / POST | `/staff/services/` | Manager; list/create |
| GET / PATCH | `/staff/services/{id}/` | Manager; read/edit |
| GET | `/staff/bookings/` | Manager; all bookings, paginated |
| GET | `/staff/bookings/{id}/` | Manager |
| GET | `/staff/bookings/{id}/history/` | Manager, includes actor ID |
| POST | `/staff/bookings/{id}/transition/` | Manager; allowed status transition |
| POST | `/staff/bookings/{id}/schedule/` | Manager; set or clear appointment |

Unsafe requests require a CSRF cookie plus `X-CSRFToken` fetched from `/auth/csrf/` on the same origin. Authenticate via OTP session; never submit `customer_id` or `status` in booking creation.

Example JSON booking:

```json
{
  "service_id": 1,
  "customer_name": "Test Customer",
  "contact_phone": "+201001234567",
  "contact_email": "",
  "address": "Test address",
  "description": "Leaking kitchen pipe"
}
```

An optional `preferred_date` is `YYYY-MM-DD`. For attachments send `multipart/form-data` with these same fields and repeated `images` file fields. Omit empty preferred date. The guest response contains `reference`, `status`, and `status_label` only. Registered response contains the full owned booking.

Lists return `{count,next,previous,results}`. Query `page` (1-based), `page_size` (default 20, max 100). Booking filters: `status=under_review|processing|finished|canceled`; staff additionally `guest=true|false`, `search=<reference,name,phone,service>`. Always use same-origin relative URLs when paginating; Next.js is the public gateway.

Status transition body: `{"status":"processing","reason":"Approved"}`. Cancel body: `{"reason":"Optional"}`. Scheduling body: `{"scheduled_at":"2027-01-15T10:00:00Z"}` or `{"scheduled_at":null}` to clear. Staff service body: name, slug, short_description, description, optional icon_key, display_order, is_published, optional multipart cover_image.

Common responses: 400 invalid inputs, 403 unauthorized or CSRF, 404 missing/not owned, 409 disallowed workflow, 429 booking throttle. These examples are a proposed contract from the source, not captured runtime responses.


## Stage 3 endpoints (base /api/v1/)

| Method | Path | Access |
|---|---|---|
| GET | /staff/technicians/ | Manager, paginated active technician directory; search name or phone |
| GET | /staff/bookings/{id}/assignments/ | Manager, full assignment history and completion snapshot |
| POST | /staff/bookings/{id}/assignments/ | Manager, add current assignment (201) |
| POST | /staff/bookings/{id}/assignments/{assignment_id}/unassign/ | Manager, end current assignment |
| POST | /staff/bookings/{id}/assignments/{assignment_id}/replace/ | Manager, atomically replace |
| GET | /technician/bookings/ | Technician, own current assignments, paginated; status filter |
| GET | /technician/bookings/{id}/ | Technician, currently assigned booking only |

All write requests require CSRF and authenticated session. Add payload: {"technician_id": 12}. Replace payload: {"technician_id": 13, "reason": "Schedule change"}. Unassign payload: {"reason": "Optional reason"}. History response: {"assignments": [...], "completion_technicians": [...]}; assignment fields are id, booking_id, technician_id, technician_name, assigned_by_id, assigned_at, unassigned_by_id, unassigned_at, end_reason, is_active. Completion rows are technician_id, technician_name, captured_at. Add/replace/unassign responses are assignment objects. Status/eligibility conflicts return 409; missing or ended assignment or cross-booking assignment ID returns 404; improperly authorized role returns 403. Customer booking response adds technicians (id/name only); Finished shows completion team. Existing private attachment path also permits currently assigned technicians. Removal revokes future download requests (does not erase a file already downloaded). Technician detail omits contact_email and customer account IDs. No assignment deletion endpoint exists.

## Stage 4 — Feedback APIs

See [STAGE_4.md, API examples](STAGE_4.md#api-examples) for request bodies, permissions, response codes, pagination and workflow. The OpenAPI contract includes the new routes. Reviews use PUT with a required version (0 for initial create). Public read responses contain no customer identity. Complaints use JSON or multipart, owner/manager-only attachment URLs, and append-only replies.

## Stage 5 — Notifications

Authenticated active account only: GET notifications/ (page, page_size, unread=true), GET notifications/unread-count/, POST notifications/{id}/read/ {}, POST notifications/read-all/ {}. List has unread_count in addition to standard pagination. Each item includes id, kind, title, message, occurred_at, created_at, read_at and a currently authorized target_url or null. POST requires CSRF, rejects unexpected fields, and is idempotent. Non-owned notification returns 404 even to a manager. See STAGE_5.md and OpenAPI for full details.

## Stage 6 — Advertisements and applications

Public POST advertisement-requests/ and applications/ (CSRF, JSON or multipart); GET advertisements/ and active detail/image. Manager-only staff/advertisement-requests/, staff/applications/, and staff/advertisements/ lists/details, decisions, private downloads and campaign changes. See STAGE_6.md for payloads, authorization, filters, status policy and examples. Notification targets now include staff_ad_request, staff_application and public_advertisement.


## Stage 7 support endpoints

See [Stage 7 API table and example](STAGE_7.md#api-base-apiv1support) and the updated OpenAPI schema. All endpoints under /api/v1/support/ require authenticated customer owner or support/manager as appropriate, with CSRF for POSTs. Conversation assignment is responsibility, not access restriction. Message history is sequence-cursor paginated; GET never implicitly changes read state.


## Stage 8 WebSocket

See [Stage 8 protocol](STAGE_8.md#websocket-protocol). /ws/updates/ is a same-origin session-authenticated server invalidation stream; exact allowed Origin required. ready, support.changed and notifications.changed are server-owned signals. Only ping is accepted from client; pong acknowledges current session. REST endpoints and CSRF/ownership behavior are unchanged. OpenAPI describes HTTP; consult Stage 8 guide for WS.
