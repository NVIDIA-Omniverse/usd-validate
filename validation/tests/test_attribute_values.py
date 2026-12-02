# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#
from unittest.mock import patch

from common import AsyncioValidationTestCase, get_url
from pxr import Sdf
from usd_validate import (
    UsdValidationAttributeAllowedTokensChecker,
    UsdValidationAttributeHardLimitsChecker,
    UsdValidatorAdapter,
)
from usd_validate.tests import IsAFailure


def _outside_limits(path: str, value: str, limits: str) -> IsAFailure:
    return IsAFailure(f"Value {value} for attribute <{path}> is outside its hard limits {limits}.", at=Sdf.Path(path))


def _not_allowed(path: str, value: str, allowed: str) -> IsAFailure:
    return IsAFailure(
        f"Value {value} for attribute <{path}> is not one of its allowed tokens {allowed}.", at=Sdf.Path(path)
    )


class _AttributeValueTestCase(AsyncioValidationTestCase):
    async def assertImplementationsAsync(
        self, rule: type[UsdValidatorAdapter], asset: str, asserts: list[IsAFailure]
    ) -> None:
        """Asserts the issues found by the Python fallback and, when OpenUSD provides it, the native validator."""
        with self.subTest(implementation="fallback"), patch.object(rule, "is_implemented", return_value=False):
            await self.assertRuleAsync(asset=asset, rule=rule, asserts=asserts)
        if rule.is_implemented():
            with self.subTest(implementation="native"):
                await self.assertRuleAsync(asset=asset, rule=rule, asserts=asserts)


class UsdValidationAttributeHardLimitsCheckerTest(_AttributeValueTestCase):
    async def test_validate(self):
        await self.assertImplementationsAsync(
            UsdValidationAttributeHardLimitsChecker,
            get_url("attributeHardLimits.usda"),
            [
                _outside_limits("/Invalid.belowMinimum", "-0.5", "[0, inf]"),
                _outside_limits("/Invalid.aboveMaximum", "11", "[-inf, 10]"),
                _outside_limits("/Invalid.nanValue", "nan", "[0, 1]"),
                _outside_limits("/Invalid.conformed", "2", "[-inf, 1]"),
                _outside_limits("/Invalid.vector", "(0, 1.5, 1)", "[(0, 0, 0), (1, 1, 1)]"),
                _outside_limits("/Sampled.sampled", "1.5 at time 2", "[-inf, 1]"),
                _outside_limits("/InvalidSphere.radius", "0.5", "[2, inf]"),
            ],
        )


class UsdValidationAttributeAllowedTokensCheckerTest(_AttributeValueTestCase):
    async def test_validate(self):
        purposes = "['default', 'render', 'proxy', 'guide']"
        await self.assertImplementationsAsync(
            UsdValidationAttributeAllowedTokensChecker,
            get_url("attributeAllowedTokens.usda"),
            [
                _not_allowed("/Invalid.purpose", "'bogus'", purposes),
                _not_allowed("/Invalid.tokenArray", "'c'", "['a', 'b']"),
                _not_allowed("/Invalid.stringValue", "'c'", "['a', 'b']"),
                _not_allowed("/Invalid.stringArray", "'c'", "['a', 'b']"),
                _not_allowed("/EmptyToken.purpose", "''", purposes),
                _not_allowed("/Sampled.visibility", "'bogus' at time 2", "['inherited', 'invisible']"),
                _not_allowed("/NotFallback.purpose", "'proxy'", "['render']"),
            ],
        )
