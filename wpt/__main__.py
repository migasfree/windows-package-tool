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

import argparse
import sys

import requests
from rich.console import Console

from wpt import __version__, exit_codes, gpg
from wpt.logging import configure_logging, logger
from wpt.package_manager import PackageManager
from wpt.settings import PROGRAM, PROGRAM_DESC
from wpt.utils import ensure_single_instance, is_admin

console = Console()
LOCKED_COMMANDS = {'install', 'remove', 'update', 'upgrade', 'clean', 'import-key'}
ADMIN_COMMANDS = {'install', 'remove', 'update', 'upgrade', 'clean', 'import-key'}


def parse_args(argv) -> argparse.Namespace:
    # Define the command-line interface
    parser = argparse.ArgumentParser(prog='wpt', description=PROGRAM_DESC)

    parser.add_argument('-q', '--quiet', action='store_true', help='perform operations with minimal (or null) output')
    parser.add_argument('-d', '--debug', action='store_true', help='enable debug output to console')
    parser.add_argument('-y', '--assume-yes', action='store_true', help='automatic yes to prompts')
    parser.add_argument('--no-check-certificate', action='store_true', help="don't validate the server's certificate")
    parser.add_argument('--ca-cert', help='path to CA certificate to verify peer against')
    parser.add_argument(
        '-v', '--version', action='version', version=f'%(prog)s {__version__}', help='show program version and exit'
    )

    subparsers = parser.add_subparsers(dest='command')

    # Install command
    install_parser = subparsers.add_parser('install', help='install packages to system')
    install_parser.add_argument('package', nargs='+', help='the name of the package to install')

    # Remove command
    remove_parser = subparsers.add_parser('remove', help='remove packages from system')
    remove_parser.add_argument('package', nargs='+', help='the name of the package to remove')
    remove_parser.add_argument(
        '-f', '--force', action='store_true', help='forces remove package without check dependencies'
    )

    # List command
    list_parser = subparsers.add_parser('list', help='list installed packages')
    list_parser.add_argument('-a', '--all', action='store_true', help='list all packages')
    list_parser.add_argument('-s', '--summary', action='store_true', help='display a summary of the packages')

    # Search command
    search_parser = subparsers.add_parser('search', help='searchs in available packages')
    search_parser.add_argument('query', nargs='?', default='*', help='the search query')
    search_parser.add_argument('-s', '--summary', action='store_true', help='display a summary of the packages')

    # Upgrade command
    subparsers.add_parser('upgrade', help='upgrades installed packages in system')

    # Update command
    subparsers.add_parser('update', help='reads online repositories and updates local one')

    # Build command
    build_parser = subparsers.add_parser('build', help='creates a PMS package')
    build_parser.add_argument('directory', help='the directory containing package files')

    # Clean command
    subparsers.add_parser('clean', help='cleans PMS cache')

    # Status command
    status_parser = subparsers.add_parser('status', help='returns package status')
    status_parser.add_argument('package', help='the name of the package to check the status of')
    status_parser.add_argument(
        '-i',
        '--is-installed',
        action='store_true',
        help='return exit code indicating if the package is installed or not',
    )

    # Info command
    info_parser = subparsers.add_parser('info', help='show detailed package information')
    info_parser.add_argument('package', help='the name of the package')

    # Download command
    download_parser = subparsers.add_parser('download', help='download package file')
    download_parser.add_argument('package', help='the name of the package')
    download_parser.add_argument('-o', '--output', help='destination directory')

    # Import-key command
    import_key_parser = subparsers.add_parser('import-key', help='import repository GPG key')
    import_key_parser.add_argument('keyfile', help='path to public key file')

    # Files command
    files_parser = subparsers.add_parser('files', help='list files installed by a package')
    files_parser.add_argument('package', help='the name of the package')

    # Config command
    subparsers.add_parser('config', help='show configuration information')

    if len(argv) < 1:
        parser.print_help()
        sys.exit()

    return parser.parse_args(argv)


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]

    args = parse_args(argv)
    configure_logging(quiet=args.quiet, debug=args.debug)
    logger.debug('Executing command: %s', args.command)

    if hasattr(args, 'quiet') and not args.quiet:
        console.print(f'[bold]{PROGRAM}[/bold] {__version__}\n')

    if args.command in ADMIN_COMMANDS and not is_admin():
        console.print('[error]This command requires administrator privileges.[/error]')
        sys.exit(exit_codes.PERM)

    if args.command in LOCKED_COMMANDS:
        ensure_single_instance()

    if args.ca_cert:
        verify = args.ca_cert
    elif args.no_check_certificate:
        verify = False
    else:
        verify = None
    pms = PackageManager(args.quiet, args.assume_yes, verify=verify)

    # Call the appropriate function based on the command
    try:
        if args.command == 'install':
            for package in args.package:
                if '=' in package:
                    name, version = package.split('=')
                    pms.install_package(name, version)
                else:
                    pms.install_package(package)
        elif args.command == 'remove':
            for package in args.package:
                pms.remove_package(package, args.force)
        elif args.command == 'list':
            pms.list_installed_packages(args.all, args.summary)
        elif args.command == 'search':
            pms.search_packages(args.query, args.summary)
        elif args.command == 'update':
            pms.update_local_repo_info(regenerate=True)
        elif args.command == 'upgrade':
            pms.upgrade()
        elif args.command == 'status':
            pms.status(args.package, args.is_installed)
        elif args.command == 'clean':
            pms.clean()
        elif args.command == 'build':
            pms.build(args.directory)
        elif args.command == 'info':
            pms.show_info(args.package)
        elif args.command == 'files':
            pms.list_package_files(args.package)
        elif args.command == 'download':
            pms.download(args.package, args.output)
        elif args.command == 'import-key' and not gpg.import_key(args.keyfile):
            if pms.config.gpg_verify == 'required':
                raise RuntimeError('Failed to import GPG key')
            else:
                logger.warning('Failed to import GPG key (ignored as GPG verification is optional/disabled)')
        elif args.command == 'config':
            pms.show_config()
    except requests.exceptions.RequestException as e:
        console.print(f'[error]Connection error: {e}[/error]')
        if 'ssl' in str(e).lower() or 'cert' in str(e).lower():
            console.print('[warning]Tip: You can use --no-check-certificate to bypass SSL validation.[/warning]')
        sys.exit(exit_codes.FAILURE)
    except (ValueError, KeyError, RuntimeError, FileNotFoundError) as e:
        console.print(f'[error]{e}[/error]')
        if isinstance(e, (FileNotFoundError, KeyError)):
            sys.exit(exit_codes.NOT_FOUND)
        elif isinstance(e, RuntimeError) and 'cancelled' in str(e).lower():
            sys.exit(exit_codes.CANCELED)
        else:
            sys.exit(exit_codes.FAILURE)


if __name__ == '__main__':
    main()
