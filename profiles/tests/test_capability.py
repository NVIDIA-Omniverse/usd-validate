# SPDX-FileCopyrightText: Copyright (c) 2025-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

import unittest

from usd_profiles.api import Capability, Requirement, RequirementRef


class TestCapability(unittest.TestCase):

    def test_dto_fields(self):
        capability = Capability(
            id="semantic_labels", version="1.0.0", path="capabilities/semantic_labels", requirements=[]
        )

        self.assertEqual(capability.id, "semantic_labels")
        self.assertEqual(capability.version, "1.0.0")
        self.assertEqual(capability.path, "capabilities/semantic_labels")
        self.assertEqual(capability.requirements, [])
        self.assertEqual(capability.fail_on_warning, [])

    def test_fail_on_warning_preserves_definitions_and_references(self):
        definition = Requirement(code="GEOMETRY.001", version="1.0.0")
        reference = RequirementRef("GEOMETRY.001", "2.0.0")
        value = Capability(
            id="geometry",
            version="1.0.0",
            path="",
            requirements=[definition, reference],
            fail_on_warning=[definition, reference],
        )

        self.assertIs(value.fail_on_warning[0], definition)
        self.assertIs(value.fail_on_warning[1], reference)
