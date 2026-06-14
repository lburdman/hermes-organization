# Phase 3 Initial Assessment

Date: 2026-06-13

## Current working components

- `hermes-org doctor` runs successfully and reports configuration counts for providers, model classes, projects, workflows, permission profiles, and approval classes.
- `hermes-org list-projects` and `hermes-org list-workflows` already exist as CLI commands.
- Configuration loading works through `src/hermes_organization/config.py`.
- The repository already contains the expected high-level configuration folders: `config/`, `policies/`, `runtime/`, `src/hermes_organization/`, `tests/`.
- Baseline tests in `tests/test_config.py` pass.

## Broken or missing components

- There is no spec management package yet.
- No `spec create`, `spec list`, `spec show`, `spec validate`, `spec path`, `spec transition`, `spec approve`, or `spec reject` CLI commands exist.
- No spec metadata schema exists.
- No spec templates exist under `templates/spec-factory/`.
- No lifecycle state machine or transition history exists.
- No validation report generation exists.
- `config/workflows.yaml` marks `spec_factory` as disabled and planned, so Phase 3 requires updating it.
- `README.md` is empty.
- No documentation exists for the spec factory lifecycle or CLI usage.

## Existing architecture

- The project is a small Python package installed as `hermes-org`.
- CLI is implemented with Typer in `src/hermes_organization/cli.py`.
- YAML configuration loading is centralized in `src/hermes_organization/config.py`.
- The repository uses `PyYAML`, `jsonschema`, `typer`, and `rich`.
- Existing configuration data is organized into `config/` and `policies/` with top-level YAML files.

## Files likely requiring changes

- `src/hermes_organization/cli.py`
- `src/hermes_organization/config.py`
- new `src/hermes_organization/specs/` package
- `config/workflows.yaml`
- `templates/spec-factory/` files
- `schemas/spec-metadata.schema.json`
- `docs/spec-factory.md`
- `docs/spec-lifecycle.md`
- `docs/phase-3-result.md`
- `README.md`
- tests under `tests/`

## Implementation plan

1. Add a formal specification metadata schema and validation helpers.
2. Implement deterministic spec identifiers, slug normalization, safe paths, rendering, storage, and validation.
3. Add explicit spec lifecycle state machine and append-only history.
4. Extend the CLI with the required spec commands.
5. Update workflow configuration to enable `spec_factory` as implemented.
6. Add documentation and the external skill update proposal file if needed.
7. Create a real specification for the model-router request and move it to `ready_for_approval` only.
8. Verify with tests, ruff, and the required CLI commands.

## Risks

- YAML and JSON schema drift could make generated metadata invalid if the schema and rendering are not kept in sync.
- Safe path handling is critical because specs are written to disk; path traversal must be prevented.
- State-transition enforcement must be strict enough to prevent accidental approval.
- Existing CLI behavior must remain intact while adding a nested `spec` command group.
- The repository currently has no spec templates, so placeholder quality must be good enough for non-LLM use.

## Assumptions

- Project spec directories live under `projects/<project-id>/specs/` inside this repository.
- `config/workflows.yaml` is the source of truth for workflow version, model class, permission profile, and enabled/status values.
- Human approval is required for the `approved` state and should be recorded in metadata/history.
- The first implementation can use conservative placeholders for unknown research and open questions.
- The existing `hermes-org` CLI and configuration loader are stable enough to extend rather than replace.
