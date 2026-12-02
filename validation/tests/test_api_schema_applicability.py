# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#
import json
import subprocess
import sys
import textwrap
from unittest.mock import patch

from common import AsyncioValidationTestCase, get_url
from pxr import Sdf, Usd
from usd_validate import UsdValidationAPISchemaApplicabilityChecker
from usd_validate.tests import IsAFailure


def _not_applicable(path: str, type_name: str) -> IsAFailure:
    # The explanation comes from Usd.Prim.CanApplyAPI, whose wording varies between OpenUSD versions
    stage = Usd.Stage.CreateInMemory()
    prim = stage.DefinePrim(path, type_name)
    why_not = prim.CanApplyAPI(Usd.SchemaRegistry.GetAPITypeFromSchemaTypeName("VisibilityAPI")).whyNot
    return IsAFailure(
        f"API schema 'VisibilityAPI' is applied to prim <{path}>, but cannot be applied to it. {why_not}",
        at=Sdf.Path(path),
    )


class UsdValidationAPISchemaApplicabilityCheckerTest(AsyncioValidationTestCase):
    async def test_validate(self):
        rule = UsdValidationAPISchemaApplicabilityChecker
        asset = get_url("apiSchemaApplicability.usda")
        asserts = [_not_applicable("/Typeless", ""), _not_applicable("/Material", "Material")]
        with self.subTest(implementation="fallback"), patch.object(rule, "is_implemented", return_value=False):
            await self.assertRuleAsync(asset=asset, rule=rule, asserts=asserts)
        if rule.is_implemented():
            with self.subTest(implementation="native"):
                await self.assertRuleAsync(asset=asset, rule=rule, asserts=asserts)

    def test_unresolvable_can_only_apply_to(self):
        """Skip a schema whose apiSchemaCanOnlyApplyTo CanApplyAPI cannot resolve, and validate the others."""
        # A fresh interpreter, as OpenUSD only reads schemas from plugins registered before its schema registry exists
        script = textwrap.dedent(f"""
            import json
            from unittest.mock import patch
            from pxr import Plug, Tf, Usd
            Plug.Registry().RegisterPlugins([{get_url("malformedApiSchema")!r}])
            from usd_validate import UsdValidationAPISchemaApplicabilityChecker, ValidationEngine

            stage = Usd.Stage.Open({get_url("malformedApiSchemaApplicability.usda")!r})
            schema = Usd.SchemaRegistry.GetAPITypeFromSchemaTypeName("MalformedCanOnlyApplyToAPI")
            try:
                stage.GetPrimAtPath("/Material").CanApplyAPI(schema)
                raises = False
            except Tf.ErrorException:
                raises = True
            rule = UsdValidationAPISchemaApplicabilityChecker
            with patch.object(rule, "is_implemented", return_value=False):
                engine = ValidationEngine(init_rules=False)
                engine.enable_rule(rule)
                issues = [(issue.severity.name, str(issue.at.path) if issue.at else None) for issue in engine.validate(stage).issues()]
            print(json.dumps({{"registered": not schema.isUnknown, "raises": raises, "issues": issues}}))
            """)
        result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        output = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertTrue(output["registered"])
        self.assertTrue(output["raises"])
        self.assertEqual(output["issues"], [["FAILURE", "/Typeless"]])
