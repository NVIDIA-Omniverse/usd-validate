# SPDX-FileCopyrightText: Copyright (c) 2025-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#
from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator

from ..capabilities import FeatureProtocol, FeatureRefProtocol, RequirementRefProtocol
from ..utils import EventListener, SemVer, singleton
from ._registry import IdVersion, VersionedRegistry
from ._requirements import Requirement, RequirementsRegistry

__all__ = [
    "Feature",
    "FeatureRegistry",
    "add_registry_feature_callback",
    "register_feature",
    "register_features",
    "unregister_feature",
    "unregister_features",
]


Feature = FeatureProtocol
""" Left for backwards compatibility. """


@singleton
class FeatureRegistry(VersionedRegistry[Feature]):
    """
    A registry of features.
    """

    def __init__(self):
        super().__init__()

    def create_key(self, value: Feature) -> IdVersion:
        return IdVersion(value.id, SemVer(value.version))

    @property
    def features(self) -> list[Feature]:
        """Get all features (all versions)."""
        return list(self)

    @property
    def latest_features(self) -> list[Feature]:
        """Get only the latest version of each feature."""
        return self.latest_values()

    def get_requirements(
        self, feature: Feature | FeatureRefProtocol, *, recursive: bool = True
    ) -> list[Requirement | RequirementRefProtocol]:
        """
        Return requirements owned by a feature, including its resolved dependencies by default.

        Args:
            feature: Either a feature or a feature ref protocol.
            recursive: Include requirements from feature dependencies.

        Returns:
            Feature requirements found in the registry, otherwise the original references.
        """
        registry = RequirementsRegistry()
        return [
            requirement
            for current in self.walk(feature, recursive=recursive)
            for requirement in registry.resolve_requirements(current.requirements)
        ]

    def get_fail_on_warning(
        self, feature: Feature | FeatureRefProtocol, *, recursive: bool = True
    ) -> list[Requirement | RequirementRefProtocol]:
        """
        Collect a feature's fail_on_warning requirements.

        Args:
            feature: A feature or reference.
            recursive: Include dependency policies.

        Returns:
            Resolved requirements or original references; empty when no policy is defined.
        """
        registry = RequirementsRegistry()
        return [
            requirement
            for current in self.walk(feature, recursive=recursive)
            for requirement in registry.resolve_requirements(list(getattr(current, "fail_on_warning", ())))
        ]

    def walk(self, feature: Feature | FeatureRefProtocol, *, recursive: bool = True) -> Iterator[FeatureProtocol]:
        """
        Walk a feature and its dependencies, skipping unresolved references and cycles.

        Args:
            feature: A feature or reference to start from.
            recursive: Include dependencies. Defaults to True.

        Returns:
            An iterator yielding each resolved feature once, starting with the selected feature.
        """
        queue: list[FeatureProtocol | FeatureRefProtocol] = [feature]
        seen: set[tuple[str, str | None]] = set()
        while queue:
            current: FeatureProtocol | FeatureRefProtocol = queue.pop()
            if (current.id, current.version) in seen:
                continue
            if not hasattr(current, "requirements"):
                resolved: Feature = self.find(current.id, current.version)
                if resolved is None:
                    continue
                current = resolved
            key: tuple[str, str | None] = (current.id, current.version)
            if key in seen:
                continue
            seen.add(key)
            yield current
            dependencies = getattr(current, "dependencies", [])
            if recursive and isinstance(dependencies, Iterable):
                queue.extend(dependencies)


def register_feature(feature: Feature) -> None:
    """
    Register a feature.

    Args:
        feature: The feature to register.
    """
    FeatureRegistry().add(feature)


def unregister_feature(feature: Feature) -> None:
    """
    Unregister a feature.

    Args:
        feature: The feature to unregister.
    """
    FeatureRegistry().remove(feature)


def register_features(features: Iterable[Feature]) -> bool:
    """
    Register multiple features, skipping any already registered.

    Args:
        features: An iterable of features to register.

    Returns:
        True if every feature was registered, False if any were skipped.
    """
    return FeatureRegistry().add_all(features)


def unregister_features(features: Iterable[Feature]) -> bool:
    """
    Unregister multiple features by ID and version, skipping any not registered.

    Args:
        features: An iterable of features to unregister.

    Returns:
        True if every feature was unregistered, False if any were missing.
    """
    return FeatureRegistry().remove_all(features)


def add_registry_feature_callback(callback: Callable[[], None]) -> EventListener:
    """
    Add a callback to be called when a feature is registered or deregistered.
    Returns a subscription object that can be used to unsubscribe.

    Args:
        callback: The callback to add.

    Returns:
        A subscription object that can be used to unsubscribe.
    """
    return FeatureRegistry().add_callback(callback)
