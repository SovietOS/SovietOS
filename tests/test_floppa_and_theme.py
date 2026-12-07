import unittest
from pathlib import Path
from unittest.mock import patch

import players
import youtube_browser
from FakeOs import FakeOS

ROOT = Path(__file__).resolve().parents[1]


class FloppaTests(unittest.TestCase):
    def test_pixel_floppa_is_default_and_has_canonical_command(self):
        os_inst = FakeOS()
        self.assertTrue(os_inst.girl_visible)
        self.assertEqual(os_inst.er_name, "Floppa")
        self.assertEqual(os_inst.execute('floppa off')['girl_visible'], False)
        self.assertEqual(os_inst.execute('floppa on')['girl_visible'], True)
        self.assertEqual(os_inst.execute('floppy off')['girl_visible'], False)
        self.assertEqual(os_inst.execute('anime on')['girl_visible'], True)
        help_text = os_inst.execute('help')['output']
        self.assertIn('floppa [on|off|toggle]', help_text)
        self.assertIn('floppy / anime / girl', help_text)

    def test_index_uses_real_caracal_pixel_sprite(self):
        html = (ROOT / 'static' / 'index.html').read_text(encoding='utf-8')
        sprite = ROOT / 'static' / 'floppa.png'
        self.assertTrue(sprite.is_file())
        self.assertIn('src="/__sos/static/floppa.png"', html)
        self.assertIn('Floppa the caracal', html)
        self.assertNotIn('<svg id="er-body"', html)


class ViewerThemeAndYoutubePlayerTests(unittest.TestCase):
    def test_internal_player_pages_listen_for_viewer_theme(self):
        html = players.render_notice('TEST', 'Theme test')
        self.assertIn('sos-viewer-theme', html)
        self.assertIn('data-theme="amber"', players.BASE_CSS)
        self.assertIn('sos-viewer-ready', html)
        app_js = (ROOT / 'static' / 'app.js').read_text(encoding='utf-8')
        self.assertIn('if (data.type === "sos-viewer-ready")', app_js)
        self.assertIn('contentWindow.postMessage(payload', app_js)

    def test_youtube_player_has_only_two_requested_sources_and_no_translation_warning(self):
        html = players.render_youtube_player({'id': 'abcdefghijk', 'list': '', 'start': 0})
        self.assertIn('YT (ADS POSSIBLE)', html)
        self.assertIn('YT DIRECT', html)
        self.assertIn('https://www.youtube-nocookie.com/embed/abcdefghijk', html)
        self.assertIn('https://www.youtube.com/embed/abcdefghijk', html)
        self.assertEqual(html.count('class="btn ch"'), 2)
        self.assertIn('cc_load_policy=0', html)
        self.assertNotIn('Audio track', html)
        self.assertNotIn('ОРИГИНАЛЬНЫЙ ЗВУК', html)
        self.assertNotIn('NO-ADS LINK', html)
        self.assertNotIn('invidious', html.lower())

    def test_youtube_player_respects_english_language_without_translation_warning(self):
        html = players.render_youtube_player({'id': 'abcdefghijk', 'list': '', 'start': 0}, language='eng')
        self.assertIn('INTERNAL TV CHANNEL', html)
        self.assertIn('SOURCE:', html)
        self.assertIn('hl=en', html)
        self.assertIn('YT (ADS POSSIBLE)', html)
        self.assertIn('YT DIRECT', html)
        self.assertNotIn('ORIGINAL AUDIO:', html)
        self.assertNotIn('translation', html.lower())

    def test_youtube_extractor_skips_auto_translated_subtitles(self):
        import youtube_browser
        import sys
        import types
        from unittest.mock import patch

        captured = {}
        class FakeYoutubeDL:
            def __init__(self, options):
                captured.update(options)
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def extract_info(self, url, download=False):
                return {"entries": []}

        fake_module = types.SimpleNamespace(YoutubeDL=FakeYoutubeDL)
        with patch.dict(sys.modules, {"yt_dlp": fake_module}):
            youtube_browser._yt_dlp_extract("ytsearch1:test", playlist_end=1)
        self.assertIn("translated_subs", captured["extractor_args"]["youtube"]["skip"])
        self.assertNotIn("lang", captured["extractor_args"]["youtube"])

    def test_viewer_chrome_has_theme_tokens(self):
        css = (ROOT / 'static' / 'styles.css').read_text(encoding='utf-8')
        for token in ('--viewer-toolbar-bg', '--viewer-input-bg', '--viewer-stage-bg', 'body[data-theme="amber"]', 'body[data-theme="ice"]'):
            self.assertIn(token, css)


if __name__ == '__main__':
    unittest.main(verbosity=2)

class YouTubePlayerChoiceTests(unittest.TestCase):
    def test_only_two_requested_youtube_choices_are_rendered(self):
        page = players.render_youtube_player({"id": "abcdefghijk", "list": "", "start": 0}, "eng")
        self.assertIn("YT (ADS POSSIBLE)", page)
        self.assertIn("YT DIRECT", page)
        self.assertNotIn("NO-ADS PLAYER", page)
        self.assertNotIn("Invidious", page)
        self.assertNotIn("translation", page.lower())
