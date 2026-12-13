from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import sessionmaker

from app.api.health import router as health_router
from app.api.auth import router as auth_router
from app.api.progression import router as progression_router
from app.api.replay import ReplayWriteLimit, router as replay_router
from app.api.assessment import router as assessment_router
from app.api.learner_views import router as learner_views_router
from app.auth import SupabaseTokenVerifier
from app.config import Settings
from app.db import create_database_engine
from app.services.tutorial_content import CheckpointEvaluator, TutorialLibrary
from app.services.assessment_content import AssessmentContent
from app.services.learner_views import LearnerPublication


def create_app(settings: Settings | None = None, *, tutorial_library: TutorialLibrary | None = None,
               checkpoint_evaluator: CheckpointEvaluator | None = None,
               assessment_content: AssessmentContent | None = None,
               learner_publication: LearnerPublication | None = None) -> FastAPI:
    settings = settings if settings is not None else Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_database_engine(settings)
        app.state.session_factory = sessionmaker(bind=engine)
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="Insyte API", version="0.1.0", lifespan=lifespan)
    if settings.cors_allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_allowed_origins,
            allow_methods=("GET", "POST"),
            allow_headers=("Authorization", "Content-Type"),
            expose_headers=("WWW-Authenticate", "Retry-After"),
        )
    app.state.token_verifier = SupabaseTokenVerifier(settings)
    app.state.tutorial_library = tutorial_library if tutorial_library is not None else TutorialLibrary()
    app.state.checkpoint_evaluator = checkpoint_evaluator
    app.state.replay_write_limit = ReplayWriteLimit()
    app.state.assessment_content = assessment_content
    app.state.assessment_write_limit = ReplayWriteLimit(requests=60)
    app.state.learner_publication = learner_publication or LearnerPublication()
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(progression_router)
    app.include_router(replay_router)
    app.include_router(assessment_router)
    app.include_router(learner_views_router)
    return app
