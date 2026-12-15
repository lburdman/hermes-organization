# CLI friction audit

Audit of the main `hermes-org` command flow (`doctor`, `route *`, `costs *`,
`spec *`), based on reading `src/hermes_organization/cli.py` against the
current README. This is a **list of actionable changes only**: no behaviour was
changed by this audit. Items are ordered by value; each names the command, the
friction and the proposed fix.

Note: the task referenced `Next_Session_Prompt.md`, which does not exist in the
repository, so the scope was taken from the task description.

## High value (errors and silent failures)

1. **DONE** — `route decide` (inline and `--request`/`--request-file`) now
   prints `Error: ...` and exits 1 on `ConfigurationError`/`RegistryError`.
   Original finding: **`route decide` with an unknown workflow ends in a traceback.**
   `DeterministicRouter.route` raises `ConfigurationError`, which `route_decide`
   does not catch (unlike `spec *`). Fix: catch `ConfigurationError` and
   `RegistryError`, call `_print_error`, exit 1.
2. **DONE** — a malformed, non-object, missing or unreadable request file now
   fails with a `typer.BadParameter` naming the file path (exit 2). Original
   finding: **`route decide --request-file` with malformed JSON ends in a traceback**
   (`json.JSONDecodeError` / missing file in `_request_payload_from_file`).
   Fix: convert to `typer.BadParameter` with the file path.
3. **DONE** — `spec path` uses the same handler as the other spec commands
   (`Error: Unknown spec: <id>`, exit 1). Original finding: **`spec path` does not handle unknown specs.** `_find_spec_dir` raises
   `FileNotFoundError` outside any `try`, so users see a traceback while every
   other `spec` command prints `Error: Unknown spec`. Fix: same handler as the
   other commands.
4. **DONE** — `route decide --project X` records `project_id` in the request
   of inline runs (a `--project` that differs from a request's `project_id` is
   a `BadParameter`). Original finding: **Inline `route decide` runs cannot be attributed to a project.** Inline
   flags have no `--project`, so `request.project_id` is absent and
   `costs summary --project X` never matches those runs (they show as
   `project_breakdown: {"None": n}`). Fix: add `--project` to `route decide`
   (and keep `project_id` required only for `--request`/`--request-file`).

## Medium value (inconsistencies)

5. **DONE** — `route show|registries` and `spec list|show|validate` now accept
   `--json` (default output unchanged; `route show` and `spec validate` stay
   JSON-only). Original finding: **`--json` is available only on some commands.** `route decide|explain|
   providers|models`, `costs show|summary` have it; `route show`,
   `route registries`, `spec list|show|validate` do not. `route show` and
   `spec validate` always print JSON, `spec list|show` always print tables.
   Fix: give every read command `--json`; make the default (table vs JSON)
   consistent per command family.
6. **DONE** — text mode also prints `routing_status`, `execution_status`,
   `provider_called: false` and `artifact_path`. Original finding: **Human output of `route decide` omits what the JSON has.** Text mode prints
   run id, provider, model class and name but not `artifact_path`,
   `routing_status`/`execution_status` or that no provider was called, which is
   the key fact of the phase-4 contract. Fix: print those lines.
7. **DONE** — `spec transition|approve|reject` print `<id>: <old> -> <new>`.
   Original finding: **State-changing `spec` commands are silent.** `spec transition|approve|
   reject` print nothing on success while `spec create` prints the id. Fix:
   print one confirmation line (`<id>: <old> -> <new>`).
8. **DONE** — `spec approve|reject` accept `--actor` as an alias of
   `--approver` (both still work). Original finding: **Actor option naming differs:** `spec create --created-by`, `spec
   transition --actor`, `spec approve|reject --approver`. Fix: document the
   mapping in the README table (cheap) or accept `--actor` as an alias.
9. **DONE** — an id found in several projects now fails with an error listing
   the projects and asking for `--project`. Original finding: **Project resolution is inconsistent.** `--project` is optional on spec
   commands and resolved by scanning every project; `spec approve` for an id
   that exists in two projects silently takes the first match. Fix: error on
   ambiguity and tell the user to pass `--project`.
10. **DONE** — `doctor` prints `Root: <path>` and states that
    config is read from the packaged dirs; `route decide` text output now
    prints the resolved root too (`--json` output is unchanged). Original finding: **`HERMES_ORG_ROOT` is honoured by `route`, `costs` and `spec` but not by
    `doctor`,** which always loads the packaged config. A user who sets the
    variable gets no hint which root was used. Fix: print the resolved root in
    `doctor` and in `route decide` output.

## Low value (cleanup)

11. **Hard-coded placeholders in routing output.** `budget_evaluation` is
    always `within_budget`, `rejected_candidates` always `[]`, and
    `route models` reports `fallback_classes: []`. Either compute them or
    label them `not_evaluated` so `route explain` does not imply a check ran.
12. **DONE** — `SpecFactoryService.load_metadata` is now public and the CLI
    uses it. Original finding: **CLI reaches into private service API**
    (`service._load_metadata` in six commands).
13. **DONE** — the inline and request paths of `route decide` now share
    `_decision_dict` and `_not_started_cost`. Going through `_route_from_request`
    would have changed saved artifacts (it requires extra request keys and
    records ledger-shaped costs), so the shared helpers were extracted
    instead. Original finding: **Duplicated payload construction** between
    inline and request paths of `route decide`.

## Suggested order

Do 1–3 first (small, no design decisions), then 4 and 6–7, then the
`--json` consistency work in 5. Items 8–13 can follow independently.
