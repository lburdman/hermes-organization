# Hermes Organization

Hermes Organization provides the external organization and workflow layer for Hermes Agent.

## Added in Phase 4

- Provider and model registries loaded from `config/providers.yaml` and `config/models.yaml`
- Deterministic routing via `hermes-org route show`
- Cost ledger summary via `hermes-org costs show`
- Run artifacts for routing and cost results
- Budget configuration in `config/budgets.yaml`

## CLI

- `hermes-org doctor`
- `hermes-org route show --workflow ... --task-type ... --complexity ... --risk ... --budget ...`
- `hermes-org costs show --workflow ... --task-type ... --complexity ... --risk ... --budget ... --prompt-tokens ... --completion-tokens ...`
- Existing `hermes-org spec` commands remain available
