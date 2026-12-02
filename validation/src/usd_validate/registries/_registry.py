# SPDX-FileCopyrightText: Copyright (c) 2025-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#
from __future__ import annotations

import logging
from bisect import insort
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from functools import cached_property, total_ordering
from typing import Generic, TypeVar

from ..utils import EventListener, EventStream, SemVer, create_event_stream

K = TypeVar("K")
V = TypeVar("V")

logger = logging.getLogger(__name__)


__all__ = [
    "IdVersion",
    "Registry",
    "VersionedRegistry",
]


class Registry(Generic[K, V]):
    """
    A generic registry of key-value pairs.
    """

    def __init__(self):
        self._registry: dict[K, V] = {}

    def add(self, key: K, value: V) -> None:
        self._registry[key] = value
        self.event_stream.notify()

    def get(self, key: K, default: V | None = None) -> V | None:
        return self._registry.get(key, default)

    def clear(self) -> None:
        self._registry.clear()
        self.event_stream.notify()

    def __getitem__(self, key: K) -> V:
        return self._registry[key]

    def __delitem__(self, key: K) -> None:
        del self._registry[key]
        self.event_stream.notify()

    def __iter__(self) -> Iterator[V]:
        return iter(self._registry.values())

    def __len__(self) -> int:
        return len(self._registry)

    def keys(self) -> list[K]:
        return list(self._registry.keys())

    def values(self) -> list[V]:
        return list(self._registry.values())

    def items(self) -> list[tuple[K, V]]:
        return list(self._registry.items())

    @cached_property
    def event_stream(self) -> EventStream:
        return create_event_stream()

    def add_callback(self, callback: Callable[[], None]) -> EventListener:
        return self.event_stream.create_event_listener(callback)


@total_ordering
@dataclass(frozen=True)
class IdVersion:
    """
    A versioned identifier used as a registry key.

    Attributes:
        id: The string identifier (e.g. a requirement code or capability id).
        version: Optional. The semantic version.
    """

    id: str
    version: SemVer | None = None

    @classmethod
    def parse(cls, id_version: str) -> IdVersion:
        """
        Parse an identifier or identifier@version.

        Args:
            id_version: An identifier with an optional version.

        Returns:
            An IdVersion with the parsed identifier and semantic version. An omitted version is
            represented by None to select the latest registered version.

        Raises:
            ValueError: The identifier/version is empty or malformed.
        """
        identifier, separator, embedded_version = id_version.partition("@")
        identifier = identifier.strip()
        if not identifier:
            raise ValueError("The identifier must not be empty")
        version = None
        if separator:
            version = embedded_version.strip()
            if not version:
                raise ValueError("The version after '@' must not be empty")
            version = SemVer(version)
        return IdVersion(identifier, version)

    def __lt__(self, other: IdVersion) -> bool:
        if self.id != other.id:
            return self.id < other.id
        elif self.version is None:
            return False
        elif other.version is None:
            return True
        else:
            return self.version < other.version


class VersionedRegistry(Registry[IdVersion, V]):
    """
    A registry of values with versioned keys.
    """

    def __init__(self, values: list[V] | None = None):
        super().__init__()
        self._registry_by_id: dict[str, list[IdVersion]] = defaultdict(list)
        if values:
            for value in values:
                self.add(value)

    def create_key(self, value: V) -> IdVersion:
        raise NotImplementedError("Subclass must implement this method")

    def add(self, value: V) -> None:
        """
        Add a value to the registry.

        Args:
            value: The value to add.

        Raises:
            ValueError: If the value already exists in the registry.
        """
        key: IdVersion = self.create_key(value)
        if key in self._registry:
            raise ValueError(f"Value with key {key} already exists")
        super().add(key, value)
        insort(self._registry_by_id[key.id], key)

    def add_all(self, values: Iterable[V]) -> bool:
        """Add every value, returning False if any ValueError was skipped."""
        success = True
        for value in values:
            try:
                self.add(value)
            except ValueError:
                logger.debug("Value %s already registered, skipping", value)
                success = False
        return success

    def remove(self, value: V) -> None:
        """
        Remove a value from the registry.

        Args:
            value: The value to remove.

        Raises:
            ValueError: If the value is not found in the registry.
        """
        key: IdVersion = self.create_key(value)
        if key not in self._registry:
            raise ValueError(f"Value with key {key} not found")
        del self[key]

    def remove_all(self, values: Iterable[V]) -> bool:
        """Remove every value, returning False if any ValueError was skipped."""
        success = True
        for value in values:
            try:
                self.remove(value)
            except ValueError:
                logger.debug("Value %s not registered, skipping", value)
                success = False
        return success

    def find(self, id: str, version: str | SemVer | None = None) -> V | None:
        """
        Find a value by ID and version. If version is not provided, returns the latest.

        Args:
            id: The identifier to look up.
            version: The exact version to find. If ``None`` or ``SemVer.LATEST``, returns the latest.

        Returns:
            The value matching the exact ID and version, or ``None`` if not found.
        """
        keys = self._registry_by_id[id]
        if not keys:
            return None
        if not version or version == SemVer.LATEST:
            return self[keys[-1]]
        version = SemVer(version) if isinstance(version, str) else version
        key = IdVersion(id, version)
        return self._registry.get(key)

    def resolve(self, id: str, version: str | SemVer | None = None) -> V | None:
        """
        Find a compatible value by ID and version (same major, >= requested version).

        Args:
            id: The identifier to look up.
            version: The minimum required version. If ``None`` or ``SemVer.LATEST``, returns the latest.

        Returns:
            The latest compatible value, or ``None`` if no compatible version is found.
        """
        keys = self._registry_by_id[id]
        if not keys:
            return None
        if not version or version == SemVer.LATEST:
            return self[keys[-1]]
        version = SemVer(version) if isinstance(version, str) else version
        for key in reversed(keys):
            if key.version.is_compatible(version):
                return self[key]
        return None

    def clear(self) -> None:
        self._registry_by_id.clear()
        super().clear()

    def latest_keys(self) -> list[IdVersion]:
        return [values[-1] for values in self._registry_by_id.values() if values]

    def latest_values(self) -> list[V]:
        return [self[key] for key in self.latest_keys()]

    def __delitem__(self, key: IdVersion) -> None:
        self._registry_by_id[key.id].remove(key)
        super().__delitem__(key)
