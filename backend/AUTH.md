# Authentication

The inspected Supabase project publishes an ES256 public key. The backend uses
PyJWT with cryptography to verify ES256/RS256 signatures, expiration, issued-at,
optional not-before, exact issuer, authenticated audience, UUID subject,
authenticated role and a false anonymous flag. It rejects unsigned, shared-secret,
anonymous and service-role tokens. Obtain a fresh asymmetric token if an old
session still uses HS256.

## Configuration

Set SUPABASE_URL to the HTTPS project API origin from the dashboard, for example
`https://your-project-ref.supabase.co`, and SUPABASE_JWT_AUDIENCE to
`authenticated`. The local .env and safe .env.example use these names.
The project issuer and JWKS endpoint are derived from this trusted configuration.
Token-provided URLs are ignored. An empty URL keeps health routes available
and makes token-bearing protected requests return 503.

Public signing keys suffice. The backend requires no Supabase privileged key,
JWT shared secret, password or refresh token. Supabase owns sign-in and refresh.

JWKS fetches time out after five seconds. Key sets expire after five minutes.
Unknown key IDs trigger refresh subject to PyJWT's 30-second cooldown, so newly
rotated keys can take up to 30 seconds to be discovered after a recent fetch.
Individual keys are not cached indefinitely. Verification fails closed when
fresh keys are needed and the provider cannot supply them. Cached valid keys
remain usable within their cache lifetime.

Offline JWT verification does not query account deletion or session revocation
on every request. Issued tokens remain usable until expiration or signing-key
revocation reaches the cache. Immediate revocation checking is a future policy.

## Identity and ownership

Migration 0003 adds auth_issuer and auth_subject to user_profiles. The pair is
unique and both values must be present together. Existing unmapped rows remain
intact. Internal UUIDs remain independent of provider subjects.

After verification, a short transaction inserts the mapping with ON CONFLICT
DO NOTHING and retrieves its internal ID. Concurrent requests receive one profile.
No email, password, phone, token or other user metadata is persisted.
Provisioning commits before the route runs. Future business operations retain
their own shared request transaction through get_session.

Routes use get_current_user or get_owned_records. OwnedRecords scopes profile,
progress, replay, attempt, cases, submission, XP and unlock queries to that
verified internal ID. Client IDs can select target resources but must never
replace the ownership scope. Unavailable owned records return 404.
require_permission returns 403 for explicit permission decisions after authentication.
There are no feature permissions or administrative roles yet.

Missing/invalid tokens return 401 with a Bearer challenge. Provider and profile
storage failures return safe 503 responses. Logs omit tokens and raw failures.
Existing private schema permissions and RLS remain intact. Because the server's
database role can access all rows, future handlers must use scoped queries for
both reads and writes.

## Test account and Swagger

Create a dedicated email/password test user in Supabase Authentication and confirm
that account through the dashboard or its email flow. Obtain a publishable API
key from the dashboard for the sign-in request. From backend, run the following
with the virtual environment. Inputs are hidden, and only the access token is
saved to the Git-ignored .auth-test-token file.

```powershell
@'
import getpass
import json
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from app.config import Settings

settings = Settings()
key = getpass.getpass("Supabase publishable API key: ")
email = getpass.getpass("Dedicated test email: ")
password = getpass.getpass("Dedicated test password: ")
request = Request(
    settings.supabase_url + "/auth/v1/token?grant_type=password",
    data=json.dumps({"email": email, "password": password}).encode(),
    headers={"apikey": key, "Content-Type": "application/json"},
    method="POST",
)
try:
    with urlopen(request, timeout=10) as response:
        access_token = json.load(response)["access_token"]
    Path(".auth-test-token").write_text(access_token, encoding="utf-8")
    print("Test access token saved locally.")
except (HTTPError, URLError):
    print("Sign-in failed. Check the test account and project settings.")
'@ | .\.venv\Scripts\python.exe -
```

Start the API with the README command, open /docs, select Authorize, and paste
the access token alone into SupabaseAccessToken. Call GET /api/v1/auth/me.
It returns only `{"id":"<internal UUID>"}`. Repeated calls return the same ID.
Remove .auth-test-token after use. The live call creates an application profile
for the dedicated test identity. Keep real users out of verification runs.

## Verification

Unit tests use generated signing keys and mocked JWKS responses. PostgreSQL
tests use INSYTE_RUN_DB_TESTS=1 and a random isolated schema, including concurrent
profile creation on separate connections. Provider tests exercise signature,
claims, key rotation, network failure, unsafe identities and protected routing.

Live authentication verification is complete, confirmed by the project owner
on December 9, 2026, using a real Supabase account through Swagger.

| Live check | Status |
| --- | --- |
| Authenticated GET /api/v1/auth/me through Swagger | Verified by the project owner. Returned HTTP 200 with the internal user UUID. |
| Internal profile creation and identity mapping | Verified by the project owner in the private insyte schema. The profile contained the correct authentication issuer and subject. |
| Repeated authenticated Swagger requests reuse the same profile without duplicates | Verified by the project owner. Repeated requests returned HTTP 200 with the same internal user UUID, and no duplicate profile was created in Supabase. |
| Unauthenticated requests return HTTP 401 | Verified by the project owner. Requests without authentication returned HTTP 401. |
