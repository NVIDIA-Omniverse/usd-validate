Installation
############

``usd-validate`` is a pure-Python package for validating OpenUSD assets.

From PyPI
=========

.. code-block:: bash

    pip install usd-validate

Optional dependencies
=====================

The core package does not pin a USD provider. Optional extras are available:

.. code-block:: bash

    # Bundle usd-core (when OpenUSD is not already provided by your environment)
    pip install usd-validate[usd]

    # Bundle usd-exchange (when USD Exchange is not already provided by your environment)
    pip install usd-validate[usdex]

    # Add NumPy, used to accelerate some geometry checks
    pip install usd-validate[numpy]

    # Both usd and NumPy
    pip install usd-validate[usd,numpy]

    # Both usdex and NumPy
    pip install usd-validate[usdex,numpy]

Do not install both ``[usd]`` and ``[usdex]`` in the same environment. Skip both
provider extras inside DCCs or runtimes that already provide USD.

For Python 3.10 - 3.13, use either ``[usd]`` or ``[usdex]``. For Python 3.14,
use ``[usd]`` because usd-core 26.8 supports Python 3.14.

Verifying the installation
==========================

.. code-block:: bash

    usd-validate --version
    usd-validate --help

.. code-block:: python

    from usd_validate import ValidationEngine

    engine = ValidationEngine()
    results = engine.validate("path/to/asset.usda")
    for issue in results.issues():
        print(f"{issue.severity}: {issue.message}")

See :doc:`cli` for the command-line interface and :doc:`api` for the Python API.

Building from source
====================

The package ships a generated ``usd_validate.capabilities`` module, produced from
the requirement specs in ``specs/`` by ``usd-profiles`` (developed in-repo under
``profiles/``). To build a wheel from a checkout, generate the capabilities package first,
then build:

.. code-block:: bash

    uv run \
      --no-project \
      --with ./profiles \
      python -m usd_profiles.codegen \
        --docs-root specs \
        --destination-dir validation/src \
        --package-name usd_validate.capabilities \
        --reverse-domain com.nvidia.usd

    uv build --all-packages -o dist

The repository tooling wraps these steps; see ``CONTRIBUTING.md`` and ``AGENTS.md`` for the
full local development setup.
