# How to Manage Repositories

Configure where WPT looks for software packages.

## Adding a Repository

WPT looks for repository URLs in the `%PROGRAMDATA%\wpt\sources.list` file (one source per line; `#` comments and blank lines are ignored).

1. Locate or create `%PROGRAMDATA%\wpt\sources.list`.
2. Add your repository URLs (with optional component names):

```text
# Primary repository
https://packages.example.com/repo pms
https://another-repo.org/stable
```

## Repository Structure

An HTTP/S repository must host:

1. A `packages.json` file describing all available versions.
2. The `.tar.gz` package files.

Example `packages.json`:

```json
{
    "my-app": {
        "1.0.0": {
            "metadata": { ... },
            "filename": "my-app_1.0.0_x64.tar.gz",
            "hash": "sha256:..."
        }
    }
}
```

## Signed Repositories (Security)

WPT supports repository signature verification to ensure the integrity of the downloaded packages.

### Requirements

- **GnuPG (gpg)** must be installed on the system.
- The repository must provide a `packages.json.sig` file.

### Trusting a Repository

To verify signatures, you must first trust the repository's public key:

1. Download the repository's public key (e.g., `repo.pub`).
2. Import the key into WPT:

    ```bash
    wpt import-key repo.pub
    ```

3. Configure WPT to require signatures in `wpt.conf`:

    ```ini
    [gpg]
    verify = required
    ```

> [!NOTE]
> Even with the default `verify = optional`, once trusted keys have been imported into `%PROGRAMDATA%\wpt\keys`, unsigned repositories (`packages.json` without `packages.json.sig`) and invalid signatures are rejected.

## Refreshing Local Cache

After changing repositories or adding keys, always run:

```bash
wpt update
```
