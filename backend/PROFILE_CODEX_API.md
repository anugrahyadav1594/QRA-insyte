# Profile, Codex and assessment result API

All routes use an existing Supabase Bearer access token. The authenticated
internal user ID scopes every query. Requests have no body and accept no
identity override. Successful responses include `Cache-Control: no-store`.
Authentication may provision an internal profile through the existing auth
dependency. The view handlers never create progression, finalize rewards, or
award XP, a badge, or an unlock.

| Method and path | Response |
| --- | --- |
| `GET /api/v1/profile` | Current learner progression, score, XP balance and badge entitlement |
| `GET /api/v1/codex/market-foundations` | Market Foundations unlock, timestamp, requirements and any released content |
| `GET /api/v1/level1/assessment/attempts/{attempt_id}/result` | Immutable grade and reward snapshot for a finalized, owned attempt |

## Profile

The internal UUID is the only approved public identity value at present. The
backend has no approved name, email, or photo fields. A learner without
progress receives a default view without creating a progression row.
Progression and the sum of the XP ledger are read from one database snapshot.
Market Initiate is derived from permanent graduation.

A new learner:

```json
{
  "id": "00000000-0000-0000-0000-000000000001",
  "xpBalance": "0",
  "state": "not_started",
  "completedStages": [],
  "completedStagesCount": 0,
  "totalStages": 6,
  "tutorialCompleted": false,
  "bestAssessmentScore": null,
  "graduated": false,
  "badgeUnlocked": false,
  "badgeName": "Market Initiate"
}
```

A learner after a first finalized attempt scoring 90 with a failed critical check:

```json
{
  "id": "00000000-0000-0000-0000-000000000001",
  "xpBalance": "90",
  "state": "assessment_available",
  "completedStages": [1, 2, 3, 4, 5, 6],
  "completedStagesCount": 6,
  "totalStages": 6,
  "tutorialCompleted": true,
  "bestAssessmentScore": "90",
  "graduated": false,
  "badgeUnlocked": false,
  "badgeName": "Market Initiate"
}
```

After the same learner graduates with a score of 80 and all critical checks
correct, their best and balance stay at 90:

```json
{
  "id": "00000000-0000-0000-0000-000000000001",
  "xpBalance": "90",
  "state": "graduated",
  "completedStages": [1, 2, 3, 4, 5, 6],
  "completedStagesCount": 6,
  "totalStages": 6,
  "tutorialCompleted": true,
  "bestAssessmentScore": "90",
  "graduated": true,
  "badgeUnlocked": true,
  "badgeName": "Market Initiate"
}
```

## Market Foundations Codex

Graduation requires an exact score of at least 80 out of 100 and all three
critical checks. The response requires both graduation and a persisted Codex
unlock before returning the timestamp or any content. A legacy graduate who
lacks an unlock keeps the badge and has a locked Codex until support resolves
the missing authoritative record. Later failed assessments leave permanent
unlock and badge records intact.

An unlocked entry without approved educational content:

```json
{
  "id": "market-foundations",
  "title": "Market Foundations",
  "unlocked": true,
  "unlockedAt": "2026-12-13T10:00:00Z",
  "badgeUnlocked": true,
  "badgeName": "Market Initiate",
  "unlockRequirements": {
    "minimumScore": "80",
    "maximumScore": "100",
    "requiredCriticalChecks": ["risk_budget_correct", "risk_per_unit_correct", "max_position_size_correct"]
  },
  "contentAvailable": false,
  "summary": null,
  "content": null
}
```

A locked response has `unlocked=false`, `unlockedAt=null`, and no content.
Trusted deployment code can pass editorially approved plain-text Codex content
in `create_app(learner_publication=...)`. The default installs no content.
Clients must render the supplied content as text. The API does not expose
content availability or prose while the entry is locked.

## Final assessment result

The attempt must be owned and completed, with both an immutable evaluator
result and an immutable reward receipt. A missing or foreign attempt returns
HTTP 404. Incomplete, submitted, evaluated with rewards pending, invalidated,
or legacy completed attempts missing a receipt return HTTP 409 with
`{"detail":"Final assessment result is unavailable"}`.
Storage or malformed persisted data returns a safe HTTP 503. All endpoints
require authentication and return HTTP 401 for a missing or invalid token.

The result exposes the stored total, pass flag, fixed rubric skill breakdown,
public skill feedback, three independent critical checks and rubric version.
XP, best score, graduation, Codex, badge and completion fields are historical
values at this attempt's finalization. These values do not change when the
learner finishes another assessment. Use Profile for current balances and
entitlements. `retryAvailable` indicates the Level 1 unlimited-retry policy for
a completed attempt. Fetch assessment entry for the active attempt, current
eligibility and the latest terminal ID to use when starting the next attempt.

Question results default to `null`. Trusted startup code can install a
`QuestionResultRelease` with the exact pinned blueprint digest and the approved
question IDs. Only those rows can return a question ID, skill, marks,
correctness and reason code. Keep release configuration consistent across
workers. Request parameters cannot grant approval. The views omit answer keys,
submitted answers, grading configurations, evaluator internals, future
candles, scenario records and raw reward receipts.

Example of a finalized score of 90 with a failed position-size check:

```json
{
  "attemptId": "00000000-0000-0000-0000-000000000002",
  "totalScore": "90",
  "maxScore": "100",
  "passed": false,
  "skillBreakdown": [
    {"skill": "market_structure", "marks": "20", "maxMarks": "20"},
    {"skill": "price_zone_placement", "marks": "15", "maxMarks": "15"},
    {"skill": "setup_classification", "marks": "20", "maxMarks": "20"},
    {"skill": "invalidation_stop_logic", "marks": "20", "maxMarks": "20"},
    {"skill": "position_sizing_risk", "marks": "10", "maxMarks": "20"},
    {"skill": "decision_rationale", "marks": "5", "maxMarks": "5"}
  ],
  "questionResults": null,
  "criticalChecks": [
    {"id": "risk_budget_correct", "label": "Risk budget", "passed": true, "explanation": null},
    {"id": "risk_per_unit_correct", "label": "Risk per unit", "passed": true, "explanation": null},
    {"id": "max_position_size_correct", "label": "Maximum position size", "passed": false, "explanation": null}
  ],
  "feedback": [
    "market_structure: strong execution (20/20).",
    "price_zone_placement: strong execution (15/15).",
    "setup_classification: strong execution (20/20).",
    "invalidation_stop_logic: strong execution (20/20).",
    "position_sizing_risk: needs review (10/20); revisit authored criteria.",
    "decision_rationale: strong execution (5/5)."
  ],
  "rubricVersion": "illustrative-approved-rubric",
  "xpDelta": "90",
  "xpBalance": "90",
  "previousBestScore": "0",
  "bestScore": "90",
  "graduatedThisAttempt": false,
  "graduated": false,
  "codexUnlockedThisAttempt": false,
  "codexUnlocked": false,
  "badgeUnlockedThisAttempt": false,
  "badgeUnlocked": false,
  "badgeName": "Market Initiate",
  "completedAt": "2026-12-13T10:00:00Z",
  "retryAvailable": true
}
```

## Decimal formatting and frontend handoff

The three views serialize scores, marks, thresholds and XP as plain decimal
strings. A missing best score is JSON `null`. Counts remain integers. Keep the
strings for exact presentation or decimal-aware formatting. Use the server's
`passed` and `graduated` fields for decisions. If ordinary rounding would make
`"79.999999"` look like 80, show more digits or display the exact score beside
the authoritative fail status.

Shikhar's HTTP adapter already has the Profile and Codex paths. The provisional
Profile contract requires `name`, `email`, and `photoUrl` that have not been
approved. The UI should use the returned `id` and render identity fields only
if explicitly supported later. Update numeric XP/score/marks fields to decimal
strings, and add the Profile progression and Codex requirement/content fields.
Handle locked and unlocked-without-content states independently.

The provisional case submission union should not be used to fetch final
results. Add a dedicated GET result operation after evaluation completes.
The backend keeps the existing camelCase result conventions such as
`totalScore`, `xpDelta`, `skillBreakdown`, `criticalChecks` and `feedback`.
Add explicit handling of HTTP 409 while a result is unavailable,
`questionResults=null`, and the historical receipt fields. Add Supabase Bearer
headers to the adapter before connecting it. Refresh generated OpenAPI types
only in the later frontend integration task.

## Independent verification

Run against a configured backend in an isolated PostgreSQL schema:

```powershell
$env:INSYTE_RUN_DB_TESTS = '1'
.\.venv\Scripts\python.exe -m pytest -q tests/test_learner_views.py
```

The tests use synthetic fixtures and clean up their schemas. In Swagger
(`/docs`), authorize with a Supabase access token and use these GET routes.
For independent HTTP calls, set an ephemeral token in your shell and use
`Invoke-RestMethod "http://127.0.0.1:8000/api/v1/profile" -Headers @{ Authorization = "Bearer $env:INSYTE_ACCESS_TOKEN" }`.
Substitute the Codex or finalized result path for the other calls. Do not save
or print the token. Full live testing requires an approved `0006` database,
approved historical and instructional content, tutorial evaluator integration
and the outstanding rollout reviews.
