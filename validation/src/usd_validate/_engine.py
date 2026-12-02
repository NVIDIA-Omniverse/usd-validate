# SPDX-FileCopyrightText: Copyright (c) 2022-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#
import asyncio
import contextlib
import logging
from collections.abc import Callable, Coroutine, Iterable
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from functools import cached_property, lru_cache, singledispatchmethod
from typing import TypeVar
from urllib.parse import ParseResult, urlparse

from pxr import Sdf, Usd

from ._assets import (
    AssetLocatedCallback,
    AssetProgress,
    AssetProgressCallback,
    AssetType,
    AssetValidatedCallback,
)
from ._compliance_checker import ComplianceChecker
from ._issues import Issue, IssuePredicate, IssuePredicates, IssueSeverity
from ._parameters import ParameterMapping
from ._plugins import PluginManager
from ._results import Results, ResultsList
from ._stats import ValidationStats
from ._validation_context import ValidationContext
from ._version import __version__
from .capabilities import ParameterProtocol, RequirementProtocol, RequirementRefProtocol
from .registries import (
    AssetFormatRegistry,
    Capability,
    CapabilityRegistry,
    CategoryRuleRegistry,
    Feature,
    FeatureRegistry,
    IdVersion,
    Profile,
    ProfileRegistry,
    Requirement,
    RequirementRefSet,
    RequirementsRegistry,
    VersionedRegistry,
)
from .rules import BaseRuleChecker
from .utils import LocalUriResolver, UriResolver, deprecated

__all__ = [
    "ValidationEngine",
]

logger = logging.getLogger(__name__)

T = TypeVar("T")


@dataclass(kw_only=True, frozen=True, eq=False, repr=False)
class ValidationEngine:
    """An engine for running rule-checkers on a given OpenUSD Asset.

    Rules are :py:class:`BaseRule` derived classes which perform specific validation checks over various aspects
    of a USD layer/stage. Rules must be added through enable_rule. removed through disable_rule.

    Validation can be performed asynchronously (using either :py:meth:`validate_async` or :py:meth:`validate_with_callbacks`)
    or blocking (via :py:meth:`validate`).

    Example:
        Construct an engine and validate several assets using the default-enabled rules:

        .. code-block:: python

            import usd_validate

            engine = usd_validate.ValidationEngine()
            engine.enable_rule(MyRule)

            # Validate a single OpenUSD file
            print( engine.validate('foo.usd') )

            # Search a folder and recursively validate all OpenUSD files asynchronously
            # note a running asyncio EvenLoop is required
            task = engine.validate_with_callbacks(
                'bar/',
                asset_located_fn = lambda url: print(f'Validating "{url}"'),
                asset_validated_fn = lambda result: print(result),
            )
            task.add_done_callback(lambda task: print('validate_with_callbacks complete'))

            # Perform the same search & validate but await the results
            import asyncio
            async def test(url):
                results = await engine.validate_async(url)
                for result in results:
                    print(result)
            asyncio.ensure_future(test('bar/'))

            # Load a layer onto a stage and validate it in-memory, including any unsaved edits
            from pxr import Usd, Kind
            stage = Usd.Stage.Open('foo.usd')
            prim = stage.DefinePrim(f'{stage.GetDefaultPrim().GetPath()}/MyCube', 'cube')
            Usd.ModelAPI(prim).SetKind(Kind.Tokens.component)
            print( engine.validate(stage) )
    """

    init_rules: bool = True
    variants: bool = True
    instance_prototypes: bool = True
    processes: int = 0

    _enabled_rules: list[type[BaseRuleChecker]] = field(init=False, default_factory=list)
    _disabled_rules: list[type[BaseRuleChecker]] = field(init=False, default_factory=list)
    _enabled_requirements: list[Requirement | RequirementRefProtocol] = field(init=False, default_factory=list)
    _disabled_requirements: list[Requirement | RequirementRefProtocol] = field(init=False, default_factory=list)
    _enabled_capabilities: list[Capability] = field(init=False, default_factory=list)
    _disabled_capabilities: list[Capability] = field(init=False, default_factory=list)
    _enabled_features: list[Feature] = field(init=False, default_factory=list)
    _disabled_features: list[Feature] = field(init=False, default_factory=list)
    _enabled_profiles: list[Profile] = field(init=False, default_factory=list)
    _disabled_profiles: list[Profile] = field(init=False, default_factory=list)
    _tasks: set[asyncio.Task] = field(init=False, default_factory=set)
    _stats: ValidationStats = field(init=False, default_factory=ValidationStats)
    _parameters: list[ParameterProtocol] = field(init=False, default_factory=list)

    @cached_property
    def _resolver(self) -> UriResolver:
        return LocalUriResolver()

    @property
    def initialized_rules(self) -> list[type[BaseRuleChecker]]:
        """
        Returns:
            A list of rules that have been initialized.
        """
        return CategoryRuleRegistry().rules

    def add_parameter(self, parameter: ParameterProtocol) -> None:
        """
        Adds a custom parameter to the engine.
        """
        self._parameters.append(parameter)

    @property
    def parameters(self) -> ParameterMapping:
        """
        Returns:
            A mapping of all parameters from enabled requirements and custom parameters.
        """
        parameters: ParameterMapping = ParameterMapping()
        for requirement in self.requirements:
            if isinstance(requirement, RequirementProtocol):
                for parameter in requirement.parameters:
                    parameters.add(parameter)
        for parameter in self._parameters:
            parameters.add(parameter)
        return parameters

    @singledispatchmethod
    @classmethod
    def is_asset_supported(cls, asset: AssetType) -> bool:
        """
        Determines if the provided asset can be validated by the engine.

        Args:
            asset (AssetType): A single Asset pointing to a file URI, folder/container URI, or a live `Usd.Stage`.

        Returns:
            Whether the provided asset can be validated by the engine.
        """
        raise NotImplementedError(f"Unknown type {type(asset)}")

    @is_asset_supported.register(type(None))
    @classmethod
    def _(cls, asset: None) -> bool:
        return False

    @is_asset_supported.register
    @classmethod
    def _(cls, asset: Usd.Stage) -> bool:
        return True

    @is_asset_supported.register
    @classmethod
    def _(cls, asset: str) -> bool:
        parse_result: ParseResult = urlparse(asset)
        return Usd.Stage.IsSupportedFile(parse_result.path) or AssetFormatRegistry().find(asset) is not None

    @singledispatchmethod
    @classmethod
    def describe(cls, asset: AssetType) -> str:
        """Provides a description of an Asset.

        Args:
            asset (AssetType): A single Asset pointing to a file URI, folder/container URI, or a live `Usd.Stage`.

        Returns:
            The `str` description of the asset that was validated.
        """
        raise NotImplementedError(f"Unknown type {type(asset)}")

    @describe.register
    @classmethod
    def _(cls, asset: Usd.Stage) -> str:
        return Usd.Describe(asset)

    @describe.register
    @classmethod
    def _(cls, asset: str) -> str:
        return asset

    def _move_value(self, value: T, source: list[T], destination: list[T]) -> None:
        """Append to the destination and remove the first matching source entry, if present."""
        destination.append(value)
        with contextlib.suppress(ValueError):
            source.remove(value)

    def _resolve_reference(self, registry: VersionedRegistry[T], reference: T | str) -> T:
        """Resolve identifier inputs while leaving supplied objects unchanged."""
        if isinstance(reference, str):
            id_version = IdVersion.parse(reference)
            reference = registry.find(id_version.id, id_version.version)
            if reference is None:
                raise ValueError(
                    f"{type(registry).__name__}: unknown identifier {id_version.id!r} (version={id_version.version!r})"
                )
        return reference

    def enable_rule(self, rule: type[BaseRuleChecker]) -> None:
        """
        Enable a given rule on this engine.

        Args:
            rule (Type[BaseRule]): A `BaseRule` derived class to be enabled
        """
        self._move_value(rule, self._disabled_rules, self._enabled_rules)

    def disable_rule(self, rule: type[BaseRuleChecker]) -> None:
        """
        Disable a given rule on this engine.

        Args:
            rule (type[BaseRule]): A `BaseRule` derived class to be enabled
        """
        self._move_value(rule, self._enabled_rules, self._disabled_rules)

    @property
    def enabled_rules(self) -> list[type[BaseRuleChecker]]:
        return self._enabled_rules

    @property
    def disabled_rules(self) -> list[type[BaseRuleChecker]]:
        return self._disabled_rules

    def enable_requirement(self, requirement: Requirement | RequirementRefProtocol | str) -> None:
        """
        Enable a given requirement on this engine.

        Args:
            requirement: A requirement, a reference or an identifier.

        Raises:
            ValueError: The identifier/version is unknown or malformed.
        """
        requirement = self._resolve_reference(RequirementsRegistry(), requirement)
        self._move_value(requirement, self._disabled_requirements, self._enabled_requirements)

    def disable_requirement(self, requirement: Requirement | RequirementRefProtocol | str) -> None:
        """
        Disable a given requirement on this engine.

        Args:
            requirement: A requirement, a reference or an identifier.

        Raises:
            ValueError: The identifier/version is unknown or malformed.
        """
        requirement = self._resolve_reference(RequirementsRegistry(), requirement)
        self._move_value(requirement, self._enabled_requirements, self._disabled_requirements)

    @property
    def enabled_requirements(self) -> list[Requirement | RequirementRefProtocol]:
        return self._enabled_requirements

    @property
    def disabled_requirements(self) -> list[Requirement | RequirementRefProtocol]:
        return self._disabled_requirements

    def enable_capability(self, capability: Capability | str) -> None:
        """
        Enable a given capability on this engine.

        Args:
            capability: A capability or an identifier.

        Raises:
            ValueError: The identifier/version is unknown or malformed.
        """
        capability = self._resolve_reference(CapabilityRegistry(), capability)
        self._move_value(capability, self._disabled_capabilities, self._enabled_capabilities)

    def disable_capability(self, capability: Capability | str) -> None:
        """
        Disable a given capability on this engine.

        Args:
            capability: A capability or an identifier.
        """
        capability = self._resolve_reference(CapabilityRegistry(), capability)
        self._move_value(capability, self._enabled_capabilities, self._disabled_capabilities)

    @property
    def enabled_capabilities(self) -> list[Capability]:
        return self._enabled_capabilities

    @property
    def disabled_capabilities(self) -> list[Capability]:
        return self._disabled_capabilities

    def enable_feature(self, feature: Feature | str) -> None:
        """
        Enable a given feature on this engine.

        Args:
            feature: A feature or an identifier.

        Raises:
            ValueError: The identifier/version is unknown or malformed.
        """
        feature = self._resolve_reference(FeatureRegistry(), feature)
        self._move_value(feature, self._disabled_features, self._enabled_features)

    def disable_feature(self, feature: Feature | str) -> None:
        """
        Disable a given feature on this engine.

        Args:
            feature: A feature or an identifier.
        """
        feature = self._resolve_reference(FeatureRegistry(), feature)
        self._move_value(feature, self._enabled_features, self._disabled_features)

    @property
    def enabled_features(self) -> list[Feature]:
        return self._enabled_features

    @property
    def disabled_features(self) -> list[Feature]:
        return self._disabled_features

    def enable_profile(self, profile: Profile | str) -> None:
        """
        Enable a given profile on this engine.

        Args:
            profile: A profile or an identifier.

        Raises:
            ValueError: The identifier/version is unknown or malformed.
        """
        profile = self._resolve_reference(ProfileRegistry(), profile)
        self._move_value(profile, self._disabled_profiles, self._enabled_profiles)

    def enable_profile_detection(self) -> None:
        """Enable all registered profiles for compliance evaluation.

        After calling this, a normal ``validate()`` call will populate
        ``result.context.profiles`` with a :py:class:`ProfileStatus`
        (PASS/FAIL) for every registered profile.
        """
        for profile in ProfileRegistry().latest_values():
            self.enable_profile(profile)

    def disable_profile(self, profile: Profile | str) -> None:
        """
        Disable a given profile on this engine.

        Args:
            profile: A profile or an identifier.
        """
        profile = self._resolve_reference(ProfileRegistry(), profile)
        self._move_value(profile, self._enabled_profiles, self._disabled_profiles)

    @property
    def enabled_profiles(self) -> list[Profile]:
        return self._enabled_profiles

    @property
    def disabled_profiles(self) -> list[Profile]:
        return self._disabled_profiles

    @property
    def _direct_rules(self) -> list[type[BaseRuleChecker]]:
        """
        Returns:
            A list of rules that are enabled directly on this engine.
        """
        rules: set[type[BaseRuleChecker]] = set()
        rules |= set(self.initialized_rules) if self.init_rules else set()
        rules |= set(self.enabled_rules)
        rules -= set(self.disabled_rules)
        return list(rules)

    @staticmethod
    def _collect_requirements(
        requirements: list[Requirement | RequirementRefProtocol],
        capabilities: Iterable[Capability],
        features: Iterable[Feature],
        profiles: Iterable[Profile],
    ) -> list[Requirement | RequirementRefProtocol]:
        """Expand selections, including requirements from feature dependencies."""
        collected = list(RequirementsRegistry().resolve_requirements(requirements))
        capability_registry = CapabilityRegistry()
        feature_registry = FeatureRegistry()
        profile_registry = ProfileRegistry()
        for capability in capabilities:
            collected.extend(capability_registry.get_requirements(capability))
        for feature in features:
            collected.extend(feature_registry.get_requirements(feature))
        for profile in profiles:
            collected.extend(profile_registry.get_requirements(profile))
        return collected

    @property
    def _direct_requirements(self) -> list[Requirement | RequirementRefProtocol]:
        """
        Returns:
            A list of requirements that are enabled directly on this engine.
        """
        insertions = self._collect_requirements(
            self.enabled_requirements, self.enabled_capabilities, self.enabled_features, self.enabled_profiles
        )
        requirements = RequirementRefSet(insertions)

        deletions = self._collect_requirements(
            self.disabled_requirements, self.disabled_capabilities, self.disabled_features, self.disabled_profiles
        )
        requirements.difference_update(deletions)

        return list(requirements)

    @property
    def rules(self) -> list[type[BaseRuleChecker]]:
        """
        Returns:
            A list of rules that are enabled on this engine.
        """
        rules: set[type[BaseRuleChecker]] = set(self._direct_rules)
        rules |= set(RequirementsRegistry().get_validators(self._direct_requirements))
        return list(rules)

    @property
    def requirements(self) -> list[Requirement | RequirementRefProtocol]:
        """
        Returns:
            A list of requirements that are enabled on this engine.
        """
        requirements = RequirementRefSet(self._direct_requirements)
        registry: RequirementsRegistry = RequirementsRegistry()
        for rule in self._direct_rules:
            requirements.update(registry.get_requirements(rule))
        return list(requirements)

    @property
    def _fails_on_warning(self) -> IssuePredicate:
        """
        Returns:
            A predicate matching warnings covered by enabled fail_on_warning policies,
            including profiles and dependencies, excluding policies from disabled selections.
        """
        fail_on_warning = RequirementRefSet()
        capability_registry = CapabilityRegistry()
        feature_registry = FeatureRegistry()
        profile_registry = ProfileRegistry()

        for capability in self.enabled_capabilities:
            fail_on_warning.update(capability_registry.get_fail_on_warning(capability))
        for feature in self.enabled_features:
            fail_on_warning.update(feature_registry.get_fail_on_warning(feature))
        for profile in self.enabled_profiles:
            fail_on_warning.update(profile_registry.get_fail_on_warning(profile))

        for capability in self.disabled_capabilities:
            fail_on_warning.difference_update(capability_registry.get_fail_on_warning(capability))
        for feature in self.disabled_features:
            fail_on_warning.difference_update(feature_registry.get_fail_on_warning(feature))
        for profile in self.disabled_profiles:
            fail_on_warning.difference_update(profile_registry.get_fail_on_warning(profile))

        return IssuePredicates.FailsOnWarning(fail_on_warning)

    @property
    def predicate(self) -> IssuePredicate:
        """
        Returns:
            A predicate that filters issues by enabled requirements and rules.
        """
        rules: set[type[BaseRuleChecker]] = set(self._direct_rules)
        requirements = RequirementRefSet(self._direct_requirements)

        def predicate(issue: Issue) -> bool:
            if issue.severity is IssueSeverity.ERROR:
                return True
            if issue.rule is not None:
                if issue.rule in rules:
                    return True
                elif issue.requirement is not None:
                    return issue.requirement in requirements
                else:
                    return False
            return True

        return predicate

    @property
    def _issues(self) -> list[Issue]:
        issues: list[Issue] = []
        if not self.rules:
            issues.append(Issue(severity=IssueSeverity.ERROR, message="No rules or requirements have been enabled."))
        elif self.requirements:
            registry = RequirementsRegistry()
            for requirement in self.requirements:
                rule: type[BaseRuleChecker] | None = registry.get_validator(requirement)
                if rule is None:
                    issues.append(
                        Issue(
                            severity=IssueSeverity.ERROR,
                            requirement=requirement,
                            message=f"Requirement ({requirement.code}, {requirement.version}) has not been implemented",
                        )
                    )
        return issues

    def validate(self, asset: AssetType) -> Results:
        """
        Run the enabled rules on the given asset. **(Blocking version)**

        .. note::
            Validation of folders/container URIs is not supported in the blocking version. Use
            :py:meth:`validate_async` or :py:meth:`validate_with_callbacks` to recursively validate a folder.

        Args:
            asset (AssetType): A single Asset pointing to a file URI or a live `Usd.Stage`.

        Returns:
            All issues reported by the enabled rules.
        """
        desc: str = self.describe(asset)

        if isinstance(asset, Usd.Stage):
            return self._validate(asset)

        if not self._resolver.is_uri_found(asset):
            return self._access_failure(asset)

        if self._resolver.is_uri_prefix(asset):
            raise RuntimeError(
                "ValidationEngine: Synchronous validation of folders/containers is not available. "
                "Use `validate_async` or `validate_with_callbacks`"
            )

        if not self.is_asset_supported(asset):
            return Results(
                asset=desc,
                issues=[
                    Issue(
                        severity=IssueSeverity.ERROR,
                        message=f'"{desc}" is not a readable USD file and has no registered format handler.',
                    )
                ],
            )

        return self._validate(asset)

    async def validate_async(self, asset: AssetType) -> ResultsList:
        """
        Asynchronously run the enabled rules on the given asset. **(Concurrent Version)**

        If the asset is a folder/container URI it will be recursively searched for individual asset files and each
        applicable URI will be validated, with all results accumulated and indexed alongside the respective asset.

        .. note::
            Even a single asset will return a list of :py:class:`Results`, so it must be indexed via
            `results[0].asset`, `results[0].failures`, etc

        Args:
            asset (AssetType): A single Asset. Note this can be a file URI, folder/container URI,
            or a live `Usd.Stage`.

        Returns:
            All issues reported by the enabled rules, index aligned with their respective asset.
        """
        if isinstance(asset, Usd.Stage):
            result: Results = await self._validate_async(asset=asset, asset_progress_fn=None)
            results_list = ResultsList(results=[result])
            return replace(results_list, context=self.build_context(results_list))

        if not self._resolver.is_uri_found(asset):
            result: Results = self._access_failure(asset)
            return ResultsList(results=[result])

        all_assets = await self._check_entry(asset)
        return await self._validate_all_async(all_assets=all_assets, asset_validated_fn=None, asset_progress_fn=None)

    def validate_with_callbacks(
        self,
        asset: AssetType,
        asset_located_fn: AssetLocatedCallback | None = None,
        asset_validated_fn: AssetValidatedCallback | None = None,
        asset_progress_fn: AssetProgressCallback | None = None,
    ) -> asyncio.Task:
        """
        Asynchronously run the enabled rules on the given asset. **(Callbacks Version)**

        If the asset is validate-able (e.g. a USD layer file), `asset_located_fn` will be invoked before validation
        begins. When validation completes, `asset_validated_fn` will be invoked with the results.

        If the asset is a folder/container URI it will be recursively searched for individual asset files and each
        applicable URL will be validated, with `asset_located_fn` and `asset_validated_fn` being invoked once per
        validate-able asset.

        Args:
            asset: A single Asset. Note this can be a file URI, folder/container URI, or a live `Usd.Stage`.
            asset_located_fn: A callable to be invoked upon locating an individual asset. If `asset` is a single
                validate-able asset (e.g. a USD layer file) `asset_located_fn` will be called once. If `asset` is a
                folder/container URI `asset_located_fn` will be called once per validate-able asset within the container
                (e.g. once per USD layer file). Signature must be `cb(AssetType)` where str is the url of the located asset.
            asset_validated_fn: A callable to be invoked when validation of an individual asset has completed. If `asset`
                is itself a single validate-able asset (e.g. a USD layer file) `asset_validated_fn` will be called once.
                If `asset` is a folder/container `asset_validated_fn` will be called once per validate-able asset within
                the container (e.g. once per USD layer file). Signature must be `cb(results)`.
            asset_progress_fn: A callable to be invoked when validation of an individual asset is running.

        Returns:
            A task to control execution.
        """
        return self._run_in_background(
            coroutine=self._validate_with_callbacks_async(
                asset=asset,
                asset_located_fn=asset_located_fn,
                asset_progress_fn=asset_progress_fn,
                asset_validated_fn=asset_validated_fn,
            )
        )

    def _validate(self, asset: AssetType) -> Results:
        checker: ComplianceChecker = self._create_compliance_checker()
        if not checker.rules:
            return Results.create(
                asset=asset,
                issues=[
                    *checker.GetIssues(),
                    Issue(severity=IssueSeverity.ERROR, message="No rules or requirements have been enabled."),
                ],
            )
        desc: str = self.describe(asset)
        try:
            checker.check(asset)
        except Exception as e:
            try:
                message: str = f'Failed to Open "{desc}": {e}'
            except Exception:
                message: str = f'Failed to Open "{desc}"'
            return Results.create(
                asset=asset,
                issues=[
                    *checker.GetIssues(),
                    Issue(
                        severity=IssueSeverity.ERROR,
                        message=message,
                    ),
                ],
            )
        else:
            result = Results.create(
                asset=asset,
                issues=[*checker.GetIssues(), *self._issues],
            ).filter_by(self.predicate)
            return replace(result, context=self.build_context(result))

    @singledispatchmethod
    def build_context(self, results) -> ValidationContext | None:
        """Build a typed validation context summarising pass/fail for every enabled
        profile, feature, and requirement.

        Returns ``None`` when no profile/feature/capability scope is active so that
        callers can skip structured output entirely for plain rule-based validation.

        Args:
            results: Validation results to evaluate against enabled profiles/features.
        """
        raise NotImplementedError(f"Unknown type {type(results)}")

    @build_context.register
    def _(self, results: Results) -> ValidationContext | None:
        """Build context for a single asset, collecting failed requirements from its issues.

        Requirements fail on FAILURE, ERROR, or warnings covered by enabled fail_on_warning policies.
        """
        fails_validation = IssuePredicates.Or(
            IssuePredicates.IsFailure(), IssuePredicates.IsError(), self._fails_on_warning
        )
        failed_requirements = RequirementRefSet()
        for issue in results.issues:
            if not fails_validation(issue):
                continue
            if requirement := issue.requirement:
                failed_requirements.add(requirement)
        return ValidationContext.build(
            enabled_profiles=self.enabled_profiles,
            enabled_features=self.enabled_features,
            enabled_capabilities=self.enabled_capabilities,
            failed_requirements=failed_requirements,
        )

    @build_context.register
    def _(self, results: ResultsList) -> ValidationContext | None:
        """Build aggregate context for a batch, unioning failed requirements across all assets."""
        failed_requirements = RequirementRefSet()
        for result in results:
            per_context = self.build_context(result)
            if per_context is None:
                continue
            failed_requirements.update(per_context.failed_requirements)
        return ValidationContext.build(
            enabled_profiles=self.enabled_profiles,
            enabled_features=self.enabled_features,
            enabled_capabilities=self.enabled_capabilities,
            failed_requirements=failed_requirements,
        )

    def stamp_asset(self, asset: AssetType, results: Results, *, key: str = "asset_validator") -> Sdf.Layer | None:
        """Stamp the USD asset's customLayerData with validation profile metadata.

        Only stamps when profiles are enabled and no failures, errors, or policy-selected warnings occur.
        Skips silently otherwise.

        Args:
            asset: The asset to stamp (Usd.Stage or file path).
            results: Validation results to check for pass/fail.
            key: The top-level key in customLayerData to write under.
                Configurable to allow different consumers (e.g. "SimReady_Metadata").

        Returns:
            The :class:`Sdf.Layer` that was stamped, or ``None`` if stamping was
            skipped (no profiles enabled, validation failures, or unresolvable asset).
            Callers are responsible for saving the layer if persistence is required.
        """
        if not self.enabled_profiles:
            return None

        fails_validation = IssuePredicates.Or(
            IssuePredicates.IsFailure(), IssuePredicates.IsError(), self._fails_on_warning
        )
        has_failures = any(fails_validation(issue) for issue in results.issues)
        if has_failures:
            logger.debug("Skipping stamp: validation has failures.")
            return None

        if isinstance(asset, Usd.Stage):
            layer = asset.GetRootLayer()
        elif isinstance(asset, str):
            layer = Sdf.Layer.FindOrOpen(asset)
        else:
            layer = None

        if layer is None:
            logger.debug(f"Skipping stamp: could not resolve layer for '{asset}'.")
            return None

        profiles_data = {p.id: {"profile_version": str(p.version)} for p in self.enabled_profiles}

        plugin_versions = {p.distribution_name: p.version for p in PluginManager().loaded_plugins}

        custom_data = layer.customLayerData
        custom_data[key] = {
            "validation": {
                "profiles": profiles_data,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "validator_version": __version__,
                "plugins": plugin_versions,
            }
        }
        layer.customLayerData = custom_data
        profile_ids = list(profiles_data.keys())
        logger.debug(f"Stamped asset with profiles {profile_ids}")
        return layer

    async def _validate_async(self, asset: AssetType, asset_progress_fn: AssetProgressCallback | None) -> Results:
        asset_describe: str = self.describe(asset)
        checker: ComplianceChecker = self._create_compliance_checker()

        @lru_cache(maxsize=1)
        def report_progress(value: float) -> None:
            if asset_progress_fn is not None:
                results: Results = Results.create(asset=asset, issues=checker.partial_issues)
                asset_progress_fn(
                    AssetProgress(
                        asset=asset_describe,
                        progress=value,
                        results=results.filter_by(self.predicate),
                    )
                )

        try:
            if not checker.rules:
                return Results.create(
                    asset=asset,
                    issues=[
                        *checker.GetIssues(),
                        Issue(severity=IssueSeverity.ERROR, message="No rules or requirements have been enabled."),
                    ],
                )
            await checker.check_async(asset, callback=report_progress if asset_progress_fn else None)
        except Exception as e:
            try:
                message: str = f'Failed to Open "{asset_describe}": {e}'
            except Exception:
                message: str = f'Failed to Open "{asset_describe}"'
            return Results.create(
                asset=asset,
                issues=[*checker.GetIssues(), Issue(severity=IssueSeverity.ERROR, message=message)],
            )
        else:
            result = Results.create(
                asset=asset,
                issues=[*checker.GetIssues(), *self._issues],
            ).filter_by(self.predicate)
            return replace(result, context=self.build_context(result))
        finally:
            report_progress(1.0)

    def _run_in_background(self, coroutine: Coroutine) -> asyncio.Task:
        # Enqueue a coroutine. Save reference, to avoid a task disappearing mid-execution.
        task: asyncio.Task = asyncio.ensure_future(coroutine)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def _call_async(self, callback: Callable[[T], None] | None, arg: T) -> None:
        # run_in_executor to avoid blocking.
        if not callback:
            return
        await asyncio.to_thread(callback, arg)

    async def _validate_all_async(
        self,
        all_assets: list[AssetType],
        asset_progress_fn: AssetProgressCallback | None,
        asset_validated_fn: AssetValidatedCallback | None,
    ) -> ResultsList:
        results: list[Results] = []
        for asset in all_assets:
            result: Results = await self._validate_async(asset=asset, asset_progress_fn=asset_progress_fn)
            await self._call_async(asset_validated_fn, result)
            results.append(result)
        results_list = ResultsList(results=results)
        results_list = replace(results_list, context=self.build_context(results_list))
        return results_list

    async def _validate_with_callbacks_async(
        self,
        asset: AssetType,
        asset_located_fn: AssetLocatedCallback | None,
        asset_progress_fn: AssetProgressCallback | None,
        asset_validated_fn: AssetValidatedCallback | None,
    ) -> ResultsList:
        if isinstance(asset, Usd.Stage):
            await self._call_async(asset_located_fn, asset)
            result: Results = await self._validate_async(asset=asset, asset_progress_fn=asset_progress_fn)
            await self._call_async(asset_validated_fn, result)
            results_list = ResultsList(results=[result])
            results_list = replace(results_list, context=self.build_context(results_list))
            return results_list
        else:
            result: ResultsList | None = await self._access_failure_with_callbacks(
                asset, asset_located_fn, asset_progress_fn, asset_validated_fn
            )
            if result is not None:
                return result
            all_assets = await self._check_entry(asset, asset_located_fn=asset_located_fn)
            return await self._validate_all_async(all_assets, asset_progress_fn, asset_validated_fn)

    async def _access_failure_with_callbacks(
        self,
        url: str,
        asset_located_fn: AssetLocatedCallback | None,
        asset_progress_fn: AssetProgressCallback | None,
        asset_validated_fn: AssetValidatedCallback | None,
    ) -> ResultsList | None:
        if not self._resolver.is_uri_found(url):
            result: Results = self._access_failure(url)
            await self._call_async(asset_located_fn, url)
            await self._call_async(asset_progress_fn, AssetProgress(asset=url, progress=1.0))
            await self._call_async(asset_validated_fn, result)
            return ResultsList(results=[result])
        return None

    async def _check_entry(self, url: str, asset_located_fn: AssetLocatedCallback | None = None) -> list[str]:
        if self._resolver.is_uri_found(url):
            if self.is_asset_supported(url):
                await self._call_async(asset_located_fn, url)
                return [url]
            elif self._resolver.is_uri_prefix(url):
                return await self._check_children(url, asset_located_fn)
            else:
                return []
        else:
            return []

    async def _check_children(self, url: str, asset_located_fn: AssetLocatedCallback | None) -> list[str]:
        all_assets: list[str] = []
        for entry_url in self._resolver.list_uris(url):
            assets: list[str] = await self._check_entry(entry_url, asset_located_fn)
            all_assets.extend(assets)
        return all_assets

    @classmethod
    def _access_failure(cls, url: str) -> Results:
        return Results.create(
            asset=url, issues=[Issue(severity=IssueSeverity.ERROR, message=f'Accessing "{url}" failed')]
        )

    def _create_compliance_checker(self) -> ComplianceChecker:
        checker = ComplianceChecker(
            stats=self.stats,
            skip_variants=not self.variants,
            instance_prototypes=self.instance_prototypes,
            processes=self.processes,
            parameters=self.parameters,
            resolver=self._resolver,
        )
        for rule in self.rules:
            checker.AddRule(rule)
        return checker

    @property
    def stats(self) -> ValidationStats:
        """
        Returns
            Statistics about each validation run.
        """
        return self._stats

    @deprecated("Use ValidationEngine.enable_rule instead")
    def enableRule(self, rule: type[BaseRuleChecker]) -> None:
        self.enable_rule(rule)

    @deprecated("Use ValidationEngine.disable_rule instead")
    def disableRule(self, rule: type[BaseRuleChecker]) -> None:
        self.disable_rule(rule)

    @classmethod
    @deprecated("Use ValidationEngine.is_asset_supported instead")
    def isAssetSupported(cls, asset: AssetType) -> bool:
        return cls.is_asset_supported(asset)
