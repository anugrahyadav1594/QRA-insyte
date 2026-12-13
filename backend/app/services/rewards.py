"""Atomic Level 1 reward finalization for trusted, persisted evaluator results."""

from datetime import datetime
from decimal import Context, Decimal, Inexact, localcontext
from uuid import UUID

from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app import repositories as repo
from app.auth import CurrentUser
from app.domain.level1.contracts import CriticalFlags
from app.models import CodexUnlock, XPTransaction
from app.services.assessment import AssessmentError, AssessmentService, conflict, now
from app.services.assessment_content import assessment_passed
from app.services.progression import ALL_STAGES, State, validate_transition


class RewardOutcome(BaseModel):
    """Private historical receipt, independent of later profile changes."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    attempt_id: UUID
    score: Decimal
    previous_best: Decimal
    best_score: Decimal
    xp_earned: Decimal
    xp_balance: Decimal
    passed: bool
    critical_flags: CriticalFlags
    graduated_this_attempt: bool
    graduated: bool
    market_foundations_unlocked_this_attempt: bool
    market_foundations_unlocked: bool
    market_initiate_awarded_this_attempt: bool
    market_initiate_entitled: bool
    completed_at: datetime


def exact_xp(score: Decimal, prior_best: Decimal, balance: Decimal) -> tuple[Decimal, Decimal]:
    # Cover digits from the lowest input exponent through the largest adjusted
    # exponent, with room for a carry. Trap loss of any nonzero digit.
    values = (score, prior_best, balance)
    high = max(value.adjusted() for value in values)
    low = min(value.as_tuple().exponent for value in values)
    with localcontext(Context(prec=max(1, high - low + 2))) as context:
        context.traps[Inexact] = True
        earned = score - prior_best if score > prior_best else Decimal(0)
        return earned, balance + earned


class RewardFinalizer:
    def __init__(self, session: Session, user: CurrentUser):
        self.db = session
        self.user = user

    def finalize(self, attempt_id: UUID) -> RewardOutcome:
        """The caller owns the transaction. Lock progression before the attempt."""
        # All Level 1 reward writers share this lock, including when the ledger
        # or Codex row does not exist yet. Level 1 is the only supported level.
        progress = repo.get_progress(self.db, self.user.id, for_update=True)
        attempt = repo.get_attempt(self.db, self.user.id, attempt_id, for_update=True) if progress else None
        if attempt is None:
            raise AssessmentError(404, "Assessment attempt not found")
        if attempt.status == "completed":
            if attempt.reward_outcome is None:
                raise AssessmentError(409, "Historical assessment has no reward receipt")
            return RewardOutcome.model_validate(attempt.reward_outcome)
        if (attempt.status != "evaluated" or not progress.tutorial_completed
                or sorted(progress.completed_stages) != ALL_STAGES
                or progress.state != (State.GRADUATED if progress.graduated else State.ASSESSMENT_IN_PROGRESS)):
            raise conflict()

        result = AssessmentService(self.db, self.user, None).verified_reward_result(attempt)
        if repo.get_xp_award(self.db, self.user.id, attempt.id) is not None:
            raise AssessmentError(409, "Assessment has an inconsistent reward ledger")
        previous_best = progress.best_score if progress.best_score is not None else Decimal(0)
        new_best = max(previous_best, result.score)
        current_balance = repo.get_xp_balance(self.db, self.user.id)
        if not current_balance.is_finite() or current_balance < 0:
            raise AssessmentError(409, "Assessment has an inconsistent reward ledger")
        earned, balance = exact_xp(result.score, previous_best, current_balance)
        passed = assessment_passed(result.score, result.critical_flags)
        graduated_now = passed and not progress.graduated
        completed = now()

        progress.best_score = new_best
        if not progress.graduated:
            target = State.GRADUATED if graduated_now else State.ASSESSMENT_AVAILABLE
            validate_transition(progress.state, target)
            progress.state = target
            if graduated_now:
                progress.graduated = True
                progress.graduated_at = completed

        unlock = repo.get_market_foundations_unlock(self.db, self.user.id)
        unlocked_now = graduated_now and unlock is None
        if unlocked_now:
            unlock = CodexUnlock(user_id=self.user.id, level_id=attempt.level_id, source_attempt_id=attempt.id)
            repo.store(self.db, unlock)
        repo.store(self.db, XPTransaction(
            user_id=self.user.id, level_id=attempt.level_id, attempt_id=attempt.id, assessment_score=result.score,
            previous_best_score=previous_best, new_best_score=new_best, xp_earned=earned, xp_balance=balance,
            idempotency_key=f"assessment-reward:{attempt.id}",
        ))

        outcome = RewardOutcome(
            attempt_id=attempt.id, score=result.score, previous_best=previous_best, best_score=new_best,
            xp_earned=earned, xp_balance=balance, passed=passed, critical_flags=result.critical_flags,
            graduated_this_attempt=graduated_now, graduated=progress.graduated,
            market_foundations_unlocked_this_attempt=unlocked_now, market_foundations_unlocked=unlock is not None,
            market_initiate_awarded_this_attempt=graduated_now, market_initiate_entitled=progress.graduated,
            completed_at=completed,
        )
        attempt.reward_outcome = outcome.model_dump(mode="json")
        attempt.completed_at = completed
        attempt.status = "completed"
        self.db.flush()
        return outcome
