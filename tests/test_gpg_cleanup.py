import json
from unittest.mock import MagicMock, patch

import pytest

from wpt.package_manager import PackageManager


@pytest.fixture
def pms():
    p = PackageManager()
    p.config = MagicMock()
    p.config.gpg_verify = 'required'
    p.quiet = True
    return p


class TestGPGCleanup:
    @patch('wpt.package_manager.repository.requests.get')
    @patch('wpt.package_manager.repository.verify_signature')
    @patch('wpt.package_manager.repository.os.unlink')
    @patch('wpt.package_manager.repository.os.path.exists', return_value=True)
    @patch('wpt.package_manager.repository.check_app_dirs')
    def test_gpg_cleanup_on_success(self, mock_check, mock_exists, mock_unlink, mock_verify, mock_get, pms):
        # Mock responses
        mock_repo_resp = MagicMock()
        mock_repo_resp.text = json.dumps({'pkg': {'1.0': {'metadata': {}}}})
        mock_repo_resp.content = mock_repo_resp.text.encode('utf-8')
        mock_repo_resp.status_code = 200

        mock_sig_resp = MagicMock()
        mock_sig_resp.text = 'signature'
        mock_sig_resp.content = b'signature'
        mock_sig_resp.status_code = 200

        mock_get.side_effect = [mock_repo_resp, mock_sig_resp]
        mock_verify.return_value = True

        pms.get_repository_sources = MagicMock(return_value=['http://test.repo stable main'])

        with patch('builtins.open', MagicMock()), patch('json.dump'):
            pms.update_local_repo_info(regenerate=True)

        # verify_signature called once
        assert mock_verify.called
        # unlink called twice (json and sig)
        assert mock_unlink.call_count == 2

    @patch('wpt.package_manager.repository.requests.get')
    @patch('wpt.package_manager.repository.verify_signature')
    @patch('wpt.package_manager.repository.os.unlink')
    @patch('wpt.package_manager.repository.os.path.exists', return_value=True)
    @patch('wpt.package_manager.repository.check_app_dirs')
    def test_gpg_cleanup_on_failure(self, mock_check, mock_exists, mock_unlink, mock_verify, mock_get, pms):
        # Mock responses
        mock_repo_resp = MagicMock()
        mock_repo_resp.text = json.dumps({'pkg': {'1.0': {'metadata': {}}}})
        mock_repo_resp.content = mock_repo_resp.text.encode('utf-8')
        mock_repo_resp.status_code = 200

        mock_sig_resp = MagicMock()
        mock_sig_resp.text = 'signature'
        mock_sig_resp.content = b'signature'
        mock_sig_resp.status_code = 200

        mock_get.side_effect = [mock_repo_resp, mock_sig_resp]
        mock_verify.return_value = False  # Verification fails

        pms.get_repository_sources = MagicMock(return_value=['http://test.repo stable main'])

        with patch('builtins.open', MagicMock()), patch('json.dump'):
            pms.update_local_repo_info(regenerate=True)

        # verify_signature called once
        assert mock_verify.called
        # unlink should still be called twice
        assert mock_unlink.call_count == 2

    @patch('wpt.package_manager.repository.requests.get')
    @patch('wpt.package_manager.repository.verify_signature')
    @patch('wpt.package_manager.repository.os.unlink')
    @patch('wpt.package_manager.repository.os.path.exists', return_value=True)
    @patch('wpt.package_manager.repository.check_app_dirs')
    def test_gpg_cleanup_on_exception(self, mock_check, mock_exists, mock_unlink, mock_verify, mock_get, pms):
        # Mock responses
        mock_repo_resp = MagicMock()
        mock_repo_resp.text = json.dumps({'pkg': {'1.0': {'metadata': {}}}})
        mock_repo_resp.content = mock_repo_resp.text.encode('utf-8')
        mock_repo_resp.status_code = 200

        mock_sig_resp = MagicMock()
        mock_sig_resp.text = 'signature'
        mock_sig_resp.content = b'signature'
        mock_sig_resp.status_code = 200

        mock_get.side_effect = [mock_repo_resp, mock_sig_resp]
        mock_verify.side_effect = Exception('Unexpected error')

        pms.get_repository_sources = MagicMock(return_value=['http://test.repo stable main'])

        with (
            patch('builtins.open', MagicMock()),
            patch('json.dump'),
            pytest.raises(Exception, match='Unexpected error'),
        ):
            pms.update_local_repo_info(regenerate=True)

        # unlink should be called even if verify_signature raised an exception
        assert mock_unlink.call_count == 2


class TestGpgHardening:
    def test_verify_signature_uses_isolated_homedir_and_requires_validsig(self, mocker, tmp_path):
        from wpt import gpg

        mocker.patch('wpt.gpg.PMS_KEYS_PATH', str(tmp_path / 'keys'))
        mock_run = mocker.patch('wpt.gpg.subprocess.run')
        mock_run.return_value.stdout = '[GNUPG:] VALIDSIG ABCDEF123456\n'
        mock_run.return_value.stderr = ''

        assert gpg.verify_signature('/tmp/packages.json', '/tmp/packages.json.sig') is True
        cmd = mock_run.call_args[0][0]
        assert '--homedir' in cmd
        assert str(tmp_path / 'keys') in cmd
        assert '--status-fd' in cmd
        assert '--' in cmd

        # Even if gpg exits 0, without VALIDSIG status line verification must return False
        mock_run.return_value.stdout = '[GNUPG:] ERRSIG ABCDEF123456\n'
        assert gpg.verify_signature('/tmp/packages.json', '/tmp/packages.json.sig') is False

    def test_optional_mode_rejects_invalid_signature_even_without_trusted_keys(self, mocker):
        p = PackageManager()
        p.config = MagicMock()
        p.config.gpg_verify = 'optional'
        p.quiet = True

        mocker.patch('wpt.package_manager.repository.check_app_dirs')
        mocker.patch('wpt.package_manager.repository.has_trusted_keys', return_value=False)
        mocker.patch('wpt.package_manager.repository.is_gpg_available', return_value=True)
        mocker.patch('wpt.package_manager.repository.verify_signature', return_value=False)
        mocker.patch('wpt.package_manager.repository.write_json_atomic')
        mocker.patch.object(p, 'get_repository_sources', return_value=['http://test.repo pms'])

        mock_repo_resp = MagicMock(status_code=200, text=json.dumps({'pkg': {'1.0': {'metadata': {}}}}))
        mock_repo_resp.content = mock_repo_resp.text.encode('utf-8')
        mock_sig_resp = MagicMock(status_code=200, content=b'bad-sig')
        mocker.patch('wpt.package_manager.repository.requests.get', side_effect=[mock_repo_resp, mock_sig_resp])

        info = p.update_local_repo_info(regenerate=True)
        assert info == {}

    def test_optional_mode_rejects_missing_sig_when_trusted_keys_exist(self, mocker):
        p = PackageManager()
        p.config = MagicMock()
        p.config.gpg_verify = 'optional'
        p.quiet = True

        mocker.patch('wpt.package_manager.repository.check_app_dirs')
        mocker.patch('wpt.package_manager.repository.has_trusted_keys', return_value=True)
        mocker.patch('wpt.package_manager.repository.is_gpg_available', return_value=True)
        mocker.patch('wpt.package_manager.repository.write_json_atomic')
        mocker.patch.object(p, 'get_repository_sources', return_value=['http://test.repo pms'])

        mock_repo_resp = MagicMock(status_code=200, text=json.dumps({'pkg': {'1.0': {'metadata': {}}}}))
        mock_repo_resp.content = mock_repo_resp.text.encode('utf-8')
        mock_sig_resp = MagicMock(status_code=404, content=b'')
        mocker.patch('wpt.package_manager.repository.requests.get', side_effect=[mock_repo_resp, mock_sig_resp])

        info = p.update_local_repo_info(regenerate=True)
        assert info == {}

    def test_optional_mode_allows_bootstrap_without_gpg_or_trusted_keys(self, mocker):
        p = PackageManager()
        p.config = MagicMock()
        p.config.gpg_verify = 'optional'
        p.quiet = True

        mocker.patch('wpt.package_manager.repository.check_app_dirs')
        mocker.patch('wpt.package_manager.repository.has_trusted_keys', return_value=False)
        mocker.patch('wpt.package_manager.repository.is_gpg_available', return_value=False)
        mocker.patch('wpt.package_manager.repository.write_json_atomic')
        mocker.patch.object(p, 'get_repository_sources', return_value=['http://test.repo pms'])

        mock_repo_resp = MagicMock(status_code=200, text=json.dumps({'pkg': {'1.0': {'metadata': {}}}}))
        mock_repo_resp.content = mock_repo_resp.text.encode('utf-8')
        mock_get = mocker.patch('wpt.package_manager.repository.requests.get', return_value=mock_repo_resp)

        info = p.update_local_repo_info(regenerate=True)
        assert 'pkg' in info
        assert mock_get.call_count == 1
