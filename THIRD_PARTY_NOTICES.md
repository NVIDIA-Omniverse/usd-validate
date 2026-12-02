# USD Validate Notices

## Project License

USD Validate is provided under the [Apache License, Version 2.0 and Creative Commons Attribution 4.0
International Public License](LICENSE).

## Runtime License Notices

These licenses pertain to the USD Validate Python packages built from this
repository.

OpenUSD uses many 3rd Party OSS to build and at runtime. Most of these are isolated to individual modules
(USD plugins). Many are only relevant to a rendering context (e.g. via Hydra) and do not apply to a 3D scene
description authoring context.

This repository does not use or redistribute generated `usd-deps` license files. The individual license entries below
therefore link to the upstream projects directly.

- [usd-validate](#usd-validate-license)
- [usd-validation-nvidia](#usd-validation-nvidia-license)
- [OpenUSD / usd-core](#openusd--usd-core-license)
- [USD Exchange / usd-exchange](#usd-exchange--usd-exchange-license)
- [NumPy](#numpy-license)
- [usd-profiles](#usd-profiles-license)
- [usd-profiles-nvidia](#usd-profiles-nvidia-license)
- [Jinja2](#jinja2-license)
- [markdown-it-py](#markdown-it-py-license)
- [Tomli](#tomli-license)
- [Python](#python-license)
- [Docutils](#docutils-license)
- [Sphinx](#sphinx-license)
- [MyST-Parser](#myst-parser-license)

## Individual Licenses

### usd-validate License

- [Apache License, Version 2.0 and Creative Commons Attribution 4.0 International Public License](LICENSE)

### usd-validation-nvidia License

- [Apache License, Version 2.0 and Creative Commons Attribution 4.0 International Public License](LICENSE)

### OpenUSD / usd-core License

- [Tomorrow Open Source Technology License 1.0](https://github.com/PixarAnimationStudios/OpenUSD/blob/release/LICENSE.txt)

### USD Exchange / usd-exchange License

- Optional USD provider selected by the `usdex` extra.
- [Apache License, Version 2.0](https://github.com/NVIDIA-Omniverse/usd-exchange/blob/main/LICENSE.md)

### NumPy License

- [BSD-3-Clause](https://numpy.org/doc/stable/license.html)

### usd-profiles License

- [Apache License, Version 2.0 and Creative Commons Attribution 4.0 International Public License](LICENSE)

### usd-profiles-nvidia License

- [Apache License, Version 2.0 and Creative Commons Attribution 4.0 International Public License](LICENSE)

### Jinja2 License

- [BSD-3-Clause](https://github.com/pallets/jinja/blob/main/LICENSE.txt)

### markdown-it-py License

- [MIT](https://github.com/executablebooks/markdown-it-py/blob/master/LICENSE)

### Tomli License

- [MIT](https://github.com/hukkin/tomli/blob/master/LICENSE)

### Python License

- [Python Software Foundation License](https://docs.python.org/3/license.html)

### Docutils License

- Docutils is used by the Sphinx integration shipped in `usd-profiles` and is declared as a runtime dependency.
  Docutils itself is installed separately; no Docutils source files are copied into these wheels.
- Attribution: David Goodger and the Docutils contributors. The imported `docutils.nodes` and
  `docutils.statemachine` modules are dedicated to the public domain in their source headers.
- [Public domain dedication and per-file copyright/license exceptions](https://docutils.sourceforge.io/COPYING.html).
  The Docutils distribution also includes files under BSD-2-Clause and other terms listed there; those files retain
  their upstream copyright notices and licenses. These terms apply to Docutils, while the `usd_profiles.sphinx`
  integration source shipped here remains Apache-2.0 as identified in its file headers.

### Sphinx License

- [BSD-2-Clause](https://github.com/sphinx-doc/sphinx/blob/master/LICENSE.rst)

### MyST-Parser License

- [MIT](https://github.com/executablebooks/MyST-Parser/blob/master/LICENSE)

## Source Attributions

Some compatibility validation code is derived from OpenUSD usdchecker patterns and retains Pixar/OpenUSD copyright
notices in the relevant source files. NVIDIA-authored source files use SPDX identifiers in their file headers.
