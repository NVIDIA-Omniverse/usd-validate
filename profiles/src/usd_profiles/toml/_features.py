# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

from typing import Any, ClassVar

from usd_profiles.descriptors._features import FeatureDescriptorParser

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib


class TomlFeaturesParser(FeatureDescriptorParser):
    """
    TOML parser for feature descriptors.

    Args:
        root_dir: Sphinx srcdir.
        path: The path to a feature file or directory.
    """

    SUFFIX: ClassVar[str] = ".toml"

    def _load_file(self, filepath: str) -> Any:
        with open(filepath, "rb") as descriptor_file:
            return tomllib.load(descriptor_file)
