# Level 1 assessment rewards

Rewards consume the owned attempt's persisted evaluator result. The finalizer
reconciles the pinned rubric and question results with the stored score, pass
bit, and three critical flags. An incomplete, submitted, or invalidated
attempt cannot receive rewards. Clients supply only the attempt ID and saved
position to the existing evaluation endpoint. Scores, XP and flags never come
from a client command.

## XP and precision

One mark equals one XP. The previous best is `level_progress.best_score`
(zero when absent). For every finalized attempt, the new best is the maximum
of the previous best and score, and the award is
`max(0, score - previous_best)`. Failed attempts may earn XP and hints have
no penalty. Scores of 65, 82, 79, 90, and 90 award 65, 17, 0, 8, and 0 XP.

The append-only XP ledger stores one outcome per attempt, including zero
awards. The authoritative current balance is the PostgreSQL `SUM` of ledger
awards. The stored balance on each ledger row and receipt is the balance
at that completion. The Level 1 progression row is the serialization lock
for writes to that ledger. If more reward-bearing levels are introduced,
their writers will need a shared learner-level serialization lock.

Migration `0006` removes fixed two-decimal scales from `level_progress.best_score`
and the ledger's `assessment_score`, `previous_best_score`, `new_best_score`,
`xp_earned` and `xp_balance`. They remain PostgreSQL `NUMERIC`. The evaluator's
attempt score was already exact. Existing ledger entries keep their values.
New XP amounts and balances must be finite. If a malformed historical entry
produces a nonfinite balance, finalization stops for support review.
The subtraction and balance addition use a local Decimal context computed
from the operands' exponent range with room for a carry. The finalizer
traps inexact arithmetic. It does not depend on the process Decimal context.
Receipts and progression API score and XP fields serialize as decimal strings.
The existing frontend is not connected to these endpoints. Its provisional
numeric fields will need adapting when the exact wire contract is integrated.

## Graduation and permanent entitlements

The exact score must be at least 80 and `risk_budget_correct`,
`risk_per_unit_correct` and `max_position_size_correct` must all be true.
A score of 79.999999 is below the threshold. Frontend display rounding must
never decide pass, graduation or XP. Round only for presentation and use
enough precision to avoid a misleading threshold display.

The first qualifying completion permanently sets graduation and adds the
existing **Market Foundations** Codex unlock with the qualifying attempt as
its source. The **Market Initiate** badge is derived from permanent graduation.
There is no redundant badge row, and the receipt records when it was first
earned. A legacy graduated profile retains its badge even if its Codex row is
missing. This finalizer does not infer the source of a historical unlock.

Graduation is independent of additional XP. A previous best of 90 with a
failed flag can be followed by a qualifying score of 80, earning the badge
and unlock with zero new XP. A later failure preserves all entitlements.
Non-graduated learners who fail return to `assessment_available`, with all
tutorial stages unchanged. Graduated learners can retry through the existing
explicit retry flow using approved scenario assignments.

## Transactions, retries, and history

The existing `POST /api/v1/level1/assessment/attempts/{id}/evaluate` first commits
the evaluator result and question outcomes. It then starts a separate reward
transaction in the same request. The reward transaction locks the learner's
progression, then the owned attempt, then an existing Codex record when needed.
It reads the ledger balance under the progression lock and writes progression,
the award, any unlock, a receipt, and `completed` together. The evaluation
itself is never rerun to recover from a reward failure.

On a temporary reward failure, the API returns an error and the attempt stays
`evaluated` with `rewardsPending=true`. Fetch the current assessment and retry
the same endpoint with its position, or retry the original submitted request.
An evaluated attempt continues to occupy the active-attempt slot. Inconsistent
persisted results or ledger state require support and stay ineligible for
finalization. Invalidated attempts remain terminal with no eligibility.

Repeat and concurrent requests use the attempt lock, unique XP attempt/key
constraints and the unique user/Codex entry constraint. The finalizer returns
the stored receipt for a completed attempt without recalculating against
newer best scores or balances. The database requires a matching ledger and
receipt on new pinned completions and protects the receipt and completion time
afterward. Historical completed rows without a receipt are preserved. They
remain readable as completed, and the finalizer does not reconstruct awards.

The private receipt contains the attempt ID, score, previous and new best,
award, balance, pass, critical flags, graduation at completion, first-time
graduation, Codex and badge outcomes, and completion time. Assessment state
responses continue to return lifecycle state and `rewardsPending`.
The owner-only result endpoint projects approved fields from a completed
attempt's receipt and evaluator result. Profile and Codex use current
progression and ledger or unlock data. See [PROFILE_CODEX_API.md](PROFILE_CODEX_API.md)
for the release rules and exact decimal wire format.

## Independent verification

Run from a configured `backend` checkout:

```powershell
$env:INSYTE_RUN_DB_TESTS = '1'
.\.venv\Scripts\python.exe -m pytest -q tests/test_rewards.py
.\.venv\Scripts\python.exe -m pytest -q
```

The suite uses isolated PostgreSQL schemas and removes them afterward. It
exercises committed `0004` data through `0007`, evaluator parity,
receipt stability, concurrent requests, and rollback after reward writes.
Revision `0007` requires reward eligibility at insertion and a matching
assessment completion in the same transaction. See [Security and deployment](SECURITY_DEPLOYMENT.md).
No fixtures are loaded into development. Review and approve pending migrations
before applying them to Supabase development or shipping the updated server.
Live learner rollout also requires approved historical scenarios, assessment
content, and the outstanding grading and recovery policy reviews.
