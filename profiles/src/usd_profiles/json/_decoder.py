# SPDX-FileCopyrightText: Copyright (c) 2025-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

import json
from collections.abc import Mapping
from dataclasses import fields

from usd_profiles.api import (
    Capability,
    Compatibility,
    Example,
    ExampleResult,
    ExampleSnippet,
    ExampleSnippetLanguage,
    Feature,
    FeatureRef,
    Parameter,
    ParameterType,
    Profile,
    ProfileFeature,
    Requirement,
    RequirementRef,
    Tag,
)
from usd_profiles.descriptors._requirements import match_requirement_refs
from usd_profiles.model import (
    Compatibilities,
    IdVersion,
    Metadata,
    Tags,
)

__all__ = ["JsonDeserialize"]

_FEATURE_FIELDS = frozenset(field.name for field in fields(Feature))
_FEATURE_JSON_FIELDS = _FEATURE_FIELDS | {"metadata"}

_CAPABILITY_FIELDS = frozenset(field.name for field in fields(Capability))
_CAPABILITY_JSON_FIELDS = _CAPABILITY_FIELDS | {"metadata"}


class JsonDeserialize(json.JSONDecoder):
    def __init__(self, *args, **kwargs):
        super().__init__(object_hook=self.object_hook, *args, **kwargs)

    @classmethod
    def object_hook(cls, dct):
        if "capability" in dct:
            return cls.decode_capability(dct["capability"])
        elif "profile" in dct:
            return cls.decode_profile(dct["profile"])
        elif "feature" in dct and isinstance(dct["feature"], dict):
            return cls.decode_feature(dct["feature"])
        elif "code" in dct and "tags" in dct:
            return cls.decode_requirement(dct)
        elif "type" in dct and "display_name" in dct and "assigned_value" in dct:
            return cls.decode_parameter(dct)
        elif "path" in dct:
            return cls.decode_metadata(dct)
        elif "snippet" in dct and ("name" in dct or "display_name" in dct) and "result" in dct:
            return cls.decode_example(dct)
        elif "language" in dct and "content" in dct:
            return cls.decode_example_snippet(dct)
        else:
            return dct

    @classmethod
    def decode_capability(cls, dct):
        metadata = dct.get("metadata")
        fail_on_warning = dct.get("fail_on_warning", [])
        if not isinstance(fail_on_warning, list):
            raise TypeError(f"'fail_on_warning' must be a list, got {type(fail_on_warning).__name__}")
        authored_custom_data = dct.get("custom_data", {})
        if not isinstance(authored_custom_data, Mapping):
            raise TypeError(f"'custom_data' must be an object, got {type(authored_custom_data).__name__}")

        # The encoder writes a requirement definition as an object and a requirement reference as "code@version".
        requirements = [
            cls.decode_requirement_refs([requirement])[0] if isinstance(requirement, str) else requirement
            for requirement in dct.get("requirements", [])
        ]
        capability_data = {key: value for key, value in dct.items() if key in _CAPABILITY_FIELDS}
        capability_data.update(
            id=dct["id"],
            version=dct.get("version", ""),
            requirements=requirements,
            path=(metadata.path if isinstance(metadata, Metadata) else dct.get("path")) or "",
            custom_data={
                **authored_custom_data,
                **{key: value for key, value in dct.items() if key not in _CAPABILITY_JSON_FIELDS},
            },
            fail_on_warning=match_requirement_refs(
                cls.decode_requirement_refs(fail_on_warning),
                requirements,
            ),
        )
        return Capability(**capability_data)

    @classmethod
    def decode_profile(cls, dct):
        metadata = dct.get("metadata")
        return Profile(
            id=dct["id"],
            version=dct.get("version", ""),
            path=(metadata.path if isinstance(metadata, Metadata) else dct.get("path")) or "",
            display_name=dct.get("name"),
            message=dct.get("description"),
            profile_features=cls.decode_profile_features(dct.get("features")),
        )

    @classmethod
    def decode_feature(cls, dct):
        metadata = dct.get("metadata")
        fail_on_warning = dct.get("fail_on_warning", [])
        if not isinstance(fail_on_warning, list):
            raise TypeError(f"'fail_on_warning' must be a list, got {type(fail_on_warning).__name__}")
        authored_custom_data = dct.get("custom_data", {})
        if not isinstance(authored_custom_data, Mapping):
            raise TypeError(f"'custom_data' must be an object, got {type(authored_custom_data).__name__}")

        requirements = cls.decode_requirement_refs(dct.get("requirements"))
        feature_data = {key: value for key, value in dct.items() if key in _FEATURE_FIELDS}
        feature_data.update(
            id=dct["id"],
            version=dct.get("version", ""),
            path=(metadata.path if isinstance(metadata, Metadata) else dct.get("path", "")),
            requirements=requirements,
            dependencies=cls.decode_feature_refs(dct.get("dependencies")),
            parameters=tuple(dct.get("parameters", ())),
            custom_data={
                **authored_custom_data,
                **{key: value for key, value in dct.items() if key not in _FEATURE_JSON_FIELDS},
            },
            fail_on_warning=match_requirement_refs(
                cls.decode_requirement_refs(fail_on_warning),
                requirements,
            ),
        )
        return Feature(**feature_data)

    @classmethod
    def decode_requirement(cls, dct):
        metadata = dct.get("metadata")
        return Requirement(
            code=dct["code"],
            version=dct.get("version"),
            display_name=dct.get("name"),
            compatibility=cls.decode_compatibility(dct.get("compatibility")),
            tags=cls.decode_tags(dct.get("tags")),
            validator=dct.get("validator"),
            parameters=tuple(dct.get("parameters", ())),
            path=metadata.path if isinstance(metadata, Metadata) else None,
            message=dct.get("message"),
            examples=tuple(dct.get("examples", ())),
        )

    @classmethod
    def decode_parameter(cls, dct):
        assigned_value = dct.get("assigned_value")
        return Parameter(
            display_name=dct["display_name"],
            type=ParameterType(dct["type"]),
            assigned_value=tuple(assigned_value) if isinstance(assigned_value, list) else assigned_value,
            enum_values=(tuple(dct["enum_values"]) if dct.get("enum_values") is not None else None),
        )

    @classmethod
    def decode_example(cls, dct):
        return Example(
            snippet=dct["snippet"],
            display_name=dct.get("display_name") or dct.get("name") or "",
            result=ExampleResult(dct["result"]),
        )

    @classmethod
    def decode_example_snippet(cls, dct):
        return ExampleSnippet(
            language=ExampleSnippetLanguage(dct["language"]),
            inline_content=dct["content"],
        )

    @classmethod
    def decode_metadata(cls, dct):
        return Metadata(
            path=dct.get("path"),
        )

    @classmethod
    def decode_tags(cls, tags: str | list[str] | tuple[str, ...] | None) -> tuple[str, ...]:
        if tags is None:
            return ()
        if isinstance(tags, str):
            tags = (tags,)
        result: list[str] = []
        for name in tags:
            tag = Tags.from_name(name) or Tag(name.strip(), name.strip())
            result.append(tag.display_name)
        return tuple(result)

    @classmethod
    def decode_compatibility(cls, value: str | list[str] | tuple[str, ...] | None) -> tuple[str, ...]:
        if value is None:
            return ()
        names = (value,) if isinstance(value, str) else value
        result: list[str] = []
        for name in names:
            compatibility = Compatibilities.from_name(name) or Compatibility(name.strip(), name.strip())
            result.append(compatibility.display_name)
        return tuple(result)

    @classmethod
    def decode_profile_features(cls, features: list[dict] | None) -> list[ProfileFeature]:
        if features is not None:
            return [cls.decode_profile_feature(feature) for feature in features]
        else:
            return []

    @classmethod
    def decode_profile_feature(cls, feature: dict) -> ProfileFeature:
        feature_ref = cls.decode_id_version(feature["feature"])
        return ProfileFeature(
            feature=FeatureRef(
                feature_ref.id,
                str(feature_ref.version) if feature_ref.version is not None else None,
            ),
            optional=feature["optional"],
        )

    @classmethod
    def decode_id_versions(cls, id_versions: list[str] | None) -> list[IdVersion]:
        if id_versions is not None:
            return [IdVersion.parse(id_version) for id_version in id_versions]
        else:
            return []

    @classmethod
    def decode_requirement_refs(cls, id_versions: list[str] | None) -> list[RequirementRef]:
        return [
            RequirementRef(
                id_version.id,
                str(id_version.version) if id_version.version is not None else None,
            )
            for id_version in cls.decode_id_versions(id_versions)
        ]

    @classmethod
    def decode_feature_refs(cls, id_versions: list[str] | None) -> list[FeatureRef]:
        return [
            FeatureRef(
                id_version.id,
                str(id_version.version) if id_version.version is not None else None,
            )
            for id_version in cls.decode_id_versions(id_versions)
        ]

    @classmethod
    def decode_id_version(cls, id_version: str | None) -> IdVersion | None:
        if id_version is not None:
            return IdVersion.parse(id_version)
        else:
            return None
