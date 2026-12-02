# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


class TestCodegenCli(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.specs = Path(__file__).parent / "resources" / "simple-spec"
        self.output = Path(directory.name) / "output"

    def run_codegen(self, *arguments):
        return subprocess.run(
            [
                sys.executable,
                "-m",
                "usd_profiles.codegen",
                "--destination-dir",
                str(self.output),
                "--package-name",
                "generated_profiles",
                *map(str, arguments),
            ],
            capture_output=True,
            text=True,
        )

    def generated_nodes(self):
        graph = self.output / "generated_profiles" / "capabilities.json"
        return json.loads(graph.read_text(encoding="utf-8"))["capabilities"]

    def test_docs_root(self):
        result = self.run_codegen("--docs-root", self.specs)
        self.assertEqual(result.returncode, 0, result.stderr)
        nodes = self.generated_nodes()
        self.assertIn("generated_profiles.geometry", nodes)
        self.assertIn("generated_profiles.descriptor_feature", nodes)
        self.assertIn("generated_profiles.descriptor_profile", nodes)

    def test_capabilities_root(self):
        result = self.run_codegen("--capabilities-root", self.specs / "capabilities")
        self.assertEqual(result.returncode, 0, result.stderr)
        nodes = self.generated_nodes()
        self.assertIn("generated_profiles.geometry", nodes)
        self.assertNotIn("generated_profiles.descriptor_feature", nodes)
        self.assertNotIn("generated_profiles.descriptor_profile", nodes)

    def test_features_root(self):
        result = self.run_codegen("--features-root", self.specs / "features")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("generated_profiles.descriptor_feature", self.generated_nodes())

    def test_profiles_root(self):
        result = self.run_codegen("--profiles-root", self.specs / "profiles")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("generated_profiles.descriptor_profile", self.generated_nodes())
