# USD Profiles NVIDIA

> **Warning:** `usd-profiles-nvidia` has been renamed to
> `usd-profiles`. This compatibility package installs `usd-profiles` automatically.
> Update your dependencies to use `usd-profiles` directly.

A framework for defining and managing [OpenUSD](https://openusd.org) asset profiles, capabilities, and requirements.
This library provides tools for parsing profile specifications from Markdown, generating Python code,
and integrating with Sphinx documentation.

## Features

- **Profile definitions** — Define capabilities, features, and requirements in structured Markdown
- **Code generation** — Generate Python enums and dataclasses from profile specifications
- **Sphinx integration** — Custom directives and roles for rendering profile documentation
- **Validation support** — Generate validation rules from requirement specifications
- **Extensible** — Modular architecture for custom profile components

## AI Agent Guidance

AI coding agents should start with [AGENTS.md](../../profiles/AGENTS.md) for package context, expectations, and common workflows,
together with the repository root [AGENTS.md](../../AGENTS.md). Repository-level agent skills live in
[.agents/skills/](../../.agents/skills/).

The runnable minimal code generation example is in [examples/python/minimal/](../../profiles/examples/python/minimal/).

## Installation

Install from PyPI:

```bash
pip install usd-profiles
```
