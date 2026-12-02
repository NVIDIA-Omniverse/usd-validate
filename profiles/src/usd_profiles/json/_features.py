# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

import json
from typing import Any, ClassVar

from usd_profiles.descriptors._features import FeatureDescriptorParser


class JsonFeaturesParser(FeatureDescriptorParser):
    """
    JSON parser for feature descriptors.

    Args:
        root_dir: Sphinx srcdir.
        path: The path to a feature file or directory.
    """

    SUFFIX: ClassVar[str] = ".json"

    def _load_file(self, filepath: str) -> Any:
        with open(filepath, encoding="utf-8") as descriptor_file:
            return json.load(descriptor_file)
