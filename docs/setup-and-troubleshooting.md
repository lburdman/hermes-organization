# Setup and Troubleshooting

This guide covers installing `hermes-org`, the static configuration files the owner edits, how to verify the setup, and the errors the code can raise.

- **Configuration** is static YAML in `config/` and `policies/`. It is edited by the owner and read by commands; no command writes to it.
- **Operation** is running `hermes-org` commands. Operation creates artifacts (spec workspaces, run records) but never changes configuration.

The full command reference lives in the README and is not repeated here.

## 1. Installation

Requirements: Python `>=3.11` (`requires-python` in `pyproject.toml`) and [uv](https://docs.astral.sh/uv/).

Runtime dependencies: `PyYAML`, `jsonschema`, `typer`, `rich`. The `dev` extra adds `pytest`, `ruff` and `mypy`.

```bash
uv sync --locked --extra dev
```

`--locked` fails instead of updating `uv.lock` if the lock file is out of date with `pyproject.toml`.

The package installs one console script, `hermes-org` (entry point `hermes_organization.cli:app`). Run it through uv:

```bash
uv run hermes-org --help
uv run hermes-org doctor
```

Run the test suite the same way CI does:

```bash
uv run --locked --extra dev pytest -q -rf
```

The tests read the real files in `config/` and `policies/`.

## 2. Configuration files (static, owner-edited)

All files are YAML mappings with a top-level `version: 1`.

| File | Purpose | Top-level keys | Read by |
| --- | --- | --- | --- |
| `config/providers.yaml` | Model providers (`openai`, `openrouter`, `anthropic`, `gemini`): enabled flag, status, purposes. Credentials are managed by Hermes and are not stored here. | `version`, `providers` | `doctor`; the routing commands (`ProviderRegistry`) |
| `config/models.yaml` | Model classes (`general_strong`, `coding_strong`, `reviewer_strong`, `routine`, `long_form`): provider, model, output-token limit, allowed task types. | `version`, `model_classes` | `doctor`; routing |
| `config/budgets.yaml` | Budget tiers (`low`, `medium`, `high`) with `unit_cost` and `max_monthly_usd`. | `version`, `budgets` | routing and cost ledger |
| `config/projects.yaml` | Registered projects (`hermes-organization`, `thesis-paper`): type, status, default team and model class, risk level, monthly budget, approval policy. | `version`, `projects` | `doctor`; `spec` commands |
| `config/workflows.yaml` | Workflows (`system_diagnostic`, `spec_factory`, `spec_executor`, `spec_auditor`, `thesis_to_paper`): model class, permission profile, enabled/status, required artifacts, supported states. | `version`, `workflows` | `doctor`; routing; `spec` commands |
| `policies/permissions.yaml` | Permission profiles (`read_only`, `spec_author`, `implementer`, `reviewer`) covering filesystem, git, network, messaging and financial access. | `version`, `permission_profiles` | `doctor` |
| `policies/approvals.yaml` | Approval classes (`automatic`, `reviewed`, `human_required`) and the mapping of actions to a class. | `version`, `approval_classes`, `actions` | `doctor` |

See [model-router.md](model-router.md) for how providers, model classes, workflows and budgets are combined into a routing decision, [cost-ledger.md](cost-ledger.md) for budget and cost semantics, and [spec-factory.md](spec-factory.md) for how projects and the `spec_factory` workflow are used.

### Where configuration is read from, and `HERMES_ORG_ROOT`

The YAML files are always loaded from the checkout that contains the installed package: `src/hermes_organization/config.py` computes its root from its own file location (`config/` and `policies/` next to `src/`). The working directory and `HERMES_ORG_ROOT` do **not** change which configuration files are read.

`HERMES_ORG_ROOT` (read in `src/hermes_organization/cli.py`) selects where **artifacts** go. If it is unset, the root is `.`, the current working directory. Under that root:

- `projects/<project-id>/specs/<spec-id>/` holds spec workspaces ([spec-factory.md](spec-factory.md)).
- `runtime/runs/` holds persisted routing runs, which `route show`, `route explain` and the `costs` commands read back ([cost-ledger.md](cost-ledger.md)).

Set it explicitly to keep artifacts in a stable place regardless of where you run the command:

```bash
export HERMES_ORG_ROOT=/path/to/hermes-organization
```

## 3. Verifying the setup (operation)

```bash
uv run hermes-org doctor
```

`doctor` loads all six configuration files and prints a Rich table titled **Hermes Organization Doctor** with columns `Area`, `Count` and `Status`. It checks these areas, in this order:

| Area | Counted key | File |
| --- | --- | --- |
| Providers | `providers` | `config/providers.yaml` |
| Model classes | `model_classes` | `config/models.yaml` |
| Projects | `projects` | `config/projects.yaml` |
| Workflows | `workflows` | `config/workflows.yaml` |
| Permission profiles | `permission_profiles` | `policies/permissions.yaml` |
| Approval classes | `approval_classes` | `policies/approvals.yaml` |

`Count` is the number of entries under that key. `Status` is `PASS` when the count is above zero and `EMPTY` when the key is missing or has no entries. With the shipped files this means 4 providers, 5 model classes, 2 projects, 5 workflows, 4 permission profiles and 3 approval classes, all `PASS`. These counts are derived from the shipped files; your table should match unless you have edited them.

Notes:

- `EMPTY` does not change the exit code. Only a `ConfigurationError` does.
- If a file is missing, is not valid YAML, or is not a mapping, `doctor` prints `Error: <message>` and exits with code `1`; no table is shown. See the next section.
- `doctor` does not check `config/budgets.yaml`.

## 4. Troubleshooting

### `Configuration file not found: <path>`

- **Cause:** one of the files listed in section 2 does not exist at the path shown. The path is inside the checkout that holds the installed package (see section 2).
- **Fix:** restore the file (for example `git checkout -- <file>`), or reinstall from a complete checkout.

### `Invalid YAML in <path>: <parser message>`

- **Cause:** the file cannot be parsed by `yaml.safe_load`. The parser message includes the line and column.
- **Fix:** correct the syntax at that location (indentation and unquoted special characters are the usual causes).

### `Expected a YAML mapping in <path>`

- **Cause:** the file parsed, but its top level is not a mapping. An empty file, a list or a scalar all trigger this.
- **Fix:** make the top level a mapping, such as `version: 1` followed by the file's main key.

### `Unknown workflow: <id>`

- **Cause:** a routing command was given a workflow id that is not a key under `workflows` in `config/workflows.yaml`.
- **Fix:** use one of the configured ids (`system_diagnostic`, `spec_factory`, `spec_executor`, `spec_auditor`, `thesis_to_paper`), or add the workflow to the file.

### `Unknown project: <id>`

- **Cause:** a `spec` command was given a project id that is not a key under `projects` in `config/projects.yaml`.
- **Fix:** use a registered id (`hermes-organization`, `thesis-paper`), or register the project in the file.

### `Workflow spec_factory is not configured`

- **Cause:** `config/workflows.yaml` has no `spec_factory` entry (or it is empty), so spec creation cannot run.
- **Fix:** restore the `spec_factory` workflow entry.

### `Unknown provider: <id>` and `Unknown model class: <id>`

- **Cause:** routing found a model class whose `provider` is not in `config/providers.yaml`, or a workflow whose `model_class` is not in `config/models.yaml`. These are raised as registry errors, not `ConfigurationError`.
- **Fix:** make the reference match a defined key, or add the missing entry.

### `Unknown run: <run-id>` and `Unknown spec: <spec-id>`

- **Cause:** the run or spec was not found under the current artifact root (`runtime/runs/` or `projects/*/specs/`).
- **Fix:** see the next entry. This is usually the wrong root rather than a missing artifact.

### `Error: run <run-id> is unreadable: <reason>` and `Warning: skipping unreadable run <run-id>: <reason>`

- **Cause:** the run directory under `runtime/runs/` is damaged: a truncated or invalid JSON file, a missing file (`artifact.json`, `request.json`, `routing-decision.json`, `costs.json`, `events.jsonl`), an empty directory, a missing `run_id`, or a cost amount that is not a finite number.
- **Behavior:** `route show`, `route explain` and `costs show` exit with 1 for that run. `costs summary` and `route list` skip it and keep working; `costs summary` lists it under `unreadable_runs` in `--json` output and warns on stderr in text mode. Damaged runs are never counted as zero or unknown cost.
- **Fix:** restore the missing or truncated file from a backup, or move the run directory out of `runtime/runs/` once you no longer need it. Nothing is deleted automatically.

### Artifacts missing or created in the wrong place

- **Cause:** `HERMES_ORG_ROOT` is unset, so the root defaults to the current working directory. Specs and runs created from one directory are not found from another, and new `projects/` and `runtime/` directories appear wherever the command was run.
- **Fix:** run from the same directory each time, or export `HERMES_ORG_ROOT` as shown in section 2. Configuration loading is not affected by this setting.

### `uv sync --locked` fails

- **Cause:** `uv.lock` no longer matches `pyproject.toml`.
- **Fix:** do not edit the lock file by hand. Ask the owner of the dependency change to update `uv.lock` and commit it.
