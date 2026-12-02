# SPDX-FileCopyrightText: Copyright (c) 2024-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

import unittest

import usd_validate
import usd_validation_nvidia


class TestCompatibility(unittest.TestCase):

    def test_root_exports(self):
        self.assertIs(usd_validation_nvidia.ValidationEngine, usd_validate.ValidationEngine)
        self.assertIs(usd_validation_nvidia.BaseRuleChecker, usd_validate.BaseRuleChecker)
        self.assertIs(usd_validation_nvidia.cli_main, usd_validate.cli_main)
        self.assertEqual(usd_validation_nvidia.__version__, usd_validate.__version__)

    def test_omni_exports(self):
        import omni.asset_validator.__main__
        import usd_validate.cli

        self.assertIs(omni.asset_validator.ValidationEngine, usd_validate.ValidationEngine)
        self.assertIs(omni.asset_validator.BaseRuleChecker, usd_validate.BaseRuleChecker)
        self.assertIs(omni.asset_validator.__main__.cli_main, usd_validate.cli.cli_main)

    def test_capabilities_exports(self):
        import omni.capabilities
        import usd_validate.capabilities
        import usd_validation_nvidia.capabilities

        self.assertIs(usd_validation_nvidia.capabilities.Capabilities, usd_validate.capabilities.Capabilities)
        self.assertIs(omni.capabilities.Capabilities, usd_validate.capabilities.Capabilities)
        self.assertIs(usd_validation_nvidia.capabilities.RequirementRef, usd_validate.RequirementRef)
        self.assertIs(omni.capabilities.FeatureRef, usd_validate.FeatureRef)

    def test_test_helpers(self):
        import omni.asset_validator.tests
        import usd_validate.tests
        import usd_validation_nvidia.tests

        self.assertIs(usd_validation_nvidia.tests.ValidationTestCaseMixin, usd_validate.tests.ValidationTestCaseMixin)
        self.assertIs(omni.asset_validator.tests.ValidationTestCaseMixin, usd_validate.tests.ValidationTestCaseMixin)
