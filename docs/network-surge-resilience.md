# Network Surge Resilience

## Purpose and safety boundary

The Network Surge Resilience page combines read-only operational snapshots
with IntelliCareX forecasting, workforce optimization, explainability, Digital
Twin/scenario comparison, and the most relevant hospital simulation run. Live
operational values, model estimates, and simulation-only values remain
separately labeled. The assessment does not create or change patients,
appointments, admissions, beds, staff, or simulation records.

Assessment, recommendation, decision-audit, and recovery-observation records
are persisted in Feature 2 tables. These are new feature records, not changes
to operational data. Audit and recovery records are append-only through the
API. An approval means only that a human approved the recommendation for
monitoring; it does not execute a transfer, staffing change, or other
operational action.

## Scope and permissions

All routes are under `/api/v1/network-resilience`.

- `Admin` can select up to 12 existing hospitals for an assessment. With no
  explicit hospital list, the service uses all hospitals only when that scope
  is within the limit.
- `HospitalAdmin` can assess and manage recommendations for their assigned
  hospital only.
- `Doctor` and `Nurse` can read single-hospital assessments and recommendations
  for their assigned hospital. They cannot create assessments or record
  decisions.
- Other roles are denied.

There is no network-membership registry in the current data model. An
administrator-selected group is an analysis scope, not a configured hospital
network. The service does not infer geography, referral relationships, or
transport routes.

## Assessment inputs and interpretation

`POST /assessments` accepts a client-generated `idempotency_key`, an optional
hospital list for administrators, up to five scenario inputs, coordination
ranking weights, and occupancy thresholds. The weights are normalized before
ranking. Candidate rankings use relative potential bed capacity, exact
department-name overlap, and active staff counts; the inputs, weights, and
score components are returned for inspection.

Default occupancy thresholds are 80% for medium and 90% for high pressure.
Those are configurable operational guardrails, not learned clinical
thresholds. Existing Decision Support pressure signals are shown separately
from current observed occupancy.

The scenario defaults compare current-operation, +10% demand, and hypothetical
staffing-uplift cases. Scenario inputs are sensitivities only. They do not
reserve or assign actual staff or beds. Digital Twin results use the existing
baseline and service-time assumptions; they are simulated estimates rather
than clinical outcomes.

The existing demand forecast has a seven-day horizon and requires sufficient
historical activity. Decision Support additionally needs usable department
matching and workforce/Digital Twin inputs. Insufficient history or
inconsistent source data is shown as unavailable with the service's reason;
the system does not fabricate a forecast. The forecast does not expose
calibrated prediction intervals, so it must be treated as directional.
When Decision Support succeeds, the dashboard also shows the existing SHAP
global feature-importance values and the first forecast date's local feature
contributions; these explain patient-registration forecasts only. It also
plots the last 14 historical daily registrations against the existing
seven-day forecast and compares the recent seven-day average with the previous
seven-day average. This comparison is descriptive and is not a forecast
confidence interval.

Potential receiving capacity is derived from current available beds and
configured department capacity. It is not verified clinical capacity.
Department labels do not establish clinical compatibility, and the system has
no transport, staff-competency, patient-choice, receiving-acceptance, or
validated network data. Candidate options are review prompts only.

The service selects the latest running or paused simulation run for a hospital,
falling back to its latest completed run. Simulation data is read from
simulation-specific tables and is never combined with live operational
counts. Simulation monitoring can re-observe only the run captured by the
assessment.

## Recommendation lifecycle

Recommendations are created with a generated audit record. The supported
human-controlled sequence is:

1. `generated` → `under_review`
2. `under_review` → `approved` or `rejected`
3. `approved` → `monitoring` after the first monitoring observation
4. `monitoring` → `resolved` only after two qualifying recovery observations
   and an authorized user records a resolution reason.

Recommendations can be cancelled from generated, under-review, approved, or
monitoring states; cancellation is distinct from resolution and does not
assert that pressure recovered. Recommendations preserve their trigger source
and trigger baseline:

- Observed-pressure triggers use current observed operational occupancy
  compared with the recorded observed baseline.
- Model-pressure triggers use fresh Decision Support evidence compared with
  the recorded model severity baseline. If comparable model evidence is
  unavailable, the observation is recorded as unavailable and does not qualify.
- Combined triggers require both observed and model measurements to show low
  pressure below their respective recorded baselines in the same observation.
- Simulation-only observations are retained for audit but never count toward
  operational/model recovery.

Invalid state transitions return a conflict response. Review, decision, and
resolve requests require a reason and idempotency key. Monitor requests require
an idempotency key; their note is optional, with a generated audit reason used
when omitted. Monitoring snapshots preserve source evidence, comparisons,
actor, and note.

A qualifying observation must have comparable, timezone-aware evidence,
belong to the recommendation's target hospital, and classify as recovered
(current pressure is low and below its medium/high baseline). Two qualifying
observations must be separated by at least the configured minimum interval.
The default is 3,600 seconds (one hour); deployments may set
`SURGE_RECOVERY_MIN_INTERVAL_SECONDS` to another value of at least 60 seconds.
The lifecycle API exposes `required_observations` and
`minimum_interval_seconds`, plus eligibility state, qualifying count, next
eligible time, evidence source, and reason. Duplicate requests are idempotent.
Observations captured before a newer accepted observation,
observations with invalid/out-of-order times, and cross-hospital evidence
cannot qualify.

Recovery evidence is a monitoring comparison, not proof of causation or a
clinical outcome. Resolution remains a human decision: only an authorized
`Admin` or `HospitalAdmin` can confirm it with a non-empty reason, after the
recommendation reaches `monitoring` and the required evidence is verified.
Every observation and lifecycle decision remains in the audit history.

## API routes

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/assessments` | Create an idempotent assessment and its generated recommendations |
| `GET` | `/assessments` | List accessible assessment summaries |
| `GET` | `/assessments/{assessment_id}` | Retrieve a saved assessment and current recommendation statuses |
| `GET` | `/recommendations` | List accessible recommendations, optionally filtered by status or assessment |
| `GET` | `/recommendations/{recommendation_id}` | Read recommendation, decision audit, and recovery snapshots |
| `POST` | `/recommendations/{recommendation_id}/review` | Start human review |
| `POST` | `/recommendations/{recommendation_id}/decisions` | Approve, reject, or cancel with a reason |
| `POST` | `/recommendations/{recommendation_id}/monitor` | Capture trigger-matched operational, model, or combined evidence; simulation evidence is audit-only |
| `POST` | `/recommendations/{recommendation_id}/resolve` | Resolve after source-comparable, time-separated evidence and human confirmation |

## Deployment and database migration

The Feature 1 migration `3a4f8d2c61b7` was applied and verified on
`intellicarex_test` only. It must not be assumed to exist in any other
environment.

Feature 2 adds the unapplied Alembic revision
`f7c4a2d1906b_add_network_surge_resilience.py`, based on `3a4f8d2c61b7`. It
creates six additive tables for assessments, hospital scopes, recommendations,
recommendation scopes, decisions, and recovery snapshots. This implementation
does not execute that migration. Review and approve it separately for each
target database; do not point deployment commands at `intellicarex_dev` unless
separately authorized.

After separate approval for a specific environment, verify both the
application's configured database and the server-reported
`current_database()` before running the migration. From `backend`, the
revision-specific command is:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade f7c4a2d1906b
```

Verify `alembic current` and the six expected tables after the approved
deployment. Do not run this command as part of routine startup or against an
unverified database target.

The assessment endpoint performs forecasting, decision support, and scenario
comparison synchronously for each selected hospital. Scope is limited to 12
hospitals, but model training can still be CPU-intensive and may exceed
production request timeouts on larger or slower deployments. Monitor API
latency before rollout; durable background assessment jobs are not implemented.

## Validation and known limitations

No live network membership or validated service-compatibility data exists.
Forecast confidence is not calibrated, operational source freshness cannot be
established uniformly, and scenario outputs depend on existing Digital Twin
assumptions. The system recommends review and monitoring; it is not an
automated dispatch, transfer, staffing, or clinical-triage system.

Feature 2 tests and frontend checks should be run without PostgreSQL-writing
fixtures unless explicitly approved. The migration remains unapplied pending
separate approval.
