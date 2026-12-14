from unittest.mock import MagicMock

import pytest

from wpt.package_manager import PackageManager
from wpt.settings import PMS_TEMP_PATH


@pytest.fixture
def pms(mocker, tmp_path):
    mocker.patch('wpt.package_manager.install.PMS_TEMP_PATH', str(tmp_path))
    mocker.patch('wpt.package_manager.install.check_app_dirs')
    pms = PackageManager()
    pms.install_package = MagicMock()
    pms.remove_package = MagicMock()
    pms.download_package = MagicMock(return_value='dummy_package_file.tar.gz')
    return pms


def test_upgrade(pms, tmp_path):
    installed_packages = [
        {
            'name': 'package-a',
            'version': '1.0.0',
        },
        {'name': 'package-b', 'version': '2.0.0'},
    ]
    pms._repository_info = {
        'package-a': {'1.0.0': {'metadata': {}}, '2.0.0': {'metadata': {}}},
        'package-b': {'2.0.0': {'metadata': {}}, '3.0.0': {'metadata': {}}},
    }

    result = pms.upgrade(installed_packages)
    assert result == {'package-a': '2.0.0', 'package-b': '3.0.0'}
    assert pms.remove_package.call_count == 2
    assert pms.install_package.call_count == 2
    pms.install_package.assert_any_call('dummy_package_file.tar.gz')
    _, kwargs = pms.download_package.call_args
    assert kwargs['target_dir'].startswith(str(tmp_path))
    assert kwargs['target_dir'] != PMS_TEMP_PATH


def test_upgrade_no_upgrades_available(pms):
    """Test that upgrade returns empty when no updates are available."""
    pms.console.print = MagicMock()
    installed_packages = [
        {'name': 'package-a', 'version': '1.0.0'},
    ]
    pms._repository_info = {
        'package-a': {'1.0.0': {'metadata': {}}},  # Same version, no upgrade
    }

    result = pms.upgrade(installed_packages)
    assert result == {}
    assert pms.remove_package.call_count == 0
    assert pms.install_package.call_count == 0
    pms.console.print.assert_called_once_with('No packages to upgrade.')


def test_upgrade_empty_installed_packages(pms):
    """Test that upgrade handles empty installed packages list."""
    pms.console.print = MagicMock()
    pms._repository_info = {
        'package-a': {'1.0.0': {'metadata': {}}},
    }
    # Pass an explicit empty list to avoid calling get_installed_packages
    result = pms.upgrade(installed_packages=[])
    assert result == {}
    assert pms.remove_package.call_count == 0
    assert pms.install_package.call_count == 0
    pms.console.print.assert_called_once_with('No packages to upgrade.')


def test_upgrade_quiet_no_print(pms):
    """Test that upgrade does not print console messages if quiet is True."""
    pms.quiet = True
    pms.console.quiet = True
    pms.console.print = MagicMock()
    pms._repository_info = {
        'package-a': {'1.0.0': {'metadata': {}}},
    }
    result = pms.upgrade(installed_packages=[])
    assert result == {}
    pms.console.print.assert_not_called()


def test_upgrade_rolls_back_to_old_version_on_install_failure(tmp_path, mocker):
    import hashlib

    mocker.patch('wpt.package_manager.install.PMS_TEMP_PATH', str(tmp_path))
    mocker.patch('wpt.package_manager.install.check_app_dirs')

    old_archive = tmp_path / 'package-a_1.0.0_x64.tar.gz'
    new_archive = tmp_path / 'package-a_2.0.0_x64.tar.gz'
    old_archive.write_bytes(b'old')
    new_archive.write_bytes(b'new')
    old_hash = hashlib.sha256(b'old').hexdigest()
    new_hash = hashlib.sha256(b'new').hexdigest()

    pms = PackageManager()
    pms._repository_info = {
        'package-a': {
            '1.0.0': {'metadata': {'name': 'package-a', 'version': '1.0.0'}, 'hash': old_hash},
            '2.0.0': {'metadata': {'name': 'package-a', 'version': '2.0.0'}, 'hash': new_hash},
        },
    }
    pms.remove_package = MagicMock()
    pms.download_package = MagicMock(side_effect=[str(new_archive), str(old_archive)])
    pms.install_package = MagicMock(side_effect=[RuntimeError('postinst failed'), None])

    with pytest.raises(RuntimeError, match='postinst failed'):
        pms.upgrade([{'name': 'package-a', 'version': '1.0.0'}])

    pms.remove_package.assert_called_once_with('package-a', force=True)
    assert pms.install_package.call_args_list[0].args == (str(new_archive),)
    assert pms.install_package.call_args_list[1].args == (str(old_archive),)
