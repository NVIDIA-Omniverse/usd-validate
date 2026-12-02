# USD Validation NVIDIA

> **Warning:** `usd-validation-nvidia` has been renamed to
> `usd-validate`. This compatibility package installs `usd-validate` automatically.
> Update your dependencies to use `usd-validate` directly.

An extensible framework to validate [OpenUSD](https://openusd.org) assets.
Inspired by Pixar's [usdchecker](https://graphics.pixar.com/usd/release/toolset.html#usdchecker),
this library extends validation capabilities with additional rules and provides automatic issue fixing.

It is the standalone successor to [`omniverse-asset-validator`](https://pypi.org/project/omniverse-asset-validator/)
and is intended for use in any USD pipeline.

## Features

- Rule-based validation — Modular rule interface with registration mechanism for custom validators
- Flexible engine — Run validation on a `Usd.Stage`, individual layers, or recursively search folders
- Auto-fixing — Issue fixing interface for applying automated corrections when rules provide suggestions
- Command line interface — Standalone CLI for validation outside of GUI applications
- Lightweight — Pure Python implementation requiring only OpenUSD

## Installation

Install from PyPI:

```bash
pip install usd-validate
```

## Optional Dependencies

For full functionality, install with optional dependencies:

```bash
# Include usd-core
pip install usd-validate[usd]

# Include USD Exchange
pip install usd-validate[usdex]

# Include NumPy (for optimizations)
pip install usd-validate[numpy]

# Include OpenUSD and NumPy
pip install usd-validate[usd,numpy]
```

The legacy `usd-validation-nvidia` package forwards the `usd`, `usdex`, and
`numpy` extras to `usd-validate`.
