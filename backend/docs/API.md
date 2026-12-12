# Stage 1 API contract

Base `/api/v1/`. JSON except Django's default CSRF error page. GET requests are read-only. POST/PATCH require session's CSRF cookie and `X-CSRFToken` header, even before authentication. `GET auth/csrf/` returns the masked token; verification rotates it. Session-based requests use credentials. No JWT or localStorage.

| Method and path | Body / response | Access |
|---|---|---|
| GET health/ | 200 `{ "status": "ok" }` (liveness, not DB readiness) | Anyone |
| GET auth/csrf/ | 200 `{ "csrf_token": "..." }` | Anyone |
| POST auth/request-otp/ | `{ "phone_number": "+12025550123" }` → 202 `{ "challenge_id": "uuid", "expires_in": 300, "resend_after": 60 }` | Anonymous + CSRF |
| POST auth/verify-otp/ | phone_number, challenge_id UUID, code **string** → 200 user and rotated csrf_token | Anonymous + CSRF |
| GET auth/me/ | 200 profile with roles and permissions | Authenticated |
| PATCH auth/me/ | first_name, last_name, email, default_address only | Authenticated + CSRF |
| POST auth/logout/ | `{}` → 200 detail | Authenticated + CSRF |
| GET auth/access/customer/ | 200 `{ "role": "Customer", "access": true }` | Customer permission |
| GET auth/access/technician/ | same structure | Technician permission |
| GET auth/access/support/ | same structure | Support permission |
| GET auth/access/manager/ | same structure | Manager permission |

Superusers can pass all permission checks. 400 validation/invalid or expired code, 403 access/CSRF denied, 409 already signed in, 429 rate/cooldown, 503 OTP provider unavailable. Malformed fields can have field-level errors. `auth/me/` never exposes a password or OTP digest. Staff roles are not accepted as request parameters. OTP issue doesn't create an account; verify does so only after a valid code. The API does not support phone changes at this stage.
