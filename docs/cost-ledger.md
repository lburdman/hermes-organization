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
