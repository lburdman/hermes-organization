# Phase 4B Traceability

> Historical document. `docs/phase-4-traceability.md` is canonical for Phase 4.
> Statements below that differ from the current CLI are marked as superseded by Phase 4C.

## Scope
- Preserve the deterministic router already implemented in `src/hermes_organization/routing.py`.
- Expose the routing surface through CLI commands for providers, models, deterministic decision output, and explanation output.
- Add a budget/cost summary view without introducing provider calls or OpenRouter enablement.
- Keep validation grounded in the existing registry/config files.

## Implementation mapping
- `route providers` -> provider registry listing from `ProviderRegistry`
- `route models` -> model registry listing from `ModelRegistry`
- `route decide` -> deterministic route decision from `DeterministicRouter.route()`; since Phase 4C it also persists a run under `runtime/runs/<RUN-ID>/`
- `route explain` -> superseded by Phase 4C: it reads the persisted run for `<RUN-ID>` and does not call `DeterministicRouter.explain()`
- `costs summary` -> superseded by Phase 4C: it aggregates persisted runs (optional `--project`, `--provider`, `--workflow`) and is not derived from `CostLedger.record()`

## Constraints preserved
- OpenRouter remains disabled in `config/providers.yaml`.
- Routing remains deterministic and config-driven.
- No provider API calls were added.
- Existing `route show` and `route registries` commands remain available.
- `costs show` was changed in Phase 4C: it now takes `<RUN-ID>` and reads the persisted cost data of that run.

## Verification
- CLI tests cover the new command surface.
- Existing routing tests continue to assert provider/model registry loading and deterministic selection.
- `CostLedger` in `routing.py` is still used by `route decide --request-file` to build the initial cost record, whose estimated and actual costs are then set to unknown (`null`).
