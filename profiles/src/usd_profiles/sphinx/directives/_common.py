# SPDX-FileCopyrightText: Copyright (c) 2025-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

import logging
import os
from functools import cache
from typing import ClassVar

from docutils import nodes
from docutils.statemachine import StringList
from jinja2 import Environment, FileSystemLoader, select_autoescape
from sphinx.util.docutils import SphinxDirective
from usd_profiles.api import Requirement
from usd_profiles.model import tag_priority

logger = logging.getLogger(__name__)


@cache
def get_directives_environment() -> Environment:
    """
    Return a cached Jinja2 Environment for directive templates.
    Not stored on app.env so Sphinx can pickle the build environment.
    """
    loader: FileSystemLoader = FileSystemLoader(os.path.dirname(__file__))
    return Environment(loader=loader, autoescape=select_autoescape(["html", "xml"]))


class RequirementsTableDirectiveBase(SphinxDirective):
    """Share requirement-table rendering and parsing between directives."""

    has_content: ClassVar[bool] = True

    def _render_table(self, requirements: list[Requirement], source: str) -> list[nodes.Node]:
        """Render sorted requirements and parse the table into document nodes."""
        template = get_directives_environment().get_template("_requirements_table.md.j2")
        table_content = template.render(requirements=sorted(requirements, key=lambda x: (tag_priority(x.tags), x.code)))
        try:
            string_list = StringList(table_content.split("\n"), source=source)
            result = []
            self.state.nested_parse(string_list, 0, result)
            return result
        except Exception as e:
            logger.error(f"Error parsing generated table content: {e}")
            return []
