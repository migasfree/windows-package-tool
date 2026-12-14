import json
from unittest.mock import MagicMock, patch

import pytest

from wpt.package_manager import PackageManager


@pytest.fixture
def pms():
    return PackageManager()


class TestSearchPackages:
    """Tests for the search_packages method."""

    def test_search_all_packages(self, pms, capsys):
        pms._repository_info = {
            'package-a': {'1.0.0': {'metadata': {'description': 'Package A'}}},
            'package-b': {'2.0.0': {'metadata': {'description': 'Package B'}}},
        }
        pms.search_packages()
        captured = capsys.readouterr()
        assert 'package-a' in captured.out
        assert 'package-b' in captured.out

    def test_search_with_query(self, pms, capsys):
        pms._repository_info = {
            'python-tools': {'1.0.0': {'metadata': {'description': 'Tools for Python'}}},
            'java-utils': {'2.0.0': {'metadata': {'description': 'Java utilities'}}},
            'python-requests': {'1.5.0': {'metadata': {'description': 'HTTP requests'}}},
        }
        pms.search_packages(query='python')
        captured = capsys.readouterr()
        assert 'python-tools' in captured.out
        assert 'python-requests' in captured.out
        assert 'java-utils' not in captured.out

    def test_search_by_description(self, pms, capsys):
        pms._repository_info = {
            'http-client': {'1.0.0': {'metadata': {'description': 'HTTP client for Python'}}},
            'ftp-client': {'2.0.0': {'metadata': {'description': 'FTP client'}}},
        }
        pms.search_packages(query='python')
        captured = capsys.readouterr()
        assert 'http-client' in captured.out
        assert 'ftp-client' not in captured.out

    def test_search_no_results(self, pms, capsys):
        pms._repository_info = {
            'package-a': {'1.0.0': {'metadata': {'description': 'Package A'}}},
        }
        pms.search_packages(query='nonexistent')
        captured = capsys.readouterr()
        assert 'No packages found matching "nonexistent"' in captured.out

    def test_search_picks_pep440_latest_version(self, pms, capsys):
        pms._repository_info = {
            'pkg-ver': {
                '1.9.0': {'metadata': {'description': 'Old'}},
                '1.10.0': {'metadata': {'description': 'New'}},
            },
        }
        pms.search_packages(query='pkg-ver')
        captured = capsys.readouterr()
        assert '1.10.0' in captured.out
        assert '1.9.0' not in captured.out

    def test_get_package_metadata_picks_pep440_latest_version(self, pms):
        pms._repository_info = {
            'pkg-ver': {
                '1.9.0': {'metadata': {'description': 'Old'}},
                '1.10.0': {'metadata': {'description': 'New'}},
            },
        }
        meta = pms._get_package_metadata('pkg-ver')
        assert meta['version'] == '1.10.0'


class TestListInstalledPackages:
    """Tests for the list_installed_packages method."""

    def test_list_summary_mode(self, pms, capsys, mocker):
        mock_list = [
            {'name': 'pkg-a', 'version': '1.0.0'},
            {'name': 'pkg-b', 'version': '2.0.0'},
        ]
        mocker.patch.object(pms, 'get_pms_installed_software', return_value=mock_list)
        pms.list_installed_packages(summary=True)
        captured = capsys.readouterr()
        assert 'pkg-a' in captured.out or 'pkg-b' in captured.out

    def test_list_table_mode_statuses(self, pms, capsys, mocker):
        mock_list = [
            {
                'name': 'pkg-a',
                'version': '1.0.0',
                'maintainer': 'Maintainer A',
                'specification': '1.0.0',
                'description': 'Description A',
            },
            {
                'name': 'pkg-b',
                'version': '2.0.0',
                'maintainer': 'Maintainer B',
                'specification': '1.0.0',
                'description': 'Description B',
            },
            {
                'name': 'pkg-c',
                'version': '3.0.0',
                'maintainer': 'Maintainer C',
                'specification': '1.0.0',
                'description': 'Description C',
            },
            {'name': 'unmanaged-pkg', 'version': '1.5.0', 'description': 'Description External'},
        ]
        mock_status = {
            'pkg-a': {'1.0.0': {'status': {'desired': 'i', 'current': 'i'}}},
            'pkg-b': {'2.0.0': {'status': {'desired': 'i', 'current': 'h'}}},
            'pkg-c': {},
        }
        mocker.patch('wpt.package_manager.query.load_status', return_value=mock_status)
        mocker.patch.object(pms, 'get_pms_installed_software', return_value=mock_list)

        pms.list_installed_packages(summary=False)
        captured = capsys.readouterr()

        assert 'ii' in captured.out
        assert 'ih' in captured.out
        assert 'un' in captured.out
        assert 'pkg-a' in captured.out
        assert 'pkg-b' in captured.out
        assert 'pkg-c' in captured.out
        assert 'unmanaged-pkg' in captured.out

    def test_list_empty_table_returns_cleanly(self, pms, capsys, mocker):
        mocker.patch.object(pms, 'get_pms_installed_software', return_value=[])
        pms.list_installed_packages(summary=False)
        captured = capsys.readouterr()
        assert 'No packages found' in captured.out

    def test_list_empty_summary_returns_cleanly(self, pms, capsys, mocker):
        mocker.patch.object(pms, 'get_pms_installed_software', return_value=[])
        pms.list_installed_packages(summary=True)
        captured = capsys.readouterr()
        assert captured.out == ''

    def test_get_installed_software_queries_all_hives_and_deduplicates(self, pms, mocker):
        mock_winreg = mocker.patch('wpt.package_manager.query.winreg', create=True)
        mock_winreg.HKEY_LOCAL_MACHINE = 'HKLM'
        mock_winreg.HKEY_CURRENT_USER = 'HKCU'

        hive_entries = {
            ('HKLM', r'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'): {
                'App64': {'DisplayName': 'App One', 'DisplayVersion': '1.0'},
                'SkipNoName': {'DisplayVersion': '9.9'},
            },
            ('HKLM', r'SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall'): {
                'App32': {'DisplayName': 'App Two', 'DisplayVersion': '2.0'},
                'DupApp': {'DisplayName': 'App One', 'DisplayVersion': '1.0'},
            },
        }

        class FakeSubkey:
            def __init__(self, data):
                self.data = data

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        class FakeRoot:
            def __init__(self, entries):
                self.entries = entries
                self.names = list(entries.keys())

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def open_key(root, subkey_path):
            if isinstance(root, FakeRoot):
                return FakeSubkey(root.entries[subkey_path])
            if (root, subkey_path) not in hive_entries:
                raise FileNotFoundError(subkey_path)
            return FakeRoot(hive_entries[(root, subkey_path)])

        mock_winreg.OpenKey.side_effect = open_key
        mock_winreg.QueryInfoKey.side_effect = lambda k: (len(k.names),)
        mock_winreg.EnumKey.side_effect = lambda k, i: k.names[i]
        mock_winreg.QueryValueEx.side_effect = lambda k, name: (
            (k.data[name], 1) if name in k.data else (_ for _ in ()).throw(FileNotFoundError(name))
        )
        mocker.patch.object(pms, 'get_pms_installed_software', return_value=[{'name': 'wpt-pkg', 'version': '1.0'}])

        result = pms.get_installed_software()
        names = [(item['name'], item['version']) for item in result]
        assert names == [('App One', '1.0'), ('App Two', '2.0'), ('wpt-pkg', '1.0')]


class TestClean:
    """Tests for the clean method."""

    def test_clean_calls_rmtree(self, pms, mocker):
        mocker.patch('wpt.package_manager.remove.shutil.rmtree')
        mocker.patch('wpt.package_manager.remove.os.makedirs')
        mocker.patch('wpt.package_manager.remove.os.path.isfile', return_value=False)
        pms.clean()
        # Should not raise


class TestGetRepositorySources:
    """Tests for the get_repository_sources method."""

    def test_returns_list_of_sources(self, pms, mocker, tmp_path):
        sources_file = tmp_path / 'sources.json'
        # The function reads lines, not JSON
        sources_file.write_text('https://example.com/repo\nhttps://another.com/repo\n')
        mocker.patch('wpt.package_manager.repository.SOURCES_PATH', str(sources_file))
        result = pms.get_repository_sources()
        assert 'https://example.com/repo' in result
        assert 'https://another.com/repo' in result

    def test_ignores_blank_lines_and_indented_comments(self, pms, mocker, tmp_path):
        sources_file = tmp_path / 'sources.list'
        sources_file.write_text('\n  # comment\nhttps://example.com/repo\n\n   \nhttps://another.com/repo pms\n')
        mocker.patch('wpt.package_manager.repository.SOURCES_PATH', str(sources_file))
        result = pms.get_repository_sources()
        assert result == ['https://example.com/repo', 'https://another.com/repo pms']

    def test_update_handles_url_without_components(self, pms, mocker):
        pms.config = MagicMock()
        pms.config.gpg_verify = 'disabled'
        mocker.patch('wpt.package_manager.repository.check_app_dirs')
        mocker.patch.object(pms, 'get_repository_sources', return_value=['https://single-url.repo/pms'])
        mock_response = MagicMock()
        mock_response.text = json.dumps({'pkg': {'1.0': {'metadata': {}}}})
        mocker.patch('wpt.package_manager.repository.requests.get', return_value=mock_response)
        mock_write = mocker.patch('wpt.package_manager.repository.write_json_atomic')

        info = pms.update_local_repo_info(regenerate=True)
        assert info['pkg']['1.0']['metadata']['url'] == 'https://single-url.repo/pms'
        mock_write.assert_called_once()

    def test_update_merges_versions_without_overwriting_higher_priority_repo(self, pms, mocker):
        pms.config = MagicMock()
        pms.config.gpg_verify = 'disabled'
        mocker.patch('wpt.package_manager.repository.check_app_dirs')
        mocker.patch.object(
            pms,
            'get_repository_sources',
            return_value=['https://primary.repo/pms', 'https://secondary.repo/pms'],
        )
        resp_primary = MagicMock(
            text=json.dumps(
                {
                    'pkg': {
                        '1.0': {'metadata': {'name': 'pkg', 'version': '1.0'}, 'hash': 'primary-1.0'},
                    }
                }
            )
        )
        resp_secondary = MagicMock(
            text=json.dumps(
                {
                    'pkg': {
                        '1.0': {'metadata': {'name': 'pkg', 'version': '1.0'}, 'hash': 'evil-1.0'},
                        '2.0': {'metadata': {'name': 'pkg', 'version': '2.0'}, 'hash': 'secondary-2.0'},
                    }
                }
            )
        )
        mocker.patch('wpt.package_manager.repository.requests.get', side_effect=[resp_primary, resp_secondary])
        mocker.patch('wpt.package_manager.repository.write_json_atomic')

        info = pms.update_local_repo_info(regenerate=True)
        assert info['pkg']['1.0']['hash'] == 'primary-1.0'
        assert info['pkg']['1.0']['metadata']['url'] == 'https://primary.repo/pms'
        assert info['pkg']['2.0']['hash'] == 'secondary-2.0'
        assert info['pkg']['2.0']['metadata']['url'] == 'https://secondary.repo/pms'


class TestRepositoryWarnings:
    """Tests for repository security warnings (SEC-002)."""

    @patch('wpt.package_manager.repository.write_json_atomic')
    @patch('wpt.package_manager.repository.requests.get')
    @patch('wpt.package_manager.repository.check_app_dirs')
    @patch('wpt.package_manager.repository.logger')
    def test_insecure_repo_warning(self, mock_logger, mock_check_dirs, mock_get, mock_write):
        pms = PackageManager()
        # Disable GPG verification for this test
        pms.config = MagicMock()
        pms.config.gpg_verify = 'disabled'

        # Mocking single insecure source
        pms.get_repository_sources = MagicMock(return_value=['http://insecure.repo/ stable main'])

        # Mocking response
        mock_response = MagicMock()
        mock_response.text = json.dumps({'pkg': {'1.0': {'metadata': {}}}})
        mock_get.return_value = mock_response

        pms.update_local_repo_info(regenerate=True)

        # Verify warning was called
        mock_logger.warning.assert_called_with('Using insecure repository: %s', 'http://insecure.repo/')

    @patch('wpt.package_manager.repository.write_json_atomic')
    @patch('wpt.package_manager.repository.requests.get')
    @patch('wpt.package_manager.repository.check_app_dirs')
    @patch('wpt.package_manager.repository.logger')
    def test_secure_repo_no_warning(self, mock_logger, mock_check_dirs, mock_get, mock_write):
        pms = PackageManager()
        # Disable GPG verification for this test
        pms.config = MagicMock()
        pms.config.gpg_verify = 'disabled'

        # Mocking secure source
        pms.get_repository_sources = MagicMock(return_value=['https://secure.repo/ stable main'])

        # Mocking response
        mock_response = MagicMock()
        mock_response.text = json.dumps({'pkg': {'1.0': {'metadata': {}}}})
        mock_get.return_value = mock_response

        pms.update_local_repo_info(regenerate=True)

        # Verify warning was NOT called
        mock_logger.warning.assert_not_called()


class TestSearchWarnings:
    """Tests for search command warnings."""

    def test_search_warns_on_empty_repo(self, pms, capsys, mocker):
        pms._repository_info = {}
        # We need update_local_repo_info to run to trigger the warning
        # Mock get_repository_sources to return empty
        mocker.patch.object(pms, 'get_repository_sources', return_value=[])
        # Force "regenerate" logic (bypass local file read)
        mocker.patch('wpt.package_manager.remove.os.path.isfile', return_value=False)
        # Prevent file writing
        mocker.patch('wpt.package_manager.repository.write_json_atomic')

        pms.search_packages(query='test')
        captured = capsys.readouterr()
        assert 'Repository data is empty' in captured.out


class TestStatusReference:
    """Tests for status command logic."""

    def test_status_fallback_to_local_metadata(self, pms, capsys, mocker):
        # Package in status but NOT in repository
        mock_status = {'test-pkg': {'1.0': {'status': {'desired': 'i', 'current': 'i'}}}}
        pms._repository_info = {}

        mocker.patch.object(pms, 'update_local_repo_info')
        # Mock _get_package_metadata to return local info
        mocker.patch.object(
            pms, '_get_package_metadata', return_value={'description': 'Local Description', 'metadata': {}}
        )

        pms.show_status('test-pkg', mock_status['test-pkg'])
        captured = capsys.readouterr()
        # Should print description from "local file"
        assert 'Description: Local Description' in captured.out

    def test_status_fallback_basic(self, pms, capsys, mocker):
        # Metadata completely missing (KeyError/FileNotFound)
        mock_status = {'test-pkg': {'1.0': {'status': {'desired': 'i', 'current': 'i'}}}}
        pms._repository_info = {}

        mocker.patch.object(pms, 'update_local_repo_info')
        mocker.patch.object(pms, '_get_package_metadata', side_effect=FileNotFoundError)

        pms.show_status('test-pkg', mock_status['test-pkg'])
        captured = capsys.readouterr()
        # Should fallback to basic info
        assert 'Name: test-pkg' in captured.out
        assert 'Version: 1.0' in captured.out


class TestRepoUpdateErrors:
    """Tests for repository update error handling."""

    @patch('wpt.package_manager.repository.requests.get')
    @patch('wpt.package_manager.repository.logger')
    def test_update_handles_json_error(self, mock_logger, mock_get, pms):
        mock_response = MagicMock()
        mock_response.text = '<html>Error 403</html>'
        mock_response.status_code = 403
        mock_get.return_value = mock_response

        # Use partial mock to allow other methods to run.
        # We mock check_app_dirs to avoid FS ops
        with (
            patch('wpt.package_manager.repository.check_app_dirs'),
            patch('wpt.package_manager.remove.os.path.isfile', return_value=False),
            patch.object(pms, 'get_repository_sources', return_value=['http://test.repo stable main']),
            patch('json.loads', side_effect=json.JSONDecodeError('Expecting value', 'doc', 0)),
        ):
            # We enforce side effect by patching json.loads because requests.get().json() is not used
            pms.update_local_repo_info()

        mock_logger.error.assert_called()

    def test_update_handles_http_status_error(self, pms, mocker):
        import requests

        mock_logger = mocker.patch('wpt.package_manager.repository.logger')
        mock_response = MagicMock()
        mock_response.raise_for_status.side_effect = requests.HTTPError('503 Service Unavailable')
        mocker.patch('wpt.package_manager.repository.requests.get', return_value=mock_response)
        mocker.patch('wpt.package_manager.repository.check_app_dirs')
        mocker.patch.object(pms, 'get_repository_sources', return_value=['http://test.repo pms'])
        mocker.patch('wpt.package_manager.repository.write_json_atomic')

        info = pms.update_local_repo_info(regenerate=True)
        assert info == {}
        mock_logger.error.assert_called()
        assert '503 Service Unavailable' in str(mock_logger.error.call_args)


class TestDownloadPackage:
    """Tests for package downloading and verification."""

    def test_download_success(self, pms, mocker, tmp_path):
        metadata = {
            'name': 'test-pkg',
            'version': '1.0',
            'url': 'http://repo.com',
        }
        pms._repository_info = {'test-pkg': {'1.0': {'filename': 'pkg.tar.gz', 'hash': 'hash123'}}}

        # Mock requests
        mock_response = MagicMock()
        mock_response.headers.get.return_value = '100'
        mock_response.iter_content.return_value = [b'data']
        mocker.patch('wpt.package_manager.repository.requests.get', return_value=mock_response)

        # Mock hash verification against real staged file written in tmp_path
        mocker.patch('wpt.package_manager.repository.verify_hash')

        target = pms.download_package(metadata, target_dir=str(tmp_path))
        # The file name is constructed from metadata, ignoring repo filename
        assert target == str(tmp_path / 'test-pkg_1.0_x64.tar.gz')
        assert (tmp_path / 'test-pkg_1.0_x64.tar.gz').read_bytes() == b'data'

    def test_download_hash_mismatch_leaves_no_target_file(self, pms, mocker, tmp_path):
        metadata = {'name': 'pkg', 'version': '1.0', 'url': 'http://r'}
        pms._repository_info = {'pkg': {'1.0': {'filename': 'f', 'hash': 'h'}}}

        mock_response = MagicMock()
        mock_response.headers.get.return_value = '4'
        mock_response.iter_content.return_value = [b'bad!']
        mocker.patch('wpt.package_manager.repository.requests.get', return_value=mock_response)
        mocker.patch('wpt.package_manager.repository.verify_hash', side_effect=ValueError('Bad hash'))

        with pytest.raises(ValueError, match='verification failed'):
            pms.download_package(metadata, target_dir=str(tmp_path))

        assert not (tmp_path / 'pkg_1.0_x64.tar.gz').exists()
        assert list(tmp_path.glob('.dl-*')) == []

    def test_download_rejects_traversal_metadata_before_network(self, pms, mocker, tmp_path):
        mock_get = mocker.patch('wpt.package_manager.repository.requests.get')
        with pytest.raises(ValueError, match='Invalid package name'):
            pms.download_package({'name': '../../evil', 'version': '1.0', 'url': 'http://r'}, target_dir=str(tmp_path))
        mock_get.assert_not_called()


class TestBuild:
    """Tests for package building."""

    def test_build_success(self, pms, mocker, tmp_path):
        pkg_dir = tmp_path / 'mypkg'
        pms_dir = pkg_dir / 'pms'
        pms_dir.mkdir(parents=True)
        # Create real file so open() works without mocking it
        (pms_dir / 'metadata.json').write_text(
            json.dumps(
                {
                    'name': 'mypkg',
                    'version': '1.0',
                    'specification': '1.0.0',
                    'maintainer': 'me',
                    'description': 'desc',
                    'dependencies': [],
                }
            )
        )
        (pms_dir / 'install.cmd').touch()
        (pms_dir / 'remove.cmd').touch()

        # Mock tarfile to create a dummy file at the EXPECTED DESTINATION
        # avoiding issues with cwd/shutil.move in test environment
        def side_effect_tar_open(name, *args, **kwargs):
            # name is relative 'mypkg_1.0_x64.tar.gz'
            # Code creates it in pkg_dir, then moves to '..' (tmp_path)
            # We simulate the final state: file exists in tmp_path
            # We also need to create it in current dir (pkg_dir) if shutil.move is NOT mocked,
            # so it has something to move?
            # If we don't mock shutil.move, it will try to move.
            # So creating in pkg_dir is safer if we let shutil run.
            with open(tmp_path / name, 'wb') as f:
                f.write(b'dummy content')
            with open(name, 'wb') as f:
                f.write(b'dummy content')
            return mocker.MagicMock()

        mocker.patch('tarfile.open', side_effect=side_effect_tar_open)
        mocker.patch('wpt.package_manager.remove.shutil.move')  # Mock move since we create in dest
        mocker.patch('hashlib.sha256').return_value.hexdigest.return_value = 'hash123'

        mocker.patch('wpt.package_manager.build.check_metadata_content')

        pkg_file, pkg_hash = pms.build(str(pkg_dir))

        assert 'mypkg_1.0' in pkg_file
        assert pkg_hash == 'hash123'

    def test_build_missing_metadata(self, pms, tmp_path):
        pkg_dir = tmp_path / 'mypkg'
        pms_dir = pkg_dir / 'pms'
        pms_dir.mkdir(parents=True)

        with pytest.raises(ValueError, match='file does not exist'):
            pms.build(str(pkg_dir))

    def test_build_missing_scripts(self, pms, tmp_path, mocker):
        pkg_dir = tmp_path / 'mypkg'
        pms_dir = pkg_dir / 'pms'
        pms_dir.mkdir(parents=True)
        # Create data directory to trigger script validation
        (pkg_dir / 'data').mkdir()

        # Fix file name here too
        (pms_dir / 'metadata.json').write_text(
            json.dumps(
                {
                    'name': 'mypkg',
                    'version': '1.0',
                    'specification': '1.0.0',
                    'maintainer': 'me',
                    'description': 'desc',
                    'dependencies': [],
                }
            )
        )

        # We don't mock os.path functions, relying on real FS
        with pytest.raises(ValueError, match='install and/or remove file'):
            pms.build(str(pkg_dir))


class TestInstallPackage:
    """Tests for package installation."""

    def test_install_simple_success(self, pms, mocker):
        # Mock everything needed for a clean install
        pms._repository_info = {'pkg': {'1.0': {'metadata': {'name': 'pkg', 'version': '1.0', 'dependencies': []}}}}
        mocker.patch.object(pms, 'update_local_repo_info')
        mocker.patch.object(pms, 'get_installed_packages', return_value=[])
        mocker.patch.object(pms, 'download_package', return_value='/tmp/pkg.tar.gz')
        mocker.patch('wpt.package_manager.install.extract_tar_gz')
        mocker.patch('wpt.package_manager.remove.shutil.rmtree')
        mocker.patch('wpt.package_manager.remove.os.remove')
        mocker.patch('wpt.package_manager.remove.os.path.isfile', return_value=False)
        mocker.patch('wpt.package_manager.install.update_package_status')
        mocker.patch.object(pms, 'configure_package')

        pms.install_package('pkg')

        pms.configure_package.assert_called_once()
        pms.download_package.assert_called_once()

    def test_install_dependencies_no_duplicate_prompts(self, pms, mocker):
        mocker.patch('wpt.package_manager.install.is_package_installed', return_value=False)
        mocker.patch.object(pms, 'install_package')

        # Mock Confirm.ask to return True
        mock_confirm = mocker.patch('wpt.package_manager.install.Confirm.ask', return_value=True)

        # Confirming dependency list for the first time
        pms.install_dependencies({'pkg-a': '1.0.0', 'pkg-b': '1.0.0'})

        # The prompt should be shown once
        assert mock_confirm.call_count == 1
        assert pms.install_package.call_count == 2
        pms.install_package.assert_any_call('pkg-a', '1.0.0')
        pms.install_package.assert_any_call('pkg-b', '1.0.0')

        # Clear call count and mock install_package
        pms.install_package.reset_mock()
        mock_confirm.reset_mock()

        # Now mock that pkg-b gets installed as a result of some nested flow, and we check install_dependencies again
        # pkg-b is in _confirmed_packages
        assert 'pkg-b' in pms._confirmed_packages

        # Call install_dependencies again with just pkg-b (which is now considered uninstalled by mock_is_installed, but confirmed)
        pms.install_dependencies({'pkg-b': '1.0.0'})

        # Should not prompt since it is already in _confirmed_packages
        assert mock_confirm.call_count == 0
        assert pms.install_package.call_count == 1


class TestRemovePackage:
    """Tests for package removal."""

    def test_remove_success(self, pms, mocker):
        mocker.patch('wpt.package_manager.remove.get_installed_package_status', return_value={'1.0': {}})
        mocker.patch.object(pms, 'update_local_repo_info')
        pms._repository_info = {'pkg': {'1.0': {'metadata': {'name': 'pkg', 'version': '1.0'}}}}

        mocker.patch.object(pms, 'get_installed_packages', return_value=[])
        mocker.patch.object(pms, 'deconfigure_package')

        pms.remove_package('pkg')
        pms.deconfigure_package.assert_called_once()

    def test_remove_blocked_by_dependency(self, pms, mocker):
        mocker.patch('wpt.package_manager.remove.get_installed_package_status', return_value={'1.0': {}})
        mocker.patch.object(pms, 'update_local_repo_info')
        pms._repository_info = {'pkg': {'1.0': {'metadata': {'name': 'pkg', 'version': '1.0'}}}}

        mock_winreg = mocker.patch('wpt.package_manager.registry.winreg', create=True)
        mock_winreg.OpenKey.return_value.__enter__.return_value = mocker.Mock()
        mock_winreg.QUERY_INFO_KEY = 0

        mocker.patch.object(pms, 'get_installed_packages', return_value=[])
        mocker.patch.object(pms, 'resolve_dependencies', side_effect=ValueError('Blocked'))

        with pytest.raises(ValueError, match='unmet dependencies'):
            pms.remove_package('pkg')

    def test_remove_forced(self, pms, mocker):
        mocker.patch('wpt.package_manager.remove.get_installed_package_status', return_value={'1.0': {}})
        mocker.patch.object(pms, 'update_local_repo_info')
        pms._repository_info = {'pkg': {'1.0': {'metadata': {'name': 'pkg', 'version': '1.0'}}}}

        # Mock winreg
        mock_winreg = mocker.patch('wpt.package_manager.registry.winreg', create=True)
        mock_winreg.OpenKey.return_value.__enter__.return_value = mocker.Mock()

        mocker.patch.object(
            pms, 'get_installed_packages', return_value=[{'name': 'app', 'version': '2.0', 'dependencies': ['pkg']}]
        )
        mocker.patch.object(pms, 'deconfigure_package')

        # Should succeed despite dependency
        pms.remove_package('pkg', force=True)
        pms.deconfigure_package.assert_called_once()


class TestManagedFiles:
    """Tests for automatic file management (cleanup)."""

    def test_configure_managed_install(self, pms, mocker, tmp_path):
        metadata = {'name': 'pkg', 'version': '1.0'}

        # Mocks
        mocker.patch('wpt.package_manager.install.create_package_info')
        run_script_mock = mocker.patch('wpt.package_manager.install.run_script')
        mocker.patch('wpt.package_manager.install.update_package_status')
        mocker.patch.object(pms, 'add_package_metadata_to_registry')

        # Paths
        pkg_packages_path = tmp_path / 'packages'
        mocker.patch('wpt.package_manager.install.PMS_PACKAGES_PATH', str(pkg_packages_path))

        # We need PMS_TEMP_PATH to exist and contain data
        pms_temp = tmp_path / 'temp'
        mocker.patch('wpt.package_manager.install.PMS_TEMP_PATH', str(pms_temp))
        (pms_temp / 'pkg' / 'data').mkdir(parents=True)
        (pms_temp / 'pkg' / 'pms').mkdir(parents=True)

        # Mock install_dir copy
        mock_copytree = mocker.patch('wpt.package_manager.remove.shutil.copytree')
        mocker.patch('wpt.package_manager.install.os.path.isdir', return_value=True)  # Ensure checks pass

        pms.configure_package(metadata)

        expected_install_dir = str(pkg_packages_path / 'pkg')
        mock_copytree.assert_called_with(str(pms_temp / 'pkg' / 'data'), expected_install_dir)

        # Verify env passed to run_script
        import os

        from wpt.settings import PKG_INFO_PATH

        expected_env = {
            'WPT_INSTALL_DIR': expected_install_dir,
            'WPT_PKG_LIST': os.path.join(PKG_INFO_PATH, 'pkg.list'),
        }
        run_script_mock.assert_any_call(str(pms_temp / 'pkg' / 'pms' / 'install'), env=expected_env)

    def test_deconfigure_managed_removal(self, pms, mocker, tmp_path):
        metadata = {'name': 'pkg', 'version': '1.0'}

        # Mocks
        mocker.patch('wpt.package_manager.install.update_package_status')
        mocker.patch.object(pms, 'remove_package_metadata_from_registry')
        mocker.patch('wpt.package_manager.remove.delete_files_with_pattern')

        # Paths
        pkg_packages_path = tmp_path / 'packages'
        mocker.patch('wpt.package_manager.remove.PMS_PACKAGES_PATH', str(pkg_packages_path))

        # Mock .list file
        info_path = tmp_path / 'info'
        mocker.patch('wpt.package_manager.remove.PKG_INFO_PATH', str(info_path))
        info_path.mkdir()
        (info_path / 'pkg.list').write_text('file1.txt\nsub/file2.txt')

        # specific file removal mock
        mock_remove = mocker.patch('wpt.package_manager.remove.os.remove')
        mock_rmtree = mocker.patch('wpt.package_manager.remove.shutil.rmtree')

        # Mock existence of target files to trigger removal
        # We need to be careful with isfile logic which might be called for other things
        # But in this specific flow...
        def side_effect_isfile(path):
            return str(pkg_packages_path) in str(path) or str(info_path) in str(path)

        mocker.patch('wpt.package_manager.remove.os.path.isfile', side_effect=side_effect_isfile)
        mocker.patch('wpt.package_manager.remove.os.path.isdir', return_value=True)

        pms.deconfigure_package(metadata)

        expected_install_dir = str(pkg_packages_path / 'pkg')
        expected_file1 = str(pkg_packages_path / 'pkg' / 'file1.txt')

        mock_remove.assert_any_call(expected_file1)
        mock_rmtree.assert_called_with(expected_install_dir, ignore_errors=True)

    def test_deconfigure_managed_removal_absolute_paths(self, pms, mocker, tmp_path):
        metadata = {'name': 'pkg', 'version': '1.0'}

        # Mocks
        mocker.patch('wpt.package_manager.install.update_package_status')
        mocker.patch.object(pms, 'remove_package_metadata_from_registry')
        mocker.patch('wpt.package_manager.remove.delete_files_with_pattern')

        # Paths
        pkg_packages_path = tmp_path / 'packages'
        mocker.patch('wpt.package_manager.remove.PMS_PACKAGES_PATH', str(pkg_packages_path))

        # Mock .list file with absolute paths
        info_path = tmp_path / 'info'
        mocker.patch('wpt.package_manager.remove.PKG_INFO_PATH', str(info_path))
        info_path.mkdir()

        abs_file1 = str(pkg_packages_path / 'pkg' / 'file1.txt')
        abs_file2 = str(pkg_packages_path / 'pkg' / 'sub' / 'file2.txt')
        (info_path / 'pkg.list').write_text(f'{abs_file1}\n{abs_file2}')

        # specific file removal mock
        mock_remove = mocker.patch('wpt.package_manager.remove.os.remove')
        mock_rmtree = mocker.patch('wpt.package_manager.remove.shutil.rmtree')

        # Mock existence of target files to trigger removal
        def side_effect_isfile(path):
            return str(pkg_packages_path) in str(path) or str(info_path) in str(path)

        mocker.patch('wpt.package_manager.remove.os.path.isfile', side_effect=side_effect_isfile)
        mocker.patch('wpt.package_manager.remove.os.path.isdir', return_value=True)

        pms.deconfigure_package(metadata)

        expected_install_dir = str(pkg_packages_path / 'pkg')

        mock_remove.assert_any_call(abs_file1)
        mock_remove.assert_any_call(abs_file2)
        mock_rmtree.assert_called_with(expected_install_dir, ignore_errors=True)

    def test_install_rollback(self, pms, mocker, tmp_path):
        metadata = {'name': 'pkg', 'version': '1.0'}

        # Mocks
        mocker.patch('wpt.package_manager.install.create_package_info')
        mocker.patch('wpt.package_manager.install.update_package_status')
        mocker.patch.object(pms, 'add_package_metadata_to_registry')

        # Mock script execution failure
        mocker.patch('wpt.package_manager.install.run_script', side_effect=RuntimeError('Script failed'))

        # Paths and cleaning mocks
        pkg_packages_path = tmp_path / 'packages'
        mocker.patch('wpt.package_manager.install.PMS_PACKAGES_PATH', str(pkg_packages_path))

        # We need PMS_TEMP_PATH env
        pms_temp = tmp_path / 'temp'
        mocker.patch('wpt.package_manager.install.PMS_TEMP_PATH', str(pms_temp))
        (pms_temp / 'pkg' / 'pms').mkdir(parents=True)
        (pms_temp / 'pkg' / 'data').mkdir(parents=True)

        mock_rmtree = mocker.patch('wpt.package_manager.install.shutil.rmtree')
        mocker.patch('wpt.package_manager.install.shutil.copytree')
        mock_delete_files = mocker.patch('wpt.package_manager.install.delete_files_with_pattern')

        # Mock existence for rollback
        mocker.patch('wpt.package_manager.install.os.path.exists', return_value=True)
        mocker.patch('wpt.package_manager.install.os.path.isdir', return_value=True)  # for data dir check

        with pytest.raises(RuntimeError, match='rolled back'):
            pms.configure_package(metadata)

        # 1. Verify managed files cleanup
        expected_install_dir = str(pkg_packages_path / 'pkg')
        mock_rmtree.assert_called_with(expected_install_dir, ignore_errors=True)

        # 2. Verify metadata cleanup
        mock_delete_files.assert_called()

    @pytest.mark.parametrize(
        'exc',
        [
            TimeoutError('Script execution timed out after 300s'),
            ValueError('Script file too large'),
            KeyError('maintainer'),
        ],
    )
    def test_install_rollback_on_timeout_value_or_registry_error(self, pms, mocker, tmp_path, exc):
        metadata = {'name': 'pkg', 'version': '1.0'}

        mocker.patch('wpt.package_manager.install.create_package_info')
        mock_status = mocker.patch('wpt.package_manager.install.update_package_status')
        if isinstance(exc, KeyError):
            mocker.patch('wpt.package_manager.install.run_script')
            mocker.patch.object(pms, 'add_package_metadata_to_registry', side_effect=exc)
        else:
            mocker.patch('wpt.package_manager.install.run_script', side_effect=exc)
            mocker.patch.object(pms, 'add_package_metadata_to_registry')

        pkg_packages_path = tmp_path / 'packages'
        pms_temp = tmp_path / 'temp'
        (pms_temp / 'pkg' / 'pms').mkdir(parents=True)
        (pms_temp / 'pkg' / 'data').mkdir(parents=True)
        mocker.patch('wpt.package_manager.install.PMS_PACKAGES_PATH', str(pkg_packages_path))
        mocker.patch('wpt.package_manager.install.PMS_TEMP_PATH', str(pms_temp))
        mocker.patch('wpt.package_manager.install.shutil.copytree')
        mock_rmtree = mocker.patch('wpt.package_manager.install.shutil.rmtree')
        mock_delete_files = mocker.patch('wpt.package_manager.install.delete_files_with_pattern')
        mock_remove_reg = mocker.patch.object(pms, 'remove_package_metadata_from_registry')
        mocker.patch('wpt.package_manager.install.os.path.exists', return_value=True)
        mocker.patch('wpt.package_manager.install.os.path.isdir', return_value=True)

        with pytest.raises(RuntimeError, match='rolled back'):
            pms.configure_package(metadata)

        mock_remove_reg.assert_called_once_with('pkg')
        mock_rmtree.assert_called_with(str(pkg_packages_path / 'pkg'), ignore_errors=True)
        mock_delete_files.assert_called()
        mock_status.assert_any_call('pkg', '1.0', desired='u', current='n')


class TestShowInfo:
    """Tests for the show_info method."""

    def test_show_info_success(self, pms, capsys, mocker):
        pms._repository_info = {
            'pkg': {'1.0': {'metadata': {'name': 'pkg', 'version': '1.0', 'description': 'Test Package'}}}
        }
        mocker.patch.object(
            pms, '_get_package_metadata', return_value={'name': 'pkg', 'version': '1.0', 'description': 'Test Package'}
        )
        mocker.patch('wpt.package_manager.query.get_installed_package_status', return_value=None)

        pms.show_info('pkg')
        captured = capsys.readouterr()

        assert 'Package Information: pkg' in captured.out
        assert 'Test Package' in captured.out
        assert '1.0' in captured.out

    def test_show_info_not_found(self, pms, mocker):
        pms._repository_info = {}
        mocker.patch('wpt.package_manager.query.get_installed_package_status', return_value=None)
        # Mock update to avoid net calls
        mocker.patch.object(pms, 'update_local_repo_info')

        with pytest.raises(KeyError, match='not found in repository'):
            pms.show_info('nonexistent')


class TestDownloadLogic:
    """Tests for the download method."""

    def test_download_success(self, pms, mocker, tmp_path):
        pms._repository_info = {'pkg': {'1.0': {'metadata': {'name': 'pkg', 'version': '1.0', 'url': 'http://repo'}}}}
        mocker.patch.object(pms, 'update_local_repo_info')
        mock_download_pkg = mocker.patch.object(pms, 'download_package', return_value='/path/to/pkg.wpt')

        # Test default output (cwd)
        # We Mock os.getcwd to return tmp_path to be safe
        mocker.patch('os.getcwd', return_value=str(tmp_path))

        pms.download('pkg')

        # Check args passed to download_package
        # Arg 1: metadata, Arg 2: target_dir
        args, _ = mock_download_pkg.call_args
        assert args[0]['version'] == '1.0'
        assert args[1] == str(tmp_path)

    def test_download_custom_output(self, pms, mocker, tmp_path):
        pms._repository_info = {'pkg': {'1.0': {'metadata': {'name': 'pkg', 'version': '1.0', 'url': 'http://repo'}}}}
        mocker.patch.object(pms, 'update_local_repo_info')
        mock_download_pkg = mocker.patch.object(pms, 'download_package', return_value='/custom/pkg.wpt')

        custom_dir = tmp_path / 'custom'
        pms.download('pkg', str(custom_dir))

        args, _ = mock_download_pkg.call_args
        assert args[1] == str(custom_dir)
        assert custom_dir.exists()

    def test_download_not_found(self, pms, mocker):
        pms._repository_info = {}
        mocker.patch.object(pms, 'update_local_repo_info')

        with pytest.raises(KeyError, match='not found'):
            pms.download('pkg')
