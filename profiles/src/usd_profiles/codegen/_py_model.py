# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from dataclasses import dataclass
from math import sqrt
from typing import Any, Generic, TypeVar

from usd_profiles.api import (
    Capability,
    Example,
    ExampleResult,
    ExampleSnippet,
    Feature,
    FeatureRef,
    Parameter,
    ParameterType,
    Profile,
    ProfileFeature,
    Requirement,
    RequirementRef,
)
from usd_profiles.descriptors._identifiers import qualify_owned_identifier
from usd_profiles.model import IdVersion, Naming, Version
from usd_profiles.store import (
    CapabilityStore,
    ExampleStore,
    FeatureStore,
    ParameterStore,
    ProfileStore,
    RequirementStore,
    SpecificationsStore,
)
from usd_profiles.store._keystore import VersionedRegistry

T = TypeVar("T")
U = TypeVar("U")


class PyLicenseParser:
    """Extract a source license header or supply the default generated header."""

    default_header = (
        "# SPDX-FileCopyrightText: Copyright (c) 2025-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.\n"
        "# SPDX-License-Identifier: Apache-2.0\n"
        "#\n"
    )

    def parse(self, header_from: str | None = None) -> str:
        """Return the first leading SPDX block with LF line endings, or the default generated header."""
        if header_from is None:
            return self.default_header
        with open(header_from, encoding="utf-8") as source:
            lines = source.read().splitlines(keepends=True)
        block: list[str] = []
        for line in lines:
            comment = line.strip()
            if comment.startswith("# SPDX-"):
                block.append(line)
            elif block:
                if comment == "#":
                    block.append(line)
                else:
                    break
            elif comment and not comment.startswith("#"):
                break
        if not block:
            raise ValueError(f"No leading SPDX comment block found in {header_from!r}")
        header = "".join(block)
        return header if header.endswith("\n") else header + "\n"


def _namespaced_id(identifier: str, namespace: str) -> str:
    return qualify_owned_identifier(identifier, namespace)


def _strip_namespace(identifier: str, namespace: str) -> str:
    prefix = f"{namespace.rstrip('.')}."
    return identifier.removeprefix(prefix) if namespace and identifier.startswith(prefix) else identifier


@dataclass(frozen=True)
class PyParameter:
    parameter: Parameter

    @property
    def display_name(self) -> str:
        return self.parameter.display_name

    @property
    def type(self) -> ParameterType:
        return self.parameter.type

    @property
    def assigned_value(self) -> int | bool | float | str | tuple[float, ...] | None:
        return self.parameter.assigned_value

    @property
    def enum_values(self) -> tuple[str, ...] | None:
        return self.parameter.enum_values

    @property
    def enum_name(self) -> str:
        return Naming.enum_name(self.display_name)


@dataclass(frozen=True)
class PyExample:
    example: Example

    @property
    def snippet(self) -> ExampleSnippet:
        return self.example.snippet

    @property
    def display_name(self) -> str:
        return self.example.display_name

    @property
    def result(self) -> ExampleResult:
        return self.example.result

    @property
    def enum_name(self) -> str:
        suffix = "_OK" if self.result is ExampleResult.SUCCESS else "_NOK"
        return Naming.enum_name(self.display_name) + suffix

    @property
    def filename(self) -> str:
        digest = hashlib.sha256(self.snippet.content.encode("utf-8")).hexdigest()[:12]
        return f"{digest}.{self.snippet.language.value}"


@dataclass(frozen=True)
class PyRequirement:
    requirement: Requirement
    namespace: str = ""

    @property
    def version(self) -> str | None:
        return str(self.requirement.version) if self.requirement.version is not None else None

    @property
    def display_name(self) -> str:
        return self.requirement.display_name or self.requirement.code

    @property
    def message(self) -> str | None:
        return self.requirement.message

    @property
    def path(self) -> str:
        return self.requirement.path or ""

    @property
    def html_path(self) -> str | None:
        path = self.requirement.path
        return f"{path}.html" if path else None

    @property
    def compatibility(self) -> str | tuple[str, ...] | None:
        return self.requirement.compatibility

    @property
    def validator(self) -> str | None:
        return self.requirement.validator

    @property
    def tags(self) -> tuple[str, ...]:
        return self.requirement.tags

    @property
    def parameters(self) -> tuple[PyParameter, ...]:
        return tuple(PyParameter(parameter) for parameter in self.requirement.parameters)

    @property
    def examples(self) -> tuple[PyExample, ...]:
        return tuple(PyExample(example) for example in self.requirement.examples)

    @property
    def namespaced_id(self) -> str:
        return _namespaced_id(self.requirement.code, self.namespace)

    @property
    def enum_id(self) -> str:
        return Naming.enum_name(self.requirement.code, namespace=self.namespace)

    @property
    def enum_id_version(self) -> str:
        return Naming.enum_name(self.requirement.code, self.version, namespace=self.namespace)


@dataclass(frozen=True)
class PyCapability:
    capability: Capability
    namespace: str = ""

    @property
    def version(self) -> str | None:
        return str(self.capability.version) if self.capability.version is not None else None

    @property
    def namespaced_id(self) -> str:
        return _namespaced_id(self.capability.id, self.namespace)

    @property
    def enum_id(self) -> str:
        return Naming.enum_name(self.capability.id, namespace=self.namespace)

    @property
    def enum_id_version(self) -> str:
        return Naming.enum_name(self.capability.id, self.version, namespace=self.namespace)

    @property
    def class_name(self) -> str:
        return Naming.class_name(self.capability.id, namespace=self.namespace)

    @property
    def requirements_class_name(self) -> str:
        return f"{self.class_name}Requirements"

    @property
    def html_path(self) -> str | None:
        path = self.capability.path
        return f"{path}.html" if path else None

    @property
    def requirements(self) -> list[PyRequirement]:
        return [PyRequirement(requirement, self.namespace) for requirement in self.capability.requirements]

    @property
    def fail_on_warning(self) -> list[PyRequirement]:
        requirements: list[PyRequirement] = []
        for reference in self.capability.fail_on_warning:
            matches = [
                requirement
                for requirement in self.capability.requirements
                if requirement.code == reference.code
                and (reference.version is None or requirement.version == reference.version)
            ]
            if not matches:
                continue
            requirements.append(PyRequirement(matches[0], self.namespace))
        return requirements


@dataclass(frozen=True)
class PyFeature:
    feature: Feature
    namespace: str = ""

    @property
    def parameters(self) -> tuple[PyParameter, ...]:
        return tuple(PyParameter(parameter) for parameter in self.feature.parameters)

    @property
    def version(self) -> str | None:
        return str(self.feature.version) if self.feature.version is not None else None

    @property
    def namespaced_id(self) -> str:
        return _namespaced_id(self.feature.id, self.namespace)

    @property
    def enum_id(self) -> str:
        return Naming.enum_name(self.feature.id, namespace=self.namespace)

    @property
    def enum_id_version(self) -> str:
        return Naming.enum_name(self.feature.id, self.version, namespace=self.namespace)

    @property
    def html_path(self) -> str | None:
        path = self.feature.path
        return f"{path}.html" if path else None

    @property
    def requirements(self) -> list[Requirement | RequirementRef]:
        return self.feature.requirements

    @property
    def dependencies(self) -> list[Feature | FeatureRef]:
        return self.feature.dependencies


@dataclass(frozen=True)
class PyProfile:
    profile: Profile
    namespace: str = ""

    @property
    def version(self) -> str | None:
        return str(self.profile.version) if self.profile.version is not None else None

    @property
    def namespaced_id(self) -> str:
        return _namespaced_id(self.profile.id, self.namespace)

    @property
    def enum_id(self) -> str:
        return Naming.enum_name(self.profile.id, namespace=self.namespace)

    @property
    def enum_id_version(self) -> str:
        return Naming.enum_name(self.profile.id, self.version, namespace=self.namespace)

    @property
    def html_path(self) -> str | None:
        path = self.profile.path
        return f"{path}.html" if path else None

    @property
    def features(self) -> list[ProfileFeature]:
        return self.profile.profile_features


class PyStoreView(Generic[T, U]):
    """Share collection operations while subclasses adapt individual values."""

    store: VersionedRegistry[T]
    namespace: str

    def _wrap(self, value: T) -> U:
        raise NotImplementedError("Subclasses must implement this method")

    def __iter__(self) -> Iterator[U]:
        return (self._wrap(value) for value in self.store)

    def __len__(self) -> int:
        return len(self.store)

    def find(self, key: Any) -> U | None:
        if value := self.store.find(key):
            return self._wrap(value)
        return None

    def latest_values(self) -> list[U]:
        return [self._wrap(value) for value in self.store.latest_values()]


@dataclass(frozen=True)
class PyRequirementStore(PyStoreView[Requirement, PyRequirement]):
    store: RequirementStore
    namespace: str = ""

    def _wrap(self, requirement: Requirement) -> PyRequirement:
        return PyRequirement(requirement, self.namespace)

    def find(self, key: Any) -> PyRequirement | None:
        if requirement := self.store.find(key):
            return self._wrap(requirement)
        elif isinstance(key, IdVersion):
            local_key = IdVersion(_strip_namespace(key.id, self.namespace), key.version)
            if local_key != key and (requirement := self.store.find(local_key)):
                return self._wrap(requirement)
        else:
            return None

    def find_all(self, keys: list[Requirement | RequirementRef]) -> list[PyRequirement | RequirementRef]:
        requirements: list[PyRequirement | RequirementRef] = []
        for key in keys:
            lookup_key = IdVersion(key.code, Version(key.version) if key.version else None)
            if requirement := self.find(lookup_key):
                requirements.append(requirement)
            else:
                requirements.append(RequirementRef(key.code, str(key.version) if key.version is not None else None))
        return requirements

    @staticmethod
    def is_requirement_ref(requirement: PyRequirement | RequirementRef) -> bool:
        return isinstance(requirement, RequirementRef)


@dataclass(frozen=True)
class PyCapabilityStore(PyStoreView[Capability, PyCapability]):
    store: CapabilityStore
    namespace: str = ""

    @property
    def has_requirements(self) -> bool:
        return self.store.has_requirements

    @property
    def has_parameters(self) -> bool:
        return self.store.has_parameters

    def _wrap(self, capability: Capability) -> PyCapability:
        return PyCapability(capability, self.namespace)


@dataclass(frozen=True)
class PyFeatureStore(PyStoreView[Feature, PyFeature]):
    store: FeatureStore
    namespace: str = ""

    @property
    def has_parameters(self) -> bool:
        return any(feature.parameters for feature in self.store)

    @property
    def has_feature_refs(self) -> bool:
        return any(
            self.is_feature_ref(dependency) for feature in self for dependency in self.find_dependencies(feature)
        )

    def _wrap(self, feature: Feature) -> PyFeature:
        return PyFeature(feature, self.namespace)

    @staticmethod
    def _unwrap(feature: Feature | PyFeature) -> Feature:
        return feature.feature if isinstance(feature, PyFeature) else feature

    def find(self, key: Feature | FeatureRef | IdVersion) -> PyFeature | None:
        if isinstance(key, Feature):
            key = FeatureRef(key.id, key.version)
        if feature := self.store.find(key):
            return self._wrap(feature)
        elif isinstance(key, FeatureRef):
            version = Version(key.version) if key.version else None
            return self.find(IdVersion(key.id, version))
        elif isinstance(key, IdVersion):
            local_key = IdVersion(_strip_namespace(key.id, self.namespace), key.version)
            if local_key != key and (feature := self.store.find(local_key)):
                return self._wrap(feature)
        return None

    def find_requirements(
        self, feature: PyFeature, requirements: PyRequirementStore
    ) -> list[PyRequirement | RequirementRef]:
        return requirements.find_all(self.resolve_requirements(feature))

    def find_fail_on_warning(
        self, feature: PyFeature, requirements: PyRequirementStore
    ) -> list[PyRequirement | RequirementRef]:
        return requirements.find_all(feature.feature.fail_on_warning)

    def resolve_requirements(self, feature: Feature | PyFeature) -> list[RequirementRef]:
        return self.store.resolve_requirements(self._unwrap(feature))

    def find_dependencies(self, feature: Feature | PyFeature) -> list[PyFeature | FeatureRef]:
        dependencies: list[PyFeature | FeatureRef] = []
        for dependency in self._unwrap(feature).dependencies:
            if resolved := self.find(dependency):
                dependencies.append(resolved)
            else:
                dependencies.append(dependency)
        return dependencies

    @staticmethod
    def is_feature_ref(feature: PyFeature | FeatureRef) -> bool:
        return isinstance(feature, FeatureRef)


@dataclass(frozen=True)
class PyProfileStore(PyStoreView[Profile, PyProfile]):
    store: ProfileStore
    namespace: str = ""

    def _wrap(self, profile: Profile) -> PyProfile:
        return PyProfile(profile, self.namespace)

    @staticmethod
    def find_features(profile: PyProfile, features: PyFeatureStore) -> list[tuple[ProfileFeature, PyFeature]]:
        return [
            (profile_feature, feature)
            for profile_feature in profile.features
            if (feature := features.find(profile_feature.feature))
        ]


@dataclass(frozen=True)
class PyParameterStore:
    store: ParameterStore

    def __iter__(self) -> Iterator[PyParameter]:
        return (PyParameter(parameter) for parameter in self.store)

    def __len__(self) -> int:
        return len(self.store)


@dataclass(frozen=True)
class PyExampleStore:
    store: ExampleStore

    def __iter__(self) -> Iterator[PyExample]:
        examples: dict[str, PyExample] = {}
        for example in self.store:
            py_example = PyExample(example)
            if existing := examples.get(py_example.enum_name):
                if existing.example != example:
                    raise ValueError(f"Example with name {py_example.enum_name} already exists")
                continue
            examples[py_example.enum_name] = py_example
            yield py_example

    def __len__(self) -> int:
        return len(self.store)

    def partition(self) -> Iterator[tuple[str, PyExample]]:
        partition_size = max(1, int(sqrt(len(self.store))))
        examples = list(self)
        for partition_index, start_index in enumerate(range(0, len(examples), partition_size)):
            for example in examples[start_index : start_index + partition_size]:
                yield (f"{partition_index:02x}", example)


@dataclass(frozen=True)
class PythonStoreView:
    store: SpecificationsStore
    namespace: str = ""

    @property
    def requirements(self) -> PyRequirementStore:
        return PyRequirementStore(self.store.requirements, self.namespace)

    @property
    def capabilities(self) -> PyCapabilityStore:
        return PyCapabilityStore(self.store.capabilities, self.namespace)

    @property
    def profiles(self) -> PyProfileStore:
        return PyProfileStore(self.store.profiles, self.namespace)

    @property
    def features(self) -> PyFeatureStore:
        return PyFeatureStore(self.store.features, self.namespace)

    @property
    def parameters(self) -> PyParameterStore:
        return PyParameterStore(self.store.parameters)

    @property
    def examples(self) -> PyExampleStore:
        return PyExampleStore(self.store.examples)
