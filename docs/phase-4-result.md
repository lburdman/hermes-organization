# Phase 4 Result

Phase 4 implements deterministic routing, persisted run artifacts, run explanation, and cost aggregation without calling model providers.

Phase 4C closes the CLI semantics gap by making `route decide`, `route explain`, `costs show`, and `costs summary` operate on persisted run data.

## Command surface

- `hermes-org route list` (optional `--project`, `--workflow`, `--provider`, `--limit N`; newest first)
- `hermes-org route show <RUN-ID>`
- `hermes-org route decide` (`--request-file`, `--request`, or `--workflow/--task-type/--complexity/--risk/--budget`; persists `runtime/runs/<RUN-ID>/`)
- `hermes-org route explain <RUN-ID>`
- `hermes-org route providers`
- `hermes-org route models`
- `hermes-org route registries`
- `hermes-org costs show <RUN-ID>`
- `hermes-org costs summary` (optional `--project`, `--provider`, `--workflow`)

## Related documents

- [Phase 4 traceability](phase-4-traceability.md) (canonical)
- [Phase 4B traceability](phase-4b-traceability.md) (historical only)
- [Phase 4C gap analysis](phase-4c-gap-analysis.md)

Key constraints preserved:
- OpenRouter remains disabled.
- No provider API calls are made during routing.
- Unknown pricing is kept unknown rather than converted to zero.
- The working deterministic router remains unchanged in design.
