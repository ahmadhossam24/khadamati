# Stage 6 — Advertisements and technician applications

Stage 5 accepted by the owner. Stage 6 implements advertisement requests, campaign publication/scheduling, notification integration, and the requested public work/training application feature. No chat or WebSocket delivery yet.

## Install the upgrade

Back up database/media as usual. Extract the Stage 6 upgrade ZIP into the existing Stage 5 project root (where compose.yaml is), overwrite code, keep .env, project name and volumes. Do not use docker compose down -v.

```powershell
docker compose up -d --build
docker compose ps
docker compose logs --tail=80 backend
docker compose logs --tail=80 notification-worker
docker compose exec backend python manage.py migrate --noinput
```

The existing notification-worker now also detects due scheduled advertisements and handles the new events. No new Docker service, secrets or dependencies. The migrations add the opportunities tables and expand the Notification target constraint without discarding existing notices or read state.

## Advertisement workflow

- Homepage has the active-ad section and an Advertise with FIXPRO call-to-action. /advertise/ accepts guest and registered submissions; /advertisements/ lists all currently active ads (public, paginated).
- Request fields: required full name, international phone, description; optional business name, email, JPEG/PNG image (5 MB, 16 MP, re-encoded JPEG). Guest submission stores no user FK; logged-in submission associates the account. Returns unique reference and pending status only. No public request listing, private attachment or status endpoint.
- Manager portal → Advertisements → Requests: search/filter, read contact details, download optional image, approve/reject with optional staff note. Pending → Approved or Rejected; final decision retained. Approved request does not create an active advertisement. Manager can create a linked draft from the approved request, at most one campaign per approved request, or create a standalone draft.
- Campaign fields: title, description, optional JPEG/PNG image, optional HTTP(S) action link (no embedded credentials), start time (default now), optional end time strictly after start. Use local times in staff UI; timestamps stored in UTC. No arbitrary HTML/script rendering, no payment integration.
- Status: Draft, Published, Inactive. Within published status, Scheduled = future start, Active = start <= now < end (or no end), Expired = end reached. Only active records appear on public homepage, public listing, detail and image routes. Managers may edit or deactivate; republish inactive campaign without another notification. Expired campaign cannot publish until end is extended/removed. Staff owns publication decisions; approving a request never automatically publishes private material.

## Technician application workflow

Homepage section **Work or train with FIXPRO** links to /join-us/. Guest or registered user can submit:
- Name and phone (international +country code).
- Select Work or Training.
- Select a currently published FIXPRO service; service choices come dynamically from catalog, or choose Other field and enter its name. Exactly one choice required. Field name captured at submission to preserve historical meaning if service renamed.
- Optional PDF CV, maximum 5 MB; optional notes (up to 3,000 characters).
- Confirmation reference. No account or technician role is created.

Manager portal → Applications: searchable and filterable by status and Work/Training; includes name, contact, field, notes, submitted time, CV download and review note. Pending → Reviewed, Accepted, or Rejected; Reviewed → Accepted or Rejected. Decisions final; managers can review one record without affecting others. Accepted does not automatically provision technician or employee access; the existing trusted operator command remains separate.

Files are stored in persistent media volume. CV and request supporting image can only be downloaded through manager-authorized endpoints; not directly exposed as public media. CVs only accept bounded PDF header/trailer and size checks, are sent as attachment with no-store and nosniff. This is not a malware scan; production deployments should scan untrusted documents before opening. PDF was selected instead of Word/executable uploads for initial scope. Old replaced ad images are retained in media (no premature transaction cleanup); media retention/cleanup is a production task.

## Database architecture and notifications

- AdvertisementRequest with optional account FK, unique reference, submitted details, status and latest decision metadata. Advertisement with optional protected one-to-one approved request, content, status, window, immutable first_available_at. TechnicianApplication with optional account and service FKs, unique reference, PDF path, Work/Train type, exactly-one service/other field constraint, field snapshot, status and decision metadata.
- OpportunityEvent with UUID, exactly one protected one-to-one FK for request/application/advertisement and checked kind/target consistency, outbox attempt/processed timestamps. Domain submission writes event in the same transaction. Published available ad records its first availability and event in same locked transaction (future ads are found by worker every cycle). Scheduled activation workers use SELECT FOR UPDATE SKIP LOCKED; outbox delivery and acknowledgment retain Stage 5 idempotency and retries.
- New ad request / technician application → active Managers/Administrators, including direct manager permission. New available advertisement → all active registered non-staff Customer accounts. No notification on draft or approval. Future advertisement sends once at first availability, not publication when future-dated. Expired or withdrawn ads are not notified if they become unavailable before the worker processes their event. Re-publishing does not send another notice. Guest visitors see active public ads, but no account notification.
- Notification links go to exact authorized request/application/public ad. Staff roles rechecked at read; expired ads have no destination link. Existing notification polling interval unchanged (worker ~2 s, UI ~10 s foreground).

## APIs

All entries relative to /api/v1/. Public submissions require CSRF even for guests (retrieve auth/csrf/); JSON or multipart. Rate limit for public intake is 30 requests/hour per account or peer IP (shared development proxy, local process cache; production needs ingress abuse controls).

| Method/path | Access | Use |
|---|---|---|
| POST advertisement-requests/ | Everyone | name, phone, description, business_name?, email?, image? |
| POST applications/ | Everyone | name, phone, application_type=work/train, service_id OR other_field, notes?, cv? |
| GET advertisements/ | Public | List active ads |
| GET advertisements/{id}/ | Public | Active ad detail |
| GET advertisements/{id}/image/ | Public | Active ad JPEG only |
| GET staff/advertisement-requests/ | Manager | Paginated list; status/search |
| GET staff/advertisement-requests/{id}/ | Manager | Request detail |
| POST staff/advertisement-requests/{id}/decision/ | Manager | status=approved/rejected, decision_note? |
| GET staff/advertisement-requests/{id}/image/ | Manager | Private image download |
| GET staff/applications/ | Manager | Paginated list; status, application_type, search |
| GET staff/applications/{id}/ | Manager | Application detail |
| POST staff/applications/{id}/decision/ | Manager | status=reviewed/accepted/rejected, decision_note? |
| GET staff/applications/{id}/cv/ | Manager | Private PDF attachment |
| GET staff/advertisements/ | Manager | List drafts/campaigns; status/search |
| POST staff/advertisements/ | Manager | Create draft: title, description, image?, destination_url?, request_id?, starts_at?, ends_at? |
| GET staff/advertisements/{id}/ | Manager | Draft/campaign detail |
| PATCH staff/advertisements/{id}/ | Manager | Edit fields; remove_image=true clears image; link immutable |
| POST staff/advertisements/{id}/status/ | Manager | status=published/inactive |
| GET staff/advertisements/{id}/image/ | Manager | Preview campaign image even if draft/inactive |

Use same-origin cookies + X-CSRFToken for POST/PATCH. No create/delete endpoints on private staff lists other than campaign create. Submission response 201 {reference,status}; lists standard count/next/previous/results. 400 invalid input, 403 forbidden/CSRF, 404 missing/not active, 409 invalid transition or already linked approved request, 429 intake throttled.

## Automated tests

```powershell
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend python -m unittest discover -s tests -v
docker compose exec backend python manage.py test apps --settings=config.test_settings -v 2
docker compose exec frontend npm run typecheck
docker compose exec frontend npm run build
```

Expected 22 standalone tests (19 prior + 3 Stage 6); 96 Django integration tests (78 prior + 18 Stage 6); no drift; successful TypeScript/build.

## Manual acceptance

1. Confirm existing Stage 5 data, notification read states and prior workflows remain. Guest homepage shows Advertise and Work or train with FIXPRO sections.
2. As guest, submit an advertisement request with contact/business/description and optional image. Reference shown. As registered customer submit another. Manager receives notifications for both and opens request detail. Technician and customer cannot list private requests or download images.
3. Manager approves one; homepage remains unchanged. Create an associated draft from approved request; set title, description, image, optional destination and schedule; draft not visible publicly. Reject another request; cannot create linked campaign.
4. Publish an immediate campaign; it appears on homepage and /advertisements/. Active registered customers receive a single notification; guest, inactive account and staff do not receive customer notification. Open notification and verify exact ad. Deactivate and republish; ad disappears/reappears, no new notification on republishing.
5. Publish a future-dated campaign (start ~1 minute ahead). Not visible / no customer notice until start. At time, wait for worker and the public list polling (10 seconds on visible pages) to see it; verify notification. End it soon after; public detail and image unavailable at expiration. Verify drafts and expired images cannot be fetched publicly.
6. Open homepage Join section as guest: submit Work with an existing service and no CV; submit Training with Other field and optional valid PDF. Confirm both have unique references. Repeat as authenticated account; registered flag recorded. Try invalid phone, fake PDF, no field and missing required inputs. The form should reject invalid submission.
7. Manager Applications: see all records, phone, work/training, field and notes. Download PDF only as manager. Search, filter, mark Reviewed then Accepted/Rejected. Confirm accepting does not create a technician account. Manager receives new application notifications; opening leads to that record.
8. Run all automated commands. Only approve Stage 6 when the gate passes. Stage 7 support chat and Stage 8 WebSockets are intentionally deferred.
