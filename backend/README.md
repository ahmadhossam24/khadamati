# FIXPRO — Stage 8 candidate

Upgrade using [the Stage 8 guide](docs/STAGE_8.md). Stage 8 adds Django Channels and Redis live chat/inbox/notification refresh, retaining all existing REST workflows and PostgreSQL data. Use the same .env and Compose project/volumes. Earlier sections are historical.

---

# FIXPRO — Stage 7 candidate

Upgrade using [the Stage 7 guide](docs/STAGE_7.md). Keep the same Compose project, .env and database/media volumes. Stage 7 adds persistent customer support conversations, linked bookings, staff inbox and read state. Earlier sections are historical.

---

# FIXPRO — Stage 6 candidate

Upgrade using [the Stage 6 guide](docs/STAGE_6.md). Keep the same Compose project, .env and database/media volumes. Stage 6 adds advertisement requests, scheduled campaigns, customer notifications and public technician applications. Earlier stage sections below are historical.

---

# FIXPRO — Stage 5 candidate

Upgrade using [the Stage 5 guide](docs/STAGE_5.md). Keep the same Compose project, .env and database/media volumes. Stage 5 adds persistent notifications and a background notification worker, with REST polling. Earlier stage sections below are historical; the Stage 5 guide and current test results take precedence.

---

# FIXPRO — Stage 4 candidate

**Existing Stage 3 installation:** use [the Stage 4 upgrade and acceptance guide](docs/STAGE_4.md). Keep the same Compose project, .env and database/media volumes. Stage 4 adds customer reviews, moderation, complaints and technician reporting. The Stage 3 attachment-test hotfix is included. Earlier stage sections are retained as historical setup, not current status.

---

# FIXPRO — Stage 3 candidate

Upgrade and test using [the Stage 3 guide](docs/STAGE_3.md). Keep the existing Compose project, .env and database/media volumes. Stage 3 adds multiple technician assignments, a read-only technician portal, and a completion team snapshot. Prior setup below remains for reference; Stage 3 instructions and current test results take precedence.

---

# FIXPRO — Stage 2 candidate

**Existing Stage 1 installation:** follow [the Stage 2 upgrade and acceptance guide](docs/STAGE_2.md). Keep your existing `.env`, Compose project and PostgreSQL volume. The OTP page has moved to `/account/`; the homepage is now the public catalog.

The Stage 1 setup below is retained for reference; Stage 2 changes and current test status take precedence.

---

# FIXPRO — Stage 1 candidate

**Gate status: NOT ACCEPTED.** Stage 0 business decisions are finalized; Stage 1 source is present, but PostgreSQL and Next.js integration tests could not be executed in the authoring environment. Do not start Stage 2 until the commands below pass. Nothing in this package is a production deployment.

## Local setup (Windows, macOS or Linux)

Install Python 3.11+ and Docker Desktop / Docker Engine with Compose. From the extracted `fixpro-stage1` directory (PowerShell or terminal):

```sh
python generate_env.py
# If Python is called py on Windows: py generate_env.py
docker compose up --build -d
docker compose logs -f backend
```

The first command creates `.env` with unique random secrets. Run it only once; it refuses to overwrite an existing file. Keep `.env` private. The Docker configuration is for localhost development only. Database data persists in the `pgdata` volume.

Open http://localhost:3000 in your browser. Use an international phone number you control (development mode does not send SMS). The backend logs show the six-digit development code. The UI accepts the code and shows your role; refresh to verify session persistence, then sign out. If the frontend starts before the backend, refresh after the backend logs indicate it is ready. Choose one hostname consistently (`localhost`, not a mix with `127.0.0.1`).

## Required acceptance gate

```sh
docker compose exec backend python manage.py check
docker compose exec backend python manage.py makemigrations --check --dry-run
docker compose exec backend python manage.py test apps.accounts.tests --settings=config.test_settings -v 2
docker compose exec backend python -m unittest discover -s tests -v
docker compose exec frontend npm run typecheck
docker compose exec frontend npm run build
```

`manage.py test` must create and use a separate PostgreSQL test database. Do not switch to SQLite to make the test pass. If migration drift is reported, review the difference and regenerate the initial migration only on a fresh database; do not delete existing data or migrations already deployed. Record the exact command outputs and resolve any failure before accepting Stage 1. Do not run tests against production settings. Compose's development database owner can create test databases.

### Provision staff (trusted operator only)

```sh
docker compose exec backend python manage.py provision_staff +12025550124 Technician --first-name Ahmed
docker compose exec backend python manage.py provision_staff +12025550125 Support
docker compose exec backend python manage.py provision_staff +12025550126 Manager
```

Replace these example numbers with appropriate staff test numbers. Use `Administrator` only for a system operator. The command creates a new account, refuses an existing account, and does not assign a password. The staff member signs in with phone OTP. A public signup can never specify a role. No password login API or Django admin interface is exposed in Stage 1. The admin UI is a later stage; staff portal authorization checks are already available. Staff-only provisioning is a local operator command, not a public endpoint.

## API smoke test (curl, Bash or Git Bash; on PowerShell use curl.exe)

```sh
curl -c cookies.txt http://localhost:3000/api/v1/auth/csrf/
# Copy the returned csrf_token into TOKEN (the quotes below are placeholders).
TOKEN='replace-with-csrf-token'
curl -b cookies.txt -c cookies.txt -H "X-CSRFToken: $TOKEN" -H 'Content-Type: application/json' -d '{"phone_number":"+12025550123"}' http://localhost:3000/api/v1/auth/request-otp/
# Copy challenge_id and six-digit code from the response / backend logs.
curl -b cookies.txt -c cookies.txt -H "X-CSRFToken: $TOKEN" -H 'Content-Type: application/json' -d '{"phone_number":"+12025550123","challenge_id":"replace-with-uuid","code":"replace-with-code"}' http://localhost:3000/api/v1/auth/verify-otp/
# The verify response rotates the CSRF token; replace TOKEN before later POST/PATCH calls.
curl -b cookies.txt http://localhost:3000/api/v1/auth/me/
curl -b cookies.txt http://localhost:3000/api/v1/auth/access/manager/
```

Expect 202 for issue, 200 for verification/profile, and 403 for the manager access check as a customer. Delete the temporary cookie file when finished. For complete contracts see `docs/openapi.json` and `docs/API.md`.

## Project layout

- `backend/config`: Django settings, URLs, ASGI/WSGI.
- `backend/apps/accounts`: custom User, OTPChallenge, RateBucket, authorization, OTP provider and auth API, migration, staff provisioning and integration tests.
- `backend/tests`: dependency-free cryptographic unit tests.
- `frontend`: Next.js App Router + TypeScript development login and account screen. API requests use same-origin rewrites and cookies, not browser token storage.
- `reference`: unchanged source HTML pages and original project description. These are not served as a production frontend.
- `docs`: finalized architecture, API, test record.

## Limitations and security gate

- The initial migration is manually authored and must be checked with Django's migration autodetector. It has not been applied here.
- Python direct dependencies and frontend direct dependencies are pinned; a fully resolved Python lock and npm lock must be generated after successful installation. No claim of dependency compatibility or security audit is made yet.
- Console OTP is intentionally development-only. With DEBUG off, console configuration is rejected. Production OTP is not available until an SMS provider is added. Logs containing test codes must never be published or retained in production.
- Rate limiting uses PostgreSQL and peer IP rather than trusting arbitrary forwarded headers. Behind the development Next.js proxy, peer-IP quotas are shared. Before public deployment configure a trusted ingress with verified client IP extraction and ingress abuse protection. Add a retention policy/cleanup for expired OTP and rate rows.
- Current frontend is a functional-intent scaffold, not the final design or a verified build. The supplied HTML pages will be converted incrementally in later stages, without changing their visual identity arbitrarily.
- No bookings, catalog, assignment, review, complaint, advertisements, support, notification, payment or real-time modules are implemented. No production release should occur until all relevant security, operational and functional gates pass.
