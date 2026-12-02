# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

from __future__ import annotations

import re
from enum import Enum

from usd_profiles.api import Compatibility, CompatibilityProtocol


class Compatibilities(Compatibility, Enum):
    """
    Compatibility levels for requirements.
    """

    COREUSD = ("core-usd", "Compatible with OpenUSD", "tag-openUSD")
    OPENUSD = ("open-usd", "Compatible with OpenUSD", "tag-openUSD")
    RTX = ("rtx", "Compatible with NVIDIA Omniverse RTX", "tag-nvidia")
    KIT = ("kit", "Compatible with NVIDIA Omniverse Kit", "tag-nvidia")
    KIT_107 = ("kit-107+", "Compatible with NVIDIA Omniverse Kit 1.0.7", "tag-nvidia")
    PHYSX = ("physx", "Compatible with NVIDIA PhysX", "tag-nvidia")
    OMNIVERSE = ("omniverse", "Compatible with NVIDIA Omniverse", "tag-nvidia")
    OTHER = ("other", "Compatible with other software", "tag-compatibility")

    @classmethod
    def from_name(cls, display_name: str) -> CompatibilityProtocol | None:
        """Resolve a built-in name or alias case-insensitively; return None if unknown."""
        aliases: dict[str, Compatibilities] = {c.display_name: c for c in cls}
        aliases.update(
            {
                "core usd": cls.COREUSD,
                "openusd": cls.OPENUSD,
                "open usd": cls.OPENUSD,
                "kit-107.0+": cls.KIT_107,
                "nvidia-omniverse": cls.OMNIVERSE,
                "nvidia omniverse": cls.OMNIVERSE,
            }
        )
        return aliases.get(display_name.strip().lower())

    @classmethod
    def from_role(cls, role: str) -> CompatibilityProtocol | None:
        """Resolve a single role such as {compatibility}`OpenUSD`, or a plain name."""
        match = re.search(r"\{compatibility\}`([^`]*)`", role)
        return cls.from_name(match.group(1) if match else role)
