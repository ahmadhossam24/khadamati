# Stage 3 test hotfix

Extract into the existing project root containing compose.yaml. This replaces only two integration test files. If you edited these tests locally, instead replace direct r.close() on the successful streaming response in each attachment test with self.assertTrue(b"".join(r.streaming_content).startswith(b"\xff\xd8")).

Django ticket #35618 describes a direct response.close() during a TestCase closing a PostgreSQL connection. Exhausting the stream runs Django's guarded response cleanup. The attachment permission assertions remain and the tests additionally verify JPEG bytes.

Run:
docker compose up -d --build backend
docker compose exec backend python -m unittest discover -s tests -v
docker compose exec backend python manage.py test apps.accounts.tests apps.bookings.tests --settings=config.test_settings -v 2 --failfast

The plain unit suite has 16 tests; the Django suite has 48. No changes to database schema, application code or volumes. Do not delete any database volume.

This is a source-verified probable fix, not a verified PostgreSQL integration result. If the tests fail again, capture the first failing test and its complete traceback, not just later cascading connection errors.
