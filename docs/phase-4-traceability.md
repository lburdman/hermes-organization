# Phase 4 Traceability

## Requirement mapping

| Requirement / acceptance reference | Implementation file(s) | Test file(s) | Validation command | Status | Notes |
|---|---|---|---|---|---|
| `route decide --request-file` accepts YAML/JSON request files | `src/hermes_organization/cli.py`, `src/hermes_organization/artifacts.py` | `tests/test_cli_routing.py` | `hermes-org route decide --request-file ... --json` | implemented | Persists a run directory and returns JSON output. |
| Persisted run artifacts contain request, routing decision, costs, and events | `src/hermes_organization/artifacts.py`, `src/hermes_organization/cli.py` | `tests/test_artifacts.py`, `tests/test_cli_routing.py` | `test -f runtime/runs/<RUN-ID>/{artifact.json,request.json,routing-decision.json,costs.json,events.jsonl}` | implemented | Artifacts are written to `runtime/runs/<RUN-ID>/`. |
| `route explain RUN-ID` reads persisted data | `src/hermes_organization/cli.py`, `src/hermes_organization/artifacts.py` | `tests/test_cli_routing.py` | `hermes-org route explain <RUN-ID> --json` | implemented | Explanation is loaded from disk; no reroute occurs. |
| `costs show RUN-ID` reads persisted cost data | `src/hermes_organization/cli.py`, `src/hermes_organization/artifacts.py` | `tests/test_cli_routing.py` | `hermes-org costs show <RUN-ID> --json` | implemented | Distinguishes estimated vs actual cost. |
| `costs summary` aggregates persisted runs without routing args | `src/hermes_organization/cli.py`, `src/hermes_organization/artifacts.py` | `tests/test_cli_routing.py` | `hermes-org costs summary --json` | implemented | Aggregates the persisted run directory. |
| `route list` lists persisted runs, newest first, with `--project`, `--workflow`, `--provider`, `--limit` filters | `src/hermes_organization/cli.py`, `src/hermes_organization/artifacts.py` | `tests/test_cli_routing.py` | `hermes-org route list --json` | implemented | Tests cover ordering, each filter, `--limit`, `--json`, markup escaping and a missing runs directory. |
| `route show RUN-ID` prints the persisted routing decision | `src/hermes_organization/cli.py`, `src/hermes_organization/artifacts.py` | none | `hermes-org route show <RUN-ID>` | implemented | No test invokes `route show`; only the artifact store round trip is covered (`tests/test_artifacts.py`). |
| `route providers` lists providers from the registry | `src/hermes_organization/cli.py`, `src/hermes_organization/routing.py` | `tests/test_cli_routing.py`, `tests/test_routing.py` | `hermes-org route providers --json` | implemented | CLI tests check the output contains `openai`; `tests/test_routing.py` covers `ProviderRegistry` loading. |
| `route models` lists model classes from the registry | `src/hermes_organization/cli.py`, `src/hermes_organization/routing.py` | `tests/test_cli_routing.py`, `tests/test_routing.py` | `hermes-org route models --json` | implemented | CLI test checks the `Models` table title; `tests/test_routing.py` covers `ModelRegistry` loading. |
| `route registries` lists providers and model classes together | `src/hermes_organization/cli.py`, `src/hermes_organization/routing.py` | none (registry loading only in `tests/test_routing.py`) | `hermes-org route registries` | implemented | No test invokes the `route registries` command itself. |
| `route decide` with inline flags (no request file) | `src/hermes_organization/cli.py` | `tests/test_cli_routing.py` | `hermes-org route decide --workflow <id> --task-type <t> --complexity <c> --risk <r> --budget <b>` | implemented | Also persists a run; `--request` accepts a JSON object or plain text. |
| `costs summary` filters by `--project`, `--provider`, `--workflow` | `src/hermes_organization/cli.py` | none | `hermes-org costs summary --project <id> --json` | implemented | Unfiltered summary is tested; the filter options have no test. |
| OpenRouter stays disabled | `config/providers.yaml` | `tests/test_config.py` | `hermes-org route providers` | implemented | No credential values are printed. `tests/test_cli_routing.py` only checks the providers command runs. |

## Acceptance evidence

- `pytest -q tests/test_artifacts.py tests/test_cli_routing.py` passes.
- Subprocess CLI coverage exercises the installed CLI through `python -m hermes_organization.cli`.
- The canonical acceptance output is captured in `docs/phase-4c-acceptance-output.txt`.

## Notes

- This document is canonical for Phase 4.
- The older `docs/phase-4b-traceability.md` is preserved for history only.
- Unknown or estimated pricing is not treated as a real provider charge.
