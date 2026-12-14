# Command: `wpt update`

> **Synopsis:** `wpt update`
> **Module:** Repository Management
> **Requires Admin:** Yes
> **Generated:** 2026-05-20

## Overview

Reads all configured repository sources, downloads each repository's package index (`packages.json`), optionally verifies its GPG signature, and stores the merged result as a local cache file. This is the prerequisite for any installation or search operation against the remote catalog.

## Layout

This is a non-interactive, terminal-output-only command. Output consists of:

- Printed list of repository URLs being contacted
- A spinner/progress indicator while fetching
- Confirmation of the cache file written
- Any warnings about insecure URLs (HTTP) or signature failures

## Parameters

This command takes no arguments beyond the global flags (`-q`, `-y`, `--no-check-certificate`, `--ca-cert`).

## Interactions

### Command Execution

- **Trigger:** User runs `wpt update`
- **Behavior:**
  1. Checks that `sources.list` exists at `%PROGRAMDATA%\wpt\sources.list`. If missing, raises a `FileNotFoundError` and exits.
  2. Reads all non-empty, non-comment lines from `sources.list` (skipping blank lines and `#` comments, including indented ones). Each line has the form `<url>` or `<url> <component...>`.
  3. For each URL, downloads `<url>/packages.json` with `DEFAULT_HTTP_TIMEOUT = (10, 60)` and `raise_for_status()` (SSL validation per config/flags).
  4. If the URL uses plain HTTP, logs a warning.
  5. Parses the downloaded JSON. If HTTP request or JSON parsing fails, logs the error and moves to the next source (partial failures do not abort the command).
  6. **GPG verification** (controlled by `[gpg] verify` config):
     - **`required`**: Downloads `<url>/packages.json.sig`. If GPG is unavailable, `.sig` is missing, or the signature fails, skips this repository entirely and logs an error.
     - **`optional`** (default): Downloads `<url>/packages.json.sig`. Invalid/corrupt/untrusted signatures are always rejected; missing signatures are rejected once trusted keys exist in `%PROGRAMDATA%\wpt\keys` (and `gpg` is available). Unsigned indexes are only allowed during bootstrap before keys are imported or when `gpg` is missing.
     - **`disabled`**: Skips GPG verification entirely.
  7. Injects the source URL into each package entry's metadata.
  8. Merges all repository data per `(package, version)`: higher-priority sources (earlier in `sources.list`) are preserved and never overwritten for the same version.
  9. Atomically writes the merged result (`write_json_atomic`) to `%PROGRAMDATA%\wpt\packages.json`.
- **On empty result:** Prints a warning that the repository data is empty and advises checking logs.

### GPG Signature Verification Flow

1. Fetch `packages.json.sig` from the same base URL.
2. Write both files to temporary paths on disk.
3. Run `gpg --homedir %PROGRAMDATA%\wpt\keys --batch --no-tty --status-fd 1 --verify <sig_path> <json_path>` and confirm `[GNUPG:] VALIDSIG ` appears in stdout.
4. Clean up temporary files regardless of outcome.
5. If GPG is not installed, logs a warning; outcome depends on `[gpg] verify` (`required` rejects, `optional` rejects if keys already exist).

## Dependencies

| Service | URL Pattern | Trigger | Notes |
|---------|-------------|---------|-------|
| Package index | `GET <repo_url>/packages.json` | On each source | HTTP timeout `(10, 60)`, `raise_for_status()`, parsed as JSON |
| GPG signature | `GET <repo_url>/packages.json.sig` | When GPG mode is not `disabled` | HTTP 404 treated as "no signature available" |

## Business Rules

- Sources with HTTP or JSON parse errors are skipped (logged as `ERROR`); they do not abort the entire update.
- GPG verification uses WPT's isolated keyring (`%PROGRAMDATA%\wpt\keys`) and requires `gpg` on `PATH`.
- `packages.json` merges per `(package, version)` preserving `sources.list` priority order (earlier source wins on duplicate versions).
- HTTP (non-HTTPS) sources are accepted but logged as warnings. They are not blocked.
