# Capabilities

A capability groups related requirements by domain. Capabilities keep the authored specs navigable and give generated
packages a structured way to expose requirements.

For the factory bounding-box example, the capability is `Factory Geometry`: a local geometry policy that can grow over
time without changing the profile structure.

## File Structure

Place the capability Markdown file beside its requirement files:

```text
specs/
  capabilities/
    factory_geometry/
      capability-factory_geometry.md
      requirements/
        factory-boundable-size.md
```

## Requirements

### Markdown links

Use a Markdown list to select specific requirement files and display their links on GitHub or GitLab:

```markdown
## Requirements

- [Factory boundable size](requirements/factory-boundable-size.md)
```

### Requirements table

Use `requirements-table` to include the sibling `requirements/` directory and render a table in Sphinx:

~~~markdown
## Requirements

```{requirements-table}
```
~~~

### Default to the requirements directory

Omit the `## Requirements` section. The parser loads every requirement in the sibling `requirements/` directory shown
above.

When more than one form is present, the Markdown list takes precedence over the directive, which takes precedence
over the directory fallback.

## Fail on Warning

The `Fail on warning` section selects requirements whose warnings should fail validation while retaining their warning
severity:

```markdown
## Fail on warning

- GEOMETRY.001
```

Each entry names one of the capability's own requirements. A code uses that requirement's version; an explicit
`code@version` must match it. Omitting the section selects no requirements for this policy.

## Capability Markdown

```{eval-rst}
.. literalinclude:: ../examples/factory-bounds/specs/capabilities/factory_geometry/capability-factory_geometry.md
   :language: md
```

## Generated Python

After code generation, the capability and its requirements are available from the generated package:

```python
from factory_asset_profiles import Capabilities

capability = Capabilities.FACTORY_GEOMETRY
for requirement in capability.requirements:
    print(requirement.code, requirement.message)
```
