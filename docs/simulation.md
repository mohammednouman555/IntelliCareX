# Multi-Hospital Simulation Engine

## Architecture and data boundaries

The simulation engine uses `simulation_configurations`, `simulation_runs`, and
`simulation_events` for configuration, run state, and the event queue.
Simulation-generated patients, appointments, bed states, admissions, and staff
shifts are stored in their corresponding `simulation_*` operation tables. Those
records are scoped to a hospital and simulation run. Handlers only read
operational departments, staff, and beds to validate references and baseline
bed availability; they do not update operational records. Each run snapshots
configuration settings, so later configuration edits cannot change an
existing run.

The base schema migration is
`backend/app/db/migrations/versions/977f471c17de_add_multi_hospital_simulation_tables.py`.
The additive migration
`backend/app/db/migrations/versions/3a4f8d2c61b7_simulation_replay_workload_workers.py`
adds run settings snapshots and workload cursors, event claim ownership,
worker heartbeats, and event action audit records. Revision `3a4f8d2c61b7`
was applied and verified on `intellicarex_test` only. This does not imply that
the migration has been applied to any other deployment database. Review and
explicitly approve migration execution separately for each environment.

## Event lifecycle and reliability

Events are validated, assigned a hospital-scoped idempotency key, and stored
with a simulated scheduled time. Workers advance persisted simulation clocks
and claim due events in scheduled-time, creation-time, then event-ID order. A
worker locks the run row while selecting an event; only one event per run may
be processing at a time. Other workers skip that locked run or leave its next
event pending, while continuing to process independent runs. The claim is
committed before the handler transaction; the handler re-locks the run and
revalidates the claim token before applying simulation-only changes. This
preserves order for eligible events within a run without holding the claim
transaction open during handler execution. Requeuing an old failed event
cannot undo later events that have already completed; retries are ordered with
the events that remain eligible.

Every failed attempt is retained in `simulation_event_actions`. Eligible
failed events can be requeued on running or paused runs; attempts and claim
metadata are reset atomically while the former error, attempt count, actor,
and reason remain auditable. Run-level row locking serializes handlers in one
simulation, including first-time simulated bed-state creation.

Workers register a unique identity and persist heartbeat, status, current
event, last successful event ID/time, and last error. Expired claims are recovered
only when the owning worker heartbeat is stale or no longer processing.
Per-claim tokens are revalidated after the run lock is acquired, preventing a
worker with an expired lease from continuing after another worker reclaimed
the event.

Runs complete when their simulated clock reaches the configured duration.
Pending events are cancelled on completion or explicit stop. Pausing saves
clock progress; resuming restores the checkpoint without counting paused wall
time.

## Workload generation and replay

Automatic generation is opt-in (`workload.enabled: true`) to preserve the
behavior of existing configurations that only schedule events manually. The
control center's new-configuration form enables it by default. Configuration
settings accept:

```json
{
  "random_seed": 42,
  "start_at": "2020-03-08T01:30:00-05:00",
  "workload": {
    "enabled": true,
    "arrival_interval_minutes": 30,
    "generation_horizon_minutes": 60,
    "emergency_probability": 0.1,
    "appointment_probability": 0.7,
    "admission_probability": 0.25,
    "appointment_lead_minutes": 30,
    "average_stay_minutes": 240,
    "shift_duration_minutes": 480,
    "shift_rest_minutes": 960
  }
}
```

Rates and probabilities are validated at configuration create/update. A seed
reproduces event choices for the same baseline data. The generator is
run-scoped, uses a persisted cursor and idempotency keys, and accounts for
active and pending arrivals against department capacity. Admission handlers
recheck capacity and simulated bed availability while holding the run lock.
Generated arrivals can schedule appointment booking/check-in, bed allocation,
admission/discharge, and recurring staff shifts. Generated operational records
are written only to simulation tables.

`start_at` is optional and must be a timezone-aware timestamp no later than
the current time. It defines simulated start; wall time is tracked separately
for clock advancement. Pause/resume excludes paused wall time, event scheduling
preserves simulated chronological ordering, and completion still occurs after
the configured simulated duration.

## API

All endpoints are under `/api/v1/simulation` and require a bearer access token.
`Admin` users can select any existing hospital. Other roles are limited to
their assigned hospital. `Admin` and `HospitalAdmin` can create or update
configurations, create and control runs, change speed, and schedule events.
`Doctor`, `Nurse`, and `Receptionist` can view simulation data for their
assigned hospital.

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/configurations` | Create a hospital configuration |
| `GET` | `/configurations?hospital_id=...` | List configurations, including inactive ones |
| `GET` | `/configurations/{configuration_id}?hospital_id=...` | Retrieve a configuration |
| `PATCH` | `/configurations/{configuration_id}?hospital_id=...` | Update settings or activate/deactivate |
| `POST` | `/runs?hospital_id=...` | Create a run from an active configuration |
| `GET` | `/runs?hospital_id=...` | List hospital runs |
| `GET` | `/runs/{run_id}?hospital_id=...` | Read run state and simulated time |
| `POST` | `/runs/{run_id}/start?hospital_id=...` | Start a pending run |
| `POST` | `/runs/{run_id}/pause?hospital_id=...` | Pause a running run |
| `POST` | `/runs/{run_id}/resume?hospital_id=...` | Resume a paused run |
| `POST` | `/runs/{run_id}/stop?hospital_id=...` | Stop a pending or active run |
| `PATCH` | `/runs/{run_id}/speed?hospital_id=...` | Change speed on a running or paused run |
| `POST` | `/runs/{run_id}/events?hospital_id=...` | Schedule a supported operation event |
| `GET` | `/runs/{run_id}/events?hospital_id=...` | Filter and page through event history |
| `GET` | `/runs/{run_id}/failed-events?hospital_id=...` | View failed events and retry details |
| `GET` | `/runs/{run_id}/events/{event_id}/actions?hospital_id=...` | Inspect failure and requeue audit history |
| `POST` | `/runs/{run_id}/events/{event_id}/requeue?hospital_id=...` | Requeue a failed event with a required reason |
| `GET` | `/overview?hospital_id=...` | Read configuration, run, event, and operation counts |
| `GET` | `/workers` | Admin-only worker heartbeat and health status |

Events accept exactly one of `scheduled_at` (timezone-aware ISO timestamp) or
`delay_seconds`, together with an `event_type`, an `idempotency_key`, and a
JSON-object `payload`. Supported event types are patient arrival, emergency
arrival, appointment booking/check-in, bed allocation, admission/discharge,
and staff shift start/end. Payload shape is validated before an event is
persisted; hospital, run, department, staff, bed, and patient relationships
are validated during processing. Scheduled event times must be timezone-aware,
not precede the current simulation clock, and fall before the configured run
completion time.

Configuration speeds are limited to greater than zero and at most 100×.
Duration is limited to 1–10,080 simulated minutes. Configuration `settings`
must be a JSON object. Workload is disabled when
`settings.workload.enabled` is omitted; see the example above for supported
parameters and replay options.

## Worker operations

The worker is not started automatically by the API, development server, or
tests. In separate PowerShell terminals, start the API and frontend from the
repository root:

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

```powershell
Set-Location frontend
npm run dev
```

From another terminal, start the worker manually:

```powershell
.\.venv\Scripts\python.exe -m app.services.simulation_worker_runner
```

Stop with Ctrl+C or a process termination signal. Available environment
settings are:

| Variable | Default | Meaning |
| --- | ---: | --- |
| `SIMULATION_POLL_INTERVAL_SECONDS` | `1.0` | Idle polling interval; must be positive |
| `SIMULATION_MAX_ATTEMPTS` | `3` | Maximum event processing attempts |
| `SIMULATION_EVENT_LEASE_SECONDS` | `300` | Time before a processing claim can be recovered |
| `SIMULATION_LOG_LEVEL` | `INFO` | Python logging level |

The admin-only `/workers` endpoint reports `healthy` when a worker heartbeat
is recent (within 30 seconds), otherwise `inactive`. The process manager should
monitor process liveness and logs, restart the worker after unexpected exit,
and allow graceful shutdown to finish the current event. The runner handles
SIGINT and SIGTERM by requesting shutdown; it finishes its current
`process_one()` call before stopping and then joins the heartbeat thread for
up to `max(1 second, lease_seconds / 3)`. There is no configured timeout for
an individual event handler, so set the supervisor's termination grace period
longer than the maximum expected handler/database operation plus that
heartbeat-thread join. If the process is forcibly terminated, its worker
heartbeat becomes stale and the event lease can be recovered after
`SIMULATION_EVENT_LEASE_SECONDS`. The default worker ID includes a per-process
UUID, so a restarted process registers a new worker record; the prior record
remains visible as inactive. The API does not supervise or restart workers.

## Simulation Control Center

After signing in, open **Simulation Control Center** from the Intelligence
navigation. Administrators can select hospitals and compare hospital activity;
hospital users see only their assigned hospital. Users with control permission
can create and activate/deactivate configurations, create runs, use lifecycle
controls, and adjust speed. The page polls run, overview, and event data every
five seconds and displays operation counts, simulated time, failed-event audit
history, and event history. Admins can inspect worker health. The configuration
JSON field controls workload generation and historical replay.

## Tests and database safety

Run the simulation test set from `backend`:

```powershell
.\.venv\Scripts\python.exe -m pytest `
  tests\unit\test_simulation_clock_service.py `
  tests\unit\test_simulation_api_access.py `
  tests\unit\test_simulation_repository_events.py `
  tests\unit\test_simulation_worker_ordering.py `
  tests\integration\test_simulation_events_postgres.py `
  tests\integration\test_simulation_handlers_postgres.py `
  tests\integration\test_simulation_lifecycle_postgres.py `
  tests\integration\test_simulation_worker_postgres.py -q
```

The PostgreSQL simulation integration tests verify that they connect to
`intellicarex_test` and run within rollback-only outer transactions. Tests
cover generated workflows/capacity, historical start time, retry audit,
abandoned claims, and competing workers' claims. They require the additive
migration above. The true two-connection worker test is skipped unless
`INTELLICAREX_RUN_CONCURRENCY_TESTS=1`; it creates and removes only its own
test rows with commits, so run it only after explicit approval. Do not run
migrations, seeds, resets, or tests with a different database target without
review and explicit approval.

## Known limitations

- Heartbeat and health state are available, but there is no metrics exporter or
  process supervisor.
- Historical replay starts from a configured timestamp but does not import
  historical hospital records.
