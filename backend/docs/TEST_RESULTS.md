# Stage 1 verification record

Status: **blocked / NOT ACCEPTED**. Do not begin Stage 2.

| Check | Observed outcome |
|---|---|
| `python -m unittest discover -s tests -v` | 5 passed: ASCII code format, leading zero, malformed inputs, keyed digest binding, bucket domain separation |
| `python -m compileall -q .` | Exit 0 (29 Python source files at this check) |
| TypeScript `transpileModule` | 4 source files, 0 diagnostics. Syntax/transpilation only, NOT dependency-aware typecheck or build. |
| Dependency installation | Failed: pip could not find Django distributions in this environment. |
| `manage.py test apps.accounts.tests --settings=config.test_settings -v 2` | Blocked at import: ModuleNotFoundError: No module named 'django'. 14 integration test methods present; none executed. |
| `manage.py makemigrations --check --dry-run --settings=config.test_settings` | Blocked by missing Django; migration consistency not verified. |
| PostgreSQL | No server/client or Docker available in the authoring environment. No actual migrations applied. |
| `npm install --offline --ignore-scripts --no-audit --no-fund` | ENOTCACHED: @types/node package not cached. No npm lock or build generated. |
| Browser login and Next.js rewrite | Not run. |

Acceptance tests cover CSRF, registration after verification, login/logout/replay, attempt exhaustion, expiry, resend invalidation/cooldown, phone send limit, existing staff role, disabled user, profile escalation rejection, normalized uniqueness, cross-phone challenge rejection, missing/failing provider, and role matrix. Additional concurrency and trusted-proxy tests are advisable before production. See README for actual execution commands. Passing dependency-free tests is not equivalent to validating Django/DRF/PostgreSQL integration.
