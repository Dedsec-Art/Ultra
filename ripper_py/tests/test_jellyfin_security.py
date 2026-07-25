"""Regression tests for secret-safe Jellyfin requests."""
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from ripper_py.core import jellyfin


class _Requests:
    def __init__(self, status=204, error=None):
        self.status = status
        self.error = error
        self.calls = []

    def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if self.error is not None:
            raise self.error
        return SimpleNamespace(status_code=self.status)


class TestJellyfinTransportSecurity(unittest.TestCase):
    def test_alle_oeffentlichen_helfer_sind_bei_fremdobjekten_fail_closed(self):
        class _Explodes:
            def __str__(self):
                raise RuntimeError("no str")

            def __bool__(self):
                raise RuntimeError("no bool")

            def __iter__(self):
                raise RuntimeError("no iter")

        bad = _Explodes()
        self.assertEqual(jellyfin.normalize_base_url(bad), "")
        self.assertIsInstance(jellyfin.build_refresh_url(bad, bad), str)
        self.assertIsInstance(jellyfin.build_media_updated_url(bad, bad), str)
        self.assertEqual(jellyfin.build_media_updated_payload(bad, bad),
                         {"Updates": []})
        self.assertEqual(jellyfin.parse_path_map(bad), [])
        self.assertEqual(jellyfin.map_local_path(bad, bad), "")

    def test_beliebige_url_eingabe_wirft_nicht(self):
        ok, message = jellyfin.trigger(object(), "x")

        self.assertFalse(ok)
        self.assertEqual(message, "Keine Jellyfin-URL konfiguriert")

    def test_key_nur_im_header_und_redirects_deaktiviert(self):
        fake = _Requests(status=204)
        with patch.dict(sys.modules, {"requests": fake}):
            ok, _message = jellyfin.trigger(
                "http://media.local:8096/", "TOP-SECRET")

        self.assertTrue(ok)
        self.assertEqual(len(fake.calls), 1)
        url, kwargs = fake.calls[0]
        self.assertEqual(url, "http://media.local:8096/Library/Refresh")
        self.assertNotIn("TOP-SECRET", url)
        self.assertEqual(kwargs["headers"], {"X-Emby-Token": "TOP-SECRET"})
        self.assertIs(kwargs["allow_redirects"], False)

    def test_targeted_request_nutzt_denselben_sicheren_transport(self):
        fake = _Requests(status=200)
        with patch.dict(sys.modules, {"requests": fake}):
            ok, _message = jellyfin.trigger(
                "https://media.local", "KEY", mode="targeted",
                paths=[r"D:\Serien\Folge.mkv"],
                path_map=r"D:\Serien=>/media/series")

        self.assertTrue(ok)
        url, kwargs = fake.calls[0]
        self.assertEqual(url,
                         "https://media.local/Library/Media/Updated")
        self.assertEqual(kwargs["headers"]["X-Emby-Token"], "KEY")
        self.assertIs(kwargs["allow_redirects"], False)
        self.assertEqual(kwargs["json"]["Updates"][0]["Path"],
                         "/media/series/Folge.mkv")

    def test_redirect_wird_nicht_als_erfolg_akzeptiert(self):
        fake = _Requests(status=302)
        with patch.dict(sys.modules, {"requests": fake}):
            ok, message = jellyfin.trigger(
                "https://media.local", "SECRET")
        self.assertFalse(ok)
        self.assertIn("Redirect", message)
        self.assertNotIn("SECRET", message)

    def test_exception_text_mit_secret_wird_nicht_weitergereicht(self):
        fake = _Requests(error=RuntimeError(
            "failed https://media.local/Library/Refresh?api_key=LEAK-ME"))
        with patch.dict(sys.modules, {"requests": fake}):
            ok, message = jellyfin.trigger(
                "https://media.local", "LEAK-ME")
        self.assertFalse(ok)
        self.assertNotIn("LEAK-ME", message)
        self.assertNotIn("api_key", message)


if __name__ == "__main__":
    unittest.main(verbosity=2)
