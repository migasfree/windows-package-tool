import ast
import importlib.util
import os
from pathlib import Path
from unittest.mock import patch

import pytest

# Dynamically import packaging/wpt/pms/install.py and remove.py
PMS_DIR = Path(__file__).parent.parent / 'packaging' / 'wpt' / 'pms'

INSTALL_SPEC = importlib.util.spec_from_file_location('install_script', str(PMS_DIR / 'install.py'))
install_module = importlib.util.module_from_spec(INSTALL_SPEC)
INSTALL_SPEC.loader.exec_module(install_module)

REMOVE_SPEC = importlib.util.spec_from_file_location('remove_script', str(PMS_DIR / 'remove.py'))
remove_module = importlib.util.module_from_spec(REMOVE_SPEC)
REMOVE_SPEC.loader.exec_module(remove_module)


def _create_user_data_tree(data_dir: Path) -> None:
    """Populate a realistic ProgramData\\wpt directory with config, DB, and package files."""
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / 'wpt.conf').write_text('user_setting = True', encoding='utf-8')
    (data_dir / 'sources.list').write_text('https://myrepo.local/wpt pms', encoding='utf-8')
    (data_dir / 'status.json').write_text('{"pkg": {"status": "ii"}}', encoding='utf-8')
    (data_dir / 'packages.json').write_text('{"pkg": {}}', encoding='utf-8')
    (data_dir / 'wpt.lock').write_text('', encoding='utf-8')
    (data_dir / 'wpt.log').write_text('log', encoding='utf-8')

    for subdir, filename, content in [
        ('conf.d', '01-custom.conf', '[gpg]\nverify = required\n'),
        ('keys', 'repo.asc', 'KEY'),
        ('gpg', 'pubring.kbx', 'RING'),
        ('info', 'package-a.list', 'file1\n'),
        ('packages', 'package-a-1.0.tar.gz', 'TAR'),
        ('temp', 'scratch.tmp', 'TMP'),
    ]:
        d = data_dir / subdir
        d.mkdir(exist_ok=True)
        (d / filename).write_text(content, encoding='utf-8')


def _assert_user_data_intact(data_dir: Path) -> None:
    """Verify every user configuration and state file in ProgramData\\wpt survived intact."""
    assert (data_dir / 'wpt.conf').read_text(encoding='utf-8') == 'user_setting = True'
    assert (data_dir / 'sources.list').read_text(encoding='utf-8') == 'https://myrepo.local/wpt pms'
    assert (data_dir / 'status.json').read_text(encoding='utf-8') == '{"pkg": {"status": "ii"}}'
    assert (data_dir / 'packages.json').read_text(encoding='utf-8') == '{"pkg": {}}'
    assert (data_dir / 'wpt.lock').exists()
    assert (data_dir / 'wpt.log').exists()
    assert (data_dir / 'conf.d' / '01-custom.conf').read_text(encoding='utf-8') == '[gpg]\nverify = required\n'
    assert (data_dir / 'keys' / 'repo.asc').exists()
    assert (data_dir / 'gpg' / 'pubring.kbx').exists()
    assert (data_dir / 'info' / 'package-a.list').exists()
    assert (data_dir / 'packages' / 'package-a-1.0.tar.gz').exists()
    assert (data_dir / 'temp' / 'scratch.tmp').exists()


def test_rename_and_cleanup_old_binaries(tmp_path):
    """Verify binary hot-swap renames active binaries to .old and cleans old backups."""
    target_dir = tmp_path / 'program_files_wpt'
    (target_dir / 'lib').mkdir(parents=True)
    (target_dir / 'wpt.exe').write_text('binary', encoding='utf-8')
    (target_dir / 'wpt.exe.old').write_text('stale-old', encoding='utf-8')
    (target_dir / 'lib' / 'helper.pyd').write_text('pyd', encoding='utf-8')

    # Locked .old removes fail -> rename_files_recursively falls back to unique .<hex>.old
    real_remove = os.remove

    def locked_remove(path):
        if str(path).endswith('wpt.exe.old'):
            raise OSError('locked')
        real_remove(path)

    with patch('os.remove', side_effect=locked_remove):
        install_module.rename_files_recursively(str(target_dir), '.old')

    assert not (target_dir / 'wpt.exe').exists()
    assert (target_dir / 'wpt.exe.old').exists()
    assert any(p.name.startswith('wpt.exe.') and p.name.endswith('.old') for p in target_dir.iterdir())
    assert (target_dir / 'lib' / 'helper.pyd.old').exists()

    install_module.cleanup_old_files(str(target_dir), '.old')
    assert not any(p.name.endswith('.old') for p in target_dir.rglob('*'))


def test_install_separates_binaries_into_program_files(tmp_path):
    """Fresh install puts binaries in ProgramFiles\\wpt and preserves ProgramData\\wpt."""
    program_files = tmp_path / 'Program Files'
    program_data = tmp_path / 'ProgramData'
    staging = tmp_path / 'staging'
    pkg_list = tmp_path / 'wpt.list'

    program_files.mkdir()
    _create_user_data_tree(program_data / 'wpt')

    (staging / 'conf').mkdir(parents=True)
    (staging / 'wpt.exe').write_text('NEW_EXE', encoding='utf-8')
    (staging / 'conf' / 'wpt.conf').write_text('default', encoding='utf-8')

    env = {
        'WPT_INSTALL_DIR': str(staging),
        'WPT_PKG_LIST': str(pkg_list),
        'PROGRAMFILES': str(program_files),
        'PROGRAMDATA': str(program_data),
    }
    with (
        patch.dict(os.environ, env, clear=False),
        patch.object(install_module, 'register_in_app_paths', return_value=True) as mock_app_paths,
        patch.object(install_module, 'add_to_system_path', return_value=True) as mock_add_path,
    ):
        with pytest.raises(SystemExit) as exc:
            install_module.main()
        assert exc.value.code == 0

    target_dir = program_files / 'wpt'
    assert (target_dir / 'wpt.exe').read_text(encoding='utf-8') == 'NEW_EXE'
    assert (target_dir / 'conf' / 'wpt.conf').read_text(encoding='utf-8') == 'default'
    # User data in ProgramData remains intact and no binaries leaked there
    _assert_user_data_intact(program_data / 'wpt')
    assert not (program_data / 'wpt' / 'wpt.exe').exists()
    # Managed staging cache was cleared
    assert list(staging.iterdir()) == []
    # Manifest and registry/PATH pointed at ProgramFiles\wpt
    manifest_lines = pkg_list.read_text(encoding='utf-8').splitlines()
    assert str(target_dir / 'wpt.exe') in manifest_lines
    mock_app_paths.assert_called_once_with(str(target_dir / 'wpt.exe'), str(target_dir))
    mock_add_path.assert_called_once_with(str(target_dir))


def test_install_hotswap_when_program_files_rename_fails(tmp_path):
    """When ProgramFiles\\wpt rename fails (running exe), binary files hot-swap in place."""
    program_files = tmp_path / 'Program Files'
    program_data = tmp_path / 'ProgramData'
    staging = tmp_path / 'staging'

    target_dir = program_files / 'wpt'
    (target_dir / 'lib').mkdir(parents=True)
    (target_dir / 'wpt.exe').write_text('OLD_EXE', encoding='utf-8')
    (target_dir / 'lib' / 'mod.pyc').write_text('OLD_PYC', encoding='utf-8')
    _create_user_data_tree(program_data / 'wpt')

    (staging / 'lib').mkdir(parents=True)
    (staging / 'wpt.exe').write_text('NEW_EXE', encoding='utf-8')
    (staging / 'lib' / 'mod.pyc').write_text('NEW_PYC', encoding='utf-8')

    real_rename = os.rename

    def fail_dir_rename(src, dst):
        if src == str(target_dir):
            raise PermissionError('Access is denied')
        real_rename(src, dst)

    env = {
        'WPT_INSTALL_DIR': str(staging),
        'PROGRAMFILES': str(program_files),
        'PROGRAMDATA': str(program_data),
    }
    with (
        patch.dict(os.environ, env, clear=False),
        patch('os.rename', side_effect=fail_dir_rename),
        patch.object(install_module, 'register_in_app_paths', return_value=True),
        patch.object(install_module, 'add_to_system_path', return_value=True),
    ):
        with pytest.raises(SystemExit) as exc:
            install_module.main()
        assert exc.value.code == 0

    assert (target_dir / 'wpt.exe').read_text(encoding='utf-8') == 'NEW_EXE'
    assert (target_dir / 'lib' / 'mod.pyc').read_text(encoding='utf-8') == 'NEW_PYC'
    assert (target_dir / 'wpt.exe.old').read_text(encoding='utf-8') == 'OLD_EXE'
    _assert_user_data_intact(program_data / 'wpt')


def test_install_migrates_and_cleans_legacy_programdata_binaries(tmp_path):
    """Legacy binaries in ProgramData\\wpt are cleaned up without losing user data."""
    program_files = tmp_path / 'Program Files'
    program_data = tmp_path / 'ProgramData'
    legacy_dir = program_data / 'wpt'
    staging = tmp_path / 'staging'

    program_files.mkdir()
    _create_user_data_tree(legacy_dir)

    # Simulate legacy cx_Freeze install inside ProgramData\wpt + stale backup dir
    (legacy_dir / 'wpt.exe').write_text('LEGACY_EXE', encoding='utf-8')
    (legacy_dir / 'python312.dll').write_text('DLL', encoding='utf-8')
    (legacy_dir / 'frozen_application_license.txt').write_text('LIC', encoding='utf-8')
    (legacy_dir / 'lib' / 'wpt').mkdir(parents=True)
    (legacy_dir / 'lib' / 'wpt' / '__init__.pyc').write_text('PYC', encoding='utf-8')
    (legacy_dir / 'conf').mkdir()
    (legacy_dir / 'conf' / 'wpt.conf').write_text('template', encoding='utf-8')
    (program_data / 'wpt.old.deadbeef').mkdir()

    staging.mkdir()
    (staging / 'wpt.exe').write_text('NEW_EXE', encoding='utf-8')

    real_remove = os.remove

    def locked_legacy_exe(path):
        if path == str(legacy_dir / 'wpt.exe'):
            raise PermissionError('currently running legacy wpt.exe')
        real_remove(path)

    env = {
        'WPT_INSTALL_DIR': str(staging),
        'PROGRAMFILES': str(program_files),
        'PROGRAMDATA': str(program_data),
    }
    with (
        patch.dict(os.environ, env, clear=False),
        patch('os.remove', side_effect=locked_legacy_exe),
        patch.object(install_module, 'remove_from_system_path', return_value=True) as mock_remove_path,
        patch.object(install_module, 'register_in_app_paths', return_value=True),
        patch.object(install_module, 'add_to_system_path', return_value=True),
    ):
        with pytest.raises(SystemExit) as exc:
            install_module.main()
        assert exc.value.code == 0

    mock_remove_path.assert_called_with(str(legacy_dir))
    assert not (program_data / 'wpt.old.deadbeef').exists()
    assert not (legacy_dir / 'python312.dll').exists()
    assert not (legacy_dir / 'frozen_application_license.txt').exists()
    assert not (legacy_dir / 'lib').exists()
    assert not (legacy_dir / 'conf').exists()
    # Locked legacy wpt.exe gets renamed to wpt.exe.old so it won't shadow new PATH
    assert not (legacy_dir / 'wpt.exe').exists()
    assert (legacy_dir / 'wpt.exe.old').exists()
    # All user data & config remain intact
    _assert_user_data_intact(legacy_dir)


def test_remove_only_deletes_program_files_and_keeps_programdata(tmp_path):
    """Uninstalling wpt removes binaries in ProgramFiles\\wpt and preserves ProgramData\\wpt."""
    program_files = tmp_path / 'Program Files'
    program_data = tmp_path / 'ProgramData'
    target_dir = program_files / 'wpt'
    (target_dir / 'lib').mkdir(parents=True)
    (target_dir / 'wpt.exe').write_text('EXE', encoding='utf-8')
    (target_dir / 'lib' / 'a.dll').write_text('DLL', encoding='utf-8')
    _create_user_data_tree(program_data / 'wpt')

    real_rename = os.rename

    def fail_dir_rename(src, dst):
        if src == str(target_dir):
            raise PermissionError('in use')
        real_rename(src, dst)

    real_remove = os.remove

    def locked_exe(path):
        if path == str(target_dir / 'wpt.exe'):
            raise PermissionError('running')
        real_remove(path)

    env = {
        'PROGRAMFILES': str(program_files),
        'PROGRAMDATA': str(program_data),
    }
    with (
        patch.dict(os.environ, env, clear=False),
        patch('os.rename', side_effect=fail_dir_rename),
        patch('os.remove', side_effect=locked_exe),
        patch.object(remove_module, 'remove_from_registry', return_value=True),
        patch.object(remove_module, 'remove_from_system_path', return_value=True) as mock_remove_path,
    ):
        with pytest.raises(SystemExit) as exc:
            remove_module.main()
        assert exc.value.code == 0

    assert not (target_dir / 'wpt.exe').exists()
    assert (target_dir / 'wpt.exe.old').exists()
    assert not (target_dir / 'lib').exists()
    mock_remove_path.assert_any_call(str(target_dir))
    mock_remove_path.assert_any_call(str(program_data / 'wpt'))
    _assert_user_data_intact(program_data / 'wpt')


def test_setup_msi_uses_program_files_target_dir():
    """Verify setup_msi.py installs MSI binaries into ProgramFiles64Folder\\wpt."""
    setup_path = Path(__file__).parent.parent / 'setup_msi.py'
    tree = ast.parse(setup_path.read_text(encoding='utf-8'))

    msi_opts = None
    for node in tree.body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == 'bdist_msi_options':
                    msi_opts = ast.literal_eval(node.value)
    assert msi_opts is not None
    assert msi_opts['initial_target_dir'] == r'[ProgramFiles64Folder]\wpt'
