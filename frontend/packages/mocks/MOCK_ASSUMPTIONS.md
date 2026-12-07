# PROVISIONAL Mock Assumptions

These endpoints and payload shapes are **PROVISIONAL** until Shubham's FastAPI OpenAPI spec is available at `OPENAPI_SPEC_PATH`.
No answer keys, grading logic, or future candles are included in `packages/mocks`.

## Assumed Endpoints
- `GET /api/v1/level1/progression` → `ProgressionSnapshot`
- `GET /api/v1/level1/tutorial` → `TutorialStageState`
- `GET /api/v1/level1/assessment/entry` → `ProgressionSnapshot`
- `POST /api/v1/level1/assessment/attempts` → `AssessmentCaseState`
- `POST /api/v1/level1/assessment/attempts/{attemptId}/hint` → `AssessmentCaseState`
- `POST /api/v1/level1/assessment/attempts/{attemptId}/cases/{caseIndex}` → `AssessmentCaseState | AssessmentResult`
- `GET /api/v1/profile` → `ProfileData`
- `GET /api/v1/codex/market-foundations` → `CodexEntry`

## Assumed Fields (Open Questions Kept Open)
- **Open Question #1 (Gate State):** `ProgressionSnapshot.assessmentEligible: boolean` is assumed as the single backend-provided boolean gating Assessment entry, alongside `ProgressionSnapshot.state: string`.
- **Open Question #7 (Auth):** Assumes session/identity is handled via cookies or proxy headers outside the JSON body; no login payload is assumed.
- **Open Question #8 (Idempotency):** Assumes client-generated idempotency keys are not yet required on `POST` calls in the provisional mock.
- **Open Question #9 (Error Shapes):** Assumes HTTP status codes `400/422` (validation), `401/403` (unauthorized), `429` (rate limit), `5xx` (server).
- **Open Question #11 (Copy):** Uses `[PLACEHOLDER-COPY: ...]` for feedback/hints and neutral labels for `"Market Foundations"` and `"Market Initiate"`.
