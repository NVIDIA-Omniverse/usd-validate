# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

import unittest

import omni.usd_profiles
import usd_profiles
import usd_profiles_nvidia


class TestCompatibility(unittest.TestCase):

    def test_root_exports(self):
        self.assertIs(usd_profiles_nvidia.CapabilityGraph, usd_profiles.CapabilityGraph)
        self.assertIs(usd_profiles_nvidia.PythonGenerator, usd_profiles.PythonGenerator)
        self.assertIs(usd_profiles_nvidia.SpecificationsLoader, usd_profiles.SpecificationsLoader)
        self.assertEqual(usd_profiles_nvidia.__version__, usd_profiles.__version__)

    def test_omni_exports(self):
        self.assertIs(omni.usd_profiles.CapabilityGraph, usd_profiles.CapabilityGraph)
        self.assertEqual(omni.usd_profiles.__version__, usd_profiles.__version__)

    def test_api_exports(self):
        import usd_profiles.api
        import usd_profiles_nvidia.api

        self.assertIs(usd_profiles_nvidia.api.Requirement, usd_profiles.api.Requirement)
        self.assertIs(usd_profiles_nvidia.api.FeatureRef, usd_profiles.api.FeatureRef)

    def test_module_entry_points(self):
        import omni.usd_profiles.codegen
        import usd_profiles_nvidia.codegen
        import usd_profiles_nvidia.lock
        from usd_profiles.codegen.__main__ import main as codegen_main
        from usd_profiles.lock.__main__ import main as lock_main

        self.assertIs(usd_profiles_nvidia.codegen.main, codegen_main)
        self.assertIs(omni.usd_profiles.codegen.main, codegen_main)
        self.assertIs(usd_profiles_nvidia.lock.main, lock_main)

    def test_sphinx_extension(self):
        import omni.usd_profiles.sphinx.ext
        import usd_profiles.sphinx.ext
        import usd_profiles_nvidia.sphinx.ext

        self.assertIs(usd_profiles_nvidia.sphinx.ext.setup, usd_profiles.sphinx.ext.setup)
        self.assertIs(omni.usd_profiles.sphinx.ext.setup, usd_profiles.sphinx.ext.setup)
