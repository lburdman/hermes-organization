# Phase 4B Traceability

## Scope
- Preserve the deterministic router already implemented in `src/hermes_organization/routing.py`.
- Expose the routing surface through CLI commands for providers, models, deterministic decision output, and explanation output.
- Add a budget/cost summary view without introducing provider calls or OpenRouter enablement.
- Keep validation grounded in the existing registry/config files.

## Implementation mapping
- `route providers` -> provider registry listing from `ProviderRegistry`
- `route models` -> model registry listing from `ModelRegistry`
- `route decide` -> deterministic route decision JSON from `DeterministicRouter.route()`
- `route explain` -> route explanation JSON from `DeterministicRouter.explain()`
- `costs summary` -> cost record summary derived from `CostLedger.record()`

## Constraints preserved
- OpenRouter remains disabled in `config/providers.yaml`.
- Routing remains deterministic and config-driven.
- No provider API calls were added.
- Existing `route show`, `route registries`, and `costs show` commands remain available.

## Verification
- CLI tests cover the new command surface.
- Existing routing tests continue to assert provider/model registry loading and deterministic selection.
- Existing cost ledger behavior remains unchanged.
