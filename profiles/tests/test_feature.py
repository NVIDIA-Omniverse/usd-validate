# SPDX-FileCopyrightText: Copyright (c) 2025-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

import unittest

from usd_profiles.api import Feature, Requirement, RequirementRef


class TestFeature(unittest.TestCase):

    def test_feature_fields(self):
        feature = Feature(
            id="semantic_labels",
            version="1.0.0",
            path="docs/features/semantic_labels",
            requirements=[],
        )

        self.assertEqual(feature.id, "semantic_labels")
        self.assertEqual(feature.version, "1.0.0")
        self.assertEqual(feature.path, "docs/features/semantic_labels")
        self.assertEqual(feature.requirements, [])
        self.assertEqual(feature.dependencies, [])
        self.assertEqual(feature.custom_data, {})
        self.assertEqual(feature.fail_on_warning, [])

    def test_fail_on_warning_preserves_definitions_and_references(self):
        definition = Requirement(code="GEOMETRY.001", version="1.0.0")
        reference = RequirementRef("GEOMETRY.001", "2.0.0")
        value = Feature(
            id="geometry",
            version="1.0.0",
            path="",
            requirements=[definition, reference],
            fail_on_warning=[definition, reference],
        )

        self.assertIs(value.fail_on_warning[0], definition)
        self.assertIs(value.fail_on_warning[1], reference)
