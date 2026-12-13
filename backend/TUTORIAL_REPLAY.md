# Level 1 tutorial replay

Level 1 is one continuous replay across the six existing progression stages. The
approximately 24-minute duration is an estimate. There is no session timeout.
The default app has no installed course or evaluator. The infrastructure is
testable independently with synthetic fixtures in isolated PostgreSQL schemas.

## Content and storage

Approved content is installed on the backend by passing a `TutorialLibrary` to
`create_app`. A `TutorialContent` manifest defines six ordered stages. Each stage
has an approved published scenario version UUID, an instructor explanation, an
initial inclusive reveal index, and ordered checkpoints. A checkpoint defines:

- A unique identifier and the public prompt for that checkpoint.
- Named answer fields, using text, number, boolean, or a choice from authored options.
- A completion condition. `acknowledge` requires an explicit advance and has no
  answer. `correct` requires a correct and completion-eligible evaluation.
  `eligible` explicitly delegates correctness policy to the approved evaluator
  and requires its completion eligibility flag.
- An optional authored inclusive reveal target. The active checkpoint must
  satisfy its completion condition before an advance reveals more candles.

All checkpoints must be processed in order. Manifest validation rejects repeated
checkpoint IDs, non-increasing reveal targets, and attempts to hide candles
already revealed in an earlier stage using the same scenario version. Content
review must also account for overlapping market windows across different
scenario versions and ensure that public prose and feedback do not disclose
answers or future outcomes. The catalog must approve every scenario for tutorial use.

The frozen manifest has a SHA-256 content version, including checkpoint rules and
scenario bindings. `replay_sessions.content_version` pins that digest.
`replay_sessions.scenario_version_id` tracks the pinned version for the active
stage and changes only on a verified transition to the next authored stage.
Publishing a more recent scenario or deploying a new current manifest does not
alter an existing session's bindings. Deploy the original manifest in the library's
`archived` tuple on every worker that serves those sessions. Missing pinned content
fails closed with HTTP 503. The hash namespace and serialization format must
remain stable for retained manifests. A production content release process must
retain the manifests and install compatible evaluators for in-flight sessions.

Existing storage suffices. Replay state stores the stage, checkpoint ordinal,
reveal index and status. The submission's session, stage and ordinal identify
its immutable content through the pinned manifest. All replay writers take the
existing user/Level 1 progression row lock before reading or writing replay state.
This serializes concurrent starts, submissions and advances on PostgreSQL. There
is no new partial unique index on active replays. Direct database writers must
use the same lock protocol. Conflicting legacy active rows fail with HTTP 409;
unrecognized legacy content fails closed. There is no schema migration.

## Protected API

Authorize in Swagger with a Supabase access token. The routes below share
the `/api/v1/level1/tutorial` prefix.

| Method and suffix | Behavior |
| --- | --- |
| `POST /start` | Existing progression-only start or resume, with its original response |
| `POST /replay/start` | Start approved replay or resume the existing replay. Accepts `{}` or no body |
| `GET` (no suffix) | Read the active replay or the most recent completed replay |
| `POST /replay/{replay_id}/submit` | Submit the active checkpoint answer |
| `POST /replay/{replay_id}/advance` | Reveal the authored window, open the next checkpoint, or finish the stage |

The response includes the session, stage, checkpoint, allowed actions, visible
candles, current public prompt and explanation, public feedback and progression.
It follows the frontend retrieval path and its stage, checkpoint, prompt,
submission and feedback field names. `completed` means the continuous replay is
finished. Candle OHLCV uses the catalog's exact decimal strings. The current
frontend mock expects numeric OHLC and a separate index, so future integration
must adapt the candle shape. The frontend is independent of this API today.

POST actions echo the latest `position` and `checkpointId`. The position identifies
the saved cursor and submission state. It is a concurrency precondition, not an
authorization secret. Submit also takes a UUID `idempotencyKey` and an `answer`
object with exactly the named fields. The client cannot send a scenario, reveal
index, evaluation result or completion flag. A stale position is rejected with
HTTP 409. Fetch current state after a conflict or ambiguous advance response.

The server checks ownership before inspecting submissions or content. An exact
retry of a successful submission returns the current replay snapshot, which may
have advanced since the original response. It does not run the evaluator again.
Reusing the same key with a different request returns HTTP 409. The database
currently allows one submission per session, stage and checkpoint. An incorrect
or ineligible evaluation is persisted and blocks progression. This design has no
correction policy. If corrections are approved, replace the checkpoint uniqueness
constraint with a partial unique constraint for accepted completions and keep
prior attempts under separate idempotency keys. Agree on the acceptance marker
and attempt policy before changing storage.

## Evaluation, reveals and stage transitions

An injected `CheckpointEvaluator` receives the pinned stage and checkpoint,
answer, only the pre-action visible candle context, and private approved scenario
configuration. `Evaluation` carries correctness, completion eligibility, optional
approved public feedback, and private validation codes. The engine persists the
answer and structured result and exposes only designated public feedback. The
evaluator must be deterministic, bounded, and free of external side effects. If
missing, failing or returning an invalid result, the service returns HTTP 503
without saving a submission. The default app does not provide a substitute.

### What needs to be supplied for a live tutorial

- **Content team:** Supply a server-side six-stage `TutorialContent` manifest. Each stage needs approved instructor copy, a pinned published scenario version approved for tutorial use, an initial zero-based reveal boundary, and ordered checkpoints with unique IDs. For each checkpoint, provide the public prompt, typed named answer fields and explicit choices where applicable, the completion mode, and any authored reveal boundary. Use `acknowledge` only for checkpoints without answers. Preserve earlier manifests in `TutorialLibrary.archived` while learners have sessions pinned to them.
- **Sakshi and the content team:** Agree on a private per-checkpoint answer-key and grading-configuration contract, expected answers, and the rules for correctness, eligibility, and public feedback. The existing `CheckpointEvaluator.evaluate(context, answer)` interface receives the pinned checkpoint, stage, content revision, scenario revision, instrument, timeframe, approved server-only configuration and only the candles visible before the action. Supply a deterministic implementation returning `Evaluation` with `correct` and `can_complete`, plus optional approved `feedback_code` and `public_feedback`, and private `validation_codes`. A `correct` checkpoint requires both booleans to be true. An `eligible` checkpoint requires `can_complete`. The assessment evaluator has a separate contract.
- **Backend deployment:** Supply that evaluator and the current and archived manifests to `create_app(checkpoint_evaluator=..., tutorial_library=...)` in the trusted deployment composition. The standalone default factory has neither approved content nor an evaluator. Agree on how incorrect answers can be retried before rollout. The existing storage holds one evaluated submission per checkpoint.

An advance performs one transition. It reveals the authored prefix if a reveal
is due; otherwise it opens the next checkpoint or completes the stage. Once a
stage is verified, the same database transaction calls
`ProgressionService.complete_verified_stage` and updates the replay cursor.
Completing stage six marks the replay complete and unlocks the assessment through
the existing progression engine. Rollback restores both replay and progression.

Candle visibility comes from the persisted index and the pinned published version.
Index `-1` exposes no candles. Responses and evaluator context use the six-field
allowlist, and do not serialize scenario records, unrevealed candles, answer keys
or grading configuration. Route errors omit submitted values and provider details.

## Limits and verification

Malformed or invalid requests receive HTTP 422, oversized request bodies receive
HTTP 413, and missing authentication receives HTTP 401. A foreign or missing replay
returns HTTP 404. Valid conflicting requests receive HTTP 409. Approved content,
evaluation or storage outages return HTTP 503. Mutating requests are capped at
30 per user per 10 seconds per worker and may return HTTP 429. Bodies are limited
to 8 KiB, answers to 12 scalar fields, text answers to 512 characters and numbers
to finite values within ±10¹⁸. The process-local limit resets after restart and is
not shared across workers. Public-edge rate and connection limits are required
for deployment-level abuse protection, including unauthenticated and read traffic.

Run from `backend` to verify without importing development data:

```powershell
$env:INSYTE_RUN_DB_TESTS = '1'
.\.venv\Scripts\python.exe -m pytest -q tests/test_replay.py
```

The tests run the protected HTTP routes with a test evaluator and isolated
PostgreSQL schemas. The default server can be checked through Swagger for
authentication, the existing progression-only start, and the content-unavailable
response from replay start for an authorized account without an existing replay.
Full live tutorial testing awaits approved historical data, instructional content,
checkpoint rules and the real evaluator.
