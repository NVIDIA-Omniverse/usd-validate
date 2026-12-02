# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

from __future__ import annotations

import re
from collections.abc import Sequence
from enum import Enum

from usd_profiles.api import Tag, TagProtocol


class Tags(Tag, Enum):
    """
    Tags for requirements.

    Args:
        display_name: The display name of the tag
        title: The title of the tag
        emoji: The emoji of the tag
        priority: The sorting priority (lower = higher priority)
    """

    ESSENTIAL = ("essential", "Essential Requirement", "🔑", 0)
    CORRECTNESS = ("correctness", "Correctness Requirement", "✅", 1)
    LIMITATION = ("limitation", "Limitation of the 'compatible' software", "⛔", 2)
    HIGH_QUALITY = ("high-quality", "High Quality Recommendation", "💎", 3)
    PERFORMANCE = ("performance", "Performance Recommendation", "🚀", 4)
    UNKNOWN = ("unknown", "Unknown Tag", "❓", 0)

    @classmethod
    def from_name(cls, display_name: str) -> TagProtocol | None:
        """Resolve a built-in name or alias case-insensitively; return None if unknown."""
        aliases: dict[str, Tags] = {tag.display_name: tag for tag in cls}
        aliases.update(
            {
                "core": cls.ESSENTIAL,
                "high quality": cls.HIGH_QUALITY,
                "highquality": cls.HIGH_QUALITY,
            }
        )
        return aliases.get(display_name.strip().lower())

    @classmethod
    def from_role(cls, role: str) -> TagProtocol | None:
        """Resolve a single role such as {tag}`performance`, or a plain name."""
        match = re.search(r"\{tag\}`([^`]*)`", role)
        return cls.from_name(match.group(1) if match else role)


def tag_priority(tags: Sequence[str]) -> int:
    known_tags = (Tags.from_name(tag) for tag in tags)
    return min((tag.priority if tag is not None else 5 for tag in known_tags), default=0)
