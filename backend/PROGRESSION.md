# Level 1 progression

The progression service manages one continuous six-stage tutorial in the existing
private insyte.level_progress table. The 24-minute estimate has no timer or forced
expiration. This feature requires no migration.

## Protected endpoints

| Method and path | Behavior |
| --- | --- |
| GET /api/v1/level1/progression | Initialize missing progress and return the authenticated user's snapshot. |
| POST /api/v1/level1/tutorial/start | Start or resume saved progress. Accepts an empty object or no body. |

The snapshot preserves the frontend contract's state, assessmentEligible,
currentStage, completedStagesCount, totalStages, xpBalance, bestScore and graduated
fields. It adds levelId, six stage summaries, completedStages, tutorialCompleted,
assessmentLockReason, learningObjective and estimatedDurationMinutes.

New progress has state not_started, stage 1 ready, no completed stages, bestScore
null, assessment locked and graduation false. xpBalance is a read-only sum of
existing XP ledger awards, or zero for an empty ledger. No XP is awarded here.
Stage summaries include number, title, objective and locked/current/completed
status. After all six stages, currentStage is null.

POST bodies containing client-supplied identity or progression fields return 422.
Query parameters never set identity or progression values. The authenticated
internal UUID supplies the ownership scope. The API exposes no candles, scenario
answers, grading content or identity metadata.

## Tutorial sequence

1. Understand a Candle.
2. Read Market Structure.
3. Find Important Price Levels.
4. Understand Breakouts.
5. Plan Risk Before a Trade.
6. First Market Challenge.

Definitions and objectives live in app/services/progression.py. They summarize
the requested learning objectives; actual content and replay remain future work.

## Transactions and trusted completion

Routes open a transaction with the existing request session and commit before
returning. The service locks progress with SELECT FOR UPDATE. Missing rows use
ON CONFLICT DO NOTHING against the existing unique user/level constraint,
followed by a locked read. Refreshed ORM reads prevent stale session state from
overwriting concurrent updates.

Services flush without committing. A future trusted tutorial engine calls
complete_verified_stage(stage_number) only after verifying required checkpoints.
That engine must share this session and transaction with checkpoint persistence.
This internal Python interface has no public HTTP route or client proof flag.

Completion requires a started tutorial and the next sequential stage. Invalid
or skipped stages raise ProgressionConflict. Already-completed stages are
idempotent no-ops, including concurrent duplicates. Stage six records completion
and advances through tutorial_completed to assessment_available within one
transaction. External readers see the committed assessment_available snapshot.

Conflicts return 409. Database errors roll back and return generic 503 responses.
Existing database constraints continue protecting achievements from regression.

## State transition rules

| Current state | Allowed next distinct state |
| --- | --- |
| not_started | tutorial_in_progress |
| tutorial_in_progress | tutorial_completed |
| tutorial_completed | assessment_available |
| assessment_available | assessment_in_progress |
| assessment_in_progress | assessment_available after failure, or graduated after trusted graduation |
| graduated | None. Graduation stays permanent. |

Same-state operations are allowed for idempotency. validate_transition checks
this graph without mutating data or authorizing an assessment. The implemented
service executes only tutorial transitions. Assessment execution, failure
handling and graduation orchestration belong to future trusted services.
Their writes must preserve completed stages, completion timestamps, best scores
and graduation.

Graduated retry attempts retain the graduated progression state. Active attempt
status belongs to assessment records. Future assessment services must separately
check for active attempts and apply a concurrency policy.

## Assessment gate

assessment_is_eligible requires exactly stages 1 through 6, tutorial_completed,
and assessment_available or graduated state. Five completed stages stay locked.
An active non-graduated attempt has lock reason assessment_in_progress.
Incomplete tutorials use tutorial_incomplete. A stored intermediate
tutorial_completed state uses assessment_not_available until availability is
finalized; start/resume can finish that transition.

Future assessment services must recheck eligibility under the progress row lock
inside their creation transaction. A frontend snapshot alone grants no access.

## Compatibility and assumptions

The nullable current_stage field is reused. Older records with a missing initial
cursor or retained stage-six cursor after completion are normalized from completed
stages. Nonsequential stages or inconsistent state/completion/graduation data fail
closed with 409 for investigation. Achievements are never reset.

Repeated internal completion calls succeed without adding duplicate stages.
The service trusts the future checkpoint engine to perform verification before
calling completion. No public progression request can substitute for that engine.

## Independent Swagger checks

Start the backend using README.md and authorize /docs with a dedicated Supabase
test account's access token.

1. GET /api/v1/level1/progression returns the saved snapshot.
2. POST /api/v1/level1/tutorial/start with {} starts stage 1.
3. Repeat either request to confirm persistent progress.
4. Clear authorization to confirm HTTP 401.
5. Include completedStages or graduated in the POST body to confirm HTTP 422.

### Live verification results

Live Level 1 progression verification is complete. The protected endpoints were
tested through Swagger with a real Supabase authenticated account.

- GET /api/v1/level1/progression returned HTTP 200 and initially showed `not_started`.
- POST /api/v1/level1/tutorial/start returned HTTP 200 and changed the state to
  `tutorial_in_progress`. A follow-up GET returned the saved state.
- The private `insyte.level_progress` table contained one progression record for
  the account with `level_id = 1`, `current_stage = 1`, an empty `completed_stages`
  array and `tutorial_completed = false`.

- Repeated POST /api/v1/level1/tutorial/start requests preserved existing progress.
- Invalid progression payloads returned HTTP 422.
- Unauthenticated requests returned HTTP 401.

Assessment remains locked until future checkpoint processing completes the
tutorial. Controlled tests exercise internal completion without a production
bypass. Run the complete suite with INSYTE_RUN_DB_TESTS=1 using the README
commands. Database tests use isolated schemas and never modify development users.
