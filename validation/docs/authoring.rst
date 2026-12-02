Authoring rules
###############

``usd-validate`` is rule-based: each check is a class that inspects a
``Usd.Stage`` (or its layers, prims, or package contents) and reports
:py:class:`~usd_validate.Issue` objects. This page shows how to write, register,
and distribute your own rules.

The rule interface
==================

A rule subclasses :py:class:`~usd_validate.BaseRule` and overrides one or
more ``Check*`` callbacks. The engine invokes them as it walks an asset, so a rule only
implements the callbacks it needs:

``BaseRuleChecker`` remains available as a backward-compatible alias, but new rules should
subclass ``BaseRule``.

.. list-table::
    :header-rows: 1
    :widths: 35 65

    * - Callback
      - Invoked with
    * - ``CheckStage(usdStage)``
      - The composed ``Usd.Stage`` (whole-stage checks).
    * - ``CheckPrim(prim)``
      - Each ``Usd.Prim`` on the stage.
    * - ``CheckLayer(layer)``
      - Each ``Sdf.Layer`` used by the asset.
    * - ``CheckDependencies(usdStage, layerDeps, assetDeps)``
      - The stage together with its layer and asset dependencies.
    * - ``CheckUnresolvedPaths(unresolvedPaths)``
      - Asset paths that did not resolve.
    * - ``CheckDiagnostics(diagnostics)``
      - Diagnostics emitted while opening/composing the stage.
    * - ``CheckZipFile(zipFile, packagePath)``
      - Each ``Usd.ZipFile`` for ``.usdz`` packages.
    * - ``CheckFormatDependency(dependency)``
      - Each format-specific dependency (a ``FormatDependency``).
    * - ``ResetCaches()``
      - Hook to clear any per-asset state the rule caches between runs.

Report findings from inside a callback with the helper methods, in increasing severity:

- ``self._AddInfo(message, ...)`` - informational only.
- ``self._AddWarning(message, ...)`` - a non-blocking concern, unless the requirement is listed in
  ``fail_on_warning``.
- ``self._AddFailedCheck(message, ...)`` - a normative failure.
- ``self._AddError(message, ...)`` - the rule itself could not run.

Each accepts an ``at=`` location (a prim, property, layer, or other
:py:class:`~usd_validate.Identifier`), an optional ``code``, and an optional
``requirement``. ``_AddFailedCheck``, ``_AddError``, and ``_AddWarning`` also take one or
more ``suggestion``\ s used for auto-fixing (see below); ``_AddInfo`` does not.

When the rule has exactly one registered requirement, the helpers attach it automatically if
``requirement`` is omitted.

Registering a rule
==================

Decorate the class with :py:func:`~usd_validate.register_rule` and a category
name. Registered rules become part of every default ``ValidationEngine``:

.. code-block:: python

    from pxr import UsdGeom
    from usd_validate import BaseRule, register_rule


    @register_rule("MyStudio")
    class VisibilityAttributeChecker(BaseRule):
        """Meshes should author a 'visibility' attribute."""

        def CheckPrim(self, prim):
            if not prim.IsA(UsdGeom.Mesh):
                return
            if not prim.GetAttribute("visibility").IsValid():
                self._AddWarning(
                    message=f"Mesh <{prim.GetPath()}> does not author 'visibility'.",
                    at=prim,
                )

Run it like any other rule; an engine created with no arguments discovers all registered
rules:

.. code-block:: python

    from usd_validate import ValidationEngine

    engine = ValidationEngine()
    results = engine.validate("asset.usda")

``register_rule`` also accepts ``skip=`` (register conditionally, for example in tests) and
``overwrite=`` (replace an existing rule in a category). Categories group related rules:
the CLI's ``--category`` flag and ``register_rule`` use them. To turn individual rules on or
off on an engine, use :py:meth:`enable_rule` / :py:meth:`disable_rule`.

Running rules asynchronously
=============================

Validation can also work asynchronously, to avoid blocking the calling thread:

.. code-block:: python

    import asyncio
    from usd_validate import ValidationEngine

    async def run_validation():
        engine = ValidationEngine()
        results = await engine.validate_async("asset.usda")

    asyncio.run(run_validation())

``validate_async`` also recursively validates folder/container URIs, which the blocking
``validate()`` method does not support. For per-asset and progress callbacks while a folder is
being validated, use :py:meth:`~usd_validate.ValidationEngine.validate_with_callbacks`,
which returns an ``asyncio.Task``:

.. code-block:: python

    import asyncio
    from usd_validate import AssetProgress, Results, ValidationEngine

    async def run_validation():
        engine = ValidationEngine()

        def on_progress(progress: AssetProgress) -> None:
            print(f"{progress.asset}: {progress.progress:.0%}")

        def on_validated(results: Results) -> None:
            for issue in results.issues():
                print(f"{results.asset} - {issue.severity}: {issue.message}")

        task = engine.validate_with_callbacks(
            "path/to/assets/",
            asset_progress_fn=on_progress,
            asset_validated_fn=on_validated,
        )
        await task

    asyncio.run(run_validation())

A ``Check*`` callback can also be declared ``async def`` directly, for example to await an
async lookup from inside the callback itself:

.. code-block:: python

    import asyncio

    from pxr import UsdGeom
    from usd_validate import BaseRule, register_rule


    @register_rule("MyStudio")
    class VisibilityAttributeChecker(BaseRule):
        """Meshes should author a 'visibility' attribute."""

        async def CheckPrim(self, prim):
            if not prim.IsA(UsdGeom.Mesh):
                return
            if not prim.GetAttribute("visibility").IsValid():
                # await an async lookup here, e.g. a studio license/asset service call
                await asyncio.sleep(0)
                self._AddWarning(
                    message=f"Mesh <{prim.GetPath()}> does not author 'visibility'.",
                    at=prim,
                )

The engine detects coroutine callbacks automatically, so no special handling is needed to run
this rule: it works under the blocking ``engine.validate("asset.usda")`` just as well as under
``validate_async()``, and sync and async callbacks can be freely mixed on the same rule.

Providing an auto-fix
=====================

Attach a :py:class:`~usd_validate.Suggestion` to an issue to make it fixable.
:py:class:`~usd_validate.IssueFixer` applies the suggestion to the stage and
writes the result back:

.. code-block:: python

    from usd_validate import IssueFixer

    fixer = IssueFixer("asset.usda")
    fixer.fix(results.issues())
    fixer.save()

See :doc:`api` for the ``Suggestion``, ``IssueFixer``, and ``Issue`` signatures.

Wrapping a native USD validator
===============================

OpenUSD ships its own ``UsdValidation`` validators. To expose one as a rule, subclass
:py:class:`~usd_validate.UsdValidatorAdapter` and provide its name:

.. code-block:: python

    from usd_validate import register_rule, UsdValidatorAdapter


    @register_rule("Basic")
    class UsdzPackageValidator(UsdValidatorAdapter):
        @classmethod
        def validator_name(cls):
            return "usdUtilsValidators:UsdzPackageValidator"

If that validator may be unavailable and there is no fallback, you can skip registration
statically when it is absent:

.. code-block:: python

    @register_rule("Basic", skip="usdUtilsValidators:UsdzPackageValidator" not in UsdValidatorAdapter)
    class UsdzPackageValidator(UsdValidatorAdapter):
        @classmethod
        def validator_name(cls):
            return "usdUtilsValidators:UsdzPackageValidator"

This evaluates the condition when the module is imported, so use it only when
the required plugins and dependencies are already available.

Alternatively, skip execution at runtime with a callable condition, allowing plugins
to register their validators first. The rule remains registered and produces an
informational issue when skipped. Omit ``reason`` to skip silently:

.. code-block:: python

    from usd_validate import skip_unless


    @register_rule("Basic")
    @skip_unless(
        lambda: UsdzPackageValidator.is_implemented(),
        reason="Native USDZ package validator is unavailable",
    )
    class UsdzPackageValidator(UsdValidatorAdapter):
        @classmethod
        def validator_name(cls):
            return "usdUtilsValidators:UsdzPackageValidator"

For a Python prim validator, set ``task`` to the same function passed to
``UsdValidation.ValidationRegistry.RegisterPrimValidator`` on releases that support registration:

.. code-block:: python

    @register_rule("Basic")
    class MyPrimValidator(UsdValidatorAdapter):
        task = my_function

        @classmethod
        def validator_name(cls):
            return "myValidators:MyPrimValidator"

When registered, the adapter uses the ``UsdValidation`` validator. On older releases that cannot register Python
validators, it calls ``my_function(prim, time_range)`` directly with a full validation time range and converts its errors
to issues. Keep this rule enabled so the task can run on those releases.

Fixing wrapped validator errors
-------------------------------

If a native validator already provides fixers, the adapter exposes them as suggestions automatically. For example,
``MaterialBindingApiAppliedValidator`` provides a fixer that applies the missing ``MaterialBindingAPI``:

.. code-block:: python

    from usd_validate import register_rule, UsdValidatorAdapter


    @register_rule("Material")
    class MaterialBindingApiAppliedValidator(UsdValidatorAdapter):
        @classmethod
        def validator_name(cls):
            return "usdShadeValidators:MaterialBindingApiAppliedValidator"

No Python fixer declaration is needed in this case. Each suggestion uses the native fixer's description. ``IssueFixer`` and
``usd-validate --fix`` apply the default suggestion in the selected edit target, checking ``CanApplyFix`` before
calling ``ApplyFix``. Native fixer support requires an OpenUSD release exposing ``GetFixersByErrorName()``.

For Python fixes that work on older OpenUSD releases and with ``task``, declare ``fixers`` on the adapter:

.. code-block:: python

    from usd_validate import register_rule, UsdValidatorAdapter, ValidatorFixer
    from my_plugin.checks import can_round_up_size, check_even_size, round_up_size


    @register_rule("Basic")
    class EvenSizeValidator(UsdValidatorAdapter):
        task = check_even_size
        fixers = (
            ValidatorFixer(
                name="RoundUpToEven",
                description="Round size up to the next even number.",
                fix=round_up_size,
                error_name="OddSize",
                can_apply=can_round_up_size,
            ),
        )

        @classmethod
        def validator_name(cls):
            return "myValidators:EvenSize"

``fixers`` accepts a sequence of objects matching :py:class:`~usd_validate.ValidatorFixerProtocol`.
Use :py:class:`~usd_validate.ValidatorFixer` or custom records with the same readable attributes,
such as frozen dataclasses or ``NamedTuple`` instances; no inheritance or import of ``usd_validate`` is required
where custom records are declared. Set ``can_apply`` to ``None`` when no check is needed.

Declarations whose ``error_name`` is empty or matches ``error.GetName()`` become suggestions, using their own ``description``.
An empty ``error_name`` allows a fixer to handle any error from the validator.
The optional ``can_apply`` callback checks applicability immediately before applying a fix in the selected edit target.
Both callbacks receive ``(error, edit_target, time_code)``;
``fix`` returns ``True`` on success, and ``can_apply`` returns whether the fix applies. The adapter uses
``Usd.TimeCode.Default()``.

Suggestions are filtered by error name without checking the current edit target, so they remain available if a different
target is selected later. The ``can_apply`` callback should inspect the error without modifying the asset.

On OpenUSD 26.11 and newer, register the same functions with ``UsdValidation``. Assuming ``check_even_size`` returns
an ``OddSize`` error:

.. code-block:: python

    from pxr import UsdValidation


    native_fixer = UsdValidation.ValidationFixer(
        name="RoundUpToEven",
        description=round_up_size.__doc__,
        fixerImplFn=round_up_size,
        canApplyFn=lambda error, edit_target, time_code: error.GetName() == "OddSize",
        errorName="OddSize",
    )
    UsdValidation.ValidationRegistry().RegisterPrimValidator(
        UsdValidation.ValidatorMetadata(
            name=EvenSizeValidator.validator_name(),
            doc="Size must be even.",
        ),
        check_even_size,
        fixers=[native_fixer],
    )

Keep ``task`` and ``fixers`` on the adapter to support older releases. Native fixers take precedence, so the fix is offered
only once.

A rejected fix, a false return value, or an exception is reported as a failed fix. Native ``ApplyFix`` saves its target
layer on success, so those changes may already be on disk before ``IssueFixer.save()`` is called.

Override ``_get_suggestions(self, error)`` to return custom suggestions or extend the native
suggestions with ``yield from super()._get_suggestions(error)``. Suggestions are attached while converting errors,
so subclasses do not need to rewrite ``GetIssues()``.

Running a callback in a process pool
====================================

By default every rule callback runs in the calling process. Decorate a callback with
:py:func:`~usd_validate.multiprocess_safe` to declare it eligible for the
process pool that ``--process COUNT`` enables:

.. code-block:: python

    from usd_validate import BaseRule, multiprocess_safe, register_rule


    @register_rule("Basic")
    class MyLayerRule(BaseRule):
        @multiprocess_safe
        def CheckLayer(self, layer):
            ...

The decorator is a declaration, not a request: marked callbacks run in the pool only
when process execution is enabled, and behave exactly as before when it is not. This
feature is experimental.

A callback is only safe to mark if it holds to both of these:

- **Its arguments and results survive pickling.** Work crosses a process boundary, so
  anything the callback receives or reports must be picklable. Validation identifiers
  and layer compliance events already are.
- **It shares no mutable state with the parent process.** Accumulating results on
  ``self`` across calls does not work — a worker mutates its own copy, and the parent
  never sees it. Report findings through the usual issue helpers instead.

``CheckStage`` and ``CheckPrim`` callbacks that traverse a live stage are generally not
safe to mark, because the stage does not cross the process boundary.

Distributing rules as a plugin
==============================

Rules register when their module is imported. To ship rules in your own package so they
load automatically, expose a plugin through the ``usd_validate`` entry-point group;
the plugin manager discovers it at startup:

.. code-block:: toml

    # pyproject.toml of your rule package
    [project.entry-points."usd_validate"]
    my_studio_rules = "my_studio_rules:Plugin"

The referenced object implements :py:class:`~usd_validate.PluginProtocol`: an
``on_startup()`` hook, where you import or register your rule modules, and an
``on_shutdown()`` hook. :py:class:`~usd_validate.DefaultPlugin` is the built-in
reference implementation. The legacy ``omni.asset_validator`` group is also scanned for
backward compatibility, but new plugins should use ``usd_validate``.

Loading authored specs and loose rules
======================================

For applications that load authored profile/specification content at runtime, use
``usd_profiles.SpecificationsLoader`` to parse the content and
:py:func:`~usd_validate.register_content` to register its requirement
definitions, capabilities, features, and profiles. Loose Python validator modules have a
separate lifecycle token from :py:func:`~usd_validate.register_validation_modules`:

.. code-block:: python

    from usd_profiles import SpecificationsLoader
    from usd_validate import (
        register_content,
        register_validation_modules,
        unregister_content,
        unregister_validation_modules,
    )

    content = SpecificationsLoader(
        root_dir="specs",
        reverse_domain="com.example.assets",
    ).load()

    registered_modules = None
    try:
        register_content(content)
        registered_modules = register_validation_modules(["specs/capabilities/geometry/validation.py"])
        ...
    finally:
        if registered_modules is not None:
            unregister_validation_modules(registered_modules)
        unregister_content(content)

The loaded ``content`` object is the lifecycle token for documentation/specification
content. The ``registered_modules`` token owns imported rule modules, so reload and
shutdown code can unregister exactly what it previously loaded.
