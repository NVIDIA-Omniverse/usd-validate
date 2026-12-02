# SPDX-FileCopyrightText: Copyright (c) 2025-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

import logging

from docutils import nodes
from usd_profiles.api import Feature, Requirement
from usd_profiles.markdown import FeatureParser
from usd_profiles.store import RequirementStore

from ._common import RequirementsTableDirectiveBase

logger = logging.getLogger(__name__)


class FeaturesTableDirective(RequirementsTableDirectiveBase):
    """
    A custom directive that generates feature tables programmatically.

    Usage (with JSON file):
        ```{features-table}
        ```

    Usage (with inline content):
        ```{features-table}
        HI.001
        HI.002
        ```
    """

    def run(self) -> list[nodes.Node]:
        root_dir: str = self.env.srcdir
        doc_file: str = self.env.doc2path(self.env.docname)

        feature: Feature | None = FeatureParser(root_dir, doc_file).parse()
        if feature is None:
            logger.warning(f"features-table directive used, but document {doc_file} is not a feature")
            return []
        elif not feature.requirements:
            logger.warning(f"features-table directive used, but document {doc_file} has no requirements")
            return []

        requirement_store: RequirementStore = self.env.requirement_store
        requirements: list[Requirement] = requirement_store.find_all(feature.requirements)

        return self._render_table(requirements, source="features-table")


def setup(app) -> dict[str, bool]:
    app.add_directive("features-table", FeaturesTableDirective)
    return {
        "version": "1.0",
        "parallel_read_safe": True,
        "parallel_write_safe": True,
    }
