# SPDX-FileCopyrightText: Copyright (c) 2024-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#
import os
import pathlib
import re
import shutil
import typing
import unittest
import unittest.mock
from dataclasses import dataclass
from tempfile import TemporaryDirectory
from typing import Any

import usd_validate.capabilities as cap
from common import AsyncioValidationTestCase, get_url
from pxr import Sdf, Sdr, Tf, Usd, UsdGeom, UsdShade
from usd_validate import (
    FixStatus,
    IssueFixer,
    IssuePredicates,
    MaterialNestingChecker,
    MaterialOutOfScopeChecker,
    MaterialPathChecker,
    MaterialUsdPreviewSurfaceChecker,
    ShaderImplementationSourceChecker,
    UsdDanglingMaterialBinding,
    UsdMaterialBindingApi,
    UsdShadeShaderSdrCompliance,
    UsdShadeSubsetsMaterialBindFamilyChecker,
    ValidationEngine,
    get_sdf_type_for_shader_property,
    is_package_installed,
    register_requirements,
)
from usd_validate.tests import IsAFailure, IsAWarning


@unittest.skipUnless(UsdShadeShaderSdrCompliance.is_implemented(), "Requires native ShaderSdrCompliance validator")
class UsdShadeShaderSdrComplianceTest(AsyncioValidationTestCase):
    async def test_unavailable_source_type_warns_but_registered_type_fails(self):
        with TemporaryDirectory() as directory:
            mdl = pathlib.Path(directory, "material.mdl")
            mdl.write_text("mdl 1.6; export material Test() = material();\n")
            stage = Usd.Stage.CreateInMemory()
            shader = UsdShade.Shader.Define(stage, "/Shader")
            shader.SetSourceAsset(Sdf.AssetPath(str(mdl)), "mdl")
            shader.SetSourceAssetSubIdentifier("Test", "mdl")
            for registered in (False, True):
                with self.subTest(registered=registered):
                    # The native validator runs unchanged. Simulate discovery of
                    # MDL definitions separately from loading this particular node.
                    source_types = ["USD", "glslfx"] + (["mdl"] if registered else [])
                    assertion = IsAFailure if registered else IsAWarning
                    with unittest.mock.patch.object(
                        Sdr.Registry, "GetAllShaderNodeSourceTypes", return_value=source_types
                    ):
                        await self.assertRuleAsync(
                            asset=stage,
                            rule=UsdShadeShaderSdrCompliance,
                            asserts=[
                                assertion("sourceType 'mdl'.*not found in sdrRegistry", at=Sdf.Path(f"/Shader.{name}"))
                                for name in ("info:mdl:sourceAsset", "info:mdl:sourceAsset:subIdentifier")
                            ],
                        )

    async def test_unknown_shader_id_still_fails(self):
        stage = Usd.Stage.CreateInMemory()
        shader = UsdShade.Shader.Define(stage, "/Shader")
        shader.CreateIdAttr("NonexistentShaderForComplianceTest")
        await self.assertRuleAsync(
            asset=stage,
            rule=UsdShadeShaderSdrCompliance,
            asserts=[IsAFailure("shaderId .* not found in sdrRegistry", at=shader.GetIdAttr().GetPath())],
        )

    async def test_known_shader_input_type_is_still_checked(self):
        try:
            node = Sdr.Registry().GetShaderNodeByIdentifier("UsdPreviewSurface")
        except Tf.ErrorException as error:
            if "Could not find shader resource: shaderDefs.usda" not in str(error):
                raise
            self.skipTest("Requires UsdPreviewSurface shader definitions")
        if not node:
            self.skipTest("Requires UsdPreviewSurface shader definitions")
        stage = Usd.Stage.CreateInMemory()
        shader = UsdShade.Shader.Define(stage, "/Shader")
        shader.CreateIdAttr("UsdPreviewSurface")
        for input_type in (Sdf.ValueTypeNames.Float, Sdf.ValueTypeNames.Color3f):
            with self.subTest(input_type=input_type):
                shader.GetPrim().RemoveProperty("inputs:roughness")
                shader.CreateInput("roughness", input_type)
                await self.assertRuleAsync(
                    asset=stage,
                    rule=UsdShadeShaderSdrCompliance,
                    asserts=(
                        []
                        if input_type == Sdf.ValueTypeNames.Float
                        else [IsAFailure("Incorrect type.*", at=Sdf.Path("/Shader.inputs:roughness"))]
                    ),
                )

    async def test_missing_mdl_file_still_fails_path_check(self):
        with TemporaryDirectory() as directory:
            stage = Usd.Stage.CreateInMemory()
            shader = UsdShade.Shader.Define(stage, "/Shader")
            shader.SetSourceAsset(Sdf.AssetPath(str(pathlib.Path(directory, "missing.mdl"))), "mdl")
            await self.assertFailureAsync(asset=stage, rule=MaterialPathChecker)


class MaterialNestingCheckerTest(AsyncioValidationTestCase):
    @staticmethod
    def nesting_failure(parent: str, nested: str) -> IsAFailure:
        return IsAFailure(
            re.escape(f"Material <{parent}> contains nested Material <{nested}>."),
            at=Sdf.Path(parent),
            requirement=cap.Requirements.VM_NEST_001,
        )

    async def test_examples(self):
        await self.assertExamplesAsync(requirement=cap.Requirements.VM_NEST_001)

    async def test_indirect_nesting(self):
        for intermediate_type in ("Scope", "NodeGraph", ""):
            with self.subTest(intermediate_type=intermediate_type):
                stage = Usd.Stage.CreateInMemory()
                UsdShade.Material.Define(stage, "/Parent")
                stage.DefinePrim("/Parent/Intermediate", intermediate_type)
                UsdShade.Material.Define(stage, "/Parent/Intermediate/Nested")
                await self.assertRuleAsync(
                    asset=stage,
                    rule=MaterialNestingChecker,
                    asserts=[self.nesting_failure("/Parent", "/Parent/Intermediate/Nested")],
                )

    async def test_one_failure_per_containing_material(self):
        stage = Usd.Stage.CreateInMemory()
        for path in ("/Parent", "/Parent/Child", "/Parent/Child/Grandchild", "/Parent/Sibling"):
            UsdShade.Material.Define(stage, path)
        await self.assertRuleAsync(
            asset=stage,
            rule=MaterialNestingChecker,
            asserts=[
                self.nesting_failure("/Parent", "/Parent/Child"),
                self.nesting_failure("/Parent/Child", "/Parent/Child/Grandchild"),
            ],
        )

    async def test_valid_materials(self):
        stage = Usd.Stage.CreateInMemory()
        UsdShade.Material.Define(stage, "/Looks/First")
        UsdShade.Material.Define(stage, "/Looks/Second")
        UsdShade.NodeGraph.Define(stage, "/Looks/First/Graph")
        UsdShade.NodeGraph.Define(stage, "/Looks/First/Graph/Subgraph")
        UsdShade.Shader.Define(stage, "/Looks/First/Graph/Subgraph/Shader")
        await self.assertRuleAsync(asset=stage, rule=MaterialNestingChecker, asserts=[])

    async def test_instance_proxy_descendant(self):
        stage = Usd.Stage.CreateInMemory()
        stage.DefinePrim("/Source", "Scope")
        UsdShade.Material.Define(stage, "/Source/Nested")
        UsdShade.Material.Define(stage, "/Parent")
        instance = stage.DefinePrim("/Parent/Instance")
        instance.GetReferences().AddInternalReference("/Source")
        instance.SetInstanceable(True)
        self.assertTrue(stage.GetPrimAtPath("/Parent/Instance/Nested").IsInstanceProxy())
        await self.assertRuleAsync(
            asset=stage,
            rule=MaterialNestingChecker,
            asserts=[self.nesting_failure("/Parent", "/Parent/Instance/Nested")],
        )
        engine = ValidationEngine(init_rules=False, instance_prototypes=False)
        engine.enable_rule(MaterialNestingChecker)
        results = await engine.validate_async(stage)
        self.assertEqualIssues([], results.issues())

    def test_shared_ancestor_walk_is_cached(self):
        stage = Usd.Stage.CreateInMemory()
        path = "/Root"
        for _ in range(50):
            path += "/Scope"
        stage.DefinePrim(path, "Scope")
        materials = [UsdShade.Material.Define(stage, f"{path}/Material{i}").GetPrim() for i in range(20)]
        checker = MaterialNestingChecker()
        get_parent = Usd.Prim.GetParent
        parent_calls = unittest.mock.Mock(side_effect=get_parent)

        def counted_get_parent(prim):
            return parent_calls(prim)

        with unittest.mock.patch.object(Usd.Prim, "GetParent", counted_get_parent):
            for material in materials:
                checker.CheckPrim(material)
            self.assertLessEqual(parent_calls.call_count, 51 + len(materials))
        self.assertEqual([], checker.GetIssues())

    def test_invalidated_ancestor_cache(self):
        for cached_ancestor_type in (None, "Scope"):
            with self.subTest(cached_ancestor_type=cached_ancestor_type):
                stage = Usd.Stage.CreateInMemory()
                material = UsdShade.Material.Define(stage, "/Material").GetPrim()
                cached_ancestor_path = Sdf.Path("/CachedAncestor")
                if cached_ancestor_type:
                    stage.DefinePrim(cached_ancestor_path, cached_ancestor_type)

                checker = MaterialNestingChecker()
                checker._material_ancestors[material.GetPath()] = cached_ancestor_path
                checker.CheckPrim(material)

                self.assertEqual([], checker.GetIssues())

    async def test_unselected_intermediate_variant(self):
        for initial_selection in ("empty", "nested"):
            with self.subTest(initial_selection=initial_selection):
                stage = Usd.Stage.CreateInMemory()
                UsdShade.Material.Define(stage, "/Parent")
                intermediate = stage.DefinePrim("/Parent/Intermediate", "Scope")
                variants = intermediate.GetVariantSets().AddVariantSet("contents")
                for selection in ("empty", "nested"):
                    variants.AddVariant(selection)
                    variants.SetVariantSelection(selection)
                    with variants.GetVariantEditContext():
                        if selection == "nested":
                            UsdShade.Material.Define(stage, "/Parent/Intermediate/Nested")
                variants.SetVariantSelection(initial_selection)
                await self.assertRuleAsync(
                    asset=stage,
                    rule=MaterialNestingChecker,
                    asserts=[self.nesting_failure("/Parent", "/Parent/Intermediate/Nested")],
                )


class MaterialOutOfScopeCheckerTest(AsyncioValidationTestCase):
    async def test_pass_no_payload(self):
        await self.assertRuleAsync(
            asset=get_url("usdMaterialBindingApiPass.usda"),
            rule=MaterialOutOfScopeChecker,
            asserts=[],
        )

    async def test_pass_with_payload(self):
        await self.assertRuleAsync(
            asset=get_url("materialInScope.usda"),
            rule=MaterialOutOfScopeChecker,
            asserts=[],
        )

    async def test_fail(self):
        await self.assertRuleAsync(
            asset=get_url("materialOutOfScope.usda"),
            rule=MaterialOutOfScopeChecker,
            asserts=[
                IsAFailure(
                    r"The relationship target from </Root/Mesh\.material:binding> in layer "
                    r"@.*materialOutOfScopeRef\.usda@ refers to a path outside the scope of the payload\."
                )
            ],
        )


class UsdDanglingMaterialBindingChecker(AsyncioValidationTestCase):
    async def test_api(self):
        await self.assertRuleAsync(
            asset=get_url("usdDanglingMaterialBindingFail.usda"),
            rule=UsdDanglingMaterialBinding,
            asserts=[
                IsAFailure(
                    "Prim 'Mesh' has a material binding to '/Material' but that location does not exist",
                    at=Sdf.Path("/World/Mesh"),
                ),
            ],
        )

    async def test_pass(self):
        await self.assertRuleAsync(
            asset=get_url("usdDanglingMaterialBindingPass.usda"),
            rule=UsdDanglingMaterialBinding,
            asserts=[],
        )

    async def test_autofix_suggestions(self):
        await self.assertSuggestionAsync(
            asset=get_url("usdDanglingMaterialBindingFail.usda"),
            rule=UsdDanglingMaterialBinding,
            predicate=IssuePredicates.ContainsMessage("Prim 'Mesh' has a material binding to '/Material'"),
        )


class UsdMaterialBindingApiChecker(AsyncioValidationTestCase):
    async def test_api(self):
        await self.assertRuleAsync(
            asset=get_url("usdMaterialBindingApiFail.usda"),
            rule=UsdMaterialBindingApi,
            asserts=[
                IsAFailure(
                    "Prim 'Mesh' has a material binding but does not have the MaterialBindingApi.",
                    at=Sdf.Path("/World/Mesh"),
                ),
            ],
        )

    async def test_pass(self):
        await self.assertRuleAsync(
            asset=get_url("usdMaterialBindingApiPass.usda"),
            rule=UsdMaterialBindingApi,
            asserts=[],
        )

    async def test_autofix_suggestions(self):
        await self.assertSuggestionAsync(
            asset=get_url("usdMaterialBindingApiFail.usda"),
            rule=UsdMaterialBindingApi,
            predicate=IssuePredicates.ContainsMessage("MaterialBindingApi"),
        )


class UsdShadeSubsetsMaterialBindFamilyCheckerTest(AsyncioValidationTestCase):
    async def test_unrestricted_material_bind_family(self):
        stage = Usd.Stage.CreateInMemory()
        mesh = UsdGeom.Mesh.Define(stage, "/World/Mesh")
        mesh.CreateFaceVertexCountsAttr([3])
        UsdGeom.Subset.SetFamilyType(mesh, UsdShade.Tokens.materialBind, UsdGeom.Tokens.unrestricted)

        subset = UsdGeom.Subset.Define(stage, "/World/Mesh/subset")
        subset.CreateFamilyNameAttr().Set(UsdShade.Tokens.materialBind)
        subset.CreateElementTypeAttr().Set(UsdGeom.Tokens.face)
        subset.CreateIndicesAttr().Set([0])

        await self.assertRuleAsync(
            asset=stage,
            rule=UsdShadeSubsetsMaterialBindFamilyChecker,
            asserts=[
                IsAFailure(
                    "Imageable prim </World/Mesh> has 'materialBind' subset family with invalid family type "
                    "'unrestricted'. Family type should be 'nonOverlapping' or 'partition' instead.",
                    at=Sdf.Path("/World/Mesh"),
                ),
            ],
        )

    async def test_restricted_material_bind_family(self):
        stage = Usd.Stage.CreateInMemory()
        mesh = UsdGeom.Mesh.Define(stage, "/World/Mesh")
        mesh.CreateFaceVertexCountsAttr([3])
        UsdGeom.Subset.SetFamilyType(mesh, UsdShade.Tokens.materialBind, UsdGeom.Tokens.nonOverlapping)

        subset = UsdGeom.Subset.Define(stage, "/World/Mesh/subset")
        subset.CreateFamilyNameAttr().Set(UsdShade.Tokens.materialBind)
        subset.CreateElementTypeAttr().Set(UsdGeom.Tokens.face)
        subset.CreateIndicesAttr().Set([0])

        await self.assertSuccessAsync(
            asset=stage,
            rule=UsdShadeSubsetsMaterialBindFamilyChecker,
        )

    async def test_partition_material_bind_family(self):
        stage = Usd.Stage.CreateInMemory()
        mesh = UsdGeom.Mesh.Define(stage, "/World/Mesh")
        mesh.CreateFaceVertexCountsAttr([3])
        UsdGeom.Subset.SetFamilyType(mesh, UsdShade.Tokens.materialBind, UsdGeom.Tokens.partition)

        subset = UsdGeom.Subset.Define(stage, "/World/Mesh/subset")
        subset.CreateFamilyNameAttr().Set(UsdShade.Tokens.materialBind)
        subset.CreateElementTypeAttr().Set(UsdGeom.Tokens.face)
        subset.CreateIndicesAttr().Set([0])

        await self.assertSuccessAsync(
            asset=stage,
            rule=UsdShadeSubsetsMaterialBindFamilyChecker,
        )


class MaterialPathCheckerTest(AsyncioValidationTestCase):
    async def test_relative_known_path(self):
        await self.assertRuleAsync(
            asset=get_url("Materials/knownMaterial.usda"),
            rule=MaterialPathChecker,
            asserts=[],
        )

    async def test_relative_unknown_path(self):
        await self.assertRuleAsync(
            asset=get_url("Materials/unknownMaterial.usda"),
            rule=MaterialPathChecker,
            asserts=[
                IsAFailure(
                    "The relative path ./unknown.mdl does not exist.",
                    at=Sdf.Path("/Looks/MatX/Shader.info:mdl:sourceAsset"),
                ),
            ],
        )

    async def test_missing_dot_slash_relative_known_path(self):
        await self.assertRuleAsync(
            asset=get_url("Materials/incorrectMaterial.usda"),
            rule=MaterialPathChecker,
            asserts=[
                IsAFailure(
                    "Relative path material.mdl should be corrected to ./material.mdl.",
                    at=Sdf.Path("/Looks/MatX/Shader.info:mdl:sourceAsset"),
                ),
            ],
        )

    async def test_missing_dot_relative_known_path(self):
        await self.assertRuleAsync(
            asset=get_url("Materials/missingDotMaterial.usda"),
            rule=MaterialPathChecker,
            asserts=[
                IsAFailure(
                    "Relative path /material.mdl should be corrected to ./material.mdl.",
                    at=Sdf.Path("/Looks/MatX/Shader.info:mdl:sourceAsset"),
                ),
            ],
        )

    # References

    async def test_reference_relative_known_path(self):
        await self.assertRuleAsync(
            asset=get_url("Materials/layerKnownReference.usda"),
            rule=MaterialPathChecker,
            asserts=[],
        )

    async def test_reference_relative_unknown_path(self):
        await self.assertRuleAsync(
            asset=get_url("Materials/layerUnknownReference.usda"),
            rule=MaterialPathChecker,
            asserts=[
                IsAFailure(
                    "The relative path ./unknown.mdl does not exist.",
                    at=Sdf.Path("/World/Looks/MatX/Shader.info:mdl:sourceAsset"),
                )
            ],
        )

    async def test_reference_relative_missing_dot_relative_known_path(self):
        await self.assertRuleAsync(
            asset=get_url("Materials/layerIncorrectReference.usda"),
            rule=MaterialPathChecker,
            asserts=[
                IsAFailure(
                    "Relative path material.mdl should be corrected to ./material.mdl.",
                    at=Sdf.Path("/World/Looks/MatX/Shader.info:mdl:sourceAsset"),
                )
            ],
        )

    async def test_absolute_known_path(self):
        src_mdl: str = get_url("Materials/material.mdl")
        src_asset: str = get_url("Materials/absoluteMaterial.usda")
        content: str = pathlib.Path(src_asset).read_text()
        self.assertIn("replace.mdl", content)
        with TemporaryDirectory() as tmp:
            dst_mdl: str = os.path.join(tmp, "material.mdl")
            shutil.copy(src_mdl, dst_mdl)
            dst_asset: str = os.path.join(tmp, "absoluteMaterial.usda")
            pathlib.Path(dst_asset).write_text(content.replace("replace.mdl", dst_mdl))  # NOSONAR

            await self.assertRuleAsync(
                asset=dst_asset,
                rule=MaterialPathChecker,
                asserts=[],
            )

    async def test_fix_path(self):
        await self.assertSuggestionAsync(
            asset=get_url("Materials/incorrectMaterial.usda"),
            rule=MaterialPathChecker,
            predicate=IssuePredicates.ContainsMessage("should be corrected to"),
        )

    async def test_fix_path_reference(self):
        await self.assertSuggestionAsync(
            asset=get_url("Materials/layerIncorrectReference.usda"),
            rule=MaterialPathChecker,
            predicate=IssuePredicates.ContainsMessage("should be corrected to"),
        )

    async def test_fix_path_reference_path(self):
        with TemporaryDirectory() as tmp:
            shutil.copy(get_url("Materials/material.mdl"), os.path.join(tmp, "material.mdl"))
            shutil.copy(
                get_url("Materials/layerIncorrectReference.usda"),
                os.path.join(tmp, "layerIncorrectReference.usda"),
            )
            shutil.copy(get_url("Materials/incorrectMaterial.usda"), os.path.join(tmp, "incorrectMaterial.usda"))

            engine = ValidationEngine(init_rules=False)
            engine.enable_rule(MaterialPathChecker)

            result = engine.validate(os.path.join(tmp, "layerIncorrectReference.usda"))
            issues = result.issues()
            self.assertTrue(issues)

            # Perform fixing
            fixer = IssueFixer(os.path.join(tmp, "layerIncorrectReference.usda"))
            results = fixer.fix(issues)
            for result in results:
                self.assertEqual(result.status, FixStatus.SUCCESS, msg=result.exception)

            result = engine.validate(os.path.join(tmp, "layerIncorrectReference.usda"))
            issues = result.issues()
            self.assertFalse(issues)

    async def test_missing_mdl_path(self):
        await self.assertRuleAsync(
            asset=get_url("Materials/missingMaterial.usda"),
            rule=MaterialPathChecker,
            asserts=[
                IsAFailure("MDL file path must be present.", at=Sdf.Path("/Looks/MatX/Shader.info:mdl:sourceAsset"))
            ],
        )

    async def test_material_path_without_mdl_extension(self):
        await self.assertRuleAsync(
            asset=get_url("Materials/wrongMaterialExtension.usda"),
            rule=MaterialPathChecker,
            asserts=[
                IsAWarning(
                    "It should have MDL (.mdl) file specified.",
                    at=Sdf.Path("/Looks/MatX/Shader.info:mdl:sourceAsset"),
                ),
                IsAFailure("The path abc does not exist", at=Sdf.Path("/Looks/MatX/Shader.info:mdl:sourceAsset")),
            ],
        )

    async def test_unresolved_material_paths_are_grouped_by_dependency_and_message(self):
        with TemporaryDirectory() as temp_dir:
            stage_path = pathlib.Path(temp_dir, "asset.usda")
            missing_path = pathlib.Path(temp_dir, "missing.mdl")

            stage = Usd.Stage.CreateNew(str(stage_path))
            for shader_path, asset_path in (
                ("/Looks/RelativeA/Shader", "./missing.mdl"),
                ("/Looks/RelativeB/Shader", "./missing.mdl"),
                ("/Looks/Absolute/Shader", str(missing_path)),
            ):
                shader = UsdShade.Shader.Define(stage, shader_path)
                shader.SetSourceAsset(Sdf.AssetPath(asset_path), "mdl")
            stage.GetRootLayer().Save()

            await self.assertRuleAsync(
                asset=str(stage_path),
                rule=MaterialPathChecker,
                asserts=[
                    IsAFailure(
                        r"The path .*missing\.mdl does not exist\.",
                        at=Sdf.Path("/Looks/Absolute/Shader.info:mdl:sourceAsset"),
                    ),
                    IsAFailure(
                        "The relative path ./missing.mdl does not exist.",
                        at=[
                            Sdf.Path("/Looks/RelativeA/Shader.info:mdl:sourceAsset"),
                            Sdf.Path("/Looks/RelativeB/Shader.info:mdl:sourceAsset"),
                        ],
                    ),
                ],
            )


class ShaderImplementationSourceCheckerTest(AsyncioValidationTestCase):
    async def test_success(self):
        await self.assertRuleAsync(
            asset=get_url("Materials/shaderImplPass.usda"),
            rule=ShaderImplementationSourceChecker,
            asserts=[],
        )

    async def test_fails(self):
        await self.assertRuleAsync(
            asset=get_url("Materials/shaderImplFail.usda"),
            rule=ShaderImplementationSourceChecker,
            asserts=[
                IsAFailure(
                    "The Shader has an invalid 'info:implementationSource'",
                    at=Sdf.Path("/Looks/Material/EmptySourceImpl"),
                ),
                IsAFailure(
                    "The Shader has an invalid 'info:implementationSource'",
                    at=Sdf.Path("/Looks/Material/IllegalSourceImpl"),
                ),
                IsAFailure(
                    "The Shader has an invalid 'info:id'",
                    at=Sdf.Path("/Looks/Material/NoShaderId"),
                ),
                IsAFailure(
                    "The Shader has an invalid 'info:id'",
                    at=Sdf.Path("/Looks/Material/EmptyShaderId"),
                ),
                IsAWarning(
                    "The Shader has multiple source implementation attributes",
                    at=Sdf.Path("/Looks/Material/AmbiguousShaderId"),
                ),
                IsAWarning(
                    "The Shader has multiple source implementation attributes",
                    at=Sdf.Path("/Looks/Material/AmbiguousShaderSourceAsset"),
                ),
                IsAWarning(
                    "The Shader has multiple source implementation attributes",
                    at=Sdf.Path("/Looks/Material/AmbiguousShaderCode"),
                ),
            ],
        )


class MaterialOldMdlSchemaCheckerTest(AsyncioValidationTestCase):
    async def test_examples(self):
        await self.assertExamplesSuggestionsAsync(requirement=cap.Requirements.VM_MDL_002)


@dataclass
class _InputValue:
    """Stores value of the underlying Usd.Attribute for a UsdShade.Input object.
    holds both static and time-sampled values.
    """

    value: Any
    time_samples: list[Any]

    @classmethod
    def create_from_input(cls, usd_shade_input: UsdShade.Input):
        """Get the value from the usd_shade_input.
        If the attr has time-sampled values store a list of tuples: [(time, value), ]
        """
        value = None
        time_samples = None

        attr = usd_shade_input.GetAttr()
        if attr and attr.HasAuthoredValue():
            value = attr.Get()

            if attr.GetNumTimeSamples():
                time_samples = []
                for sample_time in attr.GetTimeSamples():
                    time_samples.append((sample_time, attr.Get(sample_time)))

        return _InputValue(value, time_samples)


@register_requirements(cap.Requirements.VM_PS_001, override=True)
class CustomizedMaterialUsdPreviewSurfaceChecker(MaterialUsdPreviewSurfaceChecker):
    # inputs to skip/not process for whatever reason.
    INPUTS_TO_SKIP: typing.ClassVar[list[str]] = [
        # Omniverse specific items to skip
        "excludeFromWhiteMode",
        "enable_opacity",
        "enable_specular_transmission",
        # other items to skip
        UsdShade.Tokens.sdrMetadata,
    ]

    @classmethod
    def _should_input_be_filtered(cls, shade_input: UsdShade.Input) -> bool:
        base_name = shade_input.GetBaseName()

        return base_name in cls.INPUTS_TO_SKIP

    @classmethod
    def _input_value_and_connections_transform(
        cls, shade_input: UsdShade.Input, sdr_property: Sdr.ShaderProperty
    ) -> tuple[bool, Sdf.ValueTypeName, Any, list[UsdShade.ConnectionSourceInfo]]:
        base_name = shade_input.GetBaseName()
        input_value = _InputValue.create_from_input(shade_input)
        type_name = shade_input.GetTypeName()
        connections = shade_input.GetConnectedSources()
        transformed = False

        sdf_type = get_sdf_type_for_shader_property(sdr_property)

        if (
            (base_name in ["metallic", "roughness"])
            and (sdf_type == Sdf.ValueTypeNames.Float)
            and (type_name == Sdf.ValueTypeNames.Color3f)
        ):
            input_value, connections = cls.convert_color3f_to_float(input_value, connections)
            type_name = Sdf.ValueTypeNames.Float
            transformed = True

        return transformed, type_name, input_value, connections


@unittest.skipIf(
    is_package_installed("usd-core") and Usd.GetVersion() < (0, 26, 3),
    "Tests require usd-core with shader definitions, available in 26.03+",
)
class MaterialUsdPreviewSurfaceCheckerTest(AsyncioValidationTestCase):

    async def test_warns_when_shader_defs_missing(self):
        # Simulate a runtime where ``shaderDefs.usda`` is unavailable: the Sdr Registry
        # returns no ``Usd*`` shader nodes, so the checker has no shaders to validate
        # against and would otherwise silently pass.
        # The checker uses ``GetShaderNodeNames`` on USD 25.08+ and ``GetNodeNames`` before
        # that; patch whichever this runtime exposes so the cache stays empty.
        registry_method = "GetShaderNodeNames" if hasattr(Sdr.Registry, "GetShaderNodeNames") else "GetNodeNames"
        MaterialUsdPreviewSurfaceChecker.usd_preview_surface_shaders.cache_clear()
        try:
            with unittest.mock.patch.object(Sdr.Registry, registry_method, return_value=[]):
                await self.assertRuleAsync(
                    asset=get_url("Materials/usdPreviewSurfacePass.usda"),
                    rule=MaterialUsdPreviewSurfaceChecker,
                    asserts=[
                        IsAWarning(
                            "No UsdPreviewSurface shader definitions are registered with the Sdr Registry, "
                            "so this rule cannot validate any shaders. This typically means the "
                            "'shaderDefs.usda' shader resource is unavailable in the current USD runtime.",
                        ),
                    ],
                )
        finally:
            MaterialUsdPreviewSurfaceChecker.usd_preview_surface_shaders.cache_clear()

    async def test_examples(self):
        await self.assertExamplesSuggestionsAsync(requirement=cap.Requirements.VM_PS_001)

    async def test_interface_only_connections(self):
        stage = Usd.Stage.CreateInMemory()
        UsdGeom.SetStageUpAxis(stage, UsdGeom.Tokens.y)
        root = stage.DefinePrim("/World", "Xform")
        stage.SetDefaultPrim(root)

        mat_path = "/World/Looks/TexturedMaterial"
        material = UsdShade.Material.Define(stage, mat_path)

        # UsdPreviewSurface shader
        shader = UsdShade.Shader.Define(stage, f"{mat_path}/PreviewSurface")
        shader.CreateIdAttr("UsdPreviewSurface")
        shader.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f)
        shader.CreateInput("opacityThreshold", Sdf.ValueTypeNames.Float).Set(0.5)
        shader.CreateOutput("surface", Sdf.ValueTypeNames.Token)
        material.CreateSurfaceOutput().ConnectToSource(shader.ConnectableAPI(), "surface")

        # UsdUVTexture shader
        texture = UsdShade.Shader.Define(stage, f"{mat_path}/DiffuseTexture")
        texture.CreateIdAttr("UsdUVTexture")
        texture.CreateInput("file", Sdf.ValueTypeNames.Asset).Set(Sdf.AssetPath("./diffuse.png"))
        texture.CreateOutput("rgb", Sdf.ValueTypeNames.Float3)

        # Connect texture output -> shader diffuseColor
        shader.GetInput("diffuseColor").ConnectToSource(texture.ConnectableAPI(), "rgb")

        # Promote texture file input as a material interface input
        mat_file_input = material.CreateInput("DiffuseTexture", Sdf.ValueTypeNames.Asset)
        mat_file_input.Set(Sdf.AssetPath("./diffuse.png"))
        texture.GetInput("file").ConnectToSource(mat_file_input)

        # Promote opacityThreshold as a material interface input
        mat_opacity_input = material.CreateInput("opacityThreshold", Sdf.ValueTypeNames.Float)
        mat_opacity_input.Set(0.5)
        shader.GetInput("opacityThreshold").ConnectToSource(mat_opacity_input)

        await self.assertRuleAsync(
            asset=stage,
            rule=CustomizedMaterialUsdPreviewSurfaceChecker,
            asserts=[],
        )
