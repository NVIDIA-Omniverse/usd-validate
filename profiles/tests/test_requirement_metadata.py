# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

import importlib
import json
import shutil
import sys
import unittest
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from tempfile import TemporaryDirectory

from usd_profiles import CapabilityGraph, PythonGenerator, SpecificationsLoader
from usd_profiles.api import (
    Compatibility,
    CompatibilityProtocol,
    Requirement,
    Tag,
    TagProtocol,
)
from usd_profiles.json import JsonDeserialize, JsonSerialize
from usd_profiles.markdown._requirements import RequirementParser
from usd_profiles.model import Compatibilities, Tags, tag_priority
from usd_profiles.sphinx.directives._common import get_directives_environment
from usd_profiles.sphinx.roles._compatibility import compatibility_role
from usd_profiles.sphinx.roles._tags import tag_role


class TestRequirementMetadata(unittest.TestCase):
    def test_builtins_and_custom_dtos_share_api_protocols(self):
        for builtin, custom, dto, protocol in (
            (
                Compatibilities.OPENUSD,
                Compatibility("Newton", "Compatible with Newton"),
                Compatibility,
                CompatibilityProtocol,
            ),
            (Tags.CORRECTNESS, Tag("org.example.robotics", "org.example.robotics"), Tag, TagProtocol),
        ):
            with self.subTest(protocol=protocol):
                self.assertIsInstance(builtin, protocol)
                self.assertIsInstance(builtin, dto)
                self.assertIsInstance(custom, protocol)
                self.assertIsInstance(custom, dto)
                with self.assertRaises(FrozenInstanceError):
                    custom.display_name = "changed"
                with self.assertRaises(FrozenInstanceError):
                    builtin.display_name = "changed"

    def test_builtin_aliases_and_custom_names(self):
        self.assertIs(Compatibilities.from_name(" OpenUSD "), Compatibilities.OPENUSD)
        self.assertIs(Tags.from_name("HIGH QUALITY"), Tags.HIGH_QUALITY)
        self.assertIs(Compatibilities.from_name("other"), Compatibilities.OTHER)
        self.assertIs(Tags.from_name("unknown"), Tags.UNKNOWN)
        self.assertIsNone(Compatibilities.from_name("Newton"))
        self.assertIsNone(Compatibilities.from_role("{compatibility}`Newton`"))
        self.assertIsNone(Tags.from_name("org.example.robotics"))
        self.assertIsNone(Tags.from_role("{tag}`org.example.robotics`"))
        self.assertIs(Compatibilities.from_role("{compatibility}`OpenUSD`"), Compatibilities.OPENUSD)
        self.assertIs(Tags.from_role("{tag}`correctness`"), Tags.CORRECTNESS)
        self.assertGreater(tag_priority(("org.example.robotics",)), tag_priority(("performance",)))

    def test_markdown_preserves_single_and_multiple_names(self):
        for cell, expected in (
            ("{compatibility}`Newton`", "Newton"),
            ("{compatibility}`Newton` {compatibility}`MuJoCo` {compatibility}`PhysX`", ("Newton", "MuJoCo", "physx")),
            ("Newton Runtime", "Newton Runtime"),
            ("", None),
        ):
            with self.subTest(cell=cell), TemporaryDirectory() as tmp:
                path = Path(tmp, "probe.md")
                path.write_text(
                    "# probe\n\n| Code | PROBE.001 |\n|---|---|\n| Version | 1.0.0 |\n"
                    f"| Compatibility | {cell} |\n"
                    "| Tags | {tag}`correctness` {tag}`performance` {tag}`org.example.robotics` |\n"
                    "\n## Summary\n\nProbe requirement.\n",
                    encoding="utf-8",
                )
                req = RequirementParser(tmp, str(path)).parse()
                self.assertEqual(req.compatibility, expected)
                self.assertEqual(req.tags, ("correctness", "performance", "org.example.robotics"))

    def test_sphinx_table_lists_each_runtime_and_tag(self):
        req = Requirement("PROBE.001", compatibility=("Newton", "MuJoCo"), tags=("correctness", "org.example.robotics"))
        template = get_directives_environment().get_template("_requirements_table.md.j2")
        rendered = template.render(requirements=[req])
        self.assertIn("{compatibility}`Newton` {compatibility}`MuJoCo`", rendered)
        self.assertIn("{tag}`correctness` {tag}`org.example.robotics`", rendered)

    def test_json_round_trip(self):
        for value in (
            Compatibilities.OPENUSD,
            Tags.CORRECTNESS,
            Compatibility("Newton", "Compatible with Newton"),
            Tag("org.example.robotics", "org.example.robotics"),
        ):
            self.assertEqual(json.loads(json.dumps(value, cls=JsonSerialize)), value.display_name)
        for compatibility in (None, "Newton", ("Newton", "MuJoCo", "physx"), (), ("Newton",)):
            with self.subTest(compatibility=compatibility):
                req = Requirement(
                    "PROBE.001", compatibility=compatibility, tags=("correctness", "org.example.robotics")
                )
                decoded = json.loads(json.dumps(req, cls=JsonSerialize), cls=JsonDeserialize)
                if compatibility is None:
                    expected = replace(req, compatibility=())
                elif isinstance(compatibility, str):
                    expected = replace(req, compatibility=(compatibility,))
                else:
                    expected = req
                self.assertEqual(decoded, expected)
        self.assertEqual(JsonDeserialize.decode_requirement({"code": "PROBE.001"}).compatibility, ())
        decoded = JsonDeserialize.decode_requirement({"code": "PROBE.001", "compatibility": ["OpenUSD", "Newton"]})
        self.assertEqual(decoded.compatibility, ("open-usd", "Newton"))

    def test_empty_role_names_are_not_builtin(self):
        for role, role_name in ((Compatibilities, "compatibility"), (Tags, "tag")):
            with self.subTest(role=role):
                self.assertIsNone(role.from_role("{" + role_name + "}``"))

    def test_sphinx_roles_escape_custom_names(self):
        for role in (compatibility_role, tag_role):
            with self.subTest(role=role.__name__):
                nodes, messages = role("", "", 'Newton <runtime> "test"', 1, None)
                self.assertEqual(messages, [])
                html = nodes[0].astext()
                self.assertIn("Newton &lt;runtime&gt; &quot;test&quot;", html)
                self.assertNotIn("<runtime>", html)

    def test_loader_and_codegen_preserve_metadata(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp, "specs")
            shutil.copytree(Path(__file__).parent / "resources" / "simple-spec", root)
            requirement_path = root / "capabilities/geometry/requirements/usdgeom-mesh-count.md"
            content = requirement_path.read_text(encoding="utf-8")
            content = content.replace("{compatibility}`RTX`", "{compatibility}`Newton` {compatibility}`MuJoCo`")
            content = content.replace(
                "{tag}`performance`", "{tag}`correctness` {tag}`performance` {tag}`org.example.robotics`"
            )
            requirement_path.write_text(content, encoding="utf-8")

            loaded = SpecificationsLoader(root_dir=root, reverse_domain="org.example").load()
            req = loaded.requirements[0]
            self.assertEqual(req.compatibility, ("Newton", "MuJoCo"))
            self.assertEqual(req.tags, ("correctness", "performance", "org.example.robotics"))
            self.assertEqual(loaded.validate(), ())

            PythonGenerator(
                docs_root=str(root), destination_dir=tmp, package_name="metadata_probe", reverse_domain="org.example"
            ).generate()
            sys.path.insert(0, tmp)
            try:
                generated = importlib.import_module("metadata_probe")
                generated_req = next(iter(generated.Requirements))
                self.assertEqual(generated_req.compatibility, req.compatibility)
                self.assertEqual(generated_req.tags, req.tags)
                legacy = importlib.import_module("metadata_probe._capabilities")
                legacy_req = next(iter(legacy.GeometryRequirements))
                self.assertEqual(legacy_req.compatibility, req.compatibility)
                graph = json.loads(Path(tmp, "metadata_probe/capabilities.json").read_text(encoding="utf-8"))
                graph_req = next(iter(graph["capabilities"]["org.example.geometry"]["requirements"].values()))
                self.assertEqual(graph_req["compatibility"], ["Newton", "MuJoCo"])
                self.assertEqual(graph_req["tags"], list(req.tags))
                loaded_graph = CapabilityGraph.load_from_json(Path(tmp, "metadata_probe/capabilities.json"))
                loaded_graph_req = loaded_graph.get_requirement(req.code)
                self.assertEqual(loaded_graph_req.compatibility, req.compatibility)
                self.assertEqual(loaded_graph_req.tags, req.tags)
            finally:
                sys.path.pop(0)
                for name in list(sys.modules):
                    if name == "metadata_probe" or name.startswith("metadata_probe."):
                        del sys.modules[name]
