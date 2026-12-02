# SPDX-FileCopyrightText: Copyright (c) 2025-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

from __future__ import annotations

import json
import math
import os
import shutil
from dataclasses import dataclass
from functools import cache

from usd_profiles.graph import CapabilityGraphBuilder
from usd_profiles.json import JsonSerialize
from usd_profiles.model import Specifications
from usd_profiles.specs import SpecificationsLoader
from usd_profiles.store import SpecificationsStore

from ._py_model import PyLicenseParser, PythonStoreView


def _python_string(value: int | bool | float | str | tuple[str, ...] | tuple[float, ...] | None) -> str:
    if isinstance(value, str):
        if '"' in value and "'" not in value:
            return repr(value)
        return json.dumps(value)
    if isinstance(value, float) and not math.isfinite(value):
        return f'float("{value}")'
    if isinstance(value, tuple):
        items = ", ".join(_python_string(item) for item in value)
        trailing_comma = "," if len(value) == 1 else ""
        return f"({items}{trailing_comma})"
    return repr(value)


@cache
def get_environment():
    """Load the Jinja2 environment.

    Jinja2 is imported lazily because this module is loaded by the repo tool
    runner whose Python environment may not have jinja2 installed.
    """
    from jinja2 import Environment, FileSystemLoader, select_autoescape

    resources_dir: str = os.path.join(os.path.dirname(__file__), "resources")
    loader: FileSystemLoader = FileSystemLoader(resources_dir)
    environment = Environment(loader=loader, autoescape=select_autoescape(["html", "xml"]))
    environment.filters["python_string"] = _python_string
    return environment


@dataclass(kw_only=True)
class PythonGenerator:
    """
    Python code generator for USD Profiles.

    Args:
        docs_root: Root directory containing capabilities/, profiles/, and features/ subdirectories.
                   If provided, capabilities_root, profiles_root, and features_root are derived from it.
        capabilities_root: Directory containing capability files.
        profiles_root: Directory containing profile files.
        features_root: Directory containing feature files.
        destination_dir: Output directory for generated Python code.
        package_name: Python package path for generated modules (e.g. ``"omni.profiles"`` -> ``omni/profiles/``).
        reverse_domain: Reverse-domain prefix for spec identifiers (e.g. ``"com.nvidia.simready"``). Empty means legacy behavior.
        header_from: UTF-8 Python source supplying the SPDX header for rendered modules only.
    """

    docs_root: str | None = None
    capabilities_root: str | None = None
    profiles_root: str | None = None
    features_root: str | None = None
    destination_dir: str
    package_name: str
    reverse_domain: str = ""
    header_from: str | None = None

    @property
    def header_content(self) -> str:
        """The selected SPDX header, ready to render into generated modules."""
        return PyLicenseParser().parse(self.header_from)

    @property
    def python_output_dir(self) -> str:
        return os.path.join(self.destination_dir, self.package_name.replace(".", os.path.sep))

    @classmethod
    def _render_template(cls, template_name: str, **kwargs) -> str:
        """
        Render a template with the given arguments.

        Args:
            template_name: Name of the template file (without .jinja2 extension)
            **kwargs: Template variables to pass to the template

        Returns:
            The rendered template content as a string
        """
        template = get_environment().get_template(f"{template_name}.jinja2")
        return template.render(**kwargs)

    def _generate_module(
        self,
        name: str,
        store: PythonStoreView,
        header: str,
    ) -> None:
        destination_file: str = os.path.join(self.python_output_dir, f"{name}.py")
        content = self._render_template(
            f"{name}.py",
            name=name,
            capabilities=store.capabilities,
            profiles=store.profiles,
            requirements=store.requirements,
            features=store.features,
            parameters=store.parameters,
            examples=store.examples,
            header=header,
        )
        with open(destination_file, "w", encoding="utf-8") as destination_fptr:
            destination_fptr.write(content.rstrip() + "\n")

    def _generate_api(self) -> None:
        source_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "api")
        destination_dir = os.path.join(self.python_output_dir, "_api")
        shutil.rmtree(destination_dir, ignore_errors=True)
        shutil.copytree(
            source_dir,
            destination_dir,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
        )

    def _generate_example_files(self, store: PythonStoreView) -> None:
        examples_dir: str = os.path.join(self.python_output_dir, "resources", "examples")
        shutil.rmtree(examples_dir, ignore_errors=True)
        os.makedirs(examples_dir, exist_ok=True)

        for partition, example in store.examples.partition():
            filename: str = example.filename
            filepath: str = os.path.join(examples_dir, partition, filename)
            os.makedirs(os.path.join(examples_dir, partition), exist_ok=True)
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(example.snippet.content)

    def _generate_capability_graph_json(self, specifications: Specifications) -> None:
        graph_namespace: str = (self.reverse_domain or self.package_name).rstrip(".")
        graph = CapabilityGraphBuilder(
            graph_namespace=graph_namespace,
            requirement_namespace=self.reverse_domain,
        ).build(specifications)
        output_path = os.path.join(self.python_output_dir, "capabilities.json")
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(graph, f, cls=JsonSerialize, indent=2)
            f.write("\n")

    def generate(self) -> None:
        header = self.header_content
        loaded = SpecificationsLoader(
            root_dir=self.docs_root,
            capabilities_root=self.capabilities_root,
            profiles_root=self.profiles_root,
            features_root=self.features_root,
            reverse_domain=self.reverse_domain,
        ).load()
        if not any((loaded.capabilities, loaded.features, loaded.profiles)):
            raise ValueError("No capabilities, features, or profiles were loaded; check the configured input roots.")
        specifications = Specifications(
            capabilities=loaded.capabilities,
            features=loaded.features,
            profiles=loaded.profiles,
        )
        store: SpecificationsStore = SpecificationsStore(specifications)
        py_store = PythonStoreView(store, namespace=self.reverse_domain)

        shutil.rmtree(self.python_output_dir, ignore_errors=True)
        os.makedirs(self.python_output_dir, exist_ok=True)

        self._generate_module("__init__", py_store, header)
        self._generate_module("_parameters", py_store, header)
        self._generate_module("_requirements", py_store, header)
        self._generate_module("_capabilities", py_store, header)
        self._generate_module("_profiles", py_store, header)
        self._generate_module("_features", py_store, header)
        self._generate_module("_examples", py_store, header)
        self._generate_api()
        self._generate_example_files(py_store)
        self._generate_capability_graph_json(specifications)
