# Frontend integration

Use the backend's `/openapi.json` as the contract and `/docs` for independent testing. The demo's mock adapter is useful for UI work. Its provisional HTTP adapter still needs token handling and the replay and question-level operations below.

The public health endpoints are `GET /health` for API liveness, `GET /health/db` for database connectivity, and `GET /health/ready` for database revision compatibility. Learner endpoints require a Bearer token.

## Environments and authentication

| Setting | Use |
| --- | --- |
| `NEXT_PUBLIC_USE_MOCKS` | Set to `false` for backend integration. Keep `true` for local mock-only work. |
| `NEXT_PUBLIC_API_BASE_URL` | HTTPS API origin for separate hosts, or the frontend's own origin behind a same-origin proxy. The current adapter requires a nonempty value. |
| `OPENAPI_SPEC_PATH` | Local path to the exported backend schema for the frontend's type-generation command. |
| `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` | Proposed settings for the frontend Supabase Auth client. Shikhar must wire these into the app. Use the same project configured by the backend's `SUPABASE_URL`. |
| `CORS_ALLOWED_ORIGINS` | Backend JSON array of exact frontend origins. For example, `["http://localhost:3000","https://demo.example.com"]`. Use `[]` for a same-origin deployment. |

Sign in through Supabase Auth, obtain the user's current access token, and attach it as `Authorization: Bearer <access-token>` to every learner API call. For JSON POSTs send `Content-Type: application/json`. Let the Supabase client handle session refresh. Handle expired sessions and avoid replaying a write with a fresh idempotency key after an ambiguous network failure. The browser uses the provider's publishable key. Database credentials, privileged Supabase keys, tokens and refresh tokens should stay out of application logs.

Example request for the current learner:

```http
GET /api/v1/auth/me
Authorization: Bearer <access-token>
```

Example response:

```json
{"id":"0d174cec-ae7f-4607-9e44-c49c95d6c868"}
```

## Entry, tutorial and replay

| Method and path | Client behavior |
| --- | --- |
| `GET /api/v1/level1/progression` | Render `state`, `stages`, `currentStage`, completion counts, and `assessmentEligible`. |
| `POST /api/v1/level1/tutorial/start` | Optionally initialize or resume tutorial progression using an empty request. |
| `POST /api/v1/level1/tutorial/replay/start` | Start the interactive replay using an empty request, or resume its saved cursor. |
| `GET /api/v1/level1/tutorial` | Read the saved replay state. An authenticated learner without a replay gets 404. |
| `POST /api/v1/level1/tutorial/replay/{replay_id}/submit` | Submit the answer described by the current `answerFields`. |
| `POST /api/v1/level1/tutorial/replay/{replay_id}/advance` | Perform one authored transition to reveal candles, open a checkpoint, or finish a stage. |

Render `explanation`, `prompt`, `visibleCandles`, and feedback from the current replay response. Use `sessionId` for `replay_id`. Show only `allowedActions` and echo the latest `position` together with `checkpointId` from `promptId`. Add a new UUID for a new submission. An advance sends only `position` and `checkpointId`.

```json
{
  "position": "<position returned by replay>",
  "checkpointId": "<promptId returned by replay>",
  "idempotencyKey": "4870b86c-04d3-4e4e-80ad-bff922535985",
  "answer": {"<field name returned in answerFields>": "<learner value in that field's format>"}
}
```

Reload current state after a stale or ambiguous advance. The awaited evaluator and correction policies determine how a rejected checkpoint can proceed. The present backend persists one answer per checkpoint and offers no correction flow. See [Tutorial replay](TUTORIAL_REPLAY.md).

## Assessment and hints

Paths in this table are relative to `/api/v1/level1/assessment`.

| Method and suffix | Client behavior |
| --- | --- |
| `GET /entry` | Read eligibility, `contentInstalled`, active attempt and retry information. |
| `POST /attempts` | Start or resume. For a new retry, send the latest terminal `retryFromAttemptId` from entry. |
| `GET /attempts/current` or `GET /attempts/{attempt_id}` | Resume or refresh the learner's current question, visible candles, and allowed actions. |
| `POST /attempts/{attempt_id}/questions` | Submit one question with `position`, `questionId`, `idempotencyKey` and `answer`. |
| `POST /attempts/{attempt_id}/hint` | Send `position`, `questionId` and `idempotencyKey`. Read `activeHintText` and `hintsRemaining` from the response. |
| `POST /attempts/{attempt_id}/advance` | Echo `position` and `questionId` for a permitted transition. |
| `POST /attempts/{attempt_id}/evaluate` | Send the latest `position` once submission is complete. Retry this operation if evaluation or rewards are temporarily unavailable. |
| `GET /attempts/{attempt_id}/result` | Retrieve the finalized score and historical reward outcome. |

Echo the actual `position` and `questionId` from the response. A price answer, for example, is a JSON string:

```json
{
  "position": "<position returned by the assessment>",
  "questionId": "<active questionId>",
  "idempotencyKey": "88b34a3f-ca00-4bf7-a06b-041544ca2e33",
  "answer": "101.25"
}
```

For a new hint use a different UUID and omit `answer`. The same hint request and key can be retried without consuming another hint. There are three hints across an attempt and no score penalty. Use `answerFormat` and `answerOptions` to render inputs. Valid answer types include a decimal string, an integer quantity, a zone with `low` and `high` decimal strings, an authored categorical option, or an array of authored checklist options. Preserve authored instrument and currency precision. See [Assessment contracts and precision](ASSESSMENT.md).

## Results, Profile and Codex

On completed evaluation, fetch `GET /api/v1/level1/assessment/attempts/{attempt_id}/result`. Before finalization this can return 409. The final response includes the score, pass status, skill scores, optionally released question results, critical checks, rubric version, feedback, retry availability, and historical reward receipt.

Example fields from a finalized result:

```json
{
  "totalScore": "82.25",
  "maxScore": "100",
  "passed": true,
  "questionResults": null,
  "xpDelta": "17.25",
  "xpBalance": "82.25",
  "previousBestScore": "65",
  "bestScore": "82.25",
  "graduatedThisAttempt": true,
  "graduated": true,
  "codexUnlockedThisAttempt": true,
  "badgeUnlocked": true,
  "retryAvailable": true
}
```

- `GET /api/v1/profile` returns current balance, progression, best score, graduation and badge state, with the internal learner `id`. Render personal identity fields only when they are explicitly supported.
- `GET /api/v1/codex/market-foundations` returns lock state, unlock requirements, nullable `unlockedAt`, `summary` and `content`, plus `contentAvailable`. A learner can be unlocked while educational content is unavailable.
- Candle OHLCV, scores, XP and marks arrive as decimal strings. Keep exact values and use server booleans for passing and graduation. Counts and indexes are integers. Missing scores and optional fields such as `currentStage`, `questionId`, `activeHintText`, and `questionResults` can be `null`. Treat terminal attempt states explicitly. See [Profile and Codex API](PROFILE_CODEX_API.md).

## Errors and browser deployment

| HTTP status | Expected client response |
| --- | --- |
| 400 CORS preflight | Check the exact configured frontend origin, requested method, and request headers. A browser may report only a network error. |
| 401 / 403 | Refresh authentication or return to sign-in for 401. Show access denied for 403. |
| 404 | No owned resource or saved replay. Use the appropriate start or entry operation when applicable. |
| 409 | Reload state after a stale command or conflict. Results can be pending or permanently unavailable for an invalidated attempt. |
| 413 / 422 | Reduce request size or fix the input. Replay and assessment writes are limited to 8 KiB. |
| 429 | Respect `Retry-After` when present. |
| 503 | Show temporary unavailability. The API may lack approved content, an evaluator, or a ready dependency. |

For separate origins, the backend handles browser `OPTIONS` preflight for `GET` and `POST` and permits `Authorization` and `Content-Type`. Cross-origin cookies are disabled, so omit browser cookie credentials. A successful preflight does not authenticate an API call. See [FastAPI CORS](https://fastapi.tiangolo.com/tutorial/cors/).

For same-origin hosting, route `/api/v1/*` to FastAPI through the frontend's HTTPS ingress. Preserve the path, method, body, Authorization header, and API status codes. Keep the frontend's own pages and assets on their existing routes. Same-origin deployment still requires Supabase sign-in and a signed Bearer token. See [Security and deployment](SECURITY_DEPLOYMENT.md).
