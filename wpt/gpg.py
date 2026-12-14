# Copyright (c) 2026 Jose Antonio Chavarría <jachavar@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <http://www.gnu.org/licenses/>.

"""GPG signature verification utilities for Windows Package Tool."""

import contextlib
import logging
import os
import shutil
import subprocess
from typing import Optional

from .settings import PMS_KEYS_PATH

logger = logging.getLogger(__name__)


def is_gpg_available() -> bool:
    """Return True if a gpg executable is available in PATH."""
    return shutil.which('gpg') is not None


def _ensure_keyring_dir() -> str:
    """Ensure the isolated WPT GPG keyring directory exists."""
    os.makedirs(PMS_KEYS_PATH, mode=0o700, exist_ok=True)
    with contextlib.suppress(OSError):
        os.chmod(PMS_KEYS_PATH, 0o700)
    return PMS_KEYS_PATH


def _base_gpg_cmd(homedir: Optional[str] = None) -> list:
    keyring = homedir if homedir is not None else _ensure_keyring_dir()
    return ['gpg', '--homedir', keyring, '--batch', '--no-tty']


def has_trusted_keys(homedir: Optional[str] = None) -> bool:
    """Return True if at least one public key is present in WPT's isolated keyring."""
    keyring = homedir if homedir is not None else PMS_KEYS_PATH
    if not os.path.isdir(keyring):
        return False

    try:
        result = subprocess.run(  # noqa: UP022
            [*_base_gpg_cmd(keyring), '--with-colons', '--list-keys'],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,  # noqa: UP021
            check=True,
        )
        return any(line.startswith('pub:') for line in result.stdout.splitlines())
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False


def verify_signature(file_path: str, sig_path: str, homedir: Optional[str] = None) -> bool:
    """
    Verify a GPG detached signature against WPT's isolated keyring.

    Args:
        file_path: Path to the file to verify
        sig_path: Path to the signature file (.sig)
        homedir: Optional override for GPG keyring directory

    Returns:
        True if signature is valid and emits VALIDSIG, False otherwise
    """
    try:
        result = subprocess.run(  # noqa: UP022
            [*_base_gpg_cmd(homedir), '--status-fd', '1', '--verify', '--', sig_path, file_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,  # noqa: UP021
            check=True,
        )
        logger.debug('GPG verification output: %s', result.stderr)
        return any(line.startswith('[GNUPG:] VALIDSIG ') for line in result.stdout.splitlines())
    except subprocess.CalledProcessError as e:
        logger.warning('GPG verification failed: %s', e.stderr)
        return False
    except FileNotFoundError:
        logger.warning('GPG not available on this system')
        return False


def import_key(key_path: str, homedir: Optional[str] = None) -> bool:
    """
    Import a GPG public key into WPT's isolated keyring.

    Args:
        key_path: Path to the public key file
        homedir: Optional override for GPG keyring directory

    Returns:
        True if import succeeded, False otherwise
    """
    if not os.path.isfile(key_path):
        logger.error('GPG key file does not exist: %s', key_path)
        return False

    try:
        result = subprocess.run(  # noqa: UP022
            [*_base_gpg_cmd(homedir), '--import', '--', key_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,  # noqa: UP021
            check=True,
        )
        logger.info('GPG key imported successfully into %s', homedir or PMS_KEYS_PATH)
        logger.debug('GPG import output: %s', result.stderr)
        return True
    except subprocess.CalledProcessError as e:
        logger.error('Failed to import GPG key: %s', e.stderr)
        return False
    except FileNotFoundError:
        logger.error('GPG not available on this system')
        return False


def get_key_info(key_path: str, homedir: Optional[str] = None) -> Optional[str]:
    """
    Get information about a GPG key file.

    Args:
        key_path: Path to the public key file
        homedir: Optional override for GPG keyring directory

    Returns:
        Key fingerprint/info or None if failed
    """
    try:
        result = subprocess.run(  # noqa: UP022
            [*_base_gpg_cmd(homedir), '--with-colons', '--show-keys', '--', key_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            universal_newlines=True,  # noqa: UP021
            check=True,
        )
        return result.stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
