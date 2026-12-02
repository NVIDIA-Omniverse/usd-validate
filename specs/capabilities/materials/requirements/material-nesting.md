# material-nesting

| Code          | VM.NEST.001                            |
|---------------|----------------------------------------|
| Version       | 1.0.0                                  |
| Validator     | {oav-validator-latest-link}`vm-nest-001` |
| Compatibility | {compatibility}`Open USD`              |
| Tags          | {tag}`correctness`                     |

## Summary

Material prims must not contain descendant Material prims.

## Description

A Material must not contain another Material anywhere below it in the composed
namespace, including through intermediate prims. Instance proxies are checked
when the engine's instance traversal is enabled. Shader and NodeGraph descendants
are permitted. Sibling Materials are permitted.

The validator reports one failure on each containing Material and identifies the
first descendant Material visited by the engine.

## Why is it required?

The [OpenUSD UsdShade Material schema](https://openusd.org/release/api/class_usd_shade_material.html)
explicitly prohibits nested Materials. Its "Materials Encapsulate their Networks
in Namespace" section states: "UsdShadeMaterial can not be nested."
Keeping Materials separate respects this shading network encapsulation contract.
This requirement concerns namespace containment, not material specialization or
material bindings inherited by geometry.

## Examples

### Invalid: Nested Material

```usd
#usda 1.0

def Material "Parent"
{
    def Material "Nested"
    {
    }
}
```

### Valid: Sibling Materials

```usd
#usda 1.0

def Material "First"
{
    def Shader "Surface"
    {
        uniform token info:id = "UsdPreviewSurface"
    }
}

def Material "Second"
{
}
```

## How to comply

Move nested Materials outside their containing Material and update any bindings
and connections that refer to the moved prims.

## For More Information

- [OpenUSD Material encapsulation](https://openusd.org/release/api/class_usd_shade_material.html)
