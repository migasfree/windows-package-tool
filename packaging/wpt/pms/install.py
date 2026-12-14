import contextlib
import os
import shutil
import sys
import uuid

if sys.platform == 'win32':
    import ctypes
    import winreg
    from ctypes import wintypes

APP_PATHS_BASE = r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths'
EXE_NAME = 'wpt.exe'
LEGACY_BINARY_DIRS = ('lib', 'conf')
LEGACY_BINARY_FILENAMES = ('wpt.exe', 'wpt.exe.old', 'frozen_application_license.txt')
LEGACY_BINARY_EXTENSIONS = ('.dll', '.pyd', '.dll.old', '.pyd.old')


def get_program_files_dir() -> str:
    """Return the Windows Program Files directory path."""
    return os.environ.get('PROGRAMFILES', r'C:\Program Files')


def get_program_data_dir() -> str:
    """Return the Windows ProgramData directory path."""
    return os.environ.get('PROGRAMDATA', r'C:\ProgramData')


def _broadcast_environment_change() -> None:
    """Broadcast WM_SETTINGCHANGE so Windows picks up system PATH changes."""
    if sys.platform != 'win32':
        return

    hwnd_broadcast = 0xFFFF
    wm_settingchange = 0x001A
    smto_abortifhung = 0x0002

    result = wintypes.DWORD()
    ctypes.windll.user32.SendMessageTimeoutW(
        hwnd_broadcast,
        wm_settingchange,
        0,
        'Environment',
        smto_abortifhung,
        5000,
        ctypes.byref(result),
    )


def register_in_app_paths(exe_path: str, install_dir: str) -> bool:
    """Registers the executable in Windows App Paths for global shell execution."""
    if sys.platform != 'win32':
        return True

    app_paths_key = f'{APP_PATHS_BASE}\\{EXE_NAME}'
    try:
        with winreg.CreateKey(winreg.HKEY_LOCAL_MACHINE, app_paths_key) as key:
            winreg.SetValueEx(key, '', 0, winreg.REG_SZ, exe_path)
            winreg.SetValueEx(key, 'Path', 0, winreg.REG_SZ, install_dir)
        print(f"Successfully registered '{EXE_NAME}' in Windows App Paths.")
    except PermissionError:
        print(
            f"Permission denied: Unable to register '{EXE_NAME}' in App Paths. Run as Administrator.",
            file=sys.stderr,
        )
        return False
    except Exception as e:
        print(f'Error writing Registry App Paths: {e}', file=sys.stderr)
        return False

    return True


def add_to_system_path(install_dir: str) -> bool:
    """Idempotently adds the installation directory to the system PATH environment variable."""
    if sys.platform != 'win32':
        return True

    env_key_path = r'System\CurrentControlSet\Control\Session Manager\Environment'
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, env_key_path, 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
            try:
                current_path, value_type = winreg.QueryValueEx(key, 'Path')
            except FileNotFoundError:
                current_path = ''
                value_type = winreg.REG_EXPAND_SZ

            normalized_install_dir = os.path.normpath(install_dir).lower()
            paths = [os.path.normpath(p).lower() for p in current_path.split(';') if p]

            if normalized_install_dir not in paths:
                new_path = current_path
                if new_path and not new_path.endswith(';'):
                    new_path += ';'
                new_path += install_dir

                winreg.SetValueEx(key, 'Path', 0, value_type, new_path)
                print(f"Successfully added '{install_dir}' to the system PATH.")
                _broadcast_environment_change()
    except PermissionError:
        print(
            'Permission denied: Unable to modify system PATH. Run as Administrator.',
            file=sys.stderr,
        )
        return False
    except Exception as e:
        print(f'Warning: Could not modify system PATH: {e}', file=sys.stderr)
        return False

    return True


def remove_from_system_path(install_dir: str) -> bool:
    """Idempotently removes a directory from the system PATH environment variable."""
    if sys.platform != 'win32':
        return True

    env_key_path = r'System\CurrentControlSet\Control\Session Manager\Environment'
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, env_key_path, 0, winreg.KEY_READ | winreg.KEY_WRITE) as key:
            try:
                current_path, value_type = winreg.QueryValueEx(key, 'Path')
            except FileNotFoundError:
                return True

            normalized_install_dir = os.path.normpath(install_dir).lower()
            paths = [p for p in current_path.split(';') if p]
            new_paths = [p for p in paths if os.path.normpath(p).lower() != normalized_install_dir]

            if len(paths) != len(new_paths):
                new_path_str = ';'.join(new_paths)
                if current_path.endswith(';') and new_path_str and not new_path_str.endswith(';'):
                    new_path_str += ';'

                winreg.SetValueEx(key, 'Path', 0, value_type, new_path_str)
                print(f"Successfully removed '{install_dir}' from the system PATH.")
                _broadcast_environment_change()
    except PermissionError:
        print(
            'Permission denied: Unable to modify system PATH. Run as Administrator.',
            file=sys.stderr,
        )
        return False
    except Exception as e:
        print(f'Warning: Could not modify system PATH: {e}', file=sys.stderr)
        return False

    return True


def cleanup_old_installations(base_dir: str) -> None:
    """Remove any previously left over wpt.old.* backup directories."""
    if not os.path.isdir(base_dir):
        return

    try:
        for item in os.listdir(base_dir):
            if item.startswith('wpt.old.'):
                old_path = os.path.join(base_dir, item)
                try:
                    if os.path.isdir(old_path):
                        shutil.rmtree(old_path)
                        print(f"Cleaned up old installation backup: '{item}'")
                except Exception as e:
                    print(f"Warning: Could not remove old backup '{old_path}': {e}", file=sys.stderr)
    except Exception as e:
        print(f"Warning: Could not list '{base_dir}': {e}", file=sys.stderr)


def cleanup_old_files(dir_path: str, suffix: str = '.old') -> None:
    """Attempt to delete any binary files ending with the given suffix (e.g., .old)."""
    for root, _dirs, files in os.walk(dir_path, topdown=False):
        for file in files:
            if file.endswith(suffix):
                file_path = os.path.join(root, file)
                with contextlib.suppress(Exception):
                    os.remove(file_path)


def rename_files_recursively(dir_path: str, suffix: str = '.old') -> None:
    """Recursively rename all binary files inside dir_path by appending a suffix."""
    for root, _dirs, files in os.walk(dir_path, topdown=False):
        for file in files:
            if file.endswith(suffix):
                continue
            file_path = os.path.join(root, file)
            new_file_path = file_path + suffix
            try:
                if os.path.exists(new_file_path):
                    try:
                        os.remove(new_file_path)
                    except OSError:
                        new_file_path = f'{file_path}.{uuid.uuid4().hex[:8]}{suffix}'
                os.rename(file_path, new_file_path)
            except Exception as e:
                print(f"Warning: Could not rename file '{file_path}' to '{new_file_path}': {e}", file=sys.stderr)


def copy_tree_contents(src: str, dst: str) -> None:
    """Copy directory contents recursively, overwriting existing files."""
    if not os.path.exists(dst):
        os.makedirs(dst)
    for item in os.listdir(src):
        s = os.path.join(src, item)
        d = os.path.join(dst, item)
        if os.path.isdir(s):
            copy_tree_contents(s, d)
        else:
            shutil.copy2(s, d)


def _is_legacy_binary_file(filename: str) -> bool:
    """Return True only for cx_Freeze binary artifacts left in legacy ProgramData\\wpt."""
    lower = filename.lower()
    if lower in LEGACY_BINARY_FILENAMES or lower.endswith(LEGACY_BINARY_EXTENSIONS):
        return True
    return lower.endswith('.old') and ('.exe.' in lower or '.dll.' in lower or '.pyd.' in lower)


def _remove_or_rename_file(file_path: str) -> None:
    """Remove a file, or rename it to *.old if currently locked by a running process."""
    try:
        os.remove(file_path)
    except OSError:
        if file_path.lower().endswith('.old'):
            return
        fallback = (
            f'{file_path}.{uuid.uuid4().hex[:8]}.old' if os.path.exists(f'{file_path}.old') else f'{file_path}.old'
        )
        with contextlib.suppress(OSError):
            os.rename(file_path, fallback)


def _remove_or_rename_tree(dir_path: str) -> None:
    """Remove a directory tree, renaming locked files to *.old if removal fails."""
    try:
        shutil.rmtree(dir_path)
    except OSError:
        for root, dirs, files in os.walk(dir_path, topdown=False):
            for file in files:
                _remove_or_rename_file(os.path.join(root, file))
            for subdir in dirs:
                with contextlib.suppress(OSError):
                    os.rmdir(os.path.join(root, subdir))
        with contextlib.suppress(OSError):
            os.rmdir(dir_path)


def cleanup_legacy_install(legacy_dir: str, target_install_dir: str) -> None:
    """Remove legacy binaries from ProgramData\\wpt without touching user data or config."""
    if os.path.normpath(legacy_dir).lower() == os.path.normpath(target_install_dir).lower():
        return

    remove_from_system_path(legacy_dir)

    if not os.path.isdir(legacy_dir):
        return

    has_legacy_binaries = any(
        os.path.exists(os.path.join(legacy_dir, marker)) for marker in (EXE_NAME, f'{EXE_NAME}.old', 'lib')
    )
    if not has_legacy_binaries:
        return

    print(f"[*] Cleaning up legacy wpt binaries in '{legacy_dir}'...")
    for entry in os.listdir(legacy_dir):
        entry_path = os.path.join(legacy_dir, entry)
        if os.path.isdir(entry_path) and entry.lower() in LEGACY_BINARY_DIRS:
            _remove_or_rename_tree(entry_path)
        elif os.path.isfile(entry_path) and _is_legacy_binary_file(entry):
            _remove_or_rename_file(entry_path)


def update_pkg_list(target_dir: str) -> None:
    """Regenerate the WPT .list manifest with actual installed paths."""
    pkg_list = os.environ.get('WPT_PKG_LIST')
    if not pkg_list:
        return

    files = []
    for root, _, archives in os.walk(target_dir):
        for item in archives:
            files.append(os.path.join(root, item))

    with open(pkg_list, 'w', encoding='utf-8') as f:
        for path in sorted(files):
            f.write(f'{path}\n')


def main():
    wpt_install_dir = os.environ.get('WPT_INSTALL_DIR')
    if not wpt_install_dir:
        print('Error: WPT_INSTALL_DIR is not set.', file=sys.stderr)
        sys.exit(1)

    program_files = get_program_files_dir()
    program_data = get_program_data_dir()
    target_install_dir = os.path.join(program_files, 'wpt')
    legacy_install_dir = os.path.join(program_data, 'wpt')
    target_exe_path = os.path.join(target_install_dir, EXE_NAME)

    print(f"[*] Installing/upgrading wpt binaries in '{target_install_dir}'...")

    # 1. Clean up old backups from previous runs in both ProgramFiles and legacy ProgramData
    cleanup_old_installations(program_files)
    cleanup_old_installations(program_data)

    # 2. Relocate binary files into ProgramFiles\wpt (user data stays untouched in ProgramData\wpt)
    copied_successfully = False
    if os.path.exists(target_install_dir):
        backup_name = f'wpt.old.{uuid.uuid4().hex[:8]}'
        backup_dir = os.path.join(program_files, backup_name)
        try:
            os.rename(target_install_dir, backup_dir)
            print(f"[+] Active binaries moved to '{backup_name}' for clean replacement.")
            shutil.copytree(wpt_install_dir, target_install_dir)
            shutil.rmtree(backup_dir, ignore_errors=True)
            copied_successfully = True
        except Exception as rename_err:
            print(f'[*] Folder rename failed ({rename_err}). Falling back to in-place binary hot-swapping...')

            cleanup_old_files(target_install_dir, '.old')
            rename_files_recursively(target_install_dir, '.old')

            try:
                copy_tree_contents(wpt_install_dir, target_install_dir)
                print('[+] Binary files successfully hot-swapped in place.')
                copied_successfully = True
            except Exception as copy_err:
                print(f'Error relocating files in-place: {copy_err}', file=sys.stderr)
                sys.exit(1)
    else:
        try:
            shutil.copytree(wpt_install_dir, target_install_dir)
            copied_successfully = True
        except Exception as e:
            print(f'Error copying files: {e}', file=sys.stderr)
            sys.exit(1)

    if copied_successfully:
        # Clear the managed cache to save space
        try:
            for item in os.listdir(wpt_install_dir):
                item_path = os.path.join(wpt_install_dir, item)
                if os.path.isfile(item_path):
                    os.remove(item_path)
                elif os.path.isdir(item_path):
                    shutil.rmtree(item_path)
            print('[+] Managed cache cleared.')
        except Exception as e:
            print(f'Warning: Error clearing cache: {e}', file=sys.stderr)

    # 3. Clean up legacy pre-split binary installation from ProgramData\wpt
    cleanup_legacy_install(legacy_install_dir, target_install_dir)

    # 4. Update the WPT .list manifest with the actual installed paths
    update_pkg_list(target_install_dir)

    # 5. Register in App Paths
    success_reg = register_in_app_paths(target_exe_path, target_install_dir)
    if not success_reg:
        sys.exit(1)

    # 6. Add to system PATH
    success_path = add_to_system_path(target_install_dir)
    if not success_path:
        sys.exit(1)

    print('wpt installation completed successfully.')
    sys.exit(0)


if __name__ == '__main__':
    main()
