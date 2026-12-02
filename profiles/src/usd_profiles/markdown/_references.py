# SPDX-FileCopyrightText: Copyright (c) 2025-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#
import os
from functools import cached_property

from usd_profiles.api import Requirement, RequirementRef
from usd_profiles.model import IdVersion

from ._model import BulletList, Section
from ._parser import FileParser
from ._requirements import RequirementsParser


class ReferencesParser(FileParser):

    @classmethod
    def _parse_requirement_ref(cls, value: str) -> RequirementRef:
        """Parse a requirement code with an optional ``@version`` into a reference."""
        id_version = IdVersion.parse(value)
        return RequirementRef(id_version.id, str(id_version.version) if id_version.version is not None else None)

    @cached_property
    def requirements_section(self) -> Section | None:
        if len(self.document.sections) != 1:
            return None
        return self.document.sections[0].sections.get("requirements")

    @property
    def requirements_table(self) -> list[Requirement] | None:
        """
        Returns the requirements declared in the `requirements-table` directive.
        """
        if self.requirements_section is None:
            return None

        for fence in self.requirements_section.fences:
            if fence.directive == "requirements-table":
                paths: list[str] = []

                lines: list[str] = fence.lines
                if not lines:
                    default_path: str | None = self.normpath("requirements")
                    if default_path is None:
                        raise ValueError("`requirements-table` directive path `requirements` does not exist.")
                    paths.append(default_path)

                for relpath in lines:
                    path: str | None = self.normpath(relpath)
                    if path is None:
                        raise ValueError(f"`requirements-table` directive path `{relpath}` does not exist.")
                    paths.append(path)

                return RequirementsParser(self.root_dir, paths).parse()
        return None

    @property
    def requirements_dir(self) -> list[Requirement] | None:
        """
        Returns the requirements declared in the requirements directory.
        """
        default_path: str | None = self.normpath("requirements")
        if default_path is None:
            return None
        return RequirementsParser(self.root_dir, [default_path]).parse()

    @property
    def features_table(self) -> list[RequirementRef] | None:
        """
        Returns the requirements declared in the `features-table` directive.
        """
        if self.requirements_section is None:
            return None

        for fence in self.requirements_section.fences:
            if fence.directive == "features-table":
                lines: list[str] = fence.lines
                if not lines:
                    return []

                return [self._parse_requirement_ref(line) for line in lines]
        return None

    def get_requirements_list(self, section: Section) -> list[Requirement] | None:
        """
        Returns the requirements declared in a bullet list of links.
        """
        if not section.bullets:
            return None
        bullet_list: BulletList = section.bullets[0]
        paths: list[str] = []
        for bullet in bullet_list.flatten():
            for link in bullet.links:
                path: str | None = self.normpath(link.href)
                if path is None:
                    raise ValueError(f"Requirement path {link.href} does not exist.")
                basename: str = os.path.basename(path)
                if basename.startswith("capability-"):
                    continue
                elif basename.endswith(".py"):
                    continue
                else:
                    paths.append(path)
        return RequirementsParser(self.root_dir, paths).parse()

    @property
    def requirements_list(self) -> list[Requirement] | None:
        """
        Returns the requirements declared in a bullet list of links.
        """
        if self.requirements_section is None:
            return None
        return self.get_requirements_list(self.requirements_section)

    def get_fail_on_warning(self, section: Section | None) -> list[RequirementRef]:
        """
        Parse a ``Fail on warning`` bullet list of requirement codes with optional versions.
        """
        if section is None:
            return []
        references: list[RequirementRef] = [
            self._parse_requirement_ref(bullet.content.strip().strip("`"))
            for bullet_list in section.bullets
            for bullet in bullet_list.flatten()
        ]
        if not references:
            raise ValueError("The Fail on warning section must list requirement codes as a bullet list.")
        return references

    @property
    def fail_on_warning(self) -> list[RequirementRef]:
        if len(self.document.sections) != 1:
            return []
        return self.get_fail_on_warning(self.document.sections[0].sections.get("fail on warning"))
