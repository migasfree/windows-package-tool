import os
import shutil
import tempfile

import pytest

from wpt.config import Config, _get_package_conf_dir


class TestConfigOrigins:
    @pytest.fixture
    def temp_config_dir(self):
        # Create a temp directory for configuration files
        temp_dir = tempfile.mkdtemp()
        yield temp_dir
        shutil.rmtree(temp_dir)

    def test_default_origins(self, temp_config_dir):
        # No config files exist, should fall back to defaults
        main_config = os.path.join(temp_config_dir, 'wpt.conf')
        conf_d = os.path.join(temp_config_dir, 'conf.d')

        config = Config(main_config, conf_d)

        # Default keys should have 'default' origin
        assert config.origins[('logging', 'level')] == 'default'
        assert config.origins[('ssl', 'verify')] == 'default'
        assert config.loaded_files == []

    def test_main_config_origins(self, temp_config_dir):
        main_config = os.path.join(temp_config_dir, 'wpt.conf')
        conf_d = os.path.join(temp_config_dir, 'conf.d')

        # Write main config file
        with open(main_config, 'w', encoding='utf-8') as f:
            f.write('[logging]\nlevel = DEBUG\n\n[custom]\nsome_key = value\n')

        config = Config(main_config, conf_d)

        # Modified and new keys should point to main_config path
        assert config.get('logging', 'level') == 'DEBUG'
        assert config.origins[('logging', 'level')] == main_config
        assert config.origins[('custom', 'some_key')] == main_config
        # Unmodified keys should remain 'default'
        assert config.origins[('ssl', 'verify')] == 'default'
        assert config.loaded_files == [main_config]

    def test_conf_d_override_origins(self, temp_config_dir):
        main_config = os.path.join(temp_config_dir, 'wpt.conf')
        conf_d = os.path.join(temp_config_dir, 'conf.d')
        os.makedirs(conf_d)

        # Write main config file
        with open(main_config, 'w', encoding='utf-8') as f:
            f.write('[logging]\nlevel = DEBUG\n')

        # Write override in conf.d
        override_file = os.path.join(conf_d, '01-test.conf')
        with open(override_file, 'w', encoding='utf-8') as f:
            f.write('[logging]\nlevel = WARNING\n[ssl]\nverify = false\n')

        config = Config(main_config, conf_d)

        assert config.get('logging', 'level') == 'WARNING'
        assert config.get('ssl', 'verify') == 'false'
        # Check origins reflect the latest file that overrode them
        assert config.origins[('logging', 'level')] == override_file
        assert config.origins[('ssl', 'verify')] == override_file
        assert config.loaded_files == [main_config, override_file]

    def test_malformed_config_raises_value_error(self, temp_config_dir):
        main_config = os.path.join(temp_config_dir, 'wpt.conf')
        conf_d = os.path.join(temp_config_dir, 'conf.d')

        with open(main_config, 'w', encoding='utf-8') as f:
            f.write('not_an_ini_section_header = value\n')

        with pytest.raises(ValueError, match='Failed to parse configuration file'):
            Config(main_config, conf_d)

    def test_invalid_gpg_verify_raises_value_error(self, temp_config_dir):
        main_config = os.path.join(temp_config_dir, 'wpt.conf')
        conf_d = os.path.join(temp_config_dir, 'conf.d')

        with open(main_config, 'w', encoding='utf-8') as f:
            f.write('[gpg]\nverify = requierd\n')

        config = Config(main_config, conf_d)
        with pytest.raises(ValueError, match=r'Invalid gpg\.verify value'):
            _ = config.gpg_verify

    def test_percent_values_not_interpolated(self, temp_config_dir):
        main_config = os.path.join(temp_config_dir, 'wpt.conf')
        conf_d = os.path.join(temp_config_dir, 'conf.d')

        with open(main_config, 'w', encoding='utf-8') as f:
            f.write('[ssl]\nverify = %PROGRAMDATA%\\certs\\ca%20root.pem\n')

        config = Config(main_config, conf_d)
        assert config.get('ssl', 'verify') == r'%PROGRAMDATA%\certs\ca%20root.pem'


class TestConfigSslVerify:
    @pytest.fixture
    def temp_config_dir(self):
        temp_dir = tempfile.mkdtemp()
        yield temp_dir
        shutil.rmtree(temp_dir)

    def test_ssl_verify_existing_file(self, temp_config_dir):
        main_config = os.path.join(temp_config_dir, 'wpt.conf')
        conf_d = os.path.join(temp_config_dir, 'conf.d')

        # Create a real certificate file
        cert_file = os.path.join(temp_config_dir, 'cert.crt')
        with open(cert_file, 'w') as f:
            f.write('dummy cert')

        with open(main_config, 'w', encoding='utf-8') as f:
            f.write(f'[ssl]\nverify = {cert_file}\n')

        config = Config(main_config, conf_d)
        assert config.ssl_verify == cert_file

    def test_ssl_verify_missing_file_warning(self, temp_config_dir, mocker):
        main_config = os.path.join(temp_config_dir, 'wpt.conf')
        conf_d = os.path.join(temp_config_dir, 'conf.d')
        missing_cert = os.path.join(temp_config_dir, 'missing.crt')

        with open(main_config, 'w', encoding='utf-8') as f:
            f.write(f'[ssl]\nverify = {missing_cert}\n')

        mock_logger = mocker.patch('logging.Logger.warning')

        config = Config(main_config, conf_d)
        assert config.ssl_verify is True

        mock_logger.assert_called_once()
        args, _ = mock_logger.call_args
        assert any('missing.crt' in str(arg) for arg in args)


class TestPackageConfDir:
    def test_unfrozen_conf_dir(self, mocker):
        mocker.patch('sys.frozen', False, create=True)
        expected = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'conf')
        assert _get_package_conf_dir() == expected

    def test_frozen_conf_dir_uses_executable_parent(self, mocker, tmp_path):
        exe_path = tmp_path / 'Program Files' / 'wpt' / 'wpt.exe'
        mocker.patch('sys.frozen', True, create=True)
        mocker.patch('sys.executable', str(exe_path))
        assert _get_package_conf_dir() == str(exe_path.parent / 'conf')
