# Level 1 assessment orchestration

## Analytics source and updates

The authoritative runtime package is `backend/app/domain/level1`, under the
existing backend's `app` package. Eight domain files and the reference fixture
match [Sakshi's feature branch at 6f25a75](https://github.com/anugrahyadav1594/QRA-insyte/tree/6f25a753af99896d04faaa6545d542afb3f93c33/apps/api/app/domain/level1).
Only `assessment.py` differs. It retains the original checklist function and
adds explicit version-two dispatch and distractor scoring. The other graders
and the default legacy evaluator behavior remain unchanged.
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
fields per question. Before creating any attempt or assignments, the adapter
checks the pinned version, timeframe, question types, IDs, marks, skill weights,
critical mappings, required parameters and units. It executes the real evaluator
with private, valid reference probes covering every question. This exercises
the upstream tolerance, zone IoU and anchor, risk, lot and checklist checks,
including checks that the old empty-answer preflight skipped. Reference probes
must earn correctness on the configured input grid. Market structure and setup
or breakout questions use the evaluator's authored categorical labels. The
backend checks their nonempty accepted choices against the public choices.
It does not recompute an author's labels from candles.

Invalid combinations are skipped before any attempt, case or progression write
commits. If no approved compatible combination remains, start returns HTTP 503.
Content review still owns grading semantics, public prompts, hints and reveal
boundaries.

### Checklist scoring and upstream handoff

Legacy pins retain evaluator version `level1-analytics-6f25a75` and their original
rubric. New assignments with distractors require
`level1-analytics-6f25a75-checklist-v2` and a new reviewed rubric identifier
ending in `-checklist-v2`. The pinned versions select the grading behavior even
after the installed manifest changes. Existing completed results are immutable.

Version two keeps `checklist_items` as the positive mark per required option.
Add `checklist_distractors`, an object mapping every other public option to
its positive decimal penalty or `null` for the default. Use `{}` if there are
no distractors. The default penalty per distractor is the question's maximum
marks divided by the number of required correct options.

Awarded marks are the sum of authored weights for **unique** correct selections
minus the penalties for unique distractors, bounded to the range from zero to
the question maximum. Every required option and exactly zero distractors are
required for `EXACT_MATCH` and full marks. A zero result after deductions is
`OUTSIDE_TOLERANCE`; a positive nonexact result is `WITHIN_TOLERANCE`.
The evaluator counts duplicates once, treats empty selections as
`INSUFFICIENT_DATA`, and returns `INVALID_INPUT` for unknown or malformed
option IDs. The HTTP API rejects duplicate or unknown options before saving.
If an authored deduction is smaller than Decimal can represent at the result's
scale, a nonexact result is capped at the next representable value below full
marks.

For a five-mark checklist with weights 2, 1 and 2, selecting all required
options plus a distractor previously earned 5 and `EXACT_MATCH`. Under version
two, an explicit penalty of 1.25 yields 3.75 and `WITHIN_TOLERANCE`. A default
penalty yields approximately 3.333333333333333333333333333. A deduction larger
than the earned marks yields zero.

**For Sakshi's upstream review.** Port the opt-in checklist scorer and dispatcher
from `backend/app/domain/level1/assessment.py` with
`backend/tests/analytics/test_checklist_v2.py`. The reference fixture and every
non-checklist calculation stay unchanged. Review the default penalty, explicit
penalties, reason codes and both version identifiers with Sakshi and the content
owner before release.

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
A score such as `79.999999` stays below 80.

### Numerical input policy

Pin relevant units in the scenario version's private
`grading_config.assessment_precision`. An example for a USD instrument uses
`{"tick_size":"0.05","currency":"USD","currency_decimals":2,"risk_per_unit_increment":"0.005"}`.
Required settings have no defaults. Missing or inconsistent units are content
errors. Currency scale is explicit, including for INR and USD, whose ordinary
scale is two. Different instruments and currencies may configure different
increments. The effective grading `minimum_tick` for price levels must match
the configured tick.

| Input | Rule | Examples |
| --- | --- | --- |
| Entry, stop, target and zone prices | Positive exact multiples of the instrument's tick. Zone bounds must increase | With tick `0.05`, `201.5500` is valid and `201.52` is rejected |
| Account equity and risk budget | Positive exact multiples of the currency minor unit | At scale 2, `1000.0100` is valid and `1000.001` is rejected. The latter is valid at scale 3 |
| Risk percentage | Greater than 0 and at most 100, with up to four effective decimal places in percent units. Convert exactly to a fraction | `0.1234` percent becomes `0.001234`; `0.12345` percent is rejected |
| Risk per unit and authored nonzero costs | Exact multiples of the configured risk-per-unit increment. Authored costs may also be zero | With increment `0.005`, `5.0050` is valid and `5.0005` is rejected |
| Position quantity | Nonnegative integer multiple of the configured lot size, up to 10¹⁸ | For lot 25, `100`, `"100.000"` and zero are valid; `99` and `"100.1"` are rejected |

Current analytics accepts learner answers for prices, zones, risk budget, risk
per unit, quantity and the authored categorical/checklist questions. Account
equity and risk percentage are presently authored risk inputs. The evaluator
has no standalone learner question type for them. Authored risk inputs may
supply `permitted_risk_percent` or upstream's `permitted_risk_fraction`, with
equivalent precision, but may supply only one. The adapter converts the percent
representation exactly before invoking upstream.

Learner numeric strings use plain base-10 form with at most 30 digits on either
side of the decimal point. Exponents, NaN, Infinity, malformed numbers, JSON
floats and booleans are rejected. Grid checks use exact integer ratios rather
than rounding. Significant off-grid digits are rejected and harmless trailing
zeros are accepted within the length limits. Accepted answers retain their
submitted values in PostgreSQL JSONB and reach the evaluator unchanged. The
learner grid does not constrain the evaluator's Decimal context, authored ATR
and tolerance calculations, partial marks or final scores.

### Reward storage and display

Migration `0006` makes best scores, XP ledger amounts and balances exact
PostgreSQL `NUMERIC` values without a fixed scale. The existing exact assessment
score remains the source of pass, graduation and XP calculations. Progression
score and XP fields serialize as decimal strings. Frontend display rounding must
never determine graduation eligibility. See [REWARDS.md](REWARDS.md).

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

`0005` adds an `invalidated` terminal attempt status, timestamp and fixed
`invalid_assessment_content` reason. The original content reference is the existing
immutable blueprint/digest and pinned case scenario UUIDs. The active-attempt
unique index excludes terminal rows. Database guards freeze invalidated
attempts and prohibit new XP or Codex records that reference them. The locked
reward handoff only accepts evaluated attempts.

All writes take the user/Level 1 progress lock. Start checks all six stages and
persists all three assignments before returning a question. Each committed
answer is immutable through the API. Advance either reveals the authored
prefix, opens the next question or case, or marks the collection submitted.
Every mutation is tied to the saved position. Exact retries of answer or hint
commands return the current saved snapshot without consuming another action.
Conflicting key reuse and stale positions are rejected.

Attempt states are `created → in_progress → submitted → evaluated → completed`.
The evaluation route commits grading first and then runs the reward finalizer
in a separate transaction. That second transaction writes the ledger, best score,
progression, any Codex unlock, and an immutable historical receipt before marking
the attempt completed. If it fails, the attempt stays evaluated and blocks new
attempts. Retry the same route with the original or current position to finish
the saved evaluation. The response reports completion or a pending reward state.
It does not release the detailed grade or reward receipt. A genuine retry after
completion requires the latest terminal attempt ID and starts all three cases
from the beginning. Graduation remains permanent.

For an already submitted attempt, an infrastructure failure, unexpected
exception or invalid evaluator response returns HTTP 503. The submitted state
and answers stay retryable. A confirmed deterministic grading configuration error
instead transitions the attempt to `invalidated` and returns HTTP 200 with the
terminal state, audited reason and timestamp. Evaluation retries with the same
submitted position return that state without changing the audit record. There
is no public invalidation command. Only the actual owner-scoped evaluation of a
complete submission can trigger the backend transition.

The same database transaction preserves the submitted rows and pins, releases
the active-attempt restriction, and returns non-graduated learners to
`assessment_available`. Graduated users keep their state and previous rewards.
The entry response exposes the latest terminal attempt as `retryFromAttemptId`.
Pass that ID to start a fresh assessment when approved content is available.
The original attempt keeps its identity, submitted answers and content versions.
There is no automatic replacement of its content, cancellation, regrade or
award. The technical lead should approve this recovery procedure, retry rules
and support handling before rollout. An already-invalidated attempt stays
invalidated even if corrected content is published later.
Existing saved inputs are not retroactively rewritten or validated against the
new learner grid. New numeric submissions on older pinned content still require
the relevant immutable precision metadata; missing metadata needs support.

## Protected API

These routes are under `/api/v1/level1/assessment` and require a Supabase Bearer
token from the existing authentication flow.

| Method and path | Operation |
| --- | --- |
| `GET /entry` | Progression, active/last completed IDs, latest terminal retry ID and whether content is installed |
| `POST /attempts` | Start or resume. A retry supplies `retryFromAttemptId` |
| `GET /attempts/current` | Retrieve the active owned attempt |
| `GET /attempts/{id}` | Retrieve a specific owned attempt |
| `POST /attempts/{id}/questions` | Commit `answer` with `position`, `questionId` and UUID `idempotencyKey` |
| `POST /attempts/{id}/hint` | Request an authored hint with `position`, `questionId` and UUID `idempotencyKey` |
| `POST /attempts/{id}/advance` | Perform one authored action using `position` and `questionId` |
| `POST /attempts/{id}/evaluate` | Grade the submitted collection and finalize its rewards, or retry finalization |
| `GET /attempts/{id}/result` | Read the owner's finalized grade and historical reward outcome |

The question endpoint supersedes the provisional case-batch submit path.
`caseIndex` is zero-based; the database case order is one-based. OHLCV follows
the existing backend decimal string schema. Price or risk answers use decimal
strings, size uses a nonnegative integer or an integer-valued decimal string, zone answers use
low/high decimal strings, and categorical or checklist answers reference the
active authored options. Only allowlisted candles within the saved boundary are
returned. The API exposes no marks, correctness, answer keys, grading inputs or
future outcomes. Hints are available only for the active unanswered question,
once per question and at most three across the assessment. They do not affect
grading. Later responses do not return earlier questions' hints.

HTTP 401 means authentication is required, 404 means the owned attempt was not
found, 409 means locked or conflicting state or invalid pinned content, 422
means invalid input, and 503 means content or evaluation is unavailable. The common bounded request wrapper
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
and historical scenarios. Production release also needs approved migrations.
The protected final result requires a completed attempt with an evaluator result
and reward receipt. Question-level details require approval for the pinned
blueprint and question IDs. See [PROFILE_CODEX_API.md](PROFILE_CODEX_API.md).
