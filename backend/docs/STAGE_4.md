# FIXPRO Stage 4 — Reviews, complaints and technician performance

Stage 3 accepted by the project owner. Stage 4 is an incremental, locally tested candidate; the owner's Docker and browser acceptance gate is still required. Do not proceed to Stage 5 before it passes.

## Upgrade existing Stage 3 (recommended)

1. Keep the same project directory, .env file, Compose project name and volumes. Back up the database and media volume using your normal backups before changing code. Extract FIXPRO_Stage_4_Upgrade.zip **directly into the existing Stage 3 project root** (where compose.yaml lives). Allow overwrites. The Stage 3 attachment-test hotfix is included; no separate hotfix needed.
2. Run the following commands from that directory. Do not run docker compose down -v, delete volumes, regenerate .env, or reset migrations.

~~~powershell
docker compose up -d --build
docker compose logs --tail=80 backend
docker compose exec backend python manage.py migrate --noinput
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend python -m unittest discover -s tests -v
docker compose exec backend python manage.py test apps --settings=config.test_settings -v 2
docker compose exec frontend npm run typecheck
docker compose exec frontend npm run build
~~~

Expected: 19 standalone tests, 61 Django tests, no migration drift, successful frontend typecheck and build. Migrations are additive (feedback.0001_initial). Existing user, booking, service, technician assignment, completion snapshot and media data remain in the same tables and volumes. Allow backend startup/migration to complete before testing. Use http://localhost:3000, not a mix of localhost and 127.0.0.1.

The complete ZIP is an alternative for a fresh installation, not the recommended upgrade. Use the prior README setup only for fresh databases.

## Architecture and policy

- Review is a one-to-one protected relation to Booking, with rating 1–5, optional comment, status, feature flag, positive revision, moderator and timestamps. A review's owner is inherited from the booking (no separately writable customer field). Only authenticated non-staff customers may write a review for their own Finished booking, including an eligible pre-Stage-3 booking. Guests and canceled or unfinished bookings are ineligible. Booking is row-locked on save, and the revision rejects stale edits and moderation. A new review starts at revision 1; create with version 0. Every subsequent edit resets moderation and feature flag, even if the rating was unchanged. Moderator can publish or hide; feature only published reviews. Only published reviews whose service is published appear publicly. Public API does not return name, phone, address, account, booking IDs or references. Managers must screen free-text comments for sensitive information before publication; there is no automatic PII redaction.
- Internal report counts the latest valid rating for each review, regardless of visibility (pending, published, hidden). This is a deliberate policy to prevent moderation of visibility from altering performance scores. Managers should investigate abusive/manipulated ratings; separate rating invalidation and a historical revision log are not included. Public aggregate is separately calculated from published reviews for published services. Homepage shows featured cards but aggregate includes all eligible published reviews.
- Performance attribution joins completion snapshot (CompletionTechnician) to Review. Each of N recorded technicians receives the same booking-level rating once; current assignment changes cannot alter historical membership. Counts show completed booking memberships and number of reviews contributing. Average is null for no ratings; UI shows "No ratings". Current technician accounts (including inactive members) and historical technicians are included. A review for a booking with no snapshot contributes to public service/overall numbers when published, but to no individual technician. No fabricated backfill or individual customer rating.
- Complaint has required customer and service, optional booking, description, status and archive timestamp. Booking ownership is checked; when selecting a booking its service is inferred, mismatched service is rejected. Service-only complaints can target published services. Historical own bookings remain eligible even if the service is unpublished. Guests cannot complain. Image attachments are optional, max 5 JPEG/PNG, 5 MB each, 8 MB total, 16 megapixels; re-encoded JPEG, private downloads limited to owner/manager. New complaint has a unique reference and history entry. Status: Under Review → In Progress → Resolved, or Under Review → Resolved; terminal, no reopen. Customer and manager responses are persistent and append-only until resolved; resolved records may be archived by manager, still visible to the owner. Staff queue defaults to non-archived, with filters for archived/all. No delete endpoint. Status, replies and archive operations lock the complaint row.
- ComplaintEvent is a durable transactional outbox independent of BookingEvent, needed for service-only complaints. Created, replied, and status-changed events contain IDs and state rather than message/contact content. Notification recipients/delivery will be handled in Stage 5, not Stage 4.
- Next.js: customer booking review editor, complaints page, homepage featured reviews, service public reviews, manager review moderation, complaint queue and technician performance report. Service galleries, support conversation links and other later-stage items remain out of scope.

## API examples
All paths relative to /api/v1/. Cookies + X-CSRFToken for authenticated writes; obtain token from auth/csrf/. Replace example IDs with real IDs.
- GET bookings/123/review/ returns null or the owner's current review.
- PUT bookings/123/review/ JSON {"rating":5,"comment":"Great work","version":0}; returns 201. Edit with latest version, returns 200; stale version 409.
- GET my/reviews/ lists owner's reviews.
- GET staff/reviews/?status=pending&search=FP-
- POST staff/reviews/12/moderate/ {"status":"published","is_featured":true,"version":1}
- GET reviews/?service_id=4 or reviews/?featured=true; paginated, summary across all eligible published reviews matching service filter (not limited to featured).
- GET staff/reports/technicians/?search=Ahmed; paginated.
- POST complaints/ {"booking_id":123,"description":"Work incomplete"} or {"service_id":4,"description":"Describe complaint"}. For photos use multipart fields images repeated, description plus booking_id and/or service_id.
- GET complaints/ or complaints/12/; owner only.
- POST complaints/12/reply/ {"text":"More information"}
- GET staff/complaints/?status=in_progress&archived=false&search=FC-
- GET staff/complaints/12/
- POST staff/complaints/12/reply/ {"text":"We are investigating"}
- POST staff/complaints/12/status/ {"status":"resolved"}
- POST staff/complaints/12/archive/ {}
- GET complaints/attachments/12/ for a private JPEG download.

Expected errors: 400 bad input, 403 lack of role or CSRF, 404 inaccessible object, 409 invalid transition/stale version/mismatched service. All paginated lists use count, next, previous, results; page_size max 100.

## Manual acceptance checklist
1. Existing Stage 3 data remains after upgrade. OTP login, service browsing, booking, manager assignment and technician access still work.
2. Customer creates a booking; verify review control is absent until Finished. Manager assigns two technicians, changes to Processing then Finished. Use different browser profiles to test roles.
3. Owner submits 4 stars with comment, sees Pending moderation. Another customer cannot access or review this booking. Guest cannot review. Owner cannot submit a second separate review.
4. Manager uses Reviews tab, filters pending, publishes and features review. Homepage shows feature, service page shows public review. No private fields are displayed. Hide the review: public card and public summary disappear.
5. Owner edits review to 2 stars, sees Pending again. Staff must republish manually. Check public page is unchanged until approval; verify old featured review is removed immediately after edit.
6. Manager opens Technician report. Both technicians receive one review at 2 stars, including while review is pending or hidden. Third technician without reviewed jobs shows No ratings. Remove a current assignment after Finished; historical report remains correct. Finish another booking for only one of the two technicians, review it, verify count and average.
7. Customer opens Complaints; submit booking-linked complaint and service-only complaint. Select optional valid photo, check unique reference. Owner can view own complaint, response history, photo. Invalid/mismatched/another customer's booking rejected by API, as tested.
8. Manager opens Complaints tab, searches reference, marks In Progress, replies. Owner can see reply and add follow-up. Manager resolves and archives; no more replies, no reopening. Archived queue shows it, customer retains read access.
9. Technician, support and ordinary customer cannot use manager review/complaint/report APIs. Owner-only complaint attachments and private APIs protected. No actual notification badge/delivery yet; outbox only.
10. Run all commands above, verify no errors and no migration drift. Approve Stage 4 only if all pass.

See TEST_RESULTS.md for authoring results. Stage 5 will implement persistent notifications.
