# Model Router

The Hermes Organization model router is deterministic and config-driven.

## CLI

- `hermes-org route providers`
- `hermes-org route models`
- `hermes-org route registries`
- `hermes-org route decide --request-file <path>` (or `--request`, or `--workflow/--task-type/--complexity/--risk/--budget`)
- `hermes-org route list` (optional `--project`, `--workflow`, `--provider`, `--limit N`, `--json`)
- `hermes-org route show <RUN-ID>`
- `hermes-org route explain <RUN-ID>`
- `hermes-org costs show <RUN-ID>`
- `hermes-org costs summary`

## Behavior

- Routing never calls a provider.
- A decision is persisted as a run artifact before any execution.
- `route explain` and `costs show` read the persisted run.
- `costs summary` aggregates persisted runs only.

## Operational notes

- OpenRouter stays disabled until credits are available.
- Unknown costs are preserved as unknown.
- JSON output is available with `--json` for scripting.
