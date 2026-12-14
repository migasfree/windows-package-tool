# Command: `wpt upgrade`

> **Synopsis:** `wpt upgrade`
> **Module:** Package Lifecycle
> **Requires Admin:** Yes
> **Generated:** 2026-05-20

## Overview

Compares all currently installed WPT-managed packages against the repository catalog and upgrades any package for which a newer version is available. Each new archive is staged and verified in a private temp directory before removing the old version, and any failure rolls back automatically to the previous installed version.

## Layout

Terminal output only. No interactive prompts are shown per-package during the upgrade cycle; dependency prompts during individual `install` calls are suppressed by the upgrade flow.

## Parameters

No command-specific arguments. Global flags apply.

## Interactions

### Upgrade Flow

- **Trigger:** User runs `wpt upgrade`
- **Behavior:**
  1. Validates admin privileges.
  2. Reads the list of all currently installed packages from `status.json` (desired `i`, current `i`).
  3. Loads the repository cache. If empty, runs `update` automatically.
  4. For each installed package:
     a. Checks if the package exists in the repository.
     b. Identifies the latest available version (by `select_latest_version()` — PEP 440 semantics).
     c. If the latest repository version is strictly newer than the installed version:
        1. Downloads and verifies the new archive into a private directory (`%PROGRAMDATA%\wpt\temp\upgrade-*`) and re-verifies SHA-256 before modifying the existing install.
        2. Caches the previous installed version archive if available.
        3. Calls `remove --force <package>` and then `install <staged_archive>`.
        4. On failure, attempts rollback by re-installing the cached previous version archive, then cleans up the private staging directory.
  5. Returns a summary of upgraded packages (`{name: new_version}`).

## Dependencies

Internally composes `download_package`, `remove`, and `install`. See those command docs for details.

## Business Rules

- Version comparison uses PEP 440 semantics (via the `packaging` library). Non-PEP-440 version strings are rejected.
- Packages not present in the current repository are silently skipped (not an error — they may have been removed from the catalog).
- The upgrade stages and verifies the new archive before removing the old version, rolling back per-package on failure; across multiple packages, earlier successful upgrades remain applied.
- Only versions strictly newer than the installed version (`latest > installed`) are upgraded.
