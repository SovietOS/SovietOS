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
        self.assertIn('postMessage({', app_js)

    def test_youtube_player_disables_default_captions_and_prefers_invidious(self):
        with patch.object(youtube_browser, 'get_instance_bases', return_value=['https://invidious.example']):
            html = players.render_youtube_player({'id': 'abcdefghijk', 'list': '', 'start': 0})
        self.assertIn('https://invidious.example/embed/abcdefghijk?autoplay=1&amp;local=1&amp;hl=en-US', html)
        self.assertIn('cc_load_policy=0', html)
        self.assertIn('Audio track', html)
        self.assertIn('ORIGINAL AUDIO:', html)
        self.assertIn('NO-ADS LINK', html)

    def test_viewer_chrome_has_theme_tokens(self):
        css = (ROOT / 'static' / 'styles.css').read_text(encoding='utf-8')
        for token in ('--viewer-toolbar-bg', '--viewer-input-bg', '--viewer-stage-bg', 'body[data-theme="amber"]', 'body[data-theme="ice"]'):
            self.assertIn(token, css)


if __name__ == '__main__':
    unittest.main(verbosity=2)
