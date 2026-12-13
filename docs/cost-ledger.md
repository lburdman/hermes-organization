# Cost Ledger

The cost ledger summarizes persisted routing runs.

## What it tracks

- routing decisions
- execution status
- provider call status
- estimated cost
- actual cost
- project, workflow, provider, and model breakdowns

## What it does not do

- It does not charge a provider.
- It does not infer missing pricing.
- It does not convert unknown cost to zero.

## CLI

- `hermes-org costs show <RUN-ID>`
- `hermes-org costs summary` (optional `--project`, `--provider`, `--workflow`)
- `hermes-org costs summary --json`

## Damaged runs

A run directory that cannot be read (truncated or invalid JSON, a missing file such as `costs.json`, an empty directory, a missing `run_id`, or a non-numeric or non-finite cost amount) never aborts the summary:

- `costs summary` aggregates only the readable runs. Damaged runs are not counted as zero cost nor as unknown cost; they are simply excluded.
- The JSON output lists them in `unreadable_runs` (also under `summary`) as `{"run_id": ..., "reason": ...}`. In text mode, a `Warning: skipping unreadable run <id>: <reason>` line per run goes to stderr. These runs are reported regardless of the `--project`, `--provider` and `--workflow` filters, since their contents cannot be filtered.
- `costs show`, `route show` and `route explain` on a damaged run print `Error: run <id> is unreadable: <reason>` and exit with 1.
- Run files are written atomically (temporary file plus `os.replace`), so new runs are not left half-written.
