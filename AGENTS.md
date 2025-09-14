# Repository Guidelines

## Project Structure & Module Organization
- `specs/<NNN-feature-name>/` — feature folders (e.g., `specs/001-specify-feature-crypto/`) containing `spec.md`, `plan.md`, `tasks.md`, optional `research.md`, `data-model.md`, `contracts/`, `quickstart.md`.
- `scripts/` — Bash utilities for creating features and plans.
- `templates/` — Markdown templates for specs, plans, and tasks.
- `.github/prompts/` — prompt files used by agents.
- `memory/` — living context docs (e.g., `constitution.md`).

## Build, Test, and Development Commands
- `bash scripts/create-new-feature.sh "Your feature description"` — creates `NNN-<slug>` branch and spec scaffold.
- `bash scripts/setup-plan.sh` — seeds `plan.md` for the current feature branch.
- `bash scripts/check-task-prerequisites.sh [--json]` — validates required docs exist for tasks.
- `bash scripts/get-feature-paths.sh` — prints current feature paths without creating files.
- `bash scripts/update-agent-context.sh [claude|gemini|copilot]` — syncs agent context files from `plan.md`.
Note: On Windows, run via Git Bash or WSL. No build step is required.

## Coding Style & Naming Conventions
- Branches and feature dirs: `NNN-kebab-case` (e.g., `002-add-market-data`).
- Bash: use `bash`, `set -e`, 4-space indent, `lower_snake_case` for functions/vars, quote variables, prefer portable POSIX tools.
- Markdown: follow templates; use `#`, `##` headings; fenced blocks with language (e.g., ```bash); keep lines reasonably short (~100 chars).

## Testing Guidelines
- No formal test suite yet. Validate scripts with `bash -n scripts/<file>.sh` and (if available) `shellcheck scripts/*.sh`.
- Dry-run commands and prefer `--json` outputs for programmatic checks.
- For docs, preview Markdown and ensure links/paths (e.g., `specs/<NNN-...>/...`) resolve.

## Commit & Pull Request Guidelines
- History has no enforced convention; use Conventional Commits (`feat:`, `fix:`, `docs:`, `refactor:`, `chore:`, `test:`).
- Example: `feat(specs): scaffold 003-order-routing plan`
- PRs: reference the feature ID (`NNN-...`), describe scope and commands run, list touched paths, and keep changes focused.

## Security & Configuration Tips
- Do not commit secrets or credentials. Keep generated artifacts out of VCS.
- Ensure scripts remain executable (`chmod +x scripts/*.sh`). Avoid breaking Windows users; document any Unix-only steps.

## Agent-Specific Instructions
- Respect this layout; add new work under `specs/` using provided scripts and `templates/`.
- Do not rename top-level directories. Keep diffs minimal and scoped to the active feature.
