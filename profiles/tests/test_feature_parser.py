# SPDX-FileCopyrightText: Copyright (c) 2025-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from usd_profiles.api import FeatureRef, Parameter, ParameterType, RequirementRef
from usd_profiles.descriptors import DescriptorError
from usd_profiles.descriptors._features import FeatureDescriptorDecoder
from usd_profiles.json import JsonFeaturesParser
from usd_profiles.markdown import FeaturesParser
from usd_profiles.parsers import FeaturesParser as AllFeaturesParser
from usd_profiles.toml import TomlFeaturesParser


class TestFeaturesParser(unittest.TestCase):
    def test_format_parsers_report_invalid_descriptor_source_path(self):
        with tempfile.TemporaryDirectory() as tmpdirname:
            root_dir = Path(tmpdirname)
            json_path = root_dir / "invalid.json"
            toml_path = root_dir / "invalid.toml"
            markdown_path = root_dir / "invalid.md"
            json_path.write_text('{"version": "1.0.0"}', encoding="utf-8")
            toml_path.write_text('id = "invalid"', encoding="utf-8")
            markdown_path.write_text(
                """
# Invalid

| **Property** | **Value** |
|--------------|-----------|
| Dependency   | OpenUSD   |

## Requirements

```{features-table}
REQ.001
```
""".strip(),
                encoding="utf-8",
            )

            parsers = [
                (JsonFeaturesParser(root_dir=str(root_dir), path=str(json_path)), json_path),
                (TomlFeaturesParser(root_dir=str(root_dir), path=str(toml_path)), toml_path),
                (FeaturesParser(root_dir=str(root_dir), path=str(markdown_path)), markdown_path),
            ]
            for parser, source_path in parsers:
                with self.subTest(source_path=source_path):
                    with self.assertRaises(DescriptorError) as context:
                        parser.parse()
                    self.assertEqual(context.exception.path, str(source_path))
                    self.assertIn(str(source_path), str(context.exception))

    def test_parse_ok(self):
        root_dir = Path(__file__).parent / "resources" / "simple-feature"
        parser = FeaturesParser(root_dir=str(root_dir), path=str(root_dir))
        features = parser.parse()

        self.assertEqual(len(features), 1)
        self.assertEqual(features[0].id, "example")
        self.assertEqual(features[0].version, "1.0.0")
        self.assertEqual(features[0].path, "example")
        self.assertEqual(features[0].requirements, [RequirementRef("HI.001")])

    def test_parse_with_options_ok(self):
        root_dir = Path(__file__).parent / "resources" / "simple-feature-options"
        parser = FeaturesParser(root_dir=str(root_dir), path=str(root_dir))
        features = parser.parse()

        self.assertEqual(len(features), 1)
        self.assertEqual(features[0].id, "example")
        self.assertEqual(features[0].version, "1.0.0")
        self.assertEqual(features[0].path, "example")
        self.assertEqual(features[0].requirements, [RequirementRef("HI.001"), RequirementRef("HI.002")])

    def test_parse_with_extends_ok(self):
        root_dir = Path(__file__).parent / "resources" / "simple-feature-extends"
        parser = FeaturesParser(root_dir=str(root_dir), path=str(root_dir))
        features = parser.parse()

        self.assertEqual(len(features), 2)
        base, extended = sorted(features, key=lambda f: f.version or "0.0.0")
        self.assertEqual(base.id, "base")
        self.assertEqual(base.version, "1.0.0")
        self.assertEqual(
            base.requirements,
            [RequirementRef("A", "1.0.0"), RequirementRef("B", "1.0.0")],
        )
        self.assertEqual(extended.id, "extended")
        self.assertEqual(extended.version, "1.1.0")
        self.assertFalse(hasattr(extended, "extends"))

    def test_parse_with_dependencies_ok(self):
        root_dir = Path(__file__).parent / "resources" / "simple-feature-dependencies"
        parser = FeaturesParser(root_dir=str(root_dir), path=str(root_dir))
        features = parser.parse()

        self.assertEqual(len(features), 1)
        self.assertEqual(features[0].id, "dependent")
        self.assertEqual(
            features[0].dependencies,
            [
                FeatureRef("base", "1.0.0"),
                FeatureRef("external.feature", "2.0.0"),
            ],
        )

    def test_parse_json_features_with_dependencies_ok(self):
        root_dir = Path(__file__).parent / "resources" / "feature-dependency-spec"
        parser = JsonFeaturesParser(root_dir=str(root_dir), path=str(root_dir / "features"))
        features = parser.parse()

        self.assertEqual(len(features), 3)
        by_id = {feature.id: feature for feature in features}
        self.assertEqual(
            by_id["FET003_BASE_PHYSX"].dependencies,
            [FeatureRef("FET003_BASE_NEUTRAL", "0.1.0")],
        )
        self.assertEqual(by_id["FET003_BASE_PHYSX"].path, "features/FET_003-rigid_body_physics.html")
        self.assertEqual(
            by_id["FET004_BASE_STRING_DEP"].dependencies,
            [FeatureRef("FET003_BASE_NEUTRAL", "0.1.0")],
        )
        self.assertEqual(by_id["FET004_BASE_STRING_DEP"].path, "features/FET_004-string_dependency.html")

    def test_parse_minimal_json_feature(self):
        with tempfile.TemporaryDirectory() as tmpdirname:
            root_dir = Path(tmpdirname)
            features_dir = root_dir / "features"
            features_dir.mkdir()
            (features_dir / "minimal.json").write_text(
                json.dumps({"id": "minimal", "version": "1.0.0", "requirements": ["REQ.001"]}),
                encoding="utf-8",
            )

            parser = JsonFeaturesParser(root_dir=str(root_dir), path=str(features_dir))
            features = parser.parse()

        self.assertEqual(len(features), 1)
        self.assertEqual(features[0].id, "minimal")
        self.assertEqual(features[0].version, "1.0.0")
        self.assertEqual(features[0].requirements, [RequirementRef("REQ.001")])
        self.assertEqual(features[0].path, "features/minimal")

    def test_format_agnostic_parser_includes_json_features_ok(self):
        root_dir = Path(__file__).parent / "resources" / "feature-dependency-spec"
        parser = AllFeaturesParser(root_dir=str(root_dir), path=str(root_dir / "features"))
        features = parser.parse()

        self.assertEqual(len(features), 3)

    def test_json_and_toml_file_parsers_share_descriptor_decoding(self):
        with tempfile.TemporaryDirectory() as tmpdirname:
            root_dir = Path(tmpdirname)
            json_path = root_dir / "feature.json"
            toml_path = root_dir / "feature.toml"
            json_path.write_text(
                json.dumps(
                    {
                        "id": "shared",
                        "version": "1.0.0",
                        "display_name": "Shared Decoder",
                        "path": "features/shared.html",
                        "requirements": ["REQ.001@1.0.0", "org.example.EXT.001"],
                        "dependencies": [{"base": {"version": "0.1.0"}}],
                        "custom_data": {"source": "authored"},
                        "ui": {"icon": "shared"},
                    }
                ),
                encoding="utf-8",
            )
            toml_path.write_text(
                """
id = "shared"
version = "1.0.0"
display_name = "Shared Decoder"
path = "features/shared.html"
requirements = ["REQ.001@1.0.0", "org.example.EXT.001"]
dependencies = [{base = {version = "0.1.0"}}]

[custom_data]
source = "authored"

[ui]
icon = "shared"
""".strip(),
                encoding="utf-8",
            )

            json_feature = JsonFeaturesParser(
                root_dir=str(root_dir),
                path=str(root_dir),
            ).parse()[0]
            toml_feature = TomlFeaturesParser(
                root_dir=str(root_dir),
                path=str(root_dir),
            ).parse()[0]

        self.assertEqual(json_feature, toml_feature)
        self.assertEqual(
            json_feature.requirements,
            [
                RequirementRef("REQ.001", "1.0.0"),
                RequirementRef("org.example.EXT.001"),
            ],
        )
        self.assertEqual(json_feature.dependencies, [FeatureRef("base", "0.1.0")])
        self.assertEqual(
            json_feature.custom_data,
            {
                "display_name": "Shared Decoder",
                "source": "authored",
                "ui": {"icon": "shared"},
            },
        )

    def test_toml_directory_and_format_agnostic_parsers(self):
        with tempfile.TemporaryDirectory() as tmpdirname:
            root_dir = Path(tmpdirname)
            features_dir = root_dir / "features"
            features_dir.mkdir()
            (features_dir / "feature.toml").write_text(
                """
id = "toml"
version = "1.0.0"
path = "features/toml.html"
requirements = ["REQ.001"]
""".strip(),
                encoding="utf-8",
            )

            toml_features = TomlFeaturesParser(
                root_dir=str(root_dir),
                path=str(features_dir),
            ).parse()
            all_features = AllFeaturesParser(
                root_dir=str(root_dir),
                path=str(features_dir),
            ).parse()

        self.assertEqual(toml_features, all_features)
        self.assertEqual(len(all_features), 1)
        self.assertEqual(all_features[0].id, "toml")
        self.assertEqual(all_features[0].path, "features/toml.html")
        self.assertEqual(all_features[0].requirements, [RequirementRef("REQ.001")])

    def test_parse_with_requirements_sublist_ok(self):
        root_dir = Path(__file__).parent / "resources" / "simple-feature-links"
        parser = FeaturesParser(root_dir=str(root_dir), path=str(root_dir))
        features = parser.parse()

        self.assertEqual(len(features), 1)
        self.assertEqual(features[0].id, "example")
        self.assertEqual(features[0].version, "1.0.0")
        self.assertEqual(
            features[0].requirements,
            [RequirementRef("NP.001", "0.1.0")],
        )

    def test_parse_with_multi_version_ok(self):
        root_dir = Path(__file__).parent / "resources" / "simple-feature-multi-version"
        parser = FeaturesParser(root_dir=str(root_dir), path=str(root_dir / "example.md"))
        features = parser.parse()

        self.assertEqual(len(features), 2)
        by_version = sorted(features, key=lambda f: f.version)
        v01, v10 = by_version[0], by_version[1]
        self.assertEqual(v01.id, "FET_001")
        self.assertEqual(v01.version, "0.1.0")
        self.assertEqual(v01.requirements, [RequirementRef("NP.001", "0.1.0")])
        self.assertEqual(v10.id, "FET_001")
        self.assertEqual(v10.version, "1.0.0")
        self.assertEqual(v10.requirements, [RequirementRef("NP.001", "0.1.0")])

    def test_parse_with_parameters_ok(self):
        root_dir = Path(__file__).parent / "resources" / "simple-feature-parameters"
        features = FeaturesParser(root_dir=str(root_dir), path=str(root_dir)).parse()

        self.assertEqual(len(features), 1)
        self.assertEqual(
            features[0].parameters,
            (
                Parameter("TRANSFORM_TOLERANCE", ParameterType.FLOAT, 0.001),
                Parameter("MODE", ParameterType.ENUM, "strict", ("strict", "lax")),
                Parameter("GRAVITY_DIRECTION", ParameterType.FLOAT_TUPLE, (0.0, -1.0, 0.0)),
            ),
        )

    def test_parse_with_parameters_json_toml(self):
        parameter = {"display_name": "TRANSFORM_TOLERANCE", "type": "float", "assigned_value": 0.001}
        direction = {
            "display_name": "GRAVITY_DIRECTION",
            "type": "tuple[float, float, float]",
            "assigned_value": [0, 0, -1],
        }
        with tempfile.TemporaryDirectory() as tmpdirname:
            root_dir = Path(tmpdirname)
            descriptor = {
                "id": "f",
                "version": "1.0.0",
                "requirements": ["VG.025"],
                "parameters": [parameter, direction],
            }
            (root_dir / "f.json").write_text(json.dumps(descriptor), encoding="utf-8")
            (root_dir / "g.toml").write_text(
                """
id = "g"
version = "1.0.0"
requirements = ["VG.025"]

[[parameters]]
display_name = "TRANSFORM_TOLERANCE"
type = "float"
assigned_value = 0.001

[[parameters]]
display_name = "GRAVITY_DIRECTION"
type = "tuple[float, float, float]"
assigned_value = [0, 0, -1]
""".strip(),
                encoding="utf-8",
            )
            expected = (
                Parameter("TRANSFORM_TOLERANCE", ParameterType.FLOAT, 0.001),
                Parameter("GRAVITY_DIRECTION", ParameterType.FLOAT_TUPLE, (0.0, 0.0, -1.0)),
            )
            for parser_type in (JsonFeaturesParser, TomlFeaturesParser):
                with self.subTest(parser=parser_type.__name__):
                    (feature,) = parser_type(root_dir=str(root_dir), path=str(root_dir)).parse()
                    self.assertEqual(feature.parameters, expected)
                    self.assertTrue(all(isinstance(item, float) for item in feature.parameters[1].assigned_value))

            descriptor["parameters"] = [parameter, parameter]
            (root_dir / "f.json").write_text(json.dumps(descriptor), encoding="utf-8")
            with self.assertRaises(DescriptorError):
                JsonFeaturesParser(root_dir=str(root_dir), path=str(root_dir / "f.json")).parse()

    def test_parse_fail_on_warning(self):
        root = Path(__file__).parent / "resources" / "fail-on-warning-spec"
        markdown = FeaturesParser(root_dir=str(root), path=str(root / "features/feature-performance.md")).parse()[0]
        toml = TomlFeaturesParser(root_dir=str(root), path=str(root / "features/descriptor.toml")).parse()[0]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "feature.json")
            path.write_text(
                json.dumps(
                    {
                        "id": "feature",
                        "version": "1.0.0",
                        "requirements": ["VG.001@1.0.0", "VG.002@1.0.0", "VG.002@2.0.0"],
                        "fail_on_warning": ["VG.001@1.0.0", {"code": "VG.002"}],
                    }
                ),
                encoding="utf-8",
            )
            feature = JsonFeaturesParser(root_dir=directory, path=str(path)).parse()[0]

        self.assertEqual(markdown.fail_on_warning, [RequirementRef("VG.001", "1.0.0")])
        self.assertEqual(toml.fail_on_warning, [RequirementRef("VG.002", "1.0.0")])
        self.assertEqual(
            feature.fail_on_warning, [RequirementRef("VG.001", "1.0.0"), RequirementRef("VG.002", "1.0.0")]
        )
        self.assertNotIn("fail_on_warning", feature.custom_data)

    def test_parse_fail_on_warning_per_version(self):
        source = Path(__file__).parent / "resources" / "simple-feature-multi-version"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory, "spec")
            shutil.copytree(source, root)
            path = root / "example.md"
            path.write_text(path.read_text(encoding="utf-8") + "\n#### Fail on warning\n\n- NP.001\n", encoding="utf-8")
            features = FeaturesParser(root_dir=str(root), path=str(path)).parse()

        self.assertEqual(
            {feature.version: feature.fail_on_warning for feature in features},
            {
                "0.1.0": [],
                "1.0.0": [RequirementRef("NP.001", "0.1.0")],
            },
        )

    def test_fail_on_warning_rejects_invalid_entries(self):
        decoder = FeatureDescriptorDecoder()
        data = {"id": "feature", "version": "1.0.0", "requirements": ["VG.001@1.0.0", "VG.002@2.0.0", "VG.002@1.0.0"]}

        with self.assertRaisesRegex(TypeError, "must be a list"):
            decoder.decode({**data, "fail_on_warning": "VG.001"})
        with self.assertRaisesRegex(ValueError, "does not list"):
            decoder.decode({**data, "fail_on_warning": ["UNKNOWN"]})
        with self.assertRaisesRegex(ValueError, "does not select"):
            decoder.decode({**data, "fail_on_warning": ["VG.001@2.0.0"]})
        with self.assertRaisesRegex(ValueError, "more than once"):
            decoder.decode({**data, "fail_on_warning": ["VG.001", "VG.001@1.0.0"]})
