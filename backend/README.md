# AeroService backend

## End-to-end user and authentication flow

### Register and verify an email

1. The client sends `POST /users/register/request-otp` with an email and
   password. The request schema checks the email, an 8-character minimum, and
   the bcrypt input ceiling of 72 UTF-8 bytes.
2. `request_registration_otp()` normalizes the email and applies the shared OTP
   send limit before looking up the user. It hashes the password, then
   `crud/otp_store.py`'s `upsert_otp_record()` stores the OTP HMAC, expiry,
   attempt count, and pending password hash. `send_otp_email()` sends the
   plaintext code synchronously; the code itself is not stored. The endpoint
   returns `202` only after successful delivery.
3. The client sends `POST /users/register/verify-otp`. The router's
   `_get_verified_otp()` checks the request limit, loads the record through
   `get_otp_record()`, checks expiry and attempt limits, and uses
   `verify_otp_code()` for a constant-time comparison. On success, the route
   creates the user and deletes the consumed OTP in one transaction. Duplicate
   email races return `409`.

### Log in and create a server-side session

The preferred login is `POST /users/login` with JSON:

```json
{"email": "traveler@example.com", "password": "your-password"}
```

`login()` and the compatibility endpoint `POST /users/token` both call the
same `_login()` function. The token endpoint accepts OAuth2 form fields
(`username` and `password`) for existing clients. `_login()` normalizes the
email, applies login limits, loads the user with `crud/users.py`'s
`get_user_by_email()`, checks the active flag and verifies the password. A
successful login calls `_issue_access_token()`, queues the login alert, and
returns a `TokenResponse`.

`_issue_access_token()` gets the expiry from
`utils/security.py`'s `access_token_expiry_time()`, creates a unique `jti`,
then calls `create_access_token()` to sign `sub`, `jti`, and `exp` claims. It
persists the user ID, `jti`, and expiry with
`crud/user_sessions.py`'s `create_user_session()` before returning the token.
The database stores no bearer JWT.

### Authenticate protected requests

Send `Authorization: Bearer <access-token>`. `OAuth2PasswordBearer` in
`utils/oauth.py` extracts the token. `dependencies.py`'s
`get_current_session()` calls `verify_access_token()` /
`decode_access_token()` to validate the signature, algorithm, required claims,
and JWT expiry. It then uses `get_user_session_by_jti()` from
`crud/user_sessions.py` and checks that the database session is present,
unrevoked, and unexpired, and that its user exists, is active, and matches the
token subject.

`get_current_session()` returns an `AuthenticatedSession` containing the
already-loaded user and session. `get_current_user()` returns that user to
protected routes without issuing a second user query. For example,
`GET /users/me` returns the public `UserRead` fields. Invalid, expired, missing,
or revoked credentials receive HTTP `401`.

### Log out

`POST /users/logout` requires a valid bearer token. After
`get_current_session()` authenticates it, the route calls
`crud/user_sessions.py`'s `revoke_user_session()` to set `revoked_at`. The
token is rejected on its next request; other sessions remain valid.

### Reset a password

`POST /users/forgot-password` sends a reset OTP for registered accounts, but
returns the same response for unknown addresses and mail-delivery failures, so
the endpoint does not reveal account existence. On delivery failure, it
restores the prior OTP state and logs the error; the rate-limit attempt is
retained. It uses the same OTP-send rate limit. `POST /users/reset-password`
checks the reset OTP and password
limits, updates the password hash through `crud/users.py`'s
`update_user_password()`, consumes the OTP, and calls
`revoke_user_sessions()` to revoke every active session. These changes commit
in one transaction.

## Security controls and configuration

- Passwords are bcrypt-hashed. Registration, login, reset, and password hashing
  enforce a maximum of 72 UTF-8 bytes to avoid bcrypt truncation ambiguity.
- OTPs are six-digit CSPRNG values, HMAC-SHA256 hashed with `OTP_PEPPER`, expire
  after 10 minutes, and allow at most five failed checks per stored code.
- If registration OTP delivery fails, the new OTP is removed (or the previous
  OTP is restored) and the request returns HTTP `503`; the rate-limit attempt
  remains consumed.
- A database-backed fixed-window limiter applies to both login endpoints,
  registration/reset OTP sends, and OTP verification. It allows up to five
  login requests per email and 50 per client IP, three OTP sends per email and
  30 per IP, and five OTP verification requests per email and 50 per IP in a
  15-minute window. The existing five-failed-check limit per stored OTP still
  applies. Successful and failed login requests both count. Exceeded limits
  return HTTP `429` with `Retry-After`. Bucket identifiers are HMACed; stale
  buckets are cleaned up. PostgreSQL and SQLite are supported.
- The client should clear its local token and show a signed-out state on HTTP
  `401`. Expiry is enforced on the next protected request; the server does not
  push logout to an idle client.
- `SECRET_KEY`, `OTP_PEPPER`, `DATABASE_URL`, and
  `ACCESS_TOKEN_EXPIRE_MINUTES` are configured through the environment.
- The demo uses a same-origin proxy, so no backend CORS origin is enabled by
  default. For direct browser-to-API deployments, set
  `CORS_ALLOWED_ORIGINS` to a comma-separated list of exact origins; wildcard
  origins are rejected. Do not rely on forwarded IP headers for rate limiting
  unless the proxy is explicitly trusted and configured.
- The limiter uses the socket peer address. In the demo proxy setup, requests
  share the proxy's IP bucket; the higher IP limits accommodate that. Email
  limits remain per account. Forwarded-IP headers are not trusted.
- The application creates model tables at startup with
  `SQLModel.metadata.create_all()`. This bootstraps new tables but does not
  alter existing tables. Existing databases need an explicit schema update
  when the models change.
- User, OTP, session, and rate-limit timestamp columns use timezone-aware SQL
  types and UTC defaults. SQLite may return naive datetimes, which
  OTP/session/rate-limit comparisons normalize as UTC. Older databases may
  need a manual schema update; `create_all()` does not add missing columns.

## Code responsibilities

- `routers/users.py`: HTTP endpoints and orchestration of registration, login,
  logout, OTP, and password-reset flows.
- `schemas/users.py`: request and response validation.
- `models/users.py`, `models/otp.py`, `models/sessions.py`, and
  `models/rate_limits.py`: SQLModel database tables.
- `crud/users.py`, `crud/otp_store.py`, `crud/user_sessions.py`, and
  `crud/rate_limits.py`: user, OTP, session, and rate-limit database access.
- `dependencies.py`: database sessions and authenticated request context.
- `utils/security.py`, `utils/otp.py`, `utils/oauth.py`, and
  `utils/rate_limit.py`: password/JWT security, OTP logic, bearer extraction,
  and rate-limit policy.
- `database.py` registers model metadata and creates tables.
- `main.py` initializes and checks the database in the FastAPI lifespan and
  configures optional CORS.

Run the backend tests from this directory with `uv run pytest`.
