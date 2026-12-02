# SPDX-FileCopyrightText: Copyright (c) 2025-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#
import re
import tempfile
import unittest
from pathlib import Path
from shutil import copyfile
from types import SimpleNamespace
from unittest.mock import ANY, Mock, patch

from common import AsyncioValidationTestCase, get_url
from pxr import Sdf, Usd
from usd_validate import (
    FixStatus,
    IssueFixer,
    IssueSeverity,
    PrimId,
    UsdValidatorAdapter,
    ValidatorFixer,
    register_requirements,
    unregister_requirements,
)
from usd_validate.capabilities import Requirements
from usd_validate.tests import IsAFailure

try:
    from pxr import UsdValidation
except ImportError:
    UsdValidation = None


class _MissingReferenceValidator(UsdValidatorAdapter):
    """Fallback description."""

    @classmethod
    def validator_name(cls) -> str:
        return "usdUtilsValidators:MissingReferenceValidator"


class _MaterialBindingApiAppliedValidator(UsdValidatorAdapter):
    @classmethod
    def validator_name(cls) -> str:
        return "usdShadeValidators:MaterialBindingApiAppliedValidator"


def _check_even_size(prim, time_range):
    attr = prim.GetAttribute("size")
    if not attr or attr.Get() % 2 == 0:
        return []
    site = UsdValidation.ValidationErrorSite(prim.GetStage(), attr.GetPath())
    return [
        UsdValidation.ValidationError(
            "OddSize", UsdValidation.ValidationErrorType.Error, [site], f"{attr.GetPath()} must be even."
        )
    ]


class _EvenSizeValidator(UsdValidatorAdapter):
    task = _check_even_size

    @classmethod
    def validator_name(cls) -> str:
        return "testValidators:EvenSize"


def _fix_even_size(error, edit_target, time_code):
    return True


class _EvenSizeValidatorAndFixer(_EvenSizeValidator):
    fixers = (ValidatorFixer("RoundUp", "Round size up to the next even number.", _fix_even_size, "OddSize"),)


@unittest.skipIf(_MissingReferenceValidator.is_implemented(), "Tests disabled because validator is implemented")
class UsdValidatorAdapterCompatibilityTest(AsyncioValidationTestCase):
    async def test_description_ok(self):
        self.assertRegex(_MissingReferenceValidator.GetDescription(), r".*Fallback description\.")

    async def test_contains_nok(self):
        self.assertFalse(hasattr(type(UsdValidatorAdapter).__contains__, "cache_info"))
        self.assertFalse("usdUtilsValidators:MissingReferenceValidator" in UsdValidatorAdapter)

    async def test_is_implemented_nok(self):
        self.assertFalse(hasattr(_MissingReferenceValidator.is_implemented, "cache_info"))
        self.assertFalse(_MissingReferenceValidator.is_implemented())

    async def test_validate_nok(self):
        await self.assertFailureAsync(
            asset=get_url("basicFailures.usda"),
            rule=_MissingReferenceValidator,
        )


@unittest.skipUnless(_MissingReferenceValidator.is_implemented(), "Tests disabled because validator is not implemented")
class UsdValidatorAdapterTest(AsyncioValidationTestCase):
    async def test_description_ok(self):
        self.assertRegex(
            _MissingReferenceValidator.GetDescription(), r".* should not contain any unresolvable asset dependencies .*"
        )

    async def test_contains_ok(self):
        self.assertFalse(hasattr(type(UsdValidatorAdapter).__contains__, "cache_info"))
        self.assertTrue("usdUtilsValidators:MissingReferenceValidator" in UsdValidatorAdapter)

    async def test_implemented_ok(self):
        self.assertFalse(hasattr(_MissingReferenceValidator.is_implemented, "cache_info"))
        self.assertTrue(_MissingReferenceValidator.is_implemented())

    async def test_validate_nok(self):
        await self.assertRuleAsync(
            asset=get_url("basicFailures.usda"),
            rule=_MissingReferenceValidator,
            asserts=[
                IsAFailure(
                    message=re.compile(r".* unresolvable .*doesNotExist\.usda.*"),
                ),
            ],
        )


@unittest.skipUnless(_MaterialBindingApiAppliedValidator.is_implemented(), "Material binding validator is unavailable")
class UsdValidatorAdapterMaterialBindingTest(AsyncioValidationTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = str(Path(directory.name) / "material-binding.usda")
        copyfile(get_url("usdMaterialBindingApiFail.usda"), self.path)

    async def test_description_ok(self):
        self.assertRegex(
            _MaterialBindingApiAppliedValidator.GetDescription(), r"Verify a prim has the MaterialBindingAPI applied.*"
        )

    async def test_validate_nok(self):
        await self.assertRuleAsync(
            asset=self.path,
            rule=_MaterialBindingApiAppliedValidator,
            asserts=[IsAFailure(message=re.compile(r"Found material bindings but no MaterialBindingAPI applied.*"))],
        )

    async def test_validate_ok(self):
        await self.assertSuccessAsync(
            asset=get_url("usdMaterialBindingApiPass.usda"), rule=_MaterialBindingApiAppliedValidator
        )

    @unittest.skipUnless(
        UsdValidation is not None and hasattr(UsdValidation.ValidationError, "GetFixersByErrorName"),
        "Native error fixers are unavailable",
    )
    async def test_fix_ok(self):
        layer = Sdf.Layer.CreateNew(str(Path(self.path).with_name("fixes.usda")))
        await self.assertSuggestionAsync(asset=self.path, rule=_MaterialBindingApiAppliedValidator, session_layer=layer)


class UsdValidatorAdapterHelperTest(unittest.TestCase):
    def test_check_prim_fallback_ok(self):
        stage = Usd.Stage.CreateInMemory()
        prim = stage.DefinePrim("/Prim")
        checker = _MissingReferenceValidator(verbose=True, consumerLevelChecks=True, assetLevelChecks=True)

        with (
            patch.object(_MissingReferenceValidator, "is_implemented", return_value=False),
            patch.object(_MissingReferenceValidator, "_CheckPrim") as check_prim,
        ):
            checker.CheckPrim(prim)

        check_prim.assert_called_once_with(prim)

    def test_check_prim_no_fallback_nok(self):
        stage = Usd.Stage.CreateInMemory()
        prim = stage.DefinePrim("/Prim")
        checker = _MissingReferenceValidator(verbose=True, consumerLevelChecks=True, assetLevelChecks=True)

        with (
            patch.object(_MissingReferenceValidator, "is_implemented", return_value=False),
            patch.object(_MissingReferenceValidator, "_CheckPrim", UsdValidatorAdapter._CheckPrim),
            self.assertRaisesRegex(ValueError, "not implemented"),
        ):
            checker.CheckPrim(prim)

    def test_transform_sites_ok(self):
        stage = Usd.Stage.CreateInMemory()
        prim = stage.DefinePrim("/Prim")
        checker = _MissingReferenceValidator(verbose=True, consumerLevelChecks=True, assetLevelChecks=True)
        site = Mock()
        site.GetPrim.return_value = prim
        site.GetProperty.return_value = None
        site.GetPrimSpec.return_value = None
        site.GetPropertySpec.return_value = None
        site.GetLayer.return_value = None
        site.GetStage.return_value = None
        error = Mock()
        error.GetMessage.return_value = "message"
        error.GetSites.return_value = [site]
        error.GetType.return_value = SimpleNamespace(name="Warn")
        error.GetFixersByErrorName.return_value = []

        issues = checker._transform(error)

        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].message, "message")
        self.assertEqual(issues[0].severity, IssueSeverity.WARNING)
        self.assertEqual(issues[0].at, PrimId.from_(prim))

    def test_transform_no_sites_ok(self):
        checker = _MissingReferenceValidator(verbose=True, consumerLevelChecks=True, assetLevelChecks=True)
        error = Mock()
        error.GetMessage.return_value = "message"
        error.GetSites.return_value = []
        error.GetType.return_value = SimpleNamespace(name="Info")
        error.GetFixersByErrorName.return_value = []

        issues = checker._transform(error)

        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].message, "message")
        self.assertEqual(issues[0].severity, IssueSeverity.INFO)
        self.assertIsNone(issues[0].at)

    def test_transform_native_fixes_ok(self):
        stage = Usd.Stage.CreateInMemory()
        prim = stage.DefinePrim("/Prim")
        checker = _MaterialBindingApiAppliedValidator()
        site = Mock()
        site.GetPrim.return_value = prim
        site.GetStage.return_value = stage
        fixer = Mock(description="Applies the MaterialBindingAPI to the prim.")
        fixer.IsAssociatedWithErrorName.return_value = True
        error = Mock()
        error.GetMessage.return_value = "message"
        error.GetSites.return_value = [site]
        error.GetType.return_value = SimpleNamespace(name="Error")
        error.GetFixersByErrorName.return_value = [fixer]

        issues = checker._transform(error)

        self.assertEqual(len(issues), 1)
        self.assertEqual(len(issues[0].suggestions), 1)
        suggestion = issues[0].suggestions[0]
        self.assertEqual(suggestion.message, fixer.description)
        self.assertTrue(callable(suggestion.callable))
        self.assertFalse(suggestion.at)
        self.assertIs(issues[0].suggestion, suggestion)

    def test_transform_custom_fixes_ok(self):
        stage = Usd.Stage.CreateInMemory()
        prim = stage.DefinePrim("/Prim")
        checker = _EvenSizeValidatorAndFixer()
        site = Mock()
        site.GetPrim.return_value = prim
        site.GetStage.return_value = stage
        error = Mock()
        error.GetName.return_value = "OddSize"
        error.GetMessage.return_value = "message"
        error.GetSites.return_value = [site]
        error.GetType.return_value = SimpleNamespace(name="Error")
        error.GetFixersByErrorName.return_value = []

        issues = checker._transform(error)

        self.assertEqual(len(issues), 1)
        self.assertEqual(len(issues[0].suggestions), 1)
        suggestion = issues[0].suggestions[0]
        self.assertEqual(suggestion.message, _EvenSizeValidatorAndFixer.fixers[0].description)
        self.assertTrue(callable(suggestion.callable))
        self.assertFalse(suggestion.at)
        self.assertIs(issues[0].suggestion, suggestion)

        error.GetName.return_value = "OtherError"
        (issue,) = checker._transform(error)
        self.assertFalse(issue.suggestions)

    def test_apply_custom_fix_rejected_nok(self):
        stage = Usd.Stage.CreateInMemory()
        prim = stage.DefinePrim("/Prim")
        error = Mock()
        error.GetName.return_value = "OddSize"
        error.GetSites.return_value = [Mock(GetPrim=Mock(return_value=prim), GetStage=Mock(return_value=stage))]
        error.GetType.return_value = SimpleNamespace(name="Error")
        error.GetFixersByErrorName.return_value = []
        can_apply = Mock(return_value=False)
        fixer = ValidatorFixer("RoundUp", "Round size up.", Mock(), "OddSize", can_apply)

        with patch.object(_EvenSizeValidatorAndFixer, "fixers", (fixer,)):
            (issue,) = _EvenSizeValidatorAndFixer()._transform(error)
            can_apply.assert_not_called()
            result = IssueFixer(stage).apply(issue)

        self.assertEqual(result.status, FixStatus.FAILURE)
        self.assertRegex(str(result.exception), "cannot apply")
        can_apply.assert_called_once_with(error, stage.GetEditTarget(), Usd.TimeCode.Default())
        fixer.fix.assert_not_called()

    def test_apply_custom_fix_ok(self):
        stage = Usd.Stage.CreateInMemory()
        prim = stage.DefinePrim("/Prim")
        layer = Sdf.Layer.CreateAnonymous()
        stage.GetRootLayer().subLayerPaths.append(layer.identifier)
        site = Mock()
        site.GetPrim.return_value = prim
        site.GetStage.return_value = stage
        error = Mock()
        error.GetName.return_value = "OddSize"
        error.GetMessage.return_value = "message"
        error.GetSites.return_value = [site]
        error.GetType.return_value = SimpleNamespace(name="Error")
        error.GetFixersByErrorName.return_value = []

        def author_fix(error, edit_target, time_code):
            prim = error.GetSites()[0].GetPrim()
            return prim.CreateAttribute("fixed", Sdf.ValueTypeNames.Bool).Set(True, time_code)

        fix = Mock(side_effect=author_fix)
        can_apply = Mock(return_value=True)
        fixer = ValidatorFixer("RoundUp", "Round size up.", fix, "", can_apply)
        with patch.object(_EvenSizeValidatorAndFixer, "fixers", (fixer,)):
            issues = _EvenSizeValidatorAndFixer()._transform(error)
            can_apply.assert_not_called()
            fix_stage = Usd.Stage.Open(stage.GetRootLayer())
            result = IssueFixer(fix_stage).fix_at(issues, layer)[0]

        self.assertEqual(result.status, FixStatus.SUCCESS)
        fix.assert_called_once_with(error, ANY, Usd.TimeCode.Default())
        self.assertEqual(fix.call_args.args[1].GetLayer(), layer)
        self.assertTrue(layer.GetAttributeAtPath("/Prim.fixed").default)
        can_apply.assert_called_once_with(error, fix.call_args.args[1], Usd.TimeCode.Default())

    def test_apply_custom_fix_unsuccessful_nok(self):
        stage = Usd.Stage.CreateInMemory()
        prim = stage.DefinePrim("/Prim")
        site = Mock()
        site.GetPrim.return_value = prim
        site.GetStage.return_value = stage
        error = Mock()
        error.GetName.return_value = "OddSize"
        error.GetMessage.return_value = "message"
        error.GetSites.return_value = [site]
        error.GetType.return_value = SimpleNamespace(name="Error")
        error.GetFixersByErrorName.return_value = []

        fix = Mock(return_value=False)
        fixer = ValidatorFixer("RoundUp", "Round size up.", fix, "OddSize")
        with patch.object(_EvenSizeValidatorAndFixer, "fixers", (fixer,)):
            issues = _EvenSizeValidatorAndFixer()._transform(error)
            result = IssueFixer(stage).apply(issues[0])

        self.assertEqual(result.status, FixStatus.FAILURE)
        self.assertIsInstance(result.exception, ValueError)
        fix.assert_called_once_with(error, stage.GetEditTarget(), Usd.TimeCode.Default())

    def test_apply_native_fix_rejected_nok(self):
        stage = Usd.Stage.CreateInMemory()
        prim = stage.DefinePrim("/Prim")
        site = Mock()
        site.GetPrim.return_value = prim
        site.GetStage.return_value = stage
        fixer = Mock(description="Applies the MaterialBindingAPI to the prim.")
        fixer.CanApplyFix.return_value = False
        error = Mock()
        error.GetMessage.return_value = "message"
        error.GetSites.return_value = [site]
        error.GetType.return_value = SimpleNamespace(name="Error")
        error.GetFixersByErrorName.return_value = [fixer]

        issues = _MaterialBindingApiAppliedValidator()._transform(error)
        fixer.CanApplyFix.assert_not_called()
        result = IssueFixer(stage).apply(issues[0])

        self.assertEqual(result.status, FixStatus.FAILURE)
        self.assertIsInstance(result.exception, ValueError)
        fixer.CanApplyFix.assert_called_once_with(error, stage.GetEditTarget())
        fixer.ApplyFix.assert_not_called()

    def test_apply_native_fix_unsuccessful_nok(self):
        stage = Usd.Stage.CreateInMemory()
        prim = stage.DefinePrim("/Prim")
        site = Mock()
        site.GetPrim.return_value = prim
        site.GetStage.return_value = stage
        fixer = Mock(description="Applies the MaterialBindingAPI to the prim.")
        fixer.CanApplyFix.return_value = True
        fixer.ApplyFix.return_value = False
        error = Mock()
        error.GetMessage.return_value = "message"
        error.GetSites.return_value = [site]
        error.GetType.return_value = SimpleNamespace(name="Error")
        error.GetFixersByErrorName.return_value = [fixer]

        issues = _MaterialBindingApiAppliedValidator()._transform(error)
        result = IssueFixer(stage).apply(issues[0])

        self.assertEqual(result.status, FixStatus.FAILURE)
        self.assertIsInstance(result.exception, ValueError)
        fixer.CanApplyFix.assert_called_once_with(error, stage.GetEditTarget())
        fixer.ApplyFix.assert_called_once_with(error, stage.GetEditTarget())

    def test_get_issue_severity_ok(self):
        logger_name = "usd_validate.rules._usd_validator_adapter"
        for error, expected_severity, expected_log in (
            (Mock(GetType=Mock(return_value=SimpleNamespace(name="Error"))), IssueSeverity.FAILURE, None),
            (Mock(GetType=Mock(return_value=SimpleNamespace(name="Warn"))), IssueSeverity.WARNING, None),
            (Mock(GetType=Mock(return_value=SimpleNamespace(name="Info"))), IssueSeverity.INFO, None),
            (Mock(GetType=Mock(return_value=SimpleNamespace(name="None_"))), IssueSeverity.NONE, None),
            (
                Mock(GetType=Mock(return_value=SimpleNamespace(name="Unexpected"))),
                IssueSeverity.FAILURE,
                "Unexpected native USD validation error severity",
            ),
            (
                Mock(GetType=Mock(return_value=object())),
                IssueSeverity.FAILURE,
                "Unable to determine native USD validation error severity",
            ),
            (Mock(spec=[]), IssueSeverity.FAILURE, "Unable to determine native USD validation error severity"),
        ):
            if expected_log:
                with self.assertLogs(logger_name, level="WARNING") as captured_logs:
                    severity = _MissingReferenceValidator._get_issue_severity(error)
                self.assertIn(expected_log, captured_logs.output[0])
            else:
                with self.assertNoLogs(logger_name, level="WARNING"):
                    severity = _MissingReferenceValidator._get_issue_severity(error)

            self.assertEqual(severity, expected_severity)

    @unittest.skipIf(UsdValidation is None, "UsdValidation is not available")
    def test_task_ok(self):
        stage = Usd.Stage.CreateInMemory()
        prim = stage.DefinePrim("/Cube", "Cube")
        prim.GetAttribute("size").Set(3.0)
        register_requirements(Requirements.UN_004)(_EvenSizeValidator)
        try:
            checker = _EvenSizeValidator()
            with patch.object(_EvenSizeValidator, "task", wraps=_check_even_size) as task:
                checker.CheckPrim(prim)

            issues = checker.GetIssues()
            self.assertEqual(len(issues), 1)
            self.assertEqual(issues[0].message, "/Cube.size must be even.")
            self.assertEqual(issues[0].requirement, Requirements.UN_004)
            task.assert_called_once_with(prim, ANY)
            self.assertIsInstance(task.call_args.args[1], UsdValidation.ValidationTimeRange)
        finally:
            unregister_requirements(_EvenSizeValidator)

    def test_usd_validator_over_task_ok(self):
        stage = Usd.Stage.CreateInMemory()
        prim = stage.DefinePrim("/Cube", "Cube")
        checker = _EvenSizeValidator()
        with (
            patch.object(_EvenSizeValidator, "is_implemented", return_value=True),
            patch.object(_EvenSizeValidator, "_Validate") as validate,
            patch.object(_EvenSizeValidator, "task") as task,
        ):
            checker.CheckPrim(prim)
        validate.assert_called_once_with(prim)
        task.assert_not_called()
