# SPDX-FileCopyrightText: Copyright (c) 2025-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

import os
import unittest
from pathlib import Path

from usd_profiles.api import RequirementRef
from usd_profiles.markdown import CapabilitiesParser
from usd_profiles.model import Compatibilities, Tags


class TestCapabilitiesParser(unittest.TestCase):
    def test_parse_requirements_from_markdown_links(self):
        root = Path(__file__).parent / "resources" / "capability-links"
        source = root / "capability-geometry.md"
        capabilities = CapabilitiesParser(root_dir=str(root), path=str(source)).parse()

        self.assertEqual(len(capabilities), 1)
        self.assertEqual(capabilities[0].id, "geometry")
        self.assertEqual([requirement.code for requirement in capabilities[0].requirements], ["VG.RTX.002"])

    def test_parse(self):
        root_dir = os.path.join(os.path.dirname(__file__), "resources", "simple-spec")
        parser = CapabilitiesParser(root_dir=root_dir, path=root_dir)
        capabilities = parser.parse()

        self.assertEqual(len(capabilities), 1)
        self.assertEqual(capabilities[0].id, "geometry")
        self.assertEqual(capabilities[0].version, "1.0.0")
        self.assertEqual(capabilities[0].path, "capabilities/geometry/capability-geometry")
        self.assertEqual(len(capabilities[0].requirements), 1)
        self.assertEqual(capabilities[0].requirements[0].code, "VG.RTX.002")
        self.assertEqual(capabilities[0].requirements[0].display_name, "usdgeom-mesh-count")
        self.assertEqual(capabilities[0].requirements[0].message, "Use appropriate mesh count for scene.")
        self.assertEqual(capabilities[0].requirements[0].compatibility, Compatibilities.RTX.display_name)
        self.assertEqual(capabilities[0].requirements[0].tags, (Tags.PERFORMANCE.display_name,))

    def test_parse_fail_on_warning(self):
        root = Path(__file__).parent / "resources" / "fail-on-warning-spec"
        capabilities = CapabilitiesParser(root_dir=str(root), path=str(root / "capabilities")).parse()

        self.assertEqual(capabilities[0].fail_on_warning, [RequirementRef("VG.002", "1.0.0")])
