# SPDX-FileCopyrightText: Copyright (c) 2024-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#
import subprocess
import sys
import unittest


class TestLegacyCli(unittest.TestCase):
    def test_omni_asset_validator_cli(self):
        result = subprocess.run(
            [sys.executable, "-m", "omni.asset_validator", "--help"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        retcode = result.returncode
        stdout = result.stdout

        self.assertEqual(retcode, 0)
        self.assertIn("usage:", stdout.lower())
        self.assertIn("--rule", stdout)
        self.assertIn("--fix", stdout)
        self.assertIn("--predicate", stdout)
        self.assertIn("--verbose", stdout)
        self.assertIn("--variants", stdout)
        self.assertIn("--instance-prototypes", stdout)
        self.assertIn("--process", stdout)
        self.assertIn("--requirement", stdout)
        self.assertIn("--capability", stdout)
        self.assertIn("--feature", stdout)
        self.assertIn("--profile", stdout)
