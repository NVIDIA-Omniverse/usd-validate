# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace

from usd_profiles.api import (
    Capability,
    Requirement,
    RequirementRef,
    RequirementRefProtocol,
)

from ._identifiers import qualify_identifier, qualify_owned_identifier


@dataclass(frozen=True, kw_only=True)
class RequirementDescriptorEnricher:
    """Add loader namespace context to parsed requirement definitions."""

    reverse_domain: str = ""

    def enrich(self, requirement: Requirement | RequirementRef) -> Requirement | RequirementRef:
        """Qualify a requirement definition or lazy reference without resolving it."""
        qualifier = qualify_owned_identifier if isinstance(requirement, Requirement) else qualify_identifier
        return replace(
            requirement,
            code=qualifier(requirement.code, self.reverse_domain),
        )

    def enrich_capability(self, capability: Capability) -> Capability:
        """Qualify a capability definition, its requirement values, and the references listed in ``fail_on_warning``."""
        return replace(
            capability,
            id=qualify_owned_identifier(capability.id, self.reverse_domain),
            requirements=[self.enrich(requirement) for requirement in capability.requirements],
            fail_on_warning=[self.enrich(requirement) for requirement in capability.fail_on_warning],
        )


def match_requirement_refs(
    references: Iterable[RequirementRefProtocol],
    requirements: Iterable[RequirementRefProtocol],
) -> list[RequirementRef]:
    """
    Match references against requirements, filling omitted versions.

    Args:
        references: The references to match, in authored order.
        requirements: Available definitions or references; the first match supplies an omitted version.

    Returns:
        Matching references in authored order.

    Raises:
        ValueError: An entry is unknown, mismatched, or repeated.
    """
    versions: dict[str, list[str | None]] = {}
    for requirement in requirements:
        versions.setdefault(requirement.code, []).append(requirement.version)

    selected: list[RequirementRef] = []
    for reference in references:
        if reference.code not in versions:
            raise ValueError(f"Requirements does not list {reference!r}")
        matches = versions[reference.code]
        if reference.version is None:
            version = matches[0]
        else:
            if reference.version not in matches:
                raise ValueError(f"Requirements does not select {reference!r}")
            version = reference.version
        resolved = RequirementRef(reference.code, version)
        if resolved in selected:
            raise ValueError(f"Reference appears more than once: {reference!r}")
        selected.append(resolved)
    return selected
