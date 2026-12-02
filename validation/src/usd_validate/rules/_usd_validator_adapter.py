# SPDX-FileCopyrightText: Copyright (c) 2024-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

from __future__ import annotations

import logging
from abc import abstractmethod
from collections.abc import Iterable, Sequence
from contextlib import ExitStack
from dataclasses import dataclass, replace
from functools import cached_property, partial
from typing import Any, ClassVar, Protocol, final, runtime_checkable

from pxr import Gf, Sdf, Tf, Usd

from .._issues import Issue, IssueSeverity, Suggestion
from ..registries import Requirement, RequirementsRegistry
from ._base import BaseRuleChecker

__all__ = [
    "UsdValidatorAdapter",
    "ValidatorErrorProtocol",
    "ValidatorErrorSiteProtocol",
    "ValidatorFixProtocol",
    "ValidatorFixer",
    "ValidatorFixerProtocol",
    "ValidatorProtocol",
    "ValidatorTaskProtocol",
]

logger = logging.getLogger(__name__)


@runtime_checkable
class ValidatorErrorSiteProtocol(Protocol):
    """
    Temporary protocol for backward compatibility with UsdValidation.
    """

    def GetPrim(self) -> Usd.Prim | None: ...
    def GetProperty(self) -> Usd.Property | None: ...
    def GetPrimSpec(self) -> Sdf.PrimSpec | None: ...
    def GetPropertySpec(self) -> Sdf.PropertySpec | None: ...
    def GetLayer(self) -> Sdf.Layer | None: ...
    def GetStage(self) -> Usd.Stage | None: ...


@runtime_checkable
class ValidatorErrorProtocol(Protocol):
    """
    Temporary protocol for backward compatibility with UsdValidation.
    """

    def GetName(self) -> str: ...
    def GetMessage(self) -> str: ...
    def GetSites(self) -> list[ValidatorErrorSiteProtocol]: ...
    def GetType(self) -> Any: ...


@runtime_checkable
class ValidatorProtocol(Protocol):
    """
    Temporary protocol for backward compatibility with UsdValidation.
    """

    def Validate(self, obj: Any) -> list[ValidatorErrorProtocol]: ...
    def GetMetadata(self) -> Any: ...


@runtime_checkable
class ValidatorTaskProtocol(Protocol):
    """Callable for a Python prim validation task."""

    def __call__(self, prim: Usd.Prim, time_range: Any) -> Iterable[ValidatorErrorProtocol]: ...


@runtime_checkable
class ValidatorFixProtocol(Protocol):
    """Callable shared by adapter fixes and native ``fixerImplFn`` callbacks."""

    def __call__(self, error: ValidatorErrorProtocol, edit_target: Usd.EditTarget, time_code: Usd.TimeCode) -> bool: ...


@runtime_checkable
class ValidatorFixerProtocol(Protocol):
    """Python fixer declaration; attributes may be read-only and no inheritance is required."""

    @property
    def name(self) -> str: ...

    @property
    def description(self) -> str: ...

    @property
    def fix(self) -> ValidatorFixProtocol: ...

    @property
    def error_name(self) -> str: ...

    @property
    def can_apply(self) -> ValidatorFixProtocol | None: ...


@dataclass(frozen=True)
class ValidatorFixer:
    """Concrete :class:`ValidatorFixerProtocol`, optionally restricted by ``can_apply``."""

    name: str
    description: str
    fix: ValidatorFixProtocol
    error_name: str
    can_apply: ValidatorFixProtocol | None = None


class UsdValidatorAdapterMeta(type):
    """
    Metaclass for UsdValidatorAdapter.
    """

    def __contains__(cls, validator_name: str) -> bool:
        """
        Returns
            True if the validator is registered and loadable from a plugin. False otherwise.
        """
        try:
            from pxr import UsdValidation
        except ImportError:
            return False
        try:
            registry = UsdValidation.ValidationRegistry()
            return registry.GetOrLoadValidatorByName(validator_name) is not None
        except Tf.ErrorException:
            return False


class UsdValidatorAdapter(BaseRuleChecker, metaclass=UsdValidatorAdapterMeta):
    """Wrap a USD validator and its fixers, with optional Python task and fix fallbacks."""

    task: ClassVar[ValidatorTaskProtocol | None] = None
    fixers: ClassVar[Sequence[ValidatorFixerProtocol]] = ()

    @classmethod
    @abstractmethod
    def validator_name(cls) -> str: ...

    @final
    @classmethod
    def is_implemented(cls) -> bool:
        return cls.validator_name() in UsdValidatorAdapter

    @final
    @classmethod
    def _base_validator(cls) -> ValidatorProtocol | None:
        """
        Returns
            Gets the registered validator or load it from a plugin. None if not registered or not loadable.
        """
        try:
            from pxr import UsdValidation
        except ImportError:
            return None
        try:
            registry = UsdValidation.ValidationRegistry()
            return registry.GetOrLoadValidatorByName(cls.validator_name())
        except Tf.ErrorException:
            return None

    @final
    @classmethod
    def GetDescription(cls) -> str:
        validator = cls._base_validator()
        if validator is None:
            return super().GetDescription()
        return validator.GetMetadata().doc

    @final
    @cached_property
    def base_validator(self) -> ValidatorProtocol | None:
        """
        Returns:
            The underlying validator implementation, or None if the validator is not implemented.
        """
        return self._base_validator()

    @final
    def _AddValidatorError(self, error: ValidatorErrorProtocol) -> None:
        issues: list[Issue] = self._transform(error)
        self._issues.extend(issues)

    @final
    def _Validate(self, obj: Any) -> None:
        if self.base_validator is None:
            raise ValueError(f"Validator {self.validator_name()} not implemented")
        errors: list[ValidatorErrorProtocol] = list(self.base_validator.Validate(obj))
        for error in errors:
            self._AddValidatorError(error)

    @classmethod
    def _has_fallbacks(cls) -> bool:
        return (
            cls.task is not None
            or cls._CheckPrim is not UsdValidatorAdapter._CheckPrim
            or cls._CheckStage is not UsdValidatorAdapter._CheckStage
            or cls._CheckLayer is not UsdValidatorAdapter._CheckLayer
        )

    @final
    def CheckStage(self, stage: Usd.Stage) -> None:
        if self.is_implemented():
            self._Validate(stage)
        elif type(self)._CheckStage is not UsdValidatorAdapter._CheckStage:
            self._CheckStage(stage)
        elif not self._has_fallbacks():
            raise ValueError(f"Validator {self.validator_name()} not implemented")

    @final
    def CheckLayer(self, layer: Sdf.Layer) -> None:
        if self.is_implemented():
            self._Validate(layer)
        elif type(self)._CheckLayer is not UsdValidatorAdapter._CheckLayer:
            self._CheckLayer(layer)
        elif not self._has_fallbacks():
            raise ValueError(f"Validator {self.validator_name()} not implemented")

    @final
    def CheckPrim(self, prim: Usd.Prim) -> None:
        if self.is_implemented():
            self._Validate(prim)
        elif task := type(self).task:
            from pxr import UsdValidation

            time_range = UsdValidation.ValidationTimeRange(Gf.Interval.GetFullInterval(), True)
            for error in task(prim, time_range):
                self._AddValidatorError(error)
        elif type(self)._CheckPrim is not UsdValidatorAdapter._CheckPrim:
            self._CheckPrim(prim)
        elif not self._has_fallbacks():
            raise ValueError(f"Validator {self.validator_name()} not implemented")

    def _CheckStage(self, stage: Usd.Stage) -> None: ...

    def _CheckLayer(self, layer: Sdf.Layer) -> None: ...

    def _CheckPrim(self, prim: Usd.Prim) -> None: ...

    @staticmethod
    def _get_issue_severity(error: ValidatorErrorProtocol) -> IssueSeverity:
        try:
            error_type_name = error.GetType().name
        except AttributeError:
            logger.warning("Unable to determine native USD validation error severity; defaulting to failure.")
            return IssueSeverity.FAILURE

        match error_type_name:
            case "Error":
                return IssueSeverity.FAILURE
            case "Warn":
                return IssueSeverity.WARNING
            case "Info":
                return IssueSeverity.INFO
            case "None_":
                return IssueSeverity.NONE
            case _:
                logger.warning(
                    f"Unexpected native USD validation error severity '{error_type_name}'; defaulting to failure."
                )
                return IssueSeverity.FAILURE

    @final
    def _transform(self, error: ValidatorErrorProtocol) -> list[Issue]:
        """
        Transforms a validator error into issues.

        Args:
            error (ValidatorErrorProtocol): The validator error to transform.

        Returns:
            The issues corresponding to the validator error.
        """
        issue: Issue = Issue(
            message=error.GetMessage(),
            severity=self._get_issue_severity(error),
            rule=self.__class__,
            requirement=self._get_requirement(error),
            suggestions=tuple(self._get_suggestions(error)),
        )
        issues: list[Issue] = [
            replace(issue, at=at, suggestion=None)
            for site in error.GetSites()
            if (
                at := (
                    site.GetPrim()
                    or site.GetProperty()
                    or site.GetPrimSpec()
                    or site.GetPropertySpec()
                    or site.GetLayer()
                    or site.GetStage()
                )
            )
        ]
        return issues or [issue]

    def _get_suggestions(self, error: ValidatorErrorProtocol) -> Iterable[Suggestion]:
        """
        Returns suggestions for a validator error.

        Uses native fixers when available, otherwise declared Python ``fixers``.
        Override to replace or extend the suggestions.

        Args:
            error (ValidatorErrorProtocol): The validator error.

        Returns:
            The suggestions corresponding to the validator error.
        """

        def apply_native(stage, obj, *, fixer, _stages):
            edit_target = stage.GetEditTarget()
            with ExitStack() as contexts:
                for error_stage in _stages:
                    if error_stage is not None:
                        contexts.enter_context(Usd.EditContext(error_stage, edit_target))
                if not fixer.CanApplyFix(error, edit_target):
                    raise ValueError(f"Native fixer {fixer.name} cannot apply to the selected edit target")
                if not fixer.ApplyFix(error, edit_target):
                    raise ValueError(f"Native fixer {fixer.name} failed")

        def apply_python(stage, obj, *, fixer, _stages):
            edit_target = stage.GetEditTarget()
            with ExitStack() as contexts:
                for error_stage in _stages:
                    if error_stage is not None:
                        contexts.enter_context(Usd.EditContext(error_stage, edit_target))
                if fixer.can_apply is not None:
                    if not fixer.can_apply(error, edit_target, Usd.TimeCode.Default()):
                        raise ValueError(f"Fix for {error.GetName()} cannot apply to the selected edit target")
                if not fixer.fix(error, edit_target, Usd.TimeCode.Default()):
                    raise ValueError(f"Fix for {error.GetName()} failed")

        fixers = list(getattr(error, "GetFixersByErrorName", lambda: [])())
        # Error sites hold weak stage pointers; retain stages for deferred fixes.
        stages = tuple(site.GetStage() for site in error.GetSites())
        if fixers:
            for fixer in fixers:
                if fixer.IsAssociatedWithErrorName(error.GetName()):
                    yield Suggestion(partial(apply_native, fixer=fixer, _stages=stages), fixer.description)
        else:
            for fixer in type(self).fixers:
                if not fixer.error_name or fixer.error_name == error.GetName():
                    yield Suggestion(partial(apply_python, fixer=fixer, _stages=stages), fixer.description)

    def _get_requirement(self, error: ValidatorErrorProtocol) -> Requirement | None:
        """
        Returns the requirement corresponding to the validator error.

        Args:
            error (ValidatorErrorProtocol): The validator error.

        Returns:
            The requirement corresponding to the validator error.
        """
        registry: RequirementsRegistry = RequirementsRegistry()
        requirements: list[Requirement] = registry.get_requirements(self.__class__)
        return requirements[0] if requirements else None
