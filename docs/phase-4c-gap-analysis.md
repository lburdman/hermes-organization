# Phase 4C Gap Analysis

## Verified failures

### 1. `hermes-org route decide --request-file ...`
Root cause: the CLI only exposed routing-parameter options and did not accept a request file path. The command path also did not persist a run directory.

### 2. `hermes-org costs summary`
Root cause: the command still behaved like a one-off routing/cost calculation and required routing arguments instead of aggregating persisted runs.

### 3. `route explain RUN-ID`
Root cause: explanation logic was tied to recomputing routing inputs rather than reading a persisted run by ID.

### 4. `costs show RUN-ID`
Root cause: cost inspection was not implemented as a persisted-run lookup.

### 5. Traceability filename mismatch
Root cause: the repository had `docs/phase-4b-traceability.md` instead of the canonical `docs/phase-4-traceability.md`.

## Fix plan

- Add request-file and JSON request parsing for `route decide`.
- Persist run artifacts under `runtime/runs/<RUN-ID>/`.
- Make `route explain` and `costs show` read persisted run data.
- Make `costs summary` aggregate persisted runs without routing flags.
- Create the canonical traceability file.
- Add subprocess-based regression tests that exercise the public CLI.
