import json
import os
import unittest
import urllib.parse
from unittest.mock import patch

import web_app


class FakeResponse:
    def __init__(self, value):
        self.value = json.dumps(value).encode("utf-8")
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self, limit=-1):
        return self.value[:limit]


class WikipediaReaderTests(unittest.TestCase):
    def test_root_wikipedia_hosts_use_english_api_and_search(self):
        payload = {"query": {"search": [{"title": "Floppa", "snippet": "A caracal."}]}}
        for url in (
            "https://wikipedia.org/?search=Floppa",
            "https://www.wikipedia.org/?search=Floppa",
        ):
            with self.subTest(url=url), patch.object(web_app, "_wikipedia_api", return_value=payload) as api:
                html = web_app.fetch_wikipedia_reader(url)
                self.assertIn("Floppa", html)
                self.assertIn("Search results", html)
                self.assertEqual(api.call_args.args[0], "en")
                self.assertEqual(api.call_args.args[1]["srsearch"], "Floppa")

    def test_article_route_uses_language_subdomain_and_extracts(self):
        payload = {"query": {"pages": [{"title": "Sputnik 1", "extract": "First artificial satellite."}]}}
        with patch.object(web_app, "_wikipedia_api", return_value=payload) as api:
            html = web_app.fetch_wikipedia_reader("https://en.wikipedia.org/wiki/Sputnik_1")
        self.assertIn("First artificial satellite.", html)
        self.assertEqual(api.call_args.args[0], "en")
        self.assertEqual(api.call_args.args[1]["titles"], "Sputnik 1")

    def test_russian_wikipedia_keeps_russian_api_host(self):
        payload = {"query": {"search": [{"title": "Космос", "snippet": "Поиск."}]}}
        with patch.object(web_app, "_wikipedia_api", return_value=payload) as api:
            html = web_app.fetch_wikipedia_reader("https://ru.wikipedia.org/?search=Космос")
        self.assertIn("Космос", html)
        self.assertEqual(api.call_args.args[0], "ru")

    def test_reader_escapes_api_html_and_includes_theme_hook(self):
        payload = {"query": {"search": [{"title": "<script>alert(1)</script>", "snippet": "<b>safe?</b>"}]}}
        with patch.object(web_app, "_wikipedia_api", return_value=payload):
            html = web_app.fetch_wikipedia_reader("https://en.wikipedia.org/?search=escape")
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("sos-viewer-theme", html)

    def test_reader_overrides_fixed_viewer_height_and_allows_article_scrolling(self):
        payload = {"query": {"pages": [{"title": "Long article", "extract": "Paragraph one\\n\\nParagraph two"}]}}
        with patch.object(web_app, "_wikipedia_api", return_value=payload):
            html = web_app.fetch_wikipedia_reader("https://en.wikipedia.org/wiki/Long_article")
        self.assertIn("height:auto!important", html)
        self.assertIn("overflow:auto!important", html)
        self.assertIn("Paragraph two", html)


class ViewerProxyTabTests(unittest.TestCase):
    def test_injected_shim_marks_each_iframe_tab_and_strips_marker_from_remote_url(self):
        page = b"<!doctype html><html><head></head><body>ok</body></html>"
        tab1 = web_app.inject_shim(page, "https://en.wikipedia.org", "/wiki/One", "sid_12345678", "1").decode()
        tab2 = web_app.inject_shim(page, "https://en.wikipedia.org", "/wiki/Two", "sid_12345678", "2").decode()
        self.assertIn('u.searchParams.set("__sos_tab",T)', tab1)
        self.assertIn('remote.searchParams.delete("__sos_tab")', tab1)
        self.assertIn('T="1"', tab1)
        self.assertIn('T="2"', tab2)
        self.assertIn('location.href=proxy(u.href,true)', tab2)

    def test_per_tab_signed_site_cookies_are_independent(self):
        cookie1 = web_app.make_site_cookie("https://example.com", "sid_12345678", "1")
        cookie2 = web_app.make_site_cookie("https://wikipedia.org", "sid_12345678", "2")
        header = "sos_site_1=" + cookie1 + "; sos_site_2=" + cookie2
        self.assertEqual(web_app.read_site_cookie(header, "1"), ("https://example.com", "sid_12345678"))
        self.assertEqual(web_app.read_site_cookie(header, "2"), ("https://wikipedia.org", "sid_12345678"))


class GeminiFloppaTests(unittest.TestCase):
    def test_api_key_is_required_and_model_defaults_to_current_flash(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}, clear=False):
            with self.assertRaisesRegex(RuntimeError, "GEMINI_API_KEY"):
                web_app.gemini_floppa_reply([{"role": "user", "text": "Hi"}], "eng")

    def test_interactions_rest_request_and_steps_response(self):
        response_data = {
            "steps": [
                {"type": "thought", "content": [{"type": "text", "text": "hidden"}]},
                {"type": "model_output", "content": [{"type": "text", "text": "Hello from Floppa!"}]},
            ]
        }
        captured = {}
        def fake_urlopen(request, timeout=0):
            captured["url"] = request.full_url
            captured["method"] = request.get_method()
            captured["headers"] = {key.lower(): value for key, value in request.header_items()}
            captured["body"] = json.loads(request.data.decode("utf-8"))
            captured["timeout"] = timeout
            return FakeResponse(response_data)

        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-secret", "GEMINI_MODEL": ""}, clear=False), \
             patch.object(web_app.urllib.request, "urlopen", side_effect=fake_urlopen):
            result = web_app.gemini_floppa_reply([{"role": "user", "text": "Say hello"}], "eng")

        self.assertEqual(result, "Hello from Floppa!")
        self.assertEqual(captured["url"], "https://generativelanguage.googleapis.com/v1beta/interactions")
        self.assertEqual(captured["method"], "POST")
        self.assertEqual(captured["headers"]["x-goog-api-key"], "test-secret")
        self.assertEqual(captured["body"]["model"], "gemini-3.8-flash")
        self.assertIn("English", captured["body"]["input"])
        self.assertEqual(captured["timeout"], 30)

    def test_api_key_is_not_in_client_assets_or_status_response(self):
        from pathlib import Path
        root = Path(__file__).resolve().parents[1]
        for file in (root / "static" / "app.js", root / "static" / "index.html"):
            self.assertNotIn("test-secret", file.read_text(encoding="utf-8"))
        source = (root / "web_app.py").read_text(encoding="utf-8")
        self.assertIn('bool(os.environ.get("GEMINI_API_KEY", "").strip())', source)
        self.assertNotIn('"key": os.environ.get("GEMINI_API_KEY")', source)


if __name__ == "__main__":
    unittest.main(verbosity=2)
