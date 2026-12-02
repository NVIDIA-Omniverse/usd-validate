# SPDX-FileCopyrightText: Copyright (c) 2025-2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

from __future__ import annotations

from argparse import ArgumentParser


def add_arguments(parser: ArgumentParser, required: bool = True) -> None:
    """Add codegen arguments to an argument parser."""
    parser.add_argument(
        "-f",
        "--docs-root",
        dest="docs_root",
        help="Root containing capabilities/, features/, and profiles/ directories, e.g. docs/.",
    )
    parser.add_argument(
        "--capabilities-root",
        dest="capabilities_root",
        required=False,
        help="Capability directory; overrides the docs-root capabilities/ directory.",
    )
    parser.add_argument(
        "--features-root",
        dest="features_root",
        required=False,
        help="Feature directory; overrides the docs-root features/ directory.",
    )
    parser.add_argument(
        "--profiles-root",
        dest="profiles_root",
        required=False,
        help="Profile directory; overrides the docs-root profiles/ directory.",
    )
    parser.add_argument(
        "-d",
        "--destination-dir",
        dest="destination_dir",
        required=required,
        help="Destination dir for the generated code, i.e. python/.",
    )
    parser.add_argument(
        "-p",
        "--package-name",
        dest="package_name",
        required=False,
        help="Python package path for generated modules, e.g. omni.profiles.",
    )
    parser.add_argument(
        "-r",
        "--reverse-domain",
        dest="reverse_domain",
        required=False,
        default="",
        help=("Reverse-domain prefix for spec identifiers, e.g. com.nvidia.simready. Empty means legacy behavior."),
    )
    parser.add_argument(
        "--header-from",
        help="Existing UTF-8 Python source supplying the SPDX header for rendered modules (not copied API code).",
    )
    # Deprecated: use --package-name and --reverse-domain instead.
    parser.add_argument(
        "-n",
        "--namespace",
        dest="namespace",
        required=False,
        help="Deprecated: use --package-name and --reverse-domain instead.",
    )


def generate(
    docs_root: str | None,
    destination_dir: str,
    package_name: str,
    reverse_domain: str = "",
    header_from: str | None = None,
    capabilities_root: str | None = None,
    features_root: str | None = None,
    profiles_root: str | None = None,
) -> None:
    """Generate Python code from profile specifications.

    Args:
        docs_root: Root containing capabilities/, features/, and profiles/ subdirectories.
            May be None when individual input roots are provided.
        destination_dir: Directory in which to write the generated package.
        package_name: Python import path for the generated package, e.g. "mypackage.profiles".
        reverse_domain: Prefix for specification identifiers. Empty preserves unqualified identifiers.
        header_from: UTF-8 Python source supplying the SPDX header for rendered modules.
            None keeps the default header. Copied API files retain their original headers.
        capabilities_root: Capability directory overriding docs_root's capabilities/ subdirectory.
        features_root: Feature directory overriding docs_root's features/ subdirectory.
        profiles_root: Profile directory overriding docs_root's profiles/ subdirectory.
            Each individual root defaults to its docs_root subdirectory, or no input when both are None.

    Returns:
        None. Generated files are written under destination_dir using the package_name directory structure.
    """
    from usd_profiles.codegen._py_generate import PythonGenerator

    generator = PythonGenerator(
        docs_root=docs_root,
        capabilities_root=capabilities_root,
        features_root=features_root,
        profiles_root=profiles_root,
        destination_dir=destination_dir,
        package_name=package_name,
        reverse_domain=reverse_domain,
        header_from=header_from,
    )
    generator.generate()
