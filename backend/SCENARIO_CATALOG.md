# Historical scenario catalog

The catalog is an internal Python service over `insyte.scenarios` and
`insyte.scenario_versions`. It has no HTTP routes or new dependencies.
No historical dataset has been supplied or imported.

## Import and validation

Use `read_candle_file(Path(...))` for a trusted local file, or pass equivalent
UTF-8 JSON bytes from a separately approved source. The catalog does not fetch
data. The file must be a top-level array of 1 to 20,000 objects, up to 4 MiB, with
exactly these keys per object:

| Key | Format |
| --- | --- |
| `timestamp` | Candle start in ISO 8601, with seconds and an explicit UTC offset or `Z` |
| `open`, `high`, `low`, `close` | Positive decimal numbers or decimal strings |
| `volume` | Nonnegative decimal number or decimal string |

Supported timeframes are `1m`, `5m`, `15m`, `30m`, `1h`, `4h` and `1d`.
Numbers are finite and limited to 18 integral and 18 fractional places. JSON
numbers are parsed with `Decimal`; the catalog stores exact decimal values as
strings and timestamp values in UTC. Dates, duplicate or reversed timestamps,
and invalid OHLC bounds are rejected. Validation errors identify a row and/or
field without including source values.

Validation reports adjacent candle starts that differ from the nominal interval.
It does not infer an exchange calendar, fill candles, or assume weekend gaps are
valid for all instruments. Pass `expected_gap` as a trusted calendar callback
that recognizes expected adjacent starts for that instrument and timeframe,
including market closures, holidays and session offsets. Otherwise departures
from cadence are reported for review. Legitimate closures can be recognized
without changing the original candles. No gap report proves dataset completeness
at the start or end. Structural validation does not establish historical
authenticity, license rights or educational suitability.

Inside a caller-owned `Session.begin()` transaction, use `ScenarioCatalog(session)`.
Call `create_scenario()` for a new identity, then call
`import_draft(scenario_id, payload, instrument=..., timeframe=..., source=..., provenance=...)`.
Use an existing identity for a revision. `provenance` must include a nonempty
`dataset_reference` and should record acquisition and transformation details as
applicable. `metadata`, `tags`, `answer_key` and `grading_config` are optional on
import. JSON objects are bounded to 64 KiB each, with up to 32 tags of 64
characters each. Store only references to access-controlled evidence, never
credentials or tokens. Dataset provenance and version metadata are stored in
separate nested objects under `provenance`. The draft result includes the scenario
ID, version ID, version number and unresolved intervals. `validate_json` alone
performs the dry run without any database writes.

## Reviews and publication

An import leaves `status=draft`, `validation_status=pending` and
`usage_rights_status=pending`. An authorized future content operator can record a
negative validation or rights decision with `reject_draft`, including a review
reference. Rejected drafts remain ineligible and corrections require a new draft.

Trusted code calls `publish(scenario_id, version, review, expected_gap=...)` only
after verifying real authenticity, usage rights and educational approval for that
exact draft. `PublicationReview` carries the immutable row identifier being
reviewed, three evidence references and approved uses (`tutorial`, `assessment`
or both). These references record a trusted attestation. They are not checked
against any external review system. Administrative authorization and educational
approval criteria must be designed before wiring this operation into a production
workflow. Restrict draft writes to the catalog workflow so an out-of-band edit
cannot change the content between review and publication.

Publication locks the draft, rechecks its content and interval validation, and
records all approvals with the publication timestamp. As of migration `0004`,
versions approved exclusively for tutorials may omit assessment answer and grading
configuration. Versions approved for assessment still require both objects.
Tutorial checkpoint content that uses an evaluator must supply its own approved
configuration. The catalog does not supply defaults or validate evaluator-specific
rules. See [ASSESSMENT.md](ASSESSMENT.md) for the assessment case contract.

Version allocation locks the stable identity before choosing the next number.
The database also enforces unique version numbers per identity and prevents
published rows from being updated or deleted. Services flush without committing.
Replay sessions and assessment cases keep their original `scenario_version_id`
when later versions are published. `get_version` is for trusted server code only.

## Future service integration

- Use `eligible(ScenarioUse.TUTORIAL)` or `eligible(ScenarioUse.ASSESSMENT)` with
  optional tag and metadata filters. It returns the newest matching eligible
  version of each distinct identity, ordered by UUID. Eligibility requires a
  published, validated, rights-approved row carrying the catalog review marker
  for the requested use. Legacy rows lacking that marker remain ineligible.
- Pass the previous attempt's scenario identities to `select_assessment_pool`.
  It returns three distinct version references or raises `InsufficientScenarios`.
  An explicitly supplied `fallback_reason` permits reuse only to fill a shortfall.
  Each reused candidate carries that reason. The future assignment service must
  write `AttemptCase.reused` and `reuse_reason` with the pinned version in the
  assignment transaction. Case composition and assignment are separate work.
- For replay, use `visible_replay_candles(session, current_user, replay_id)` with a
  verified `CurrentUser`. The owner-scoped query reads the bound version and the
  persisted inclusive reveal index. Index `-1` returns no candles. The client-safe
  projection includes only timestamp and OHLCV. Assessment can reuse the projection
  once it has owner-scoped persisted reveal state. Never pass a client-provided
  range to it. Keep whole records, future candles, answer keys and configuration on
  the server and out of user responses, logs and OpenAPI examples.

## Verification without historical data

From `backend`, run the catalog suite against a temporary PostgreSQL schema:

```powershell
$env:INSYTE_RUN_DB_TESTS = '1'
.\.venv\Scripts\python.exe -m pytest -q tests/test_scenario_catalog.py
```

The fixtures are labeled synthetic and are confined to the isolated test schema.
Remove `INSYTE_RUN_DB_TESTS` to run only tests that do not need PostgreSQL. For the
full suite, run pytest without the file argument. No Swagger catalog operations
are available. Real content requires approved datasets, calendar policy, usage
rights, provenance and team-supplied educational and evaluator material.
