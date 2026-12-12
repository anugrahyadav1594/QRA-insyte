# Level 1 assessment orchestration

## Analytics source and updates

The authoritative runtime package is `backend/app/domain/level1`, under the
existing backend's `app` package. Its nine files and the reference fixture are
byte-identical to [Sakshi's feature branch at 6f25a75](https://github.com/anugrahyadav1594/QRA-insyte/tree/6f25a753af99896d04faaa6545d542afb3f93c33/apps/api/app/domain/level1).
The evaluator and fixture originated in upstream commit `9a1e1b6`. Original
commits remain on that branch. The tests in `backend/tests/analytics` use the
copied fixture. Only the fixture path and the app-specific health smoke test
were adapted. The runtime uses our existing FastAPI app and dependencies.

For future updates, review the upstream commit, refresh only the domain package
and its tests and fixtures, and run both suites. Coordinate grading changes with
the evaluator owner. Version the compatibility contract and retain a compatible
evaluator for existing pinned attempts before enabling a new evaluator version.

## Approved content and evaluation

Trusted startup code can pass `AssessmentContent` to `create_app`. The default
app has no installed assessment content. The manifest lists three ordered case
slots with one or more approved variants. Each variant binds a scenario identity
and immutable published version to ordered questions, public prompts and answer
formats, exact marks, skill and critical mappings, optional authored hints,
initial candle visibility and optional post-answer reveals. Question IDs must
be unique across a selected blueprint. Case selection considers only approved
assessment versions and prefers three distinct identities outside the previous
attempt. Reuse requires an explicit authored reason and is recorded per case.

The manifest pins the rubric and evaluator compatibility versions. The catalog
version's private `grading_config.assessment_case` holds Sakshi's case input.
When present, `answer_key.assessment_questions` can add nonoverlapping private
fields per question. The adapter verifies that the authored and grading inputs
agree and performs an empty-answer preflight before creating an attempt. Content
review still needs to validate the actual configurations, public prompts, hint
prose and reveal boundaries against approved data.

The total is 100 marks: market structure 20, price-zone placement 15, setup
classification or insufficient evidence 20, invalidation and stop logic 20,
position sizing and risk 20, and decision rationale 5. The selected questions
must add up to these weights. Each case's approved configuration determines
its allocation. The reference fixture's question count and case split are
test data only.

After all required answers are submitted, the adapter invokes upstream
`evaluate_assessment(blueprint=..., submissions=..., rubric_version=...)` with
answers keyed by question ID. It verifies the result covers every question
once, marks are in bounds, skill and total scores reconcile, the rubric matches
and critical flags match the mapped outcomes. It saves the complete result and
per-question evaluations in the same transaction. The score uses upstream
Decimal arithmetic, exact PostgreSQL `NUMERIC`, and decimal strings in JSON.
Pass compares the exact score to 80 and requires all three critical flags.
Future two-place best score and XP writes still need an agreed precision policy.

## Database and state

`0004` adds an immutable pinned blueprint and digest, attempt-level result and
hint receipts, case question/reveal cursors, and question IDs on submissions.
Question uniqueness is scoped to the assigned case. The existing owner and case
foreign keys still apply. A partial unique index covers active attempts with a
pinned blueprint. Legacy case-level rows retain their original one-case
uniqueness and cannot resume through the new flow. Tutorial submission behavior
is unchanged. Tutorial-only publication can omit assessment grading objects.
Assessment case assignments for new attempts require explicit assessment
approval in addition to the existing immutable scenario protection.

All writes take the user/Level 1 progress lock. Start checks all six stages and
persists all three assignments before returning a question. Each committed
answer is immutable through the API. Advance either reveals the authored
prefix, opens the next question or case, or marks the collection submitted.
Every mutation is tied to the saved position. Exact retries of answer or hint
commands return the current saved snapshot without consuming another action.
Conflicting key reuse and stale positions are rejected.

Attempt states are `created → in_progress → submitted → evaluated → completed`.
An evaluated attempt stays pending and blocks retries. The internal
`AssessmentService.for_reward_finalization` interface returns the locked attempt,
progress and validated result for a future reward transaction. It does not mark
completion or release results. A genuine retry after completion requires the
last completed attempt ID and starts all three cases from the beginning.
Graduation remains intact for previously graduated users.

## Protected API

These routes are under `/api/v1/level1/assessment` and require a Supabase Bearer
token from the existing authentication flow.

| Method and path | Operation |
| --- | --- |
| `GET /entry` | Progression, active/last completed IDs and whether content is installed |
| `POST /attempts` | Start or resume. A retry supplies `retryFromAttemptId` |
| `GET /attempts/current` | Retrieve the active owned attempt |
| `GET /attempts/{id}` | Retrieve a specific owned attempt |
| `POST /attempts/{id}/questions` | Commit `answer` with `position`, `questionId` and UUID `idempotencyKey` |
| `POST /attempts/{id}/hint` | Request an authored hint with `position`, `questionId` and UUID `idempotencyKey` |
| `POST /attempts/{id}/advance` | Perform one authored action using `position` and `questionId` |
| `POST /attempts/{id}/evaluate` | Grade the complete collection using its `position` |

The question endpoint supersedes the provisional case-batch submit path.
`caseIndex` is zero-based; the database case order is one-based. OHLCV follows
the existing backend decimal string schema. Price or risk answers use decimal
strings, size uses a nonnegative integer or integer string, zone answers use
low/high decimal strings, and categorical or checklist answers reference the
active authored options. Only allowlisted candles within the saved boundary are
returned. The API exposes no marks, correctness, answer keys, grading inputs or
future outcomes. Hints are available only for the active unanswered question,
once per question and at most three across the assessment. They do not affect
grading. Later responses do not return earlier questions' hints.

HTTP 401 means authentication is required, 404 means the owned attempt was not
found, 409 means locked or conflicting state, 422 means invalid input, and 503
means content or evaluation is unavailable. The common bounded request wrapper
limits write bodies to 8 KiB with a process-local limit of 60 authenticated
assessment writes per user per ten seconds per worker. Production deployments
still need their normal edge and connection limits.

## Independent verification

From a configured `backend` checkout:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/analytics
$env:INSYTE_RUN_DB_TESTS = '1'
.\.venv\Scripts\python.exe -m pytest -q
```

The full suite creates and removes isolated PostgreSQL schemas. The assessment
flow exercises the actual evaluator with the upstream reference inputs and uses
separate synthetic scenario rows. No synthetic data is installed in development.
Swagger can verify route availability, auth, the eligibility gate and the
content-unavailable response. An end-to-end live attempt needs approved content
and historical scenarios. Release of learner scores and any XP, graduation,
Profile or Codex updates requires the future reward and result-release workflow.
