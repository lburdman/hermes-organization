# Hermes Organization

Hermes Organization provides the external organization and workflow layer for Hermes Agent.

## Added in Phase 4

- Provider and model registries loaded from `config/providers.yaml` and `config/models.yaml`
- Deterministic routing via `hermes-org route decide` (inspect results with `hermes-org route show` / `hermes-org route explain`)
- Cost ledger inspection via `hermes-org costs show` and `hermes-org costs summary`
- Run artifacts for routing and cost results, persisted under `runtime/runs/<RUN-ID>/`
- Budget configuration in `config/budgets.yaml`

## CLI

Run `hermes-org --help` (or `hermes-org <group> --help`) for the full option list. Commands read configuration from `config/` and persist data under the directory named by the `HERMES_ORG_ROOT` environment variable (default: the current directory), so run them from the repository root or set `HERMES_ORG_ROOT`.

Routing never calls a provider: `route decide` only records a decision (`execution_status: not_started`, `provider_called: false`, costs `null`).

### Health

- `hermes-org doctor` — validate the organization config and print a count of providers, model classes, projects, workflows, permission profiles and approval classes. Precondition: valid files in `config/`; exits with code 1 on a configuration error. `--json` prints the same counts as JSON (`{"root": ..., "config_dir": ..., "checks": [...]}`). It also prints the resolved `HERMES_ORG_ROOT` (where runs and specs are stored) and the packaged `config_dir` it validated.

Every read command (`doctor`, `route list|show|explain|providers|models|registries`, `costs show|summary`, `spec list|show|validate|history|path`) accepts `--json` for plain machine-readable JSON. Defaults per family: `route show`, `route explain`, `costs *` and `spec validate` print JSON; `doctor`, `route list|providers|models|registries` and `spec list|show` print tables; `spec path` prints the bare path.

### Routing

- `hermes-org route decide` — make a deterministic routing decision and persist it as a new run (prints `run_id`). Provide **either** all of `--workflow`, `--task-type`, `--complexity`, `--risk`, `--budget` **or** a request via `--request` (a JSON object string, or plain text) / `--request-file PATH` (`.json`, otherwise YAML). A request must contain the keys `project_id`, `workflow_id`, `task_type`, `complexity`, `risk`, `privacy`, `context_size`, `required_tools`, `budget_usd`, `fallback_allowed`. Add `--json` for machine-readable output (including `artifact_path`). Precondition: valid routing config in `config/`; fails if neither form is fully supplied. Writes `runtime/runs/<RUN-ID>/`.
- `hermes-org route list` — list the persisted runs as a table (`run_id`, `created_at`, `workflow`, `project`, `provider`, `model_class`), newest first. Optional filters `--project`, `--workflow`, `--provider` (same as `costs summary`) and `--limit N`; `--json` prints a list of objects with those fields. With no runs it prints an empty table and exits with code 0.
- `hermes-org route show RUN-ID` — print the persisted routing decision for a run. Precondition: the run exists under `runtime/runs/<RUN-ID>/` (created by `route decide`); otherwise `Unknown run` and exit code 1.
- `hermes-org route explain RUN-ID` — show the request, selected route, rejected candidates, budget evaluation, fallback policy and cost status of a run (`--json` for plain JSON). Precondition: same persisted run as `route show`.
- `hermes-org route providers` — list registered providers with enabled/configured state, eligibility and capabilities (`--json` available). Precondition: `config/providers.yaml`.
- `hermes-org route models` — list model classes with provider, model, enabled state and allowed task types (`--json` available). Precondition: `config/models.yaml`.
- `hermes-org route registries` — combined table of providers and model classes. Precondition: `config/providers.yaml` and `config/models.yaml`.

### Costs

- `hermes-org costs show RUN-ID` — show the cost record of one run: execution status, whether a provider was called, estimated/actual cost (`--json` available). Precondition: the run was persisted earlier by `route decide`; otherwise `Unknown run` and exit code 1.
- `hermes-org costs summary` — aggregate all persisted runs under `runtime/runs/` (counts, cost totals, provider / model class / project / workflow breakdowns, first and last timestamps). Optional filters `--project`, `--provider`, `--workflow`; `--json` available. Precondition: none strictly (with no runs the totals are zero), but it only sees runs created by `route decide`. `--project` matches the `project_id` of the run's request, which only exists for runs decided with `--request`/`--request-file`.

### Specifications

Spec commands operate on specs stored under `projects/<project>/specs/<SPEC-ID>/` in `HERMES_ORG_ROOT`. Where a command accepts `--project` it is optional and narrows the lookup; without it every project is searched.

- `hermes-org spec create --project PROJECT --title TITLE (--request TEXT | --request-file PATH)` — create a spec and print its ID. Exactly one of `--request` / `--request-file` is required; `--created-by` (alias `--actor`) defaults to `human`. Precondition: `PROJECT` is defined in `config/projects.yaml`.
- `hermes-org spec list [--project PROJECT] [--status STATE ...]` — table of specs with ID, project, title, status, last update (`updated_at`) and path, sorted by project and then spec ID (the JSON output has the same fields and order). `--status` is repeatable (a spec matches if it is in any of the given states); each value must be a spec state (`draft`, `researching`, `under_review`, `changes_requested`, `ready_for_approval`, `approved`, `rejected`, `superseded`), otherwise it is a usage error listing the valid states. A spec whose `metadata.yaml` cannot be read is listed with status `unreadable` (empty title and `updated_at`) instead of aborting the listing; it is hidden when `--status` is given. Precondition: none (an empty table is printed when there are no specs).
- `hermes-org spec show SPEC-ID [--project PROJECT]` — show metadata, status and validation result of a spec. Precondition: the spec exists.
- `hermes-org spec validate SPEC-ID [--project PROJECT]` — validate a spec and print the result as JSON; exit code 1 if invalid. Precondition: the spec exists.
- `hermes-org spec transition SPEC-ID --to STATE [--project PROJECT] [--actor ACTOR] [--note NOTE]` — move a spec to another lifecycle state (`--actor` defaults to `human`). Preconditions: the spec exists and `STATE` is an allowed transition from its current state; otherwise an error and exit code 1.
- `hermes-org spec approve SPEC-ID --approver NAME [--note NOTE] [--project PROJECT]` — approve a spec (`--actor` is an alias of `--approver`). If the ID exists in several projects, `--project` is required. Preconditions: the spec exists and its status is `ready_for_approval`.
- `hermes-org spec reject SPEC-ID --approver NAME [--note NOTE] [--project PROJECT]` — reject a spec. Preconditions: the spec exists and its status is `ready_for_approval`, `under_review` or `changes_requested`.
- `hermes-org spec history SPEC-ID [--project PROJECT] [--json]` — show the transitions recorded in the spec's `state-history.jsonl` as a table (date, state, actor, note) in chronological order; `--json` prints the stored entries as a list. A spec with no history prints an empty table. Preconditions: the spec exists (otherwise `Unknown spec` and exit code 1; `--project` is required if the ID exists in several projects); a line that is not a valid JSON object is reported with its line number and exit code 1.
- `hermes-org spec path SPEC-ID [--project PROJECT]` — print the absolute directory of a spec. Precondition: the spec exists.

### Phase 4 documents

The command lists in this README, in `docs/phase-4-result.md` and in `docs/phase-4-traceability.md` must stay in sync with the registered `route` and `costs` commands; `tests/test_readme_commands.py` checks this.

- [Phase 4 result](docs/phase-4-result.md) — command surface and constraints.
- [Phase 4 traceability](docs/phase-4-traceability.md) — canonical requirement-to-test mapping.
- [Phase 4B traceability](docs/phase-4b-traceability.md) — historical only; superseded by the canonical document where they differ.
- [CLI friction audit](docs/cli-friction-audit.md) — short list of proposed command-flow improvements (not yet implemented).

### Example: route, explain and account for a run

```bash
# 1. Record a routing decision; note the run_id in the output (run-xxxxxxxxxxxx)
hermes-org route decide --workflow spec_factory --task-type implementation \
  --complexity complex --risk medium --budget medium --json

# 2. Explain why that route was chosen (uses runtime/runs/<RUN-ID>/)
hermes-org route explain run-xxxxxxxxxxxx

# 3. Inspect the cost record of that run
hermes-org costs show run-xxxxxxxxxxxx

# 4. Aggregate every persisted run, optionally filtered
hermes-org costs summary --workflow spec_factory --json
```
