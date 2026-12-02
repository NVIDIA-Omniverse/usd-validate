# SPDX-FileCopyrightText: Copyright (c) 2025-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

import re
from dataclasses import dataclass, field
from enum import Enum
from functools import cached_property
from importlib.resources import files
from typing import Any

_FLOAT_TUPLE_TYPE_RE = re.compile(r"tuple\[\s*(?:float(?:\s*,\s*float)*|float\s*,\s*\.\.\.)\s*\]", re.IGNORECASE)


@dataclass(frozen=True)
class Tag:
    """Presentation metadata for built-in and custom tags."""

    display_name: str
    title: str
    emoji: str = ""
    priority: int = 5


@dataclass(frozen=True)
class Compatibility:
    """Presentation metadata for built-in and custom compatibility values."""

    display_name: str
    title: str
    style: str = "tag-compatibility"


class ParameterType(str, Enum):
    """Valid parameter types for requirements."""

    INT = "int"
    BOOL = "bool"
    FLOAT = "float"
    FLOAT_TUPLE = "tuple[float, ...]"
    ENUM = "enum"

    @classmethod
    def _missing_(cls, value: object):
        if isinstance(value, str) and _FLOAT_TUPLE_TYPE_RE.fullmatch(value.strip()):
            return cls.FLOAT_TUPLE
        return None


@dataclass(frozen=True)
class Parameter:
    display_name: str
    type: ParameterType
    assigned_value: int | bool | float | str | tuple[float, ...] | None = None
    enum_values: tuple[str, ...] | None = None


class ExampleResult(str, Enum):
    SUCCESS = "success"
    FAILURE = "failure"


class ExampleSnippetLanguage(str, Enum):
    PYTHON = "python"
    USD = "usd"


@dataclass(frozen=True)
class ExampleSnippet:
    language: ExampleSnippetLanguage
    path: str | None = None
    inline_content: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if self.path is None and self.inline_content is None:
            raise ValueError("ExampleSnippet requires path or inline_content")

    @cached_property
    def content(self) -> str:
        if self.inline_content is not None:
            return self.inline_content
        if not __package__:
            raise ValueError("__package__ not found")
        package_name: str = __package__.rsplit(".", 1)[0]
        resource_files = files(package_name) / self.path
        return resource_files.read_text(encoding="utf-8")


@dataclass(frozen=True)
class Example:
    snippet: ExampleSnippet
    display_name: str
    result: ExampleResult


@dataclass(frozen=True)
class Requirement:
    code: str
    version: str | None = None
    display_name: str | None = None
    message: str | None = None
    path: str | None = None
    compatibility: str | tuple[str, ...] | None = None
    validator: str | None = None
    tags: tuple[str, ...] = ()
    parameters: tuple[Parameter, ...] = ()
    examples: tuple[Example, ...] = ()


@dataclass(frozen=True)
class RequirementRef:
    """A reference to a requirement owned by another package."""

    code: str
    version: str | None = None


@dataclass(frozen=True)
class Capability:
    id: str
    version: str
    path: str
    requirements: list[Requirement | RequirementRef] = field(default_factory=list, hash=False)
    custom_data: dict[str, Any] = field(default_factory=dict, hash=False)
    fail_on_warning: list[Requirement | RequirementRef] = field(default_factory=list, hash=False)


@dataclass(frozen=True)
class FeatureRef:
    """A reference to another feature."""

    id: str
    version: str | None = None


@dataclass(frozen=True)
class Feature:
    id: str
    version: str
    path: str
    requirements: list[Requirement | RequirementRef] = field(default_factory=list)
    dependencies: list["Feature | FeatureRef"] = field(default_factory=list)
    parameters: tuple[Parameter, ...] = ()
    custom_data: dict[str, Any] = field(default_factory=dict)
    fail_on_warning: list[Requirement | RequirementRef] = field(default_factory=list)


@dataclass(frozen=True)
class ProfileFeature:
    feature: Feature | FeatureRef
    optional: bool = False


@dataclass(frozen=True)
class Profile:
    id: str
    version: str | None
    path: str
    features: list[Feature | FeatureRef] = field(default_factory=list)
    capabilities: list[Capability] = field(default_factory=list)
    profile_features: list[ProfileFeature] = field(default_factory=list)
    display_name: str | None = None
    message: str | None = None
