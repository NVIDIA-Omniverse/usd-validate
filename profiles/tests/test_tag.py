# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

import unittest

from usd_profiles.model import Tags, tag_priority


class TestTag(unittest.TestCase):
    def test_tag_priority_uses_highest_priority_tag(self):
        self.assertEqual(
            tag_priority((Tags.PERFORMANCE.display_name, Tags.ESSENTIAL.display_name)),
            Tags.ESSENTIAL.priority,
        )

    def test_tag_priority_defaults_to_zero(self):
        self.assertEqual(tag_priority(()), 0)
