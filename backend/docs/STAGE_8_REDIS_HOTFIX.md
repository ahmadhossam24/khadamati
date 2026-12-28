# Stage 8 — Redis idle timeout hotfix

Stage 8's original Redis URL-only configuration inherited redis-py 8's 5-second socket read timeout. Channels Redis 4.3.0 uses a 5-second blocking read; on idle sockets the timeouts race, producing repeated Redis TimeoutError and reconnects. REST fallback keeps persistent data available but does not fix the underlying live transport.

This hotfix explicitly configures a 15-second Redis socket read timeout and a 5-second connection timeout. No database changes, no credentials, no changes to authorization or REST APIs. The existing post-commit publish deadline remains two seconds.

Extract into the existing FIXPRO Stage 8 project root (where compose.yaml is); overwrite backend/config/settings.py. If you have customized that file, merge only the hosts entry rather than overwriting your custom settings. Rebuild backend and notification-worker:

```powershell
docker compose up -d --build backend notification-worker
docker compose exec redis redis-cli ping
docker compose logs --tail=100 -f backend
```

Keep an authenticated support page idle for 30–60 seconds. The normal live socket should remain connected; then exchange a message and verify no new repetitive Redis read timeouts appear. Old logs remain in Docker logs; look for new timestamps. Occasional errors during actual Redis outages differ from repeated idle timeouts. The same fallback remains available. No migration or volume deletion is needed.

Focused real Redis test: channels-redis 4.3.0, redis-py 8.2.1, real Redis 6.2.14. Original URL-only config reproduced TimeoutError at 5.0 seconds; explicit timeout received a message after 16.0 seconds of idle time without timeout. This directly tests the transport cause; the complete Docker regression and longer idle check on the user's installation are still needed.
