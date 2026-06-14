# Proposed Hermes Organization Skill Update

Use this content only if the human chooses to update the external Hermes skill at `~/.hermes/skills/hermes-organization/SKILL.md`.

## Replacement guidance

- Run `hermes-org doctor` first.
- Verify the target project exists.
- Use `hermes-org spec create` to convert the request into a spec workspace.
- Never implement code during Spec Factory.
- Validate the spec after each major refinement.
- Stop at `ready_for_approval`.
- Require explicit human approval before `approved`.

## Proposed exact text

1. Run `hermes-org doctor`.
2. Confirm the project is registered.
3. Create the spec with `hermes-org spec create`.
4. Review and refine the generated artifacts only.
5. Run `hermes-org spec validate <SPEC-ID>`.
6. Transition the spec through draft/researching/under_review as needed.
7. Stop at `ready_for_approval` unless a human explicitly approves.
8. Never implement the requested feature during Spec Factory.
9. Use `hermes-org spec path <SPEC-ID>` when scripting against the workspace.
