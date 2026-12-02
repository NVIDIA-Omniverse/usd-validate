# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#
from __future__ import annotations

import importlib
import logging
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from typing import Protocol, runtime_checkable

__all__ = [
    "RulePredicate",
    "RulePredicates",
    "is_importable",
    "should_skip",
    "skip_condition",
    "skip_if",
    "skip_unless",
]

_RULE_CONDITION_ATTR = "__usd_validate_rule_condition__"
logger = logging.getLogger(__name__)


@runtime_checkable
class RulePredicate(Protocol):
    def __call__(self) -> bool: ...


@dataclass(frozen=True, slots=True)
class _RuleCondition:
    predicate: RulePredicate
    reason: str | None = None

    def should_skip(self) -> bool:
        return bool(self.predicate())


class RulePredicates:
    @staticmethod
    def Create(condition: bool | RulePredicate) -> RulePredicate:
        if isinstance(condition, RulePredicate):
            return condition
        if isinstance(condition, bool):
            return lambda: condition
        raise TypeError("condition must be a bool or a callable returning bool.")

    @staticmethod
    def Not(condition: bool | RulePredicate) -> RulePredicate:
        predicate = RulePredicates.Create(condition)
        return lambda: not predicate()

    @staticmethod
    def IsImportable(module_name: str) -> RulePredicate:
        return is_importable(module_name)


def skip_if(condition: bool | RulePredicate, reason: str | None = None) -> Callable[[type], type]:
    """
    Decorate a validation rule so it is skipped at runtime when ``condition`` is true.

    Skipped rules remain registered. When a reason is provided, the compliance
    checker reports an informational issue; otherwise it skips silently. Predicates are
    evaluated when preparing validation, so runtime support checks can be deferred
    until plugins have registered their dependencies.
    """
    if reason is not None and not isinstance(reason, str):
        raise ValueError("reason must be a string or None.")

    predicate = RulePredicates.Create(condition)

    def decorator(rule_type: type) -> type:
        conditions = getattr(rule_type, _RULE_CONDITION_ATTR, ())
        setattr(
            rule_type,
            _RULE_CONDITION_ATTR,
            (
                *conditions,
                _RuleCondition(predicate=predicate, reason=reason),
            ),
        )
        return rule_type

    return decorator


def skip_unless(condition: bool | RulePredicate, reason: str | None = None) -> Callable[[type], type]:
    """
    Decorate a validation rule so it is skipped at runtime unless ``condition`` is true.

    Skipped rules remain registered. When a reason is provided, the compliance
    checker reports an informational issue; otherwise it skips silently. Predicates are
    evaluated when preparing validation, so runtime support checks can be deferred
    until plugins have registered their dependencies.
    """
    return skip_if(RulePredicates.Not(condition), reason=reason)


@cache
def is_importable(module_name: str) -> RulePredicate:
    """
    Return a cached predicate that checks whether ``module_name`` can be imported.

    This helper imports the module instead of only checking for a module spec,
    because optional schema packages can be discoverable while still failing to
    load due to missing native dependencies.
    """

    def predicate() -> bool:
        try:
            importlib.import_module(module_name)
        except ImportError:
            return False
        return True

    return predicate


def should_skip(rule_type: type) -> str | None:
    """
    Return the rule skip reason for ``rule_type``, or ``None`` when it should run.

    Silent skips return a generic reason so a matching condition is always truthy.
    """
    condition = skip_condition(rule_type)
    return (condition.reason or "Rule condition matched") if condition is not None else None


def skip_condition(rule_type: type) -> _RuleCondition | None:
    """Return the first matching skip condition, or ``None`` when the rule should run.

    The returned condition's optional ``reason`` is used for an informational issue.
    Each predicate is evaluated at most once per call.
    """
    for condition in getattr(rule_type, _RULE_CONDITION_ATTR, ()):
        try:
            if condition.should_skip():
                return condition
        except Exception as error:
            logger.exception(f"Failed to evaluate rule condition for rule {rule_type.__name__}")
            # Predicate failures remain visible even for otherwise silent conditions.
            return _RuleCondition(predicate=lambda: True, reason=f"Failed to evaluate rule condition: {error}")
    return None
