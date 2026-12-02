# SPDX-FileCopyrightText: Copyright (c) 2025-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#
from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator

from ..capabilities import (
    CapabilityProtocol,
    FeatureProtocol,
    FeatureRefProtocol,
    ProfileProtocol,
    RequirementRefProtocol,
)
from ..utils import EventListener, SemVer, deprecated, singleton
from ._capabilities import CapabilityRegistry
from ._features import FeatureRegistry
from ._registry import IdVersion, VersionedRegistry
from ._requirements import Requirement, RequirementRefSet, RequirementsRegistry

__all__ = [
    "Profile",
    "ProfileRegistry",
    "add_registry_profile_callback",
    "register_profile",
    "register_profiles",
    "unregister_profile",
    "unregister_profiles",
]


Profile = ProfileProtocol
""" Left for backwards compatibility. """


@singleton
class ProfileRegistry(VersionedRegistry[Profile]):
    """
    A singleton class that keeps profiles.
    """

    def __init__(self):
        super().__init__()

    def create_key(self, value: Profile) -> IdVersion:
        return IdVersion(value.id, SemVer(value.version))

    @property
    def profiles(self) -> list[Profile]:
        """Get all profiles (all versions)."""
        return list(self)

    def get_requirements(
        self, profile: Profile, *, optional: bool = True, recursive: bool = True
    ) -> list[Requirement | RequirementRefProtocol]:
        """
        Return requirements owned by a profile.

        Use profile_features when present, otherwise legacy features and
        capabilities. Resolve feature references through FeatureRegistry, then
        CapabilityRegistry. Include feature dependencies by default.

        Args:
            profile: The profile whose requirements should be returned.
            optional: Include optional profile features when available.
            recursive: Include requirements from feature dependencies.

        Returns:
            Unique requirements per code and version.
        """
        requirements = [
            requirement
            for feature in self.walk_members(profile, optional=optional, recursive=recursive)
            for requirement in feature.requirements
        ]
        return list(RequirementRefSet(RequirementsRegistry().resolve_requirements(requirements)))

    def get_fail_on_warning(
        self, profile: Profile, *, optional: bool = True, recursive: bool = True
    ) -> list[Requirement | RequirementRefProtocol]:
        """
        Collect fail_on_warning requirements from a profile's features and capabilities.

        Args:
            profile: The profile to collect policies from.
            optional: Include optional profile features when available.
            recursive: Include dependency policies.

        Returns:
            Unique resolved requirements or original references, matched by code and version.
        """
        requirements = [
            requirement
            for feature in self.walk_members(profile, optional=optional, recursive=recursive)
            for requirement in getattr(feature, "fail_on_warning", ())
        ]
        return list(RequirementRefSet(RequirementsRegistry().resolve_requirements(requirements)))

    def walk_members(
        self, profile: Profile, *, optional: bool = True, recursive: bool = True
    ) -> Iterator[FeatureProtocol | CapabilityProtocol]:
        """
        Walk a profile's features, capabilities, and dependencies.

        Args:
            profile: The profile to walk.
            optional: Include optional profile features when available.
            recursive: Include feature dependencies.

        Returns:
            An iterator of resolved features and capabilities, each yielded once.

        Raises:
            ValueError: A required profile feature is not registered.
        """
        selections: list[tuple[FeatureProtocol | FeatureRefProtocol | CapabilityProtocol, bool]] = []
        if profile_features := getattr(profile, "profile_features", ()):
            selections.extend(
                (entry.feature, entry.optional) for entry in profile_features if optional or not entry.optional
            )
        else:
            selections.extend((feature, True) for feature in getattr(profile, "features", ()))
            selections.extend((capability, True) for capability in getattr(profile, "capabilities", ()))

        feature_registry = FeatureRegistry()
        capability_registry = CapabilityRegistry()
        seen: set[tuple[bool, str, str | None]] = set()
        for selected, is_optional in selections:
            if not isinstance(selected, (FeatureProtocol, CapabilityProtocol)):
                feature_id, feature_version = selected.id, selected.version
                selected = feature_registry.find(feature_id, feature_version) or capability_registry.find(
                    feature_id, feature_version
                )
                if selected is None:
                    if is_optional:
                        continue
                    raise ValueError(
                        f"Required feature {feature_id!r} version {feature_version!r} "
                        f"referenced by profile {profile.id!r} version {profile.version!r} is not registered"
                    )
            features = (
                feature_registry.walk(selected, recursive=recursive)
                if isinstance(selected, FeatureProtocol)
                else (selected,)
            )
            for feature in features:
                key = (isinstance(feature, FeatureProtocol), feature.id, feature.version)
                if key not in seen:
                    seen.add(key)
                    yield feature

    @deprecated("Use add() instead")
    def add_profile(self, profile: Profile) -> None:
        """
        Add a profile to the registry.

        Args:
            profile: The profile to add

        Raises:
            ValueError: If a profile with the same ID and version already exists
        """
        self.add(profile)

    @deprecated("Use find() instead")
    def find_profile(self, id: str, version: str | None = None) -> Profile | None:
        """
        Find a profile by ID and version.

        Args:
            id: The profile ID
            version: The version to find, defaults to latest

        Returns:
            The profile if found, None otherwise
        """
        return self.find(id, version)


def register_profile(profile: Profile) -> None:
    """
    Register a profile.

    Args:
        profile: The profile to register.
    """
    ProfileRegistry().add(profile)


def unregister_profile(profile: Profile) -> None:
    """
    Unregister a profile.

    Args:
        profile: The profile to unregister.
    """
    ProfileRegistry().remove(profile)


def register_profiles(profiles: Iterable[Profile]) -> bool:
    """
    Register multiple profiles, skipping any already registered.

    Args:
        profiles: An iterable of profiles to register.

    Returns:
        True if every profile was registered, False if any were skipped.
    """
    return ProfileRegistry().add_all(profiles)


def unregister_profiles(profiles: Iterable[Profile]) -> bool:
    """
    Unregister multiple profiles by ID and version, skipping any not registered.

    Args:
        profiles: An iterable of profiles to unregister.

    Returns:
        True if every profile was unregistered, False if any were missing.
    """
    return ProfileRegistry().remove_all(profiles)


def add_registry_profile_callback(callback: Callable[[], None]) -> EventListener:
    """
    Add a callback to be called when a profile is registered or deregistered.
    Returns a subscription object that can be used to unsubscribe.

    Args:
        callback: The callback to add.

    Returns:
        A subscription object that can be used to unsubscribe.
    """
    return ProfileRegistry().add_callback(callback)
