import json
import os
import re
import shutil
import subprocess
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

import web_app
import youtube_browser as yb
from FakeOs import FakeOS, HOME_URL, YT_DIRECTORY_URL, resolve_browser_input

def norm(url):
    """Python encodes spaces as '+', JavaScript as '%20'; servers treat both the same."""
    return url.replace("+", "%20")


CASES = [
    ("", HOME_URL),
    ("wikipedia", "https://en.wikipedia.org/"),
    ("Wikipedia", "https://en.wikipedia.org/"),
    ("wiki Sputnik 1", "https://en.wikipedia.org/w/index.php?search=Sputnik%201"),
    ("example.com", "https://example.com"),
    ("example.com/a?b=1", "https://example.com/a?b=1"),
    ("https://example.com/x", "https://example.com/x"),
    ("github", "https://github.com/"),
    ("youtube", YT_DIRECTORY_URL),
    ("dQw4w9WgXcQ", "https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
    # an ordinary 11-letter word is a search, not a video ID
    ("programming", "https://html.duckduckgo.com/html/?q=programming"),
    ("cats", "https://html.duckduckgo.com/html/?q=cats"),
    ("example.com cats", "https://html.duckduckgo.com/html/?q=example.com%20cats"),
    ("рецепт борща", "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote_plus("рецепт борща")),
]


class ResolverTests(unittest.TestCase):
    def test_python_resolver(self):
        for text, expected in CASES:
            with self.subTest(text=text):
                self.assertEqual(norm(resolve_browser_input(text)), norm(expected))

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_javascript_resolver_matches_python(self):
        with open(os.path.join(os.path.dirname(__file__), "..", "static", "app.js"), encoding="utf-8") as fh:
            src = fh.read()
        a = src.index("  const HOME_URL"); b = src.index("  function displayUrl")
        script = (src[a:b] + "\nconst cases = " + json.dumps([c[0] for c in CASES], ensure_ascii=False) +
                  ";\nconsole.log(JSON.stringify(cases.map(resolveBrowserInput)));")
        out = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout
        js = json.loads(out)
        for (text, expected), got in zip(CASES, js):
            if text == "":
                continue          # JS returns "" (nothing to open); Python opens the start page
            with self.subTest(text=text):
                self.assertEqual(norm(got), norm(expected))


class CommandTests(unittest.TestCase):
    def setUp(self):
        self.os = FakeOS()
        self.os.locked = False
        self.os.connected = True

    def test_browse_without_arguments_opens_start_page(self):
        r = self.os.execute("browse")
        self.assertEqual((r["action"], r["url"]), ("open_url", HOME_URL))

    def test_browse_accepts_plain_words_and_domains(self):
        self.assertEqual(self.os.execute("browse example.com")["url"], "https://example.com")
        self.assertIn("duckduckgo", self.os.execute("browse best borscht recipe")["url"])
        self.assertEqual(self.os.execute("open wikipedia")["url"], "https://en.wikipedia.org/")

    def test_browse_requires_connection(self):
        self.os.connected = False
        self.assertIsNone(self.os.execute("browse wikipedia")["action"])

    def test_yt_lists_channel_names_and_opens_directory(self):
        r = self.os.execute("yt")
        self.assertEqual(r["url"], YT_DIRECTORY_URL)
        for ch in yb.FEATURED_CHANNELS:
            self.assertIn(ch["title"], r["output"])

    def test_yt_with_a_featured_name_opens_that_channel(self):
        r = self.os.execute("yt abylit")
        self.assertTrue(r["url"].endswith("&q=Abylit"))

    def test_music_command_opens_music_tab_and_specific_groups(self):
        result = self.os.execute("music")
        self.assertEqual(result["action"], "open_url")
        self.assertIn("sos_channels=1&tab=playlists", result["url"])
        self.assertIn("music kino", self.os.execute("help")["output"])
        kino = self.os.execute("music kino")
        self.assertIn("tab=playlists", kino["url"])
        self.assertIn("group=kino", kino["url"])
        molchat = self.os.execute("music molchat doma")
        self.assertIn("group=molchat-doma", molchat["url"])

    def test_music_command_requires_connection(self):
        self.os.connected = False
        result = self.os.execute("music")
        self.assertIsNone(result["action"])

    def test_featured_list_is_only_abylit(self):
        self.assertEqual([c["title"] for c in yb.FEATURED_CHANNELS], ["Abylit"])

    def test_yt_with_unknown_name_searches(self):
        r = self.os.execute("yt some other channel")
        self.assertIn("&q=some%20other%20channel", r["url"])

    def test_featured_channel_ids_are_valid(self):
        for ch in yb.FEATURED_CHANNELS:
            if ch.get("id"):
                self.assertRegex(ch["id"], r"^UC[A-Za-z0-9_-]{20,30}$")
            else:
                self.assertTrue(ch.get("query"))


class PageRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = web_app.ThreadingHTTPServer(("127.0.0.1", 0), web_app.SovietHandler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = "http://127.0.0.1:%d" % cls.server.server_address[1]
        cls.sid = "browse-route-test-01"
        s = web_app.get_os(cls.sid)
        s.locked = False
        s.connected = True
        s.touch_activity()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def entry(self, url):
        path = "/__sos/api/proxy?" + urllib.parse.urlencode({"sid": self.sid, "entry": "1", "url": url})
        with urllib.request.urlopen(self.base + path, timeout=5) as r:
            return r.read().decode("utf-8")

    def test_home_page_has_search_box_and_tiles(self):
        page = self.entry(HOME_URL)
        self.assertIn('id="sf"', page)
        self.assertIn("Wikipedia", page)
        self.assertIn("sos_channels%3D1", page)       # YouTube channel tile

    def test_directory_page_embeds_featured_names(self):
        page = self.entry(YT_DIRECTORY_URL)
        self.assertIn("Abylit", page)
        self.assertNotIn("Veritasium", page)
        self.assertIn("showFeatured", page)

    def test_directory_page_prefills_search_query(self):
        page = self.entry(YT_DIRECTORY_URL + "&q=" + urllib.parse.quote("</script><b>"))
        self.assertNotIn("</script><b>", page)       # injected markup must be escaped
        self.assertIn("\\u003c/script>", page)

    def test_music_command_route_opens_playlist_tab_and_kino_group(self):
        page = self.entry(YT_DIRECTORY_URL + "&tab=playlists&group=kino")
        self.assertIn('const INITIAL_TAB="playlists"', page)
        self.assertIn('const INITIAL_GROUP="kino"', page)
        self.assertIn("if(INITIAL_TAB==='playlists')", page)

    def test_music_tab_opens_all_groups_without_command_arguments(self):
        page = self.entry(YT_DIRECTORY_URL + "&tab=playlists")
        self.assertIn('const INITIAL_TAB="playlists"', page)
        self.assertIn("showPlaylistHome()", page)

    def test_music_command_url_opens_music_screen_inside_viewer(self):
        session = web_app.get_os(self.sid)
        session.connected = True
        session.locked = False
        result = session.execute("music kino")
        page = self.entry(result["url"])
        self.assertIn('const INITIAL_TAB="playlists"', page)
        self.assertIn('const INITIAL_GROUP="kino"', page)

    def test_server_renders_youtube_music_page_in_selected_english_language(self):
        session = web_app.get_os(self.sid)
        previous = session.language
        session.language = "eng"
        try:
            page = self.entry(YT_DIRECTORY_URL + "&tab=playlists")
            self.assertIn("Music groups and playlists", page)
            self.assertIn("CREATE PLAYLIST", page)
            self.assertNotIn("ПЛЕЙЛИСТЫ / МУЗЫКА", page)
        finally:
            session.language = previous

    def test_directory_page_script_is_valid_javascript(self):
        if not shutil.which("node"):
            self.skipTest("node is not installed")
        page = self.entry(YT_DIRECTORY_URL)
        with open("/tmp/_yt_page.js", "w", encoding="utf-8") as script_file:
            script_file.write("\n".join(re.findall(r"<script>(.*?)</script>", page, re.S)))
        subprocess.run(["node", "--check", "/tmp/_yt_page.js"], check=True)

    def test_home_requires_connection(self):
        web_app.get_os(self.sid).connected = False
        try:
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                self.entry(HOME_URL)
            self.assertEqual(ctx.exception.code, 403)
        finally:
            web_app.get_os(self.sid).connected = True


if __name__ == "__main__":
    unittest.main(verbosity=2)
