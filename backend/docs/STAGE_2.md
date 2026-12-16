# FIXPRO Stage 2 — Services and bookings

## Upgrade an existing Stage 1 installation (recommended)

1. Back up or commit your Stage 1 source. Keep `.env`, the existing Compose project name, and its PostgreSQL volume. Do not run `docker compose down -v`, change passwords, or generate new secrets.
2. Extract `FIXPRO_Stage_2_Upgrade.zip` **into the existing directory containing `compose.yaml`**. Allow the changed files to replace the old ones. The archive has no parent directory, no `.env`, and no database data. Alternatively, copy the contents of the full Stage 2 project into the existing root. A fresh folder may use a different Compose project and create a new database volume.
3. Run these commands from that same directory:

```powershell
docker compose up -d --build
docker compose ps
docker compose logs --tail=80 backend
docker compose exec backend python manage.py seed_services
```

The backend startup applies additive catalog/bookings migrations. `seed_services` creates only missing reference services; it does not overwrite existing catalog records. The Next.js trailing-slash fix from Stage 1 is included. The new `media` named volume preserves uploaded photos across container replacement.

For a fresh installation only, generate `.env` with `python generate_env.py` before Compose startup. Docker Desktop must be running.

## Pages

- `http://localhost:3000/`: public catalog
- `/services/plumbing/` (or any published service slug): service details and booking form
- `/account/`: preserved Stage 1 OTP screen, sign in/out
- `/dashboard/`: customer booking history, photos and cancellation
- `/staff/`: manager-only maintenance requests and services manager

Create a manager account if none exists (choose a valid **different** international phone number not already registered as a customer):

```powershell
docker compose exec backend python manage.py provision_staff +201001234567 Manager --first-name Manager
```

This command deliberately refuses to elevate an existing account. Sign in through `/account/`, read the console OTP using `docker compose logs -f backend`, then open `/staff/`. Sign out when switching roles, or use a separate browser profile/incognito window. The development OTP is not an actual SMS.

## Data model

`Service 1:N Booking`, `User 0..1:N Booking` (nullable customer, NOT matched by contact phone), `Booking 1:N BookingAttachment`, `Booking 1:N BookingStatusHistory`, `Booking 1:N BookingEvent`. Service and account deletions are protected when referenced. No single technician column or assignment logic is introduced. Stage 3 will add a historical many-to-many assignment model and completion attribution.

References are random UUID-derived `FP-` plus 32 hex characters, unique and immutable. Contact information is a snapshot, separate from the account profile. Dates are stored using Django UTC-aware datetimes; appointment entry/display follows the browser's local time zone, preferred dates are calendar dates validated against UTC. Service catalog images are public only while the service is published. Booking images are served exclusively by an authenticated owner/manager endpoint, not a public media route.

Booking status transitions and scheduling acquire row locks. New booking, initial history, and creation outbox event commit together. Status changes, history and status-change event commit together. Events remain unprocessed until Stage 5 notification delivery; this is not yet a notification system. A completion timestamp is set now, but no technician rating attribution is possible until Stage 3. Use test data for now.

## Accepted business rules

- Customers may cancel only their own Under Review bookings. Managers can move Under Review → Processing/Canceled and Processing → Finished/Canceled. Finished and Canceled are terminal. No restore action yet.
- Guests receive a reference and status only; no tracking or account is created. Registering a matching phone does not claim old guest bookings.
- Required name, valid international phone, address, service and description. Optional email, preferred date and photos. Profile values are UI defaults, not automatic server updates.
- Up to five JPEG/PNG problem photos, 5 MB each, 8 MB total, maximum 16 megapixels per image. Photos are re-encoded as JPEG, stripping metadata. One optional cover image (same per-file limits). No image deletion/replacement UI for existing booking photos.
- Public services must be published; managers may unpublish rather than delete. The seed data are example descriptions, not official service claims.
- Technician and support accounts cannot see general staff bookings. Managers and superusers have management access. Other roles' booking permissions arrive in their respective stages.
- A development-only basic submission throttle allows 60 requests/hour per authenticated user or immediate network peer. Behind Next.js, guest requests may share the proxy's peer address; production requires a trusted edge and shared rate limiter before public launch. No production SMS provider yet.

## Automated acceptance gate

Run in the existing Compose project:

```powershell
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend python -m unittest discover -s tests -v
docker compose exec backend python manage.py test apps.accounts.tests apps.bookings.tests --settings=config.test_settings -v 2
docker compose exec frontend npm run typecheck
docker compose exec frontend npm run build
```

Expected: 14 local unit tests and 31 Django tests (14 Stage 1, 17 Stage 2), no pending migrations, successful typecheck/build. Django tests create a separate PostgreSQL test database; do not use a production server. The 31 Django tests were written but not run successfully in the authoring environment. See `TEST_RESULTS.md`.

## Manual acceptance gate

1. Open the public catalog, verify four seed cards and details. In manager portal create a draft service, verify it is absent from public view, then publish and confirm it is visible. Edit it and unpublish again.
2. Sign out; submit a guest booking with all required fields and a small JPEG/PNG. Save its reference. Verify guest cannot open `/dashboard/` and cannot download a private image.
3. Sign in as a customer. Submit two bookings with a preferred date and photos; verify they appear in `/dashboard/` after refresh, including first history item. Contact phone/address edits must not change profile values. Cancel one while Under Review and verify history/status persist.
4. Log in using a separate customer account and verify the first customer's bookings are not visible. Try their booking detail/history/photo URLs: expect 404. A matching contact phone does not claim guest bookings.
5. Sign in as manager; search for the guest reference, filter by customer type and status, page through requests if more than 20. Download its attachment. Move the other registered booking to Processing, confirm appointment, then sign in as customer and verify cancellation is unavailable and direct API cancellation is rejected (409). Manager finishes the booking; confirm history and terminal state.
6. As a manager, try skipping Under Review → Finished; verify 409. As a technician/support user, staff portal and direct staff APIs must reject access. Verify service/booking persistence after refreshing/restarting containers.
7. On mobile width check navigation, service cards, forms and booking filters. Try invalid inputs and non-image uploads; verify clear errors and no booking is saved.

Do not begin Stage 3 until the automated and manual gates pass. Full pixel-perfect conversion, previous-work galleries, homepage slideshow, advertisements, reviews, complaints, chat, notification UI and real-time delivery are deferred. The current responsive UI is an incremental functional implementation based on the original navy/blue design, not a complete reproduction.
