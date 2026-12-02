Migrating from omniverse-asset-validator
########################################

``usd-validate`` is the successor to the ``omniverse-asset-validator`` (OAV)
Python module. The engine, rule interface, and CLI are the same; only the package and
import names change, and compatibility shims keep most existing code working.

What changed
============

.. list-table::
    :header-rows: 1
    :widths: 45 55

    * - omniverse-asset-validator
      - usd-validate
    * - ``omniverse-asset-validator`` (Kit extension / ``omni`` package)
      - ``usd-validate`` - a standalone, pure-Python package
    * - ``import omni.asset_validator.core``
      - ``import usd_validate``
    * - ``from omni.asset_validator.core import ValidationEngine, IssueFixer``
      - ``from usd_validate import ValidationEngine, IssueFixer``
    * - run inside Kit / ``python -m omni.asset_validator``
      - the ``usd-validate`` CLI

The rule API is the same: rules still subclass ``BaseRule``, override the same
``Check*`` callbacks, report with ``_AddFailedCheck`` / ``_AddWarning`` / ..., and register
with ``register_rule``. ``BaseRuleChecker`` remains a backward-compatible alias for existing
plugins. See :doc:`authoring`.

Compatibility shims
===================

The legacy ``usd-validation-nvidia`` distribution installs ``usd-validate`` and provides
the ``usd_validation_nvidia`` and ``omni.asset_validator`` compatibility namespaces:

- ``usd_validation_nvidia`` and ``omni.asset_validator`` re-export the ``usd_validate`` public API.
- ``omni.asset_validator.tests`` re-exports the test helpers.
- ``python -m omni.asset_validator`` and ``nvidia_usd_validate`` run the validator.

These shims ease the transition. New code should install ``usd-validate`` and import
``usd_validate`` directly. Install ``usd-validation-nvidia`` only when legacy imports or
the ``nvidia_usd_validate`` command are needed.

Updating your project
=====================

#. Replace ``omniverse-asset-validator`` with ``usd-validate`` in your
   dependencies. Add the ``[usdex]`` extra for the USD Exchange stack, or
   ``[usd]`` for the PyPI ``usd-core`` stack, if your environment does not already
   provide USD (see :doc:`installation`). USD Exchange supports Python 3.10 - 3.13;
   use the ``[usd]`` extra for Python 3.14 environments.
#. Update imports from ``omni.asset_validator`` / ``omni.asset_validator.core`` to
   ``usd_validate``.
#. Replace any ``omni.asset_validator`` command-line invocation with ``usd-validate``
   (see :doc:`cli`).
#. Custom rules carry over unchanged because ``BaseRuleChecker`` remains an alias. Prefer
   ``BaseRule`` in new code, keep the existing ``register_rule`` decorators, and confirm the
   rules appear in a default ``ValidationEngine``.
