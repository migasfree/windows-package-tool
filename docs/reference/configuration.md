# Configuration Reference

Windows Package Tool (wpt) uses INI-based configuration files with support for override directories.

## Configuration Files

Configuration is loaded from the following locations in order:

1. **Main configuration file**: `%PROGRAMDATA%\wpt\wpt.conf`
2. **Override directory**: `%PROGRAMDATA%\wpt\conf.d\*.conf` (loaded alphabetically)

Values from later files override earlier ones, allowing customization without modifying the main configuration.

## Configuration Structure

```text
%PROGRAMDATA%\wpt\
├── wpt.conf           # Main configuration file
└── conf.d\            # Override directory
    └── *.conf         # Override files (loaded in alphabetical order)
```

## Auto-deployment

On first CLI run, if the configuration file doesn't exist, wpt automatically:

- Copies the default `wpt.conf` from the package installation
- Creates the `conf.d/` directory

> **Note:** INI variable interpolation is disabled, so literal `%` characters (such as Windows environment variables or URL-encoded strings) can be used safely. Malformed INI syntax or invalid `[gpg] verify` values fail closed with a configuration error.

## Configuration Options

### [logging]

| Option  | Type   | Default | Description                                                    |
|---------|--------|---------|----------------------------------------------------------------|
| `level` | string | `INFO`  | Log verbosity: `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |

**Example:**

```ini
[logging]
level = DEBUG
```

### [ssl]

| Option | Type | Default | Description |
|---|---|---|---|
| `verify` | bool/path | `true` | SSL certificate verification. Set to `false` to disable, or path to CA bundle |

**Example:**

```ini
[ssl]
# Disable verification (not recommended for production)
verify = false

# Or use a custom CA bundle
verify = C:\path\to\ca-bundle.crt
```

> **Note:** Command-line arguments (`--no-check-certificate`, `--ca-cert`) always TAKE PRECEDENCE over these
> configuration settings.

### [scripts]

| Option | Type | Default | Description |
|---|---|---|---|
| `timeout` | integer | `300` | Max execution time in seconds for maintainer scripts |

**Example:**

```ini
[scripts]
timeout = 600
```

### [gpg]

| Option | Type | Default | Description |
|---|---|---|---|
| `verify` | string | `optional` | Signature verification mode: `required`, `optional`, `disabled` |

> [!IMPORTANT]
> GPG signature verification requires the **GnuPG (gpg)** binary to be installed on the system and available in `PATH`. Imported repository keys are stored in an isolated keyring under `%PROGRAMDATA%\wpt\keys`.

**Values:**

- `required` - Fail if GPG is unavailable, signature is missing, or signature is invalid
- `optional` - Verify signatures whenever GPG is available or keys are present; always reject invalid signatures, and reject unsigned repositories once trusted keys have been imported
- `disabled` - Skip signature verification entirely

**Example:**

```ini
[gpg]
verify = required
```

## Example Configuration

### Default wpt.conf

```ini
# Windows Package Tool Configuration

[logging]
level = INFO

[ssl]
verify = true

[scripts]
timeout = 300

[gpg]
verify = optional
```

### Override for Development (conf.d/10-development.conf)

```ini
# Development overrides
[logging]
level = DEBUG

[ssl]
verify = false
```

## Log File Location

The log file is stored in the system's temporary directory (`%TEMP%\wpt.log`).

Log rotation is enabled with:

- Maximum size: 5MB per file
- Backup count: 3 files

## System Paths

WPT uses the following system locations (data paths defined by `PMS_DATA_PATH`):

- **Binary Install Directory**: `%PROGRAMFILES%\wpt` - Holds `wpt.exe`, runtime libraries, and default config templates.
- **Data Directory**: `%PROGRAMDATA%\wpt` - Root directory for configuration, repositories, and state (`PMS_DATA_PATH`).
- **GPG Keyring**: `%PROGRAMDATA%\wpt\keys` - Isolated keyring for trusted repository keys.
- **Managed Packages**: `%PROGRAMDATA%\wpt\packages` - Files installed by `wpt` are copied here.
- **Lock File**: `%PROGRAMDATA%\wpt\wpt.lock` - Ensures single instance execution for state-modifying commands.

## Active Configuration Diagnosis

To inspect the effective configuration on a machine and find exactly where each configuration setting was loaded from, run:

```bash
wpt config
```

This will print the loaded configuration files in order of precedence (defaults, main config file, and any override files in `conf.d/`), followed by a formatted table displaying the active keys, their effective values, and the origin file for each value.
