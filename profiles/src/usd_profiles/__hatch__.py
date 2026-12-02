# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
#

from pathlib import Path
from typing import Any

from hatchling.builders.hooks.plugin.interface import BuildHookInterface
from hatchling.plugin import hookimpl


class ProfilesBuildHook(BuildHookInterface):
    """Generate a profile package from authored specs before building."""

    PLUGIN_NAME = "usd-profiles"

    def _resolve_path(self, name: str, default: str | None = None) -> Path | None:
        value: Any = self.config.get(name, default)
        if value is None:
            return None
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be a single non-empty path string")
        return (Path(self.root) / value).resolve()

    def _resolve_directory(self, name: str, default: str | None = None) -> str | None:
        value: str | list[str] | None = self.config.get(name, default)
        if value is None:
            return None
        if isinstance(value, str):
            value = [value]
        if (
            not isinstance(value, list)
            or not value
            or any(not isinstance(path, str) or not path.strip() for path in value)
        ):
            raise ValueError(f"{name} must contain non-empty path strings")
        candidates: list[Path] = [(Path(self.root) / path).resolve() for path in value]
        selected: Path | None = next((path for path in candidates if path.is_dir()), None)
        if selected is None:
            raise FileNotFoundError(f"{name} directory not found in {value!r}")
        return str(selected)

    def _resolve_file(self, name: str) -> str | None:
        file: Path | None = self._resolve_path(name)
        if file is None:
            return None
        if not file.exists():
            raise FileNotFoundError(f"{name} file does not exist: {file}")
        if not file.is_file():
            raise ValueError(f"{name} is not a file: {file}")
        return str(file)

    def initialize(self, version: str, build_data: dict[str, Any]) -> None:
        from usd_profiles import PythonGenerator

        root: Path = Path(self.root).resolve()
        input_roots: dict[str, str | None] = {
            name.replace("-", "_"): self._resolve_directory(name)
            for name in ("capabilities-root", "features-root", "profiles-root")
            if name in self.config
        }
        docs_root: str | None = self._resolve_directory("docs-root", None if input_roots else "specs")
        header_from: str | None = self._resolve_file("header-from")
        destination_dir: str = str(root / self.config.get("destination-dir", "src"))
        package_name: str = self.config["package-name"]
        reverse_domain: Any = self.config.get("reverse-domain", "")
        if not isinstance(reverse_domain, str):
            raise ValueError("reverse-domain must be a string")

        generator: PythonGenerator = PythonGenerator(
            docs_root=docs_root,
            **input_roots,
            destination_dir=destination_dir,
            package_name=package_name,
            reverse_domain=reverse_domain,
            header_from=header_from,
        )
        generated_path: str = Path(generator.python_output_dir).resolve().relative_to(root).as_posix()
        generator.generate()
        build_data["artifacts"].append(f"/{generated_path}/**")


@hookimpl
def hatch_register_build_hook() -> type[ProfilesBuildHook]:
    return ProfilesBuildHook
