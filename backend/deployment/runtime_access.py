"""Render the reviewed grants for a separately provisioned PostgreSQL login."""

from argparse import ArgumentParser
import re

from psycopg.sql import Identifier, Literal

READ_ONLY = ("scenarios", "scenario_versions")
INSERT_ONLY = ("user_profiles", "xp_transactions", "codex_unlocks")
UPDATABLE = {
    "level_progress": (
        "state", "completed_stages", "current_stage", "tutorial_completed", "best_score", "graduated",
        "tutorial_completed_at", "graduated_at", "updated_at",
    ),
    "replay_sessions": (
        "scenario_version_id", "current_stage", "checkpoint", "revealed_candle_index",
        "status", "updated_at", "completed_at",
    ),
    "assessment_attempts": (
        "status", "total_score", "result", "reward_outcome", "hint_receipts", "hints_used", "passed",
        "risk_budget_correct", "risk_per_unit_correct", "max_position_size_correct", "started_at",
        "submitted_at", "evaluated_at", "completed_at", "invalidated_at", "invalidation_reason",
    ),
    "attempt_cases": ("status", "question_index", "revealed_candle_index"),
    "submissions": ("evaluation_result", "evaluated_at"),
}


def runtime_access_sql(role: str, *, schema: str = "insyte", version_schema: str = "public") -> str:
    if (not re.fullmatch(r"[a-z_][a-z_0-9]{0,62}", role)
            or role in {"public", "anon", "authenticated", "service_role", "postgres"}):
        raise ValueError("Use a dedicated application runtime login")
    if not all(re.fullmatch(r"[a-z_][a-z_0-9]{0,62}", name) for name in (schema, version_schema)):
        raise ValueError("Invalid application or Alembic schema name")

    login = Identifier(role).as_string()
    app_schema = Identifier(schema).as_string()
    alembic = Identifier(version_schema, "alembic_version").as_string()
    check = f"""
DO $runtime_access$
BEGIN
    IF NOT EXISTS (
        SELECT FROM pg_catalog.pg_roles AS r
        WHERE r.rolname = {Literal(role).as_string()} AND r.rolcanlogin
          AND NOT (r.rolsuper OR r.rolbypassrls OR r.rolcreatedb OR r.rolcreaterole
                   OR r.rolreplication OR r.rolinherit)
          AND NOT EXISTS (SELECT FROM pg_catalog.pg_auth_members WHERE member = r.oid)
          AND NOT EXISTS (
              SELECT FROM pg_catalog.pg_shdepend
              WHERE refclassid = 'pg_catalog.pg_authid'::regclass AND refobjid = r.oid AND deptype = 'o'
          )
    ) THEN
        RAISE EXCEPTION 'Runtime login must be unprivileged, own no objects, and have no role memberships';
    END IF;
    IF pg_catalog.has_schema_privilege({Literal(role).as_string()}, {Literal(schema).as_string()}, 'CREATE')
       OR pg_catalog.has_schema_privilege({Literal(role).as_string()}, {Literal(version_schema).as_string()}, 'CREATE')
       OR pg_catalog.has_database_privilege({Literal(role).as_string()}, pg_catalog.current_database(), 'CREATE') THEN
        RAISE EXCEPTION 'Runtime login must lack persistent database and schema creation privileges';
    END IF;
END
$runtime_access$;"""
    statements = [
        "BEGIN;",
        check,
        f"GRANT USAGE ON SCHEMA {app_schema} TO {login};",
        f"GRANT SELECT ON TABLE {alembic} TO {login};",
    ]
    for name in (*READ_ONLY, *INSERT_ONLY, *UPDATABLE):
        table = Identifier(schema, name).as_string()
        statements.append(f"GRANT SELECT ON TABLE {table} TO {login};")
        policies = {"select": "USING (true)"}
        if name not in READ_ONLY:
            statements.append(f"GRANT INSERT ON TABLE {table} TO {login};")
            policies["insert"] = "WITH CHECK (true)"
        if name in UPDATABLE:
            columns = ", ".join(Identifier(column).as_string() for column in UPDATABLE[name])
            statements.append(f"GRANT UPDATE ({columns}) ON TABLE {table} TO {login};")
            policies["update"] = "USING (true) WITH CHECK (true)"
        for command, expression in policies.items():
            policy = f"insyte_runtime_{command}"
            statements.append(f"DROP POLICY IF EXISTS {policy} ON {table};")
            statements.append(f"CREATE POLICY {policy} ON {table} FOR {command.upper()} TO {login} {expression};")
    statements.append("COMMIT;")
    return "\n".join(statements)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("role", help="Dedicated PostgreSQL runtime role name, without pooler suffix")
    print(runtime_access_sql(parser.parse_args().role))
