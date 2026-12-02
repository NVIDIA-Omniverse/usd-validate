<!-- SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved. -->
<!-- SPDX-License-Identifier: Apache-2.0 AND CC-BY-4.0 -->

# AGENTS.md - AI Agent Guide for USD Validate

This file gives AI coding agents the minimum context needed to work effectively with this repository. Use it as a
starting map, then go to `.agents/skills/` for task-level validation guidance.

## What This Repo Is

`usd-validate` is a Python validation engine for OpenUSD assets. It provides:

- A Python package under `validation/src/usd_validate/`
- A command line validator, `usd-validate`
- Rule, requirement, capability, feature, and profile registries
- JSON and CSV reporting for automation
- Entry-point based plugin discovery for external rule/profile packages

The package contains the validation engine and built-in validators. It is commonly used with generated profile
definitions; profile packages or custom plugins must be installed in the same Python environment as the engine so their
entry points are discovered.

## Start Here

- Read `validation/README.md` for validation package installation and basic CLI/API examples.
- Read `.agents/skills/README.md` to understand the skill format and available task guides.
- For agents that do not automatically load `.agents/skills/`, such as Claude in some setups or Codex CLI when skills are not
  auto-discovered, explicitly read `AGENTS.md`, `.agents/skills/README.md`, and then the relevant `.agents/skills/*/SKILL.md` file
  before following a workflow.
- Use `usd-validate --help` inside the target Python environment to discover the profiles, features,
  capabilities, requirements, categories, and rules actually registered there.

## Source Builds

The packaged `usd-profiles` Hatchling hook generates `usd_validate.capabilities` from `specs/` automatically for wheels,
source distributions, and editable installs. Build all distributions with `uv build --all-packages -o dist`.
`uv run --with ./validation ...` invokes the build hook when needed.
The uv workspace uses the in-repo `profiles/` member as the generator build dependency.

`nvidia_usd_validate` remains a CLI alias provided by the legacy `usd-validation-nvidia` distribution.

## Repo Layout (High Level)

- `validation/src/usd_validate/` - validation package source
- `legacy/usd-validation-nvidia/src/omni/asset_validator/` - compatibility namespace for legacy `omni.asset_validator` imports
- `validation/pyproject.toml` - `usd-validate` package metadata
- `profiles/` - `usd-profiles` package source (uv workspace member, published as its own wheel)
- `validation/docs/` - validation package documentation
- `specs/` - source Markdown specs for capabilities, features, and requirements
- `validation/examples/` - runnable examples referenced by skill files
- `validation/src/usd_validate/capabilities/` - generated package from `specs/`; do not edit by hand
- `validation/tests/` - unit and CLI tests
- `.agents/skills/` - task-oriented agent skills (`*/SKILL.md`)

## Common Workflows

### Minimal Plugin Example

Install the repo and minimal plugin example into the run environment, then run the custom rule against the example
asset:

```bash
uv run \
  --with ./validation \
  --with validation/examples/python/minimal \
  usd-validate --rule ExampleDefaultPrimChecker validation/examples/assets/asset.usda
```

On Windows:

```powershell
uv run `
  --with ./validation `
  --with validation\examples\python\minimal `
  usd-validate --rule ExampleDefaultPrimChecker validation\examples\assets\asset.usda
```

### Requirement-Backed Plugin Example

Generate the example requirement package, then run the plugin with one custom requirement registered for CLI filtering
and JSON mapping:

```bash
uv run \
  --no-project \
  --with ./profiles \
  python -m usd_profiles.codegen \
    --docs-root validation/examples/python/requirement/specs \
    --destination-dir validation/examples/python/requirement \
    --package-name example_requirements \
    --reverse-domain com.nvidia.usd
```

On Windows:

```powershell
uv run `
  --no-project `
  --with ./profiles `
  python -m usd_profiles.codegen `
    --docs-root validation\examples\python\requirement\specs `
    --destination-dir validation\examples\python\requirement `
    --package-name example_requirements `
    --reverse-domain com.nvidia.usd
```

After codegen, run the plugin:

```bash
uv run \
  --with ./validation \
  --with validation/examples/python/requirement \
  usd-validate --requirement com.nvidia.usd.EXAMPLE.001 validation/examples/assets/asset.usda
```

To see a requirement-mapped failure:

```bash
uv run \
  --with ./validation \
  --with validation/examples/python/requirement \
  usd-validate --requirement com.nvidia.usd.EXAMPLE.001 validation/examples/assets/asset-missing-default-prim.usda
```

On Windows:

```powershell
uv run `
  --with ./validation `
  --with validation\examples\python\requirement `
  usd-validate --requirement com.nvidia.usd.EXAMPLE.001 validation\examples\assets\asset.usda
```

To see a requirement-mapped failure on Windows:

```powershell
uv run `
  --with ./validation `
  --with validation\examples\python\requirement `
  usd-validate --requirement com.nvidia.usd.EXAMPLE.001 validation\examples\assets\asset-missing-default-prim.usda
```

### CLI Example

Discover registered validation scopes in the active environment:

```bash
uv run --with ./validation usd-validate --help
```

Run a smoke validation and write JSON:

```bash
mkdir -p reports
uv run --with ./validation usd-validate \
  --json-output reports/asset.validation.json \
  validation/examples/assets/asset.usda
```

### Tests

For CI parity, build the wheel and run tests against it rather than the editable source tree. A fresh checkout has no
`dist/` folder; clear that temporary build folder before repeating this workflow in the same checkout:

```bash
uv build --all-packages -o dist
uv run \
  --no-project \
  --with ./dist/usd_validate-*.whl \
  --with usd-core==25.11 \
  --with numpy==2.2 \
  python -m unittest discover -s validation/tests
```

On Windows:

```powershell
uv build --all-packages -o dist
$wheel = (Get-ChildItem .\dist\usd_validate-*.whl | Select-Object -First 1).FullName
uv run `
  --no-project `
  --with $wheel `
  --with usd-core==25.11 `
  --with numpy==2.2 `
  python -m unittest discover -s validation/tests
```

## Use Skills for Task-Specific Work

When a request maps to a known validation workflow, go directly to the relevant skill in `.agents/skills/`:

- Python setup and first sample validation: `.agents/skills/project-setup-python/SKILL.md`
- Project venv build, install, and test setup: `.agents/skills/project-venv-setup/SKILL.md`
- Requirement and feature reference validation: `.agents/skills/validate-references/SKILL.md`
- Validate Requirements: `.agents/skills/validate-requirements/SKILL.md`

If multiple skills seem relevant, start with the narrowest skill that matches the user request, then layer in adjacent
skills only when the workflow needs them.

## Agent Expectations

- Prefer small, targeted edits over broad refactors unless requested.
- Do not edit generated files under `validation/src/usd_validate/capabilities/` directly. Update `specs/` and
  regenerate instead.
- Keep `validation/README.md`, `AGENTS.md`, and `.agents/skills/` in sync when CLI flags, package names, profile
  behavior, or JSON output change.
- Preserve licensing headers in source files where present.
- Use `--json-output` for machine-readable validation results in automation.
- Treat profile names as case-sensitive and environment-dependent; verify available profiles with
  `usd-validate --help`.

## Notes

- The project is pre-release; behavior, APIs, and packaging details may evolve.
- Profile/capability code generation uses the in-repo `profiles/` member (`usd_profiles`); the same code is published as the `usd-profiles` wheel.
