# FIXPRO Stage 3 — Multiple technician assignments

Stage 2 was accepted by the user. Stage 3 is a candidate pending the integration and browser checks below.

## Upgrade existing Stage 2

1. Back up or commit your existing source and database. Extract the contents of the Stage 3 upgrade ZIP into the existing project root containing compose.yaml, replacing matching files. The ZIP contains only new/modified source files, no secrets or database data. Preserve the existing directory name/Compose project, .env, PostgreSQL and media volumes. Do not run docker compose down -v or regenerate secrets.
2. From that same directory, run:

~~~powershell
docker compose up -d --build
docker compose ps
docker compose logs --tail=80 backend
~~~

The existing backend startup automatically runs the additive migration bookings.0002_technician_assignments. The full project ZIP is an alternative for a fresh installation (generate secrets and seed services using Stage 2's guide). The upgrade is preferred because a renamed/new Compose directory may use a different database.

3. Provision two or more technicians using different valid international numbers not already associated with users:

~~~powershell
docker compose exec backend python manage.py provision_staff +12025550150 Technician --first-name Ahmed
docker compose exec backend python manage.py provision_staff +12025550151 Technician --first-name Omar
~~~

Use your own appropriate test numbers. Sign in as your existing manager at /account/; open /staff/, select Maintenance requests and click Manage assignments on an open booking. Search the technician directory and choose an account; assign more technicians in the same panel. Replace or remove individual assignments, inspect assignment history. Sign in as each technician separately (separate browser profiles if helpful), obtain the development OTP from docker compose logs -f backend, then open /technician/.

## Data model and lifecycle

- TechnicianAssignment: FK booking, technician, assigned_by and assigned_at; nullable unassigned_by/at; end_reason. There is no single technician field on Booking. Current assignment means unassigned_at IS NULL.
- Conditional PostgreSQL uniqueness on (booking, technician) for current assignments prevents duplicates; paired end fields and end-time checks enforce audit consistency. Old assignments are retained; reassigning creates a new record. FK deletion protection preserves history.
- CompletionTechnician: unique (booking, technician), captured_at. Created from current assignments in the same transaction as Finished status. This immutable-by-application snapshot defines attribution for future Stage 4 rating calculations. No ratings are calculated yet.
- Assign, remove, replace and status transition acquire the same booking row lock. Replacement adds the new assignment and ends the old one in one transaction; invalid replacement leaves the old assignment intact.
- Managers and administrators can assign/remove/replace; directory includes only active staff in the Technician group, excluding superusers. Technician portal is read-only, and requires a current assignment for each booking and each private photo.
- Customer sees technician names/IDs only on owned booking; on Finished, sees completion team. Technician sees service, relevant contact name/phone, address, problem description, appointment and private problem images, but no account email, other bookings, or staff audit history.
- New assignments/replacements are allowed in Under Review and Processing. Finishing captures the team but leaves current assignments in place until manager explicitly removes them (technicians then lose access). Managers may end a remaining assignment after Finished without altering the captured team. Cancellation automatically ends all current assignments and revokes access. Finished or canceled bookings cannot get new assignments. Finishing without technicians remains allowed for compatibility with Stage 2. These are Stage 3 defaults; adjust before Stage 4 if desired.
- Previously Finished Stage 2 bookings have no known technician team; no historical membership is fabricated. No snapshot records are backfilled. Existing Stage 2 records are retained unchanged.
- Assignment additions/endings produce booking.technician_assigned / booking.technician_unassigned outbox events with technician_id and assignment_id in the same transaction. Replace produces both events; cancellation produces unassignment events plus status event. Actual notification delivery is Stage 5.

## Acceptance tests

Run from the existing Compose project root:

~~~powershell
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend python -m unittest discover -s tests -v
docker compose exec backend python manage.py test apps.accounts.tests apps.bookings.tests --settings=config.test_settings -v 2
docker compose exec frontend npm run typecheck
docker compose exec frontend npm run build
~~~

Expected **16 unit tests and 48 Django tests** (31 prior + 17 Stage 3, including 2 concurrent PostgreSQL tests). Integration tests create a separate PostgreSQL test database. Do not switch to SQLite. Migration drift checks, typecheck and Next.js build must pass.

Manual gate:

1. Check existing accounts, services and bookings remain present after upgrade. Log in as manager; verify technician picker search and paging.
2. Create/open one registered booking and one guest booking. Assign two technicians to the same booking and one technician to multiple bookings. Refresh; confirm history and team persist.
3. Try duplicate assignment (API must return 409 even if UI filters it). Assigning a non-technician or inactive technician must fail. Remove one technician; history remains. Reassign the same person; a new assignment ID is created.
4. Replace one technician with another. Try replacing with an already assigned technician: original assignment must remain. On success old assignment ends, new one is active.
5. Log in as each technician. Confirm only their current bookings are listed and their assigned problem photos can be downloaded. Try another booking detail URL and photo URL; expect 404. Manager endpoints and status mutations must be denied. After manager removes technician, refresh and check direct URLs again.
6. Log in as customer and check assigned names on owned booking (no technician private phone or audit fields). Try manager/technician APIs and confirm denial.
7. Advance a booking from Under Review to Processing then Finished. Check Team recorded at completion. Remove a remaining assignment; confirm snapshot unchanged. Attempt adding or replacing after Finished; expect 409. Cancel an Under Review booking with assignments; confirm assignments end and technician access is revoked.
8. Verify original Stage 2 guest/registered booking, scheduling, photo, filtering, cancellation and OTP flows. Test mobile layout.

Do not start Stage 4 until automated and manual checks pass. Original reference HTML is unchanged; the new manager panel and technician portal extend the existing Next.js functional layout.
