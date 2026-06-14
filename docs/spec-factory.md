# Hermes Organization

Hermes Organization provides the external workflow layer for Hermes Agent.

## Features

- `hermes-org doctor`
- `hermes-org list-projects`
- `hermes-org list-workflows`
- `hermes-org spec create`
- `hermes-org spec list`
- `hermes-org spec show`
- `hermes-org spec validate`
- `hermes-org spec transition`
- `hermes-org spec approve`
- `hermes-org spec reject`
- `hermes-org spec path`

## Spec Factory

The Spec Factory turns a natural-language request into a structured specification workspace under `projects/<project-id>/specs/<spec-id>/`.

The workflow is intentionally conservative:

- it creates documentation and validation artifacts only;
- it does not implement code;
- it does not auto-approve specs;
- it stops at `ready_for_approval` unless a human explicitly approves.

## Usage

Create a spec from inline request text:

```bash
hermes-org spec create \
  --project hermes-organization \
  --title "Model routing by complexity, risk and cost" \
  --request "Create a configurable model router..."
```

Create from a file:

```bash
hermes-org spec create \
  --project hermes-organization \
  --title "Model router" \
  --request-file ./request.md
```

Inspect a spec:

```bash
hermes-org spec show SPEC-YYYYMMDD-001-model-router
```

Validate a spec:

```bash
hermes-org spec validate SPEC-YYYYMMDD-001-model-router
```

Move between lifecycle states with `spec transition`, approve only with `spec approve`, and print the filesystem path with `spec path`.

## Directory layout

- `config/` — project and workflow configuration
- `policies/` — approval and permission profiles
- `schemas/` — JSON schemas for metadata validation
- `templates/spec-factory/` — canonical markdown templates
- `projects/<project-id>/specs/<spec-id>/` — generated spec workspaces
- `docs/` — lifecycle and implementation notes

## How Hermes should use it

1. Run `hermes-org doctor`.
2. Verify the target project exists.
3. Create the specification with `hermes-org spec create`.
4. Review and refine the spec artifacts.
5. Validate the spec.
6. Move it through lifecycle states only as needed.
7. Stop at `ready_for_approval` unless a human approves.
8. Never implement code during Spec Factory.
