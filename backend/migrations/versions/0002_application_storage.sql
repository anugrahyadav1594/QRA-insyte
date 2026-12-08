-- Frozen schema for revision 0002. Never regenerated during migration.

CREATE SCHEMA insyte;

CREATE TABLE insyte.scenarios (
	id UUID NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id)
);

CREATE TABLE insyte.user_profiles (
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	id UUID NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id)
);

CREATE TABLE insyte.level_progress (
	user_id UUID NOT NULL,
	level_id INTEGER DEFAULT '1' NOT NULL,
	state VARCHAR(32) DEFAULT 'not_started' NOT NULL,
	completed_stages INTEGER[] DEFAULT '{}'::integer[] NOT NULL,
	current_stage INTEGER,
	tutorial_completed BOOLEAN DEFAULT false NOT NULL,
	best_score NUMERIC(5, 2),
	graduated BOOLEAN DEFAULT false NOT NULL,
	tutorial_completed_at TIMESTAMP WITH TIME ZONE,
	graduated_at TIMESTAMP WITH TIME ZONE,
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	id UUID NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_progress_user_level UNIQUE (user_id, level_id),
	CONSTRAINT ck_progress_level CHECK (level_id = 1),
	CONSTRAINT ck_progress_state CHECK (state IN ('not_started','tutorial_in_progress','tutorial_completed','assessment_available','assessment_in_progress','graduated')),
	CONSTRAINT ck_progress_stage CHECK (current_stage BETWEEN 1 AND 6),
	CONSTRAINT ck_progress_score CHECK (best_score BETWEEN 0 AND 100),
	CONSTRAINT ck_progress_stages CHECK (completed_stages <@ ARRAY[1,2,3,4,5,6] AND array_position(completed_stages, NULL) IS NULL),
	CONSTRAINT ck_progress_completion_time CHECK (tutorial_completed = (tutorial_completed_at IS NOT NULL)),
	CONSTRAINT ck_progress_graduation_time CHECK (graduated = (graduated_at IS NOT NULL)),
	FOREIGN KEY(user_id) REFERENCES insyte.user_profiles (id)
);

CREATE TABLE insyte.scenario_versions (
	scenario_id UUID NOT NULL,
	version INTEGER NOT NULL,
	instrument VARCHAR(128) NOT NULL,
	timeframe VARCHAR(32) NOT NULL,
	source VARCHAR(512) NOT NULL,
	provenance JSONB NOT NULL,
	usage_rights_status VARCHAR(16) DEFAULT 'pending' NOT NULL,
	validation_status VARCHAR(16) DEFAULT 'pending' NOT NULL,
	tags VARCHAR[] DEFAULT '{}'::varchar[] NOT NULL,
	candles JSONB NOT NULL,
	answer_key JSONB NOT NULL,
	grading_config JSONB NOT NULL,
	status VARCHAR(16) DEFAULT 'draft' NOT NULL,
	published_at TIMESTAMP WITH TIME ZONE,
	id UUID NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_scenario_version UNIQUE (scenario_id, version),
	CONSTRAINT uq_version_scenario UNIQUE (id, scenario_id),
	CONSTRAINT ck_version_number CHECK (version > 0),
	CONSTRAINT ck_version_status CHECK (status IN ('draft','published')),
	CONSTRAINT ck_version_validation CHECK (validation_status IN ('pending','validated','rejected')),
	CONSTRAINT ck_version_rights CHECK (usage_rights_status IN ('pending','approved','rejected')),
	CONSTRAINT ck_version_candles CHECK (jsonb_typeof(candles) = 'array'),
	CONSTRAINT ck_version_objects CHECK (jsonb_typeof(provenance) = 'object' AND jsonb_typeof(answer_key) = 'object' AND jsonb_typeof(grading_config) = 'object'),
	CONSTRAINT ck_version_publishable CHECK (status <> 'published' OR (published_at IS NOT NULL AND validation_status = 'validated' AND usage_rights_status = 'approved' AND jsonb_array_length(candles) > 0 AND answer_key <> '{}'::jsonb AND grading_config <> '{}'::jsonb)),
	FOREIGN KEY(scenario_id) REFERENCES insyte.scenarios (id)
);

CREATE INDEX ix_insyte_scenario_versions_scenario_id ON insyte.scenario_versions (scenario_id);

CREATE TABLE insyte.assessment_attempts (
	user_id UUID NOT NULL,
	level_id INTEGER DEFAULT '1' NOT NULL,
	status VARCHAR(16) DEFAULT 'created' NOT NULL,
	scenario_set_version VARCHAR(128) NOT NULL,
	total_score NUMERIC(5, 2),
	hints_used INTEGER DEFAULT '0' NOT NULL,
	passed BOOLEAN,
	risk_budget_correct BOOLEAN,
	risk_per_unit_correct BOOLEAN,
	max_position_size_correct BOOLEAN,
	started_at TIMESTAMP WITH TIME ZONE,
	submitted_at TIMESTAMP WITH TIME ZONE,
	evaluated_at TIMESTAMP WITH TIME ZONE,
	completed_at TIMESTAMP WITH TIME ZONE,
	id UUID NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_attempt_owner_level UNIQUE (id, user_id, level_id),
	CONSTRAINT uq_attempt_owner UNIQUE (id, user_id),
	FOREIGN KEY(user_id, level_id) REFERENCES insyte.level_progress (user_id, level_id),
	CONSTRAINT ck_attempt_status CHECK (status IN ('created','in_progress','submitted','evaluated','completed')),
	CONSTRAINT ck_attempt_score CHECK (total_score BETWEEN 0 AND 100),
	CONSTRAINT ck_attempt_hints CHECK (hints_used BETWEEN 0 AND 3),
	CONSTRAINT ck_attempt_evaluation CHECK ((status IN ('evaluated','completed') AND total_score IS NOT NULL AND passed IS NOT NULL AND risk_budget_correct IS NOT NULL AND risk_per_unit_correct IS NOT NULL AND max_position_size_correct IS NOT NULL AND evaluated_at IS NOT NULL) OR (status NOT IN ('evaluated','completed') AND total_score IS NULL AND passed IS NULL AND risk_budget_correct IS NULL AND risk_per_unit_correct IS NULL AND max_position_size_correct IS NULL AND evaluated_at IS NULL)),
	CONSTRAINT ck_attempt_completed CHECK (status <> 'completed' OR completed_at IS NOT NULL),
	FOREIGN KEY(user_id) REFERENCES insyte.user_profiles (id)
);

CREATE INDEX ix_insyte_assessment_attempts_user_id ON insyte.assessment_attempts (user_id);

CREATE TABLE insyte.replay_sessions (
	user_id UUID NOT NULL,
	level_id INTEGER DEFAULT '1' NOT NULL,
	content_version VARCHAR(128) NOT NULL,
	scenario_version_id UUID,
	current_stage INTEGER NOT NULL,
	checkpoint INTEGER DEFAULT '0' NOT NULL,
	revealed_candle_index INTEGER DEFAULT '-1' NOT NULL,
	status VARCHAR(16) DEFAULT 'active' NOT NULL,
	updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	completed_at TIMESTAMP WITH TIME ZONE,
	id UUID NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_replay_owner UNIQUE (id, user_id),
	FOREIGN KEY(user_id, level_id) REFERENCES insyte.level_progress (user_id, level_id),
	CONSTRAINT ck_replay_stage CHECK (current_stage BETWEEN 1 AND 6),
	CONSTRAINT ck_replay_position CHECK (checkpoint >= 0 AND revealed_candle_index >= -1),
	CONSTRAINT ck_replay_status CHECK (status IN ('active','completed','abandoned')),
	FOREIGN KEY(scenario_version_id) REFERENCES insyte.scenario_versions (id)
);

CREATE INDEX ix_insyte_replay_sessions_scenario_version_id ON insyte.replay_sessions (scenario_version_id);

CREATE INDEX ix_insyte_replay_sessions_user_id ON insyte.replay_sessions (user_id);

CREATE TABLE insyte.attempt_cases (
	attempt_id UUID NOT NULL,
	case_order INTEGER NOT NULL,
	scenario_id UUID NOT NULL,
	scenario_version_id UUID NOT NULL,
	status VARCHAR(16) DEFAULT 'assigned' NOT NULL,
	reused BOOLEAN DEFAULT false NOT NULL,
	reuse_reason VARCHAR(256),
	id UUID NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_case_position UNIQUE (attempt_id, case_order),
	CONSTRAINT uq_case_attempt UNIQUE (id, attempt_id),
	FOREIGN KEY(scenario_version_id, scenario_id) REFERENCES insyte.scenario_versions (id, scenario_id),
	CONSTRAINT ck_case_order CHECK (case_order BETWEEN 1 AND 3),
	CONSTRAINT ck_case_status CHECK (status IN ('assigned','in_progress','submitted','evaluated')),
	CONSTRAINT ck_case_reuse CHECK (NOT reused OR reuse_reason IS NOT NULL),
	FOREIGN KEY(attempt_id) REFERENCES insyte.assessment_attempts (id)
);

CREATE INDEX ix_insyte_attempt_cases_attempt_id ON insyte.attempt_cases (attempt_id);

CREATE INDEX ix_insyte_attempt_cases_scenario_version_id ON insyte.attempt_cases (scenario_version_id);

CREATE TABLE insyte.codex_unlocks (
	user_id UUID NOT NULL,
	entry_id VARCHAR(64) DEFAULT 'market-foundations' NOT NULL,
	level_id INTEGER DEFAULT '1' NOT NULL,
	source_attempt_id UUID NOT NULL,
	id UUID NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_codex_user_entry UNIQUE (user_id, entry_id),
	FOREIGN KEY(source_attempt_id, user_id, level_id) REFERENCES insyte.assessment_attempts (id, user_id, level_id),
	CONSTRAINT ck_codex_entry CHECK (entry_id = 'market-foundations')
);

CREATE INDEX ix_insyte_codex_unlocks_source_attempt_id ON insyte.codex_unlocks (source_attempt_id);

CREATE TABLE insyte.xp_transactions (
	user_id UUID NOT NULL,
	level_id INTEGER DEFAULT '1' NOT NULL,
	attempt_id UUID NOT NULL,
	assessment_score NUMERIC(5, 2) NOT NULL,
	previous_best_score NUMERIC(5, 2) NOT NULL,
	new_best_score NUMERIC(5, 2) NOT NULL,
	xp_earned NUMERIC(12, 2) NOT NULL,
	xp_balance NUMERIC(12, 2) NOT NULL,
	idempotency_key VARCHAR(128) NOT NULL,
	id UUID NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_xp_attempt UNIQUE (attempt_id),
	CONSTRAINT uq_xp_key UNIQUE (idempotency_key),
	FOREIGN KEY(attempt_id, user_id, level_id) REFERENCES insyte.assessment_attempts (id, user_id, level_id),
	CONSTRAINT ck_xp_scores CHECK (assessment_score BETWEEN 0 AND 100 AND previous_best_score BETWEEN 0 AND 100 AND new_best_score BETWEEN 0 AND 100),
	CONSTRAINT ck_xp_nonnegative CHECK (new_best_score >= previous_best_score AND xp_earned >= 0 AND xp_balance >= xp_earned),
	CONSTRAINT ck_xp_key CHECK (length(idempotency_key) > 0)
);

CREATE INDEX ix_insyte_xp_transactions_user_id ON insyte.xp_transactions (user_id);

CREATE TABLE insyte.submissions (
	user_id UUID NOT NULL,
	replay_session_id UUID,
	stage INTEGER,
	checkpoint INTEGER,
	attempt_id UUID,
	attempt_case_id UUID,
	answer_payload JSONB NOT NULL,
	evaluation_result JSONB,
	evaluated_at TIMESTAMP WITH TIME ZONE,
	idempotency_key VARCHAR(128) NOT NULL,
	id UUID NOT NULL,
	created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uq_submission_idempotency UNIQUE (user_id, idempotency_key),
	CONSTRAINT uq_submission_checkpoint UNIQUE (replay_session_id, stage, checkpoint),
	CONSTRAINT uq_submission_case UNIQUE (attempt_case_id),
	FOREIGN KEY(replay_session_id, user_id) REFERENCES insyte.replay_sessions (id, user_id),
	FOREIGN KEY(attempt_id, user_id) REFERENCES insyte.assessment_attempts (id, user_id),
	FOREIGN KEY(attempt_case_id, attempt_id) REFERENCES insyte.attempt_cases (id, attempt_id),
	CONSTRAINT ck_submission_target CHECK ((replay_session_id IS NOT NULL AND stage IS NOT NULL AND checkpoint IS NOT NULL AND attempt_id IS NULL AND attempt_case_id IS NULL) OR (replay_session_id IS NULL AND stage IS NULL AND checkpoint IS NULL AND attempt_id IS NOT NULL AND attempt_case_id IS NOT NULL)),
	CONSTRAINT ck_submission_checkpoint CHECK (stage BETWEEN 1 AND 6 AND checkpoint >= 0),
	CONSTRAINT ck_submission_key CHECK (length(idempotency_key) > 0),
	CONSTRAINT ck_submission_payload CHECK (jsonb_typeof(answer_payload) = 'object' AND (evaluation_result IS NULL OR jsonb_typeof(evaluation_result) = 'object')),
	FOREIGN KEY(user_id) REFERENCES insyte.user_profiles (id)
);

CREATE INDEX ix_insyte_submissions_attempt_id ON insyte.submissions (attempt_id);

CREATE INDEX ix_insyte_submissions_replay_session_id ON insyte.submissions (replay_session_id);

-- Database invariants apply to direct SQL and ORM writes alike.
CREATE FUNCTION insyte.guard_published_version() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
    IF OLD.status = 'published' THEN
        RAISE EXCEPTION 'Published scenario versions are immutable' USING ERRCODE = '23514';
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER immutable_published_version BEFORE UPDATE OR DELETE
ON insyte.scenario_versions FOR EACH ROW EXECUTE FUNCTION insyte.guard_published_version();

CREATE FUNCTION insyte.guard_case_assignment() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
DECLARE
    parent_status text;
    target_attempt uuid;
BEGIN
    IF TG_OP = 'UPDATE' AND OLD.attempt_id <> NEW.attempt_id THEN
        RAISE EXCEPTION 'Cases cannot move between attempts' USING ERRCODE = '23514';
    END IF;
    IF TG_OP = 'DELETE' THEN target_attempt := OLD.attempt_id;
    ELSE target_attempt := NEW.attempt_id; END IF;
    SELECT status INTO parent_status FROM insyte.assessment_attempts
        WHERE id = target_attempt FOR UPDATE;
    IF parent_status <> 'created' THEN
        IF TG_OP <> 'UPDATE' THEN
            RAISE EXCEPTION 'Started attempt assignments are immutable' USING ERRCODE = '23514';
        END IF;
        IF ROW(OLD.case_order, OLD.scenario_id, OLD.scenario_version_id, OLD.reused, OLD.reuse_reason)
           IS DISTINCT FROM ROW(NEW.case_order, NEW.scenario_id, NEW.scenario_version_id, NEW.reused, NEW.reuse_reason) THEN
            RAISE EXCEPTION 'Started attempt assignments are immutable' USING ERRCODE = '23514';
        END IF;
    END IF;
    IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
    PERFORM 1 FROM insyte.scenario_versions
        WHERE id = NEW.scenario_version_id AND scenario_id = NEW.scenario_id AND status = 'published';
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Assessment cases require a published scenario version' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER guard_case_assignment BEFORE INSERT OR UPDATE OR DELETE
ON insyte.attempt_cases FOR EACH ROW EXECUTE FUNCTION insyte.guard_case_assignment();

CREATE FUNCTION insyte.require_three_cases() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
DECLARE
    current_status text;
BEGIN
    SELECT status INTO current_status FROM insyte.assessment_attempts WHERE id = NEW.id;
    IF current_status <> 'created' AND
       (SELECT count(*) FROM insyte.attempt_cases WHERE attempt_id = NEW.id) <> 3 THEN
        RAISE EXCEPTION 'Started assessments require exactly three cases' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
CREATE CONSTRAINT TRIGGER require_three_cases AFTER INSERT OR UPDATE
ON insyte.assessment_attempts DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION insyte.require_three_cases();

CREATE FUNCTION insyte.guard_attempt_identity() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
    IF ROW(OLD.user_id, OLD.level_id) IS DISTINCT FROM ROW(NEW.user_id, NEW.level_id)
       OR (OLD.status <> 'created' AND (NEW.status = 'created' OR OLD.scenario_set_version <> NEW.scenario_set_version)) THEN
        RAISE EXCEPTION 'Attempt ownership and started scenario sets cannot change' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER guard_attempt_identity BEFORE UPDATE ON insyte.assessment_attempts
FOR EACH ROW EXECUTE FUNCTION insyte.guard_attempt_identity();

CREATE FUNCTION insyte.guard_progress() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
    IF cardinality(NEW.completed_stages) <>
       (SELECT count(DISTINCT stage) FROM unnest(NEW.completed_stages) AS stage) THEN
        RAISE EXCEPTION 'Completed stages must be distinct' USING ERRCODE = '23514';
    END IF;
    IF NEW.tutorial_completed AND cardinality(NEW.completed_stages) <> 6 THEN
        RAISE EXCEPTION 'Tutorial completion requires six stages' USING ERRCODE = '23514';
    END IF;
    IF TG_OP = 'UPDATE' AND (
        NOT OLD.completed_stages <@ NEW.completed_stages
        OR (OLD.tutorial_completed AND NOT NEW.tutorial_completed)
        OR (OLD.graduated AND NOT NEW.graduated)
        OR (OLD.best_score IS NOT NULL AND (NEW.best_score IS NULL OR NEW.best_score < OLD.best_score))
        OR ROW(OLD.user_id, OLD.level_id) IS DISTINCT FROM ROW(NEW.user_id, NEW.level_id)
    ) THEN
        RAISE EXCEPTION 'Progress achievements and ownership cannot be revoked' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER guard_progress BEFORE INSERT OR UPDATE ON insyte.level_progress
FOR EACH ROW EXECUTE FUNCTION insyte.guard_progress();

CREATE FUNCTION insyte.reject_ledger_change() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
    RAISE EXCEPTION 'Achievement and XP history is append-only' USING ERRCODE = '23514';
END;
$$;
CREATE TRIGGER append_only_xp BEFORE UPDATE OR DELETE ON insyte.xp_transactions
FOR EACH ROW EXECUTE FUNCTION insyte.reject_ledger_change();
CREATE TRIGGER permanent_codex BEFORE UPDATE OR DELETE ON insyte.codex_unlocks
FOR EACH ROW EXECUTE FUNCTION insyte.reject_ledger_change();
CREATE TRIGGER retain_progress BEFORE DELETE ON insyte.level_progress
FOR EACH ROW EXECUTE FUNCTION insyte.reject_ledger_change();

-- Private schema, explicit grants, and RLS with no public policies.
REVOKE ALL ON SCHEMA insyte FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA insyte FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA insyte FROM PUBLIC;
DO $$
DECLARE
    api_role text;
    table_name text;
BEGIN
    FOREACH api_role IN ARRAY ARRAY['anon', 'authenticated', 'service_role'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = api_role) THEN
            EXECUTE format('REVOKE ALL ON SCHEMA insyte FROM %I', api_role);
            EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA insyte FROM %I', api_role);
            EXECUTE format('REVOKE ALL ON ALL FUNCTIONS IN SCHEMA insyte FROM %I', api_role);
        END IF;
    END LOOP;
    FOR table_name IN SELECT tablename FROM pg_tables WHERE schemaname = 'insyte' LOOP
        EXECUTE format('ALTER TABLE insyte.%I ENABLE ROW LEVEL SECURITY', table_name);
    END LOOP;
END;
$$;
