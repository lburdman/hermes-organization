# Spec Lifecycle

## States

- `draft`
- `researching`
- `under_review`
- `changes_requested`
- `ready_for_approval`
- `approved`
- `rejected`
- `superseded`

## Allowed transitions

- `draft` → `researching`
- `researching` → `under_review`
- `under_review` → `changes_requested`
- `under_review` → `ready_for_approval`
- `changes_requested` → `researching`
- `changes_requested` → `under_review`
- `ready_for_approval` → `approved`
- `ready_for_approval` → `changes_requested`
- `ready_for_approval` → `rejected`
- `approved` → `superseded`

## Approval rules

- Specs must never be auto-approved.
- `approved` requires explicit human approval.
- Approval records must include approver, timestamp, and note.
- The spec factory stops at `ready_for_approval` unless a human explicitly approves.

## History

Each transition is appended to `state-history.jsonl` inside the spec directory, one JSON object per line with `state`, `at`, `actor` and `note`.

Use `hermes-org spec history SPEC-ID [--project PROJECT] [--json]` to read it: a table (date, state, actor, note) in chronological order, or with `--json` the stored entries as a list. A spec without history prints an empty table. A line that is not a valid JSON object (including `NaN`/`Infinity`) makes the command fail with an error naming the line number and exit code 1. The reading is exposed as `SpecFactoryService.read_history(spec_dir)`.

## Validation rules

A spec is considered structurally valid only when:

- `metadata.yaml` exists and matches the schema;
- all required markdown artifacts exist;
- identifiers are well formed and unique;
- required requirements have acceptance criteria;
- artifact paths stay inside the spec directory;
- the history file remains internally consistent.

### History check

`spec validate` records a `history` check whose `passed` value reflects the real result. It fails (adding errors) when:

- a non-blank line is not valid JSON (including `NaN`/`Infinity` or absurdly deep nesting), is not a JSON object, or has no string `state` field; each error names the 1-based line number and validation continues with the following lines;
- a transition is not allowed by the state machine; the error names the line and the pair of states (`line 3 has an inconsistent transition: draft -> approved`);
- the last state of the history differs from `metadata.status`;
- the file exists but has no entries, is not valid UTF-8, or cannot be read (for example it is a directory).

If `state-history.jsonl` does not exist, the spec stays valid but validation adds a warning (`State history file is missing`) and the `history` check passes. Specs created by `spec create` always have the file.

## Operational guidance

Use `hermes-org spec validate SPEC-ID` after each major edit. Use `hermes-org spec path SPEC-ID` when scripting against the filesystem.
