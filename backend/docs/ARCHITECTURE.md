# Architecture decision record — Stage 0 accepted / Stage 1 candidate

## Architecture
A modular Django monolith, Django REST Framework, PostgreSQL, and a separately deployable Next.js App Router / React / TypeScript client. One repository; one public origin, with /api/v1 routed to Django. Django is the sole business-rule and authorization authority. Use session cookies + CSRF; no browser localStorage for business data or authentication. Redis and Channels are later additions, not Stage 1 dependencies. Public media and private booking attachments will have distinct access policies. No payment processing.

The source designs in `reference/` are preserved. The public homepage, service details, customer dashboard and staff dashboard are all Next.js routes eventually. The current login is a new temporary UI because the references lack authentication screens. Source-level audit completed in Stage 0; visual rendering was not verified.

## Confirmed business rules
1. Bookings: Under Review -> Processing -> Finished; Under Review -> Canceled (owner or manager); Processing -> Canceled (manager only); Finished/Canceled terminal, restoration deferred. Staff managers control transitions.
2. Customer cancellation only Under Review.
3. Technicians can view their current assigned bookings only, not modify booking status.
4. Capture technicians at Finished; rating attribution uses immutable completion membership.
5. One active support conversation per customer (Open or Pending); enforce with conditional uniqueness.
6. Text chat, linked owned bookings, read state initially.
7. Any visitor or registered customer can request advertising.
8. Notify active registered customers when an ad first becomes available; homepage shows published active ads.
9. Guest bookings show reference/confirmation, no authenticated tracking, no automatic guest account or SMS.
10. Console OTP only in development; production provider deferred. Verify phone at each sign-in; first verification creates a customer account if none exists.
11. Customers may edit their own eligible review, resubmitting it for moderation.
12. Preferred booking date optional; staff confirm actual schedule.

Additional Stage 0 defaults: manager event notifications for bookings, complaints and ad requests; support inbox notifications for incoming customer conversations/messages; technician assignment notifications. Explicit authorization on linked booking access. Complaint statuses Under Review, In Progress, Resolved; archive rather than delete resolved records. These operational defaults can be refined before their corresponding stages; they are not implemented now.

## Data model plan
Stage 1 actual candidate schema: User (custom phone unique, profile, verification timestamp, inherited Django permissions and sessions); OTPChallenge (UUID, phone, keyed digest, expiry, attempt count, invalidation/consumption/delivery timestamps); RateBucket (HMAC key, window start, count). Django auth groups and permissions provide Customer, Technician, Support, Manager roles; Administrator is a superuser. Role grants are separate from `is_staff`.

Future logical models (not migrated):
- Catalog: Service (slug, descriptions, cover, publish state), PreviousWork (service, optional booking), WorkMedia (work, media type, file, label, order), HeroSlide and SiteContent.
- Booking: nullable customer FK, required contact snapshots and service/address/problem, unique reference, status, preferred/scheduled/completed dates, BookingAttachment, BookingStatusHistory. Guest iff customer is null; do not auto-link based on phone.
- TechnicianAssignment: booking, technician, assigned_by/at, unassigned_by/at; partial unique active pair. CompletionTechnician: unique booking/technician snapshot captured atomically at Finished.
- Review: unique booking, rating 1–5, comment, moderation state, feature flag. Review eligibility and ownership server-side; public moderation independent from report inclusion policy (decide at Stage 4).
- Complaint: customer, booking and/or service, description, status, responses, attachments, history; validate consistent relationship and ownership.
- Conversation: customer, optional assignee, lifecycle; conditional uniqueness for one active conversation. Message (sender, text, timestamp); ConversationBooking unique pair, ownership validation; ConversationReadState per authorized participant.
- AdvertisementRequest and Advertisement distinct; approved request does not imply published ad; first availability event idempotent.
- Notification recipient + event key unique; safe typed target, read timestamp; OutboxEvent committed with domain changes then retried idempotently after commit.
- Reports computed from persisted data, not hardcoded revenue or technician punctuality metrics. No payment logic.

## Stage 1 security decisions
International phone input (+country code) normalized via phonenumbers; no assumed default country. OTP six digits, 5 minute expiry, 60 second cooldown, five sends per phone per hour, five attempts per challenge, 20 verifications per phone per hour and peer-IP quotas. These are configurable-by-code initial defaults, subject to abuse testing. Keyed HMAC with independent secret protects database digest; single-use OTP and serialized counter updates use transactions. New OTP invalidates older challenges. A staff provisioning command is trusted-operator only. No direct role editing via profile APIs. CSRF enforced for anonymous request and verify too. Django session cookie is HTTP-only and Secure outside development; CSRF token delivered by same-origin endpoint and kept in memory. Production HTTPS, actual SMS, retention, ingress, monitoring and audit requirements remain open.

## Delivery gates
Stage 1: install, migrate, no migration drift, real PostgreSQL integration suite, Next.js typecheck/build and browser login/logout. Stage 2: services and bookings only after Stage 1 passes. Later: assignments; reviews/complaints/reporting; persistent notifications; advertisements/content; support; real-time; full frontend and deployment. No stage advances on syntax checks alone.


## Stage 2 implementation notes

Catalog and bookings are separate Django apps. Booking customer is nullable, not inferred from phone. All lifecycle operations go through transaction-safe services; booking events form a durable outbox for Stage 5. Private photo bytes live in a persistent media volume. No technician foreign key exists on Booking. Frontend routes: `/`, `/services/[slug]/`, `/account/`, `/dashboard/`, `/staff/`. See STAGE_2.md for exact decisions and deferred work.


## Stage 3 implementation

TechnicianAssignment is the historical through model between Booking and User. Current rows have no unassigned_at and a partial unique constraint on (booking, technician). CompletionTechnician stores the team at Finished via a unique (booking, technician) pair. All assignment/lifecycle mutations serialize on the Booking row, including replacement. Cancellation ends current assignments; finishing preserves them until a manager ends them, but forbids adding or replacing. Completion snapshot remains unchanged. Existing Stage 2 completions have no known team. Stage 5 can consume assignment outbox events; Stage 4 will use completion snapshot to attribute ratings. Technician portal /technician/ only shows current assignments and relevant work details. See STAGE_3.md.

## Stage 4 — Feedback

The feedback app adds Review (one-to-one Booking, 1–5 check, moderation, feature, optimistic version), Complaint (owner, required service, optional owned booking), ComplaintAttachment, ComplaintResponse, ComplaintHistory and ComplaintEvent. The latter records durable events for future notification delivery even without a booking. Complaint status transitions and review edits are transaction-safe. Public aggregate only includes published reviews on published services; the manager report includes all submitted ratings, independent of visibility, joining the immutable CompletionTechnician snapshot. See STAGE_4.md for design rules and migration.

## Stage 5 — Persistent in-app notification projection

Notification is unique by recipient, source namespace and event UUID; the typed target and current domain access determine a safe link, with no arbitrary redirect. BookingEvent and ComplaintEvent are durable outboxes with retry metadata and partial indexes. A separate worker processes only committed events, using row locks and atomic notification fan-out + acknowledgement, with bounded retry backoff and idempotency. REST list, unread count, mark-one and mark-all operations enforce recipient ownership. Next.js uses foreground polling; future ads/chat can extend the event handlers and typed target set, WebSockets in Stage 8. Previously unprocessed recognized events are delivered once at upgrade. See STAGE_5.md for exact recipients and gates.

## Stage 6 — Advertisement and technician application opportunities

AdvertisementRequest is separate from Advertisement (optional protected one-to-one approved request). Advertisement availability is derived from status and date window. The notification worker detects first availability atomically and sends one event to active registered customers, without draft/approval notifications or duplicate republication. TechnicianApplication accepts guest or registered submissions, stores normalized phone, work/training type, published Service FK or other field, field label snapshot, notes, optional private PDF, and review status. OpportunityEvent has one checked target FK and shares Stage 5 retry/idempotent delivery. Manager notices for new submissions; private media guarded by existing role permission. See STAGE_6.md.


## Stage 7 — Support chat

See [Stage 7 architecture and database decisions](STAGE_7.md). Conversation (one active per customer, optional assigned support agent), Message (ordered per-conversation sequence, idempotency UUID), ConversationBooking (unique explicit link), ReadState (per-user monotonic cursor) and SupportEvent (durable notification outbox) are isolated in apps.support. Existing Django session/CSRF, PostgreSQL, Next.js same-origin proxy and notification worker are reused. Shared support/manager inbox with role and owner checks; closed conversations read-only, text only, five-second visible-page polling until Stage 8.


## Stage 8 — Live updates

See [Stage 8 architecture](STAGE_8.md). Next.js same-origin /ws/updates/ proxy → Daphne ASGI + Django Channels → internal Redis channel layer. Persistent records and outbox remain PostgreSQL. Post-commit generic hints are isolated by authenticated user and support permission, with fresh session/role revalidation. REST snapshots and incremental message history recover missed hints, with disconnected polling and connected reconciliation. No database schema changes.
