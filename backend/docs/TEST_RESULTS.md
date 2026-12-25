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
