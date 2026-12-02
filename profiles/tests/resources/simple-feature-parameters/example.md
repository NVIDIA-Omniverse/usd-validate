# Example

| **Property**            | **Value**         |
|-------------------------|-------------------|
| Version                 | 1.0.0             |
| Dependency              | OpenUSD           |

## Requirements

```{features-table}
VG.025
```

## Parameters

| Parameter           | Type                       | Default Value    |
|---------------------|----------------------------|------------------|
| TRANSFORM_TOLERANCE | float                      | 0.001            |
| MODE                | enum("strict", "lax")      | strict           |
| GRAVITY_DIRECTION   | tuple[float, float, float] | (0.0, -1.0, 0.0) |
