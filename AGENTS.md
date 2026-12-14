# AGENTS.md

> **Context for AI Agents working on `windows-package-tool` (wpt)**
> This file provides the essential context, commands, and conventions for AI agents to work effectively on this project.

## 1. Project Overview

**Windows Package Tool (wpt)** is a simplified Package Management System (PMS) for Windows environments, designed to integrate with the Migasfree Systems Management ecosystem. It replicates, on Windows, a package management experience similar to APT/DNF on Linux.

- **Language**: Python 3.12+
- **Platform**: Windows 10 / 11.
- **Security**: GPG signature verification for repository integrity.
- **Integration**: Acts as a `PMS` backend for `migasfree-client` on Windows machines.

## 2. Setup & Commands

Always use a virtual environment (e.g., `.venv`).

- **Install Dependencies**: `pip install -e .[dev]`
- **Run WPT (CLI)**: `wpt update`, `wpt install <pkg>`, `wpt search <term>`
- **Run Tests**: `pytest`
- **Lint Code**: `ruff check .`
- **Format Code**: `ruff format .`

## 3. Code Style & Conventions

- **Compatibility**: Code MUST target **Python 3.12+**.
- **Linter/Formatter**: Ruff is authoritative for both linting and formatting.
- **Quote Style**: Single quotes (`'`) are preferred.
- **GPG**: Package signature verification relies on an external `gpg` binary. Ensure it is present in the system `PATH`.
- **Config**: Templates are located in `conf/wpt.conf`, user config/data live in `%PROGRAMDATA%\wpt\`, and installed binaries live in `%PROGRAMFILES%\wpt\`.

## 4. Architecture Standards

- **`wpt/`**: Main package module.
  - `wpt/__main__.py`: CLI entry point defining all subcommands.
  - `wpt/package_manager/`: Mixin-based `PackageManager` (`base.py`, `repository.py`, `install.py`, `remove.py`, `query.py`, `build.py`, `registry.py`).
  - `wpt/config.py`: INI + `conf.d/*.conf` configuration loader.
  - `wpt/utils.py`: Filesystem, archive, locking, validation, and script runner helpers.
  - `wpt/gpg.py`: Wrapper for GPG signature verification.
- **`conf/`**: Default configuration templates.
- **`docs/`**: Full Diátaxis-structured documentation.
- **`tests/`**: Unit tests using `pytest` and `pytest-mock`.

## 5. Available Skills & Specialized Constraints

This project has no `.agent/skills` directory. Apply the following generalist skills when needed:

- **Python Language**: Pythonic patterns, quality, and Python 3.12+ compatibility.
- **QA & Testing**: Testing patterns with `pytest` and mock strategies.
- **Security**: GPG key management and Windows integrity flows.
- **Documentation**: Diátaxis-structured docs as per `docs/` directory.

## 6. Critical Rules

1. **Python 3.12+ Target**: Target Python 3.12+ (`requires-python = ">=3.12"`). Keep type hints and Ruff formatting consistent with `pyproject.toml`.
2. **Package Format Integrity**: The WPT package format specification (`docs/reference/package-format.md`) MUST be kept in sync if the binary format is changed.
3. **GPG Dependency**: `wpt update` and signature verification require `gpg` to be installed. Any changes must handle the case where `gpg` is not found gracefully.
4. **Windows-only Code**: Guard Windows-specific stdlib imports (`winreg`, `msvcrt`) so Linux development and test runs work without errors.
5. **Version Updates**: When changing the project version, make sure to also update the version in `packaging/wpt/pms/metadata.json` accordingly.
