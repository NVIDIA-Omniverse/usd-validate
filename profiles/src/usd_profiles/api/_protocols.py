# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from ._dataclasses import Example, ParameterType


@runtime_checkable
class CompatibilityProtocol(Protocol):
    """Presentation metadata shared by built-in and custom compatibility values."""

    @property
    def display_name(self) -> str: ...

    @property
    def title(self) -> str: ...

    @property
    def style(self) -> str: ...


@runtime_checkable
class TagProtocol(Protocol):
    """Presentation metadata shared by built-in and custom tags."""

    @property
    def display_name(self) -> str: ...

    @property
    def title(self) -> str: ...

    @property
    def emoji(self) -> str: ...

    @property
    def priority(self) -> int: ...


@runtime_checkable
class ParameterProtocol(Protocol):
    """A protocol definition of a requirement parameter."""

    display_name: str
    type: ParameterType
    assigned_value: int | bool | float | str | tuple[float, ...] | None
    enum_values: tuple[str, ...] | None


@runtime_checkable
class RequirementProtocol(Protocol):
    """A protocol definition of requirement."""

    code: str
    version: str | None
    display_name: str | None
    message: str | None
    path: str | None
    compatibility: str | tuple[str, ...] | None
    validator: str | None
    tags: tuple[str, ...]
    parameters: tuple[ParameterProtocol, ...]
    examples: tuple[Example, ...]


@runtime_checkable
class RequirementRefProtocol(Protocol):
    """A protocol definition of a requirement reference."""

    code: str
    version: str | None


@runtime_checkable
class CapabilityProtocol(Protocol):
    """A protocol definition of capability."""

    id: str
    version: str
    path: str
    requirements: list[RequirementProtocol | RequirementRefProtocol]
    custom_data: dict[str, Any]
    # fail_on_warning: Sequence[RequirementProtocol | RequirementRefProtocol]


@runtime_checkable
class FeatureRefProtocol(Protocol):
    """A protocol definition of a feature reference."""

    id: str
    version: str | None


@runtime_checkable
class FeatureProtocol(Protocol):
    """A protocol definition of feature."""

    id: str
    version: str
    path: str
    requirements: list[RequirementProtocol | RequirementRefProtocol]
    dependencies: list[FeatureProtocol | FeatureRefProtocol]
    parameters: tuple[ParameterProtocol, ...]
    custom_data: dict[str, Any]
    # fail_on_warning: Sequence[RequirementProtocol | RequirementRefProtocol]


@runtime_checkable
class ProfileFeatureProtocol(Protocol):
    """A protocol definition of a profile feature reference."""

    feature: FeatureProtocol | FeatureRefProtocol
    optional: bool


@runtime_checkable
class ProfileProtocol(Protocol):
    """A protocol definition of profile."""

    id: str
    version: str | None
    path: str
    features: list[FeatureProtocol | FeatureRefProtocol]
    capabilities: list[CapabilityProtocol]
    profile_features: list[ProfileFeatureProtocol]
    display_name: str | None
    message: str | None
