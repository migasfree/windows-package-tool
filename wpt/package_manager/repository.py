# Copyright (c) 2024-2026 Jose Antonio Chavarría <jachavar@gmail.com>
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

"""Repository operations mixin for PackageManager."""

import json
import os
import shutil
import tempfile
from typing import Any, Dict, List, Optional

import requests
from rich.progress import (
    BarColumn,
    DownloadColumn,
    Progress,
    SpinnerColumn,
    TextColumn,
    TimeRemainingColumn,
    TransferSpeedColumn,
)

from ..gpg import has_trusted_keys, is_gpg_available, verify_signature
from ..logging import logger
from ..settings import (
    PKG_ARCH,
    PKG_EXT,
    PKG_INFO_PATH,
    PKG_METADATA_FILE,
    PMS_TEMP_PATH,
    REPO_FILE,
    REPO_LOCAL_PATH,
    SOURCES_PATH,
)
from ..utils import (
    check_app_dirs,
    extract_tar_gz,
    select_latest_version,
    validate_package_identity,
    verify_hash,
    write_json_atomic,
)

DEFAULT_HTTP_TIMEOUT = (10, 60)  # (connect, read) seconds


class RepositoryMixin:
    """Mixin class for repository operations."""

    def get_repository_sources(self) -> List[str]:
        if not os.path.isfile(SOURCES_PATH):
            raise FileNotFoundError(f'File with repositories lists ({SOURCES_PATH}) does not exist. Create a new one.')

        # Read the URLs from the sources file
        with open(SOURCES_PATH) as f:
            repository_sources = [line.strip() for line in f if line.strip() and not line.lstrip().startswith('#')]

        if not self.quiet:
            self.console.print('[bold]Package sources:[/bold]')
            self.console.print('\n'.join(repository_sources))
            self.console.print()

        return repository_sources

    def update_local_repo_info(self, regenerate: bool = False) -> Dict[str, Any]:
        check_app_dirs()

        if os.path.isfile(REPO_LOCAL_PATH) and not regenerate:
            with open(REPO_LOCAL_PATH) as f:
                self._repository_info = json.load(f)

            return self._repository_info

        # Initialize an empty dictionary to store the repository info
        self._repository_info = {}

        sources = self.get_repository_sources()
        logger.debug('Updating local repository info from %d sources', len(sources))

        with self.console.status('[success]Updating repository information...[/success]', spinner='dots'):
            # Iterate over the repository URLs
            for item in sources:
                parts = item.strip().split(None, 1)
                if not parts:
                    continue
                url = parts[0]

                if not self.quiet:
                    self.console.print(f'Downloading package index from [url]{url}[/url]')

                if url.startswith('http://'):
                    logger.warning('Using insecure repository: %s', url)

                # Make a request to the repository's index file
                try:
                    response = requests.get(f'{url}/{REPO_FILE}', verify=self.verify, timeout=DEFAULT_HTTP_TIMEOUT)
                    response.raise_for_status()
                except requests.RequestException as e:
                    logger.error('Failed to download package index from %s: %s', url, e)
                    if not self.quiet:
                        self.console.print(f'[error]Failed to download repository index from {url}: {e}[/error]')
                    continue

                try:
                    repo_info = json.loads(response.text)
                except json.JSONDecodeError as e:
                    logger.error('Failed to decode JSON from %s (Status: %d)', url, response.status_code)
                    logger.debug('Response content:\n%s', response.text)
                    if not self.quiet:
                        self.console.print(f'[error]Error decoding repository data from {url}: {e}[/error]')
                    continue

                # GPG signature verification
                gpg_mode = self.config.gpg_verify if self.config else 'optional'
                if gpg_mode != 'disabled':
                    trusted_keys_present = has_trusted_keys()
                    gpg_available = is_gpg_available()
                    must_verify = gpg_mode == 'required' or trusted_keys_present

                    if gpg_mode == 'optional' and not trusted_keys_present and not gpg_available:
                        logger.warning(
                            'GPG not available and no trusted repository keys imported; skipping signature check for %s',
                            url,
                        )
                    else:
                        sig_url = f'{url}/packages.json.sig'
                        try:
                            sig_response = requests.get(sig_url, verify=self.verify, timeout=DEFAULT_HTTP_TIMEOUT)
                        except requests.RequestException as e:
                            msg = f'Failed to fetch GPG signature from {url}: {e}'
                            if must_verify:
                                logger.error(msg)
                                if not self.quiet:
                                    self.console.print(f'[error]{msg}[/error]')
                                continue
                            logger.debug(msg)
                        else:
                            if sig_response.status_code == 200:
                                json_path = None
                                sig_path = None
                                try:
                                    with tempfile.NamedTemporaryFile(mode='wb', suffix='.json', delete=False) as f:
                                        f.write(response.content)
                                        json_path = f.name
                                    with tempfile.NamedTemporaryFile(mode='wb', suffix='.sig', delete=False) as f:
                                        f.write(sig_response.content)
                                        sig_path = f.name

                                    if verify_signature(json_path, sig_path):
                                        logger.info('GPG signature verified for %s', url)
                                    else:
                                        msg = f'GPG signature verification failed for {url}'
                                        logger.error(msg)
                                        if not self.quiet:
                                            self.console.print(f'[error]{msg}[/error]')
                                        continue
                                finally:
                                    if json_path and os.path.exists(json_path):
                                        os.unlink(json_path)
                                    if sig_path and os.path.exists(sig_path):
                                        os.unlink(sig_path)
                            else:
                                msg = f'No GPG signature available for {url}'
                                if must_verify:
                                    logger.error(msg)
                                    if not self.quiet:
                                        self.console.print(f'[error]{msg}[/error]')
                                    continue
                                logger.warning(msg)

                if not isinstance(repo_info, dict):
                    logger.error('Invalid repository index format from %s (expected JSON object)', url)
                    continue

                # Merge per package/version preserving earlier (higher-priority) sources
                for package_name, package_info in repo_info.items():
                    if not isinstance(package_info, dict):
                        continue
                    target_versions = self._repository_info.setdefault(package_name, {})
                    for version, version_info in package_info.items():
                        if not isinstance(version_info, dict):
                            continue
                        if version in target_versions:
                            logger.warning(
                                'Ignoring shadowed package %s_%s from %s (already provided by %s)',
                                package_name,
                                version,
                                url,
                                target_versions[version].get('metadata', {}).get('url', 'earlier source'),
                            )
                            continue
                        version_info.setdefault('metadata', {})['url'] = url
                        target_versions[version] = version_info

        logger.debug('Local repository info updated with %d packages', len(self._repository_info))

        if not self.quiet:
            self.console.print(f'Writing package list in [bold]{REPO_LOCAL_PATH}[/bold]')

        # Store the repository info in a local cache atomically
        write_json_atomic(REPO_LOCAL_PATH, self._repository_info)

        if not self._repository_info and not self.quiet:
            self.console.print(
                '[warning]Repository data is empty. Update may have failed. Check logs for details.[/warning]'
            )

        return self._repository_info

    def _get_package_metadata(self, package_name: str, package_version: Optional[str] = None) -> Dict[str, Any]:
        if os.path.isfile(package_name):
            check_app_dirs()
            local_stage = tempfile.mkdtemp(prefix='local-', dir=PMS_TEMP_PATH)
            try:
                target = os.path.join(local_stage, os.path.basename(package_name))
                shutil.copy(package_name, target)
                extract_tar_gz(target, local_stage)

                with open(os.path.join(local_stage, 'pms', PKG_METADATA_FILE)) as f:
                    metadata = json.load(f)
            finally:
                shutil.rmtree(local_stage, ignore_errors=True)

            validate_package_identity(metadata['name'], metadata['version'])
            return metadata

        if self._repository_info:
            if package_name not in self._repository_info:
                raise KeyError(f'Package {package_name} not found in repository info')

            if not package_version:
                package_version = select_latest_version(self._repository_info[package_name].keys())

            validate_package_identity(package_name, package_version)
            metadata = self._repository_info[package_name][package_version]['metadata']
            metadata['name'] = package_name
            metadata['version'] = package_version

            return metadata

        validate_package_identity(package_name, package_version or '0')
        with open(os.path.join(PKG_INFO_PATH, f'{package_name}.{PKG_METADATA_FILE}')) as f:
            return json.load(f)

    def download_package(self, metadata: Dict[str, Any], target_dir: str = PMS_TEMP_PATH) -> str:
        validate_package_identity(metadata['name'], metadata['version'])
        pkg_entry = self._repository_info[metadata['name']][metadata['version']]
        filename = pkg_entry['filename']
        expected_hash = pkg_entry['hash']
        url = f'{metadata["url"]}/{filename}'
        logger.info('Downloading package from %s', url)

        if not os.path.isdir(target_dir):
            os.makedirs(target_dir, exist_ok=True)

        target = os.path.join(target_dir, f'{metadata["name"]}_{metadata["version"]}_{PKG_ARCH}{PKG_EXT}')

        fd, tmp_target = tempfile.mkstemp(prefix='.dl-', suffix=PKG_EXT, dir=target_dir)
        os.close(fd)
        try:
            with Progress(
                SpinnerColumn(),
                TextColumn('[info]{task.description}'),
                BarColumn(),
                DownloadColumn(),
                TransferSpeedColumn(),
                TimeRemainingColumn(),
                console=self.console,
                transient=True,
                disable=self.quiet,
            ) as progress:
                task = progress.add_task(f'Downloading {filename}', total=None)
                response = requests.get(url, stream=True, verify=self.verify, timeout=DEFAULT_HTTP_TIMEOUT)
                response.raise_for_status()
                total_length = response.headers.get('content-length')

                if total_length:
                    progress.update(task, total=int(total_length))

                with open(tmp_target, 'wb') as f:
                    for chunk in response.iter_content(chunk_size=8192):
                        if chunk:
                            f.write(chunk)
                            progress.update(task, advance=len(chunk))

            logger.debug('Package downloaded to %s', tmp_target)
            try:
                verify_hash(tmp_target, expected_hash)
            except ValueError as e:
                raise ValueError(f'Package verification failed: {e}') from e

            logger.debug('Package hash verified')
            os.replace(tmp_target, target)
        except requests.ConnectionError as e:
            if os.path.exists(tmp_target):
                os.remove(tmp_target)
            raise RuntimeError(f'Connection error downloading package: {e}') from e
        except Exception:
            if os.path.exists(tmp_target):
                os.remove(tmp_target)
            raise

        return target

    def download(self, package_name: str, output_dir: Optional[str] = None) -> None:
        """Downloads a package without installing it."""
        logger.debug('Downloading package: %s to %s', package_name, output_dir or 'current directory')
        if not self._repository_info:
            self.update_local_repo_info()

        if package_name not in self._repository_info:
            logger.error('Package %s not found in repository', package_name)
            raise KeyError(f'Package {package_name} not found in repository')

        # Get latest version
        latest_version = select_latest_version(self._repository_info[package_name].keys())

        pkg_info = self._repository_info[package_name][latest_version]
        # Metadata needed by download_package: name, version, url
        # And download_package looks up filename/hash from _repository_info internally
        metadata = pkg_info['metadata']

        target_dir = output_dir if output_dir else os.getcwd()
        if not os.path.exists(target_dir):
            os.makedirs(target_dir)

        downloaded_path = self.download_package(metadata, target_dir)

        if not self.quiet:
            self.console.print(f'[success]Package downloaded successfully to:[/success] {downloaded_path}')
