"""Regressionstests fuer TLS-Pruefung und TMDB-Credential-Transport."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from ripper_py import episode_matcher
from ripper_py.core import tmdb, updater


class TestTmdbAuthentication(unittest.TestCase):
    def test_read_access_token_landet_im_header_nicht_in_url(self):
        token = "eyJ" + ("a" * 90) + ".payload.signature"
        with patch.object(tmdb, "_curl_get", return_value={}) as get:
            tmdb._tmdb_get("search/movie", token, query="A & B",
                           language="de-DE")

        url = get.call_args.args[0]
        self.assertNotIn(token, url)
        self.assertNotIn("api_key", parse_qs(urlsplit(url).query))
        self.assertEqual(get.call_args.kwargs, {"auth_token": token})

    def test_legacy_v3_key_bleibt_kompatibel_und_wird_url_encoded(self):
        legacy_key = "abc&def"
        with patch.object(tmdb, "_curl_get", return_value={}) as get:
            tmdb._tmdb_get("search/tv", legacy_key, query="A & B")

        url = get.call_args.args[0]
        query = parse_qs(urlsplit(url).query)
        self.assertEqual(query["api_key"], [legacy_key])
        self.assertEqual(query["query"], ["A & B"])
        self.assertEqual(get.call_args.kwargs, {})

    def test_header_injection_wird_abgelehnt(self):
        with patch.object(tmdb, "_curl_get", return_value={}) as get:
            self.assertIsNone(tmdb._tmdb_get("movie/1", "Bearer ok\r\nX: bad"))
        get.assert_not_called()

    def test_legacy_matcher_hardcodiert_keinen_key_und_nutzt_core_transport(self):
        with patch.object(episode_matcher, "TMDB_API_KEY", "safe-token"), \
             patch.object(episode_matcher._tmdb, "search_tv",
                          return_value={"id": 7, "name": "Serie"}) as search:
            self.assertEqual(episode_matcher.search_series("Serie"), 7)

        search.assert_called_once_with("safe-token", "Serie")

    def test_legacy_matcher_verwirft_header_injection(self):
        with patch.object(episode_matcher, "TMDB_API_KEY", "ok\r\nX: bad"), \
             patch.object(episode_matcher._tmdb, "search_tv") as search:
            self.assertIsNone(episode_matcher.search_series("Serie"))
        search.assert_not_called()


class TestCurlTlsVerification(unittest.TestCase):
    def test_tmdb_curl_deaktiviert_tls_pruefung_nicht(self):
        completed = SimpleNamespace(returncode=0, stdout="{}", stderr="")
        with (patch.object(tmdb.Path, "exists", return_value=True),
              patch.object(tmdb.subprocess, "run", return_value=completed) as run):
            self.assertEqual(tmdb._curl_get("https://example.invalid", auth_token="tok"), {})

        cmd = run.call_args.args[0]
        self.assertNotIn("-k", cmd)
        self.assertNotIn("--insecure", cmd)
        self.assertIn("Authorization: Bearer tok", cmd)

    def test_tmdb_curl_weist_header_injection_auch_direkt_ab(self):
        with patch.object(tmdb.subprocess, "run") as run:
            self.assertIsNone(tmdb._curl_get("https://example.invalid",
                                             auth_token="ok\r\nX: bad"))
        run.assert_not_called()

    def test_updater_curl_deaktiviert_tls_pruefung_nicht(self):
        completed = SimpleNamespace(returncode=0, stdout="{}", stderr="")
        with (patch.object(updater.Path, "exists", return_value=True),
              patch.object(updater.subprocess, "run", return_value=completed) as run):
            self.assertEqual(updater._curl_get("https://example.invalid"),
                             (True, "{}"))

        cmd = run.call_args.args[0]
        self.assertNotIn("-k", cmd)
        self.assertNotIn("--insecure", cmd)

    def test_updater_ohne_echtes_repository_bleibt_offline(self):
        delivered = []
        with patch.object(updater, "GITHUB_API", ""), \
             patch.object(updater, "_curl_get") as get:
            thread = updater.check_update(
                lambda has, version, url: delivered.append(
                    (has, version, url)))
            thread.join(timeout=2)
        get.assert_not_called()
        self.assertEqual(delivered, [(False, updater.APP_VERSION, "")])

    def test_updater_akzeptiert_nur_konkreten_github_release_endpoint(self):
        self.assertEqual(
            updater.GITHUB_API,
            "https://api.github.com/repos/Dedsec-Art/Ultra/releases/latest")
        self.assertTrue(updater._valid_release_api(updater.GITHUB_API))
        self.assertTrue(updater._valid_release_api(
            "https://api.github.com/repos/acme/ultra/releases/latest"))
        self.assertFalse(updater._valid_release_api(
            "https://api.github.com/repos/owner/bluray-ripper/releases/latest"))
        self.assertFalse(updater._valid_release_api(
            "http://api.github.com/repos/acme/ultra/releases/latest"))
        self.assertFalse(updater._valid_release_api(
            "https://evil.invalid/repos/acme/ultra/releases/latest"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
