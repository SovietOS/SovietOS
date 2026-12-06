import json
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request
from unittest.mock import patch

import web_app


class YouTubeHttpRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = web_app.ThreadingHTTPServer(('127.0.0.1', 0), web_app.SovietHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = 'http://127.0.0.1:' + str(cls.server.server_address[1])

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def make_session(self, connected=True, locked=False):
        sid = 'yt-route-test-0001'
        session = web_app.get_os(sid)
        session.locked = locked
        session.connected = connected
        session.touch_activity()
        return sid, session

    def fetch_json(self, path):
        with urllib.request.urlopen(self.base + path, timeout=5) as response:
            return response.status, json.loads(response.read().decode('utf-8'))

    def test_channel_search_route_uses_session_and_returns_json(self):
        sid, _ = self.make_session()
        expected = {'channels': [{'id': 'UC' + 'a' * 22, 'title': 'Demo'}]}
        with patch.object(web_app.youtube_browser, 'search_channels', return_value=expected) as search:
            status, payload = self.fetch_json('/__sos/api/youtube-search?' + urllib.parse.urlencode({'sid': sid, 'q': 'demo'}))
        self.assertEqual(status, 200)
        self.assertEqual(payload, expected)
        search.assert_called_once_with('demo')

    def test_channel_video_route_uses_session_and_returns_json(self):
        sid, _ = self.make_session()
        expected = {'channel': 'Demo', 'videos': []}
        channel_id = 'UC' + 'a' * 22
        with patch.object(web_app.youtube_browser, 'channel_videos', return_value=expected) as videos:
            status, payload = self.fetch_json('/__sos/api/youtube-channel?' + urllib.parse.urlencode({'sid': sid, 'id': channel_id}))
        self.assertEqual(status, 200)
        self.assertEqual(payload, expected)
        videos.assert_called_once_with(channel_id)

    def test_youtube_routes_require_connected_unlocked_session(self):
        sid, session = self.make_session(connected=False, locked=False)
        path = '/__sos/api/youtube-search?' + urllib.parse.urlencode({'sid': sid, 'q': 'demo'})
        try:
            urllib.request.urlopen(self.base + path, timeout=5)
        except urllib.error.HTTPError as error:
            self.assertEqual(error.code, 403)
        else:
            self.fail('Disconnected session should be rejected')
        session.locked = True
        session.connected = True
        try:
            urllib.request.urlopen(self.base + path, timeout=5)
        except urllib.error.HTTPError as error:
            self.assertEqual(error.code, 403)
        else:
            self.fail('Locked session should be rejected')

    def test_yt_command_viewer_entry_returns_channel_directory_page(self):
        sid, _ = self.make_session()
        target = 'https://www.youtube.com/?sos_channels=1'
        path = '/__sos/api/proxy?' + urllib.parse.urlencode({'sid': sid, 'entry': '1', 'url': target})
        with urllib.request.urlopen(self.base + path, timeout=5) as response:
            html = response.read().decode('utf-8')
        self.assertIn('YOUTUBE DIRECTORY', html)
        self.assertIn('youtube-search', html)

    def test_music_search_route_uses_session_and_returns_json(self):
        sid, _ = self.make_session()
        expected = {'query': 'kino', 'videos': []}
        with patch.object(web_app.youtube_browser, 'search_music', return_value=expected) as search:
            status, payload = self.fetch_json('/__sos/api/youtube-music?' + urllib.parse.urlencode({'sid': sid, 'q': 'kino'}))
        self.assertEqual(status, 200)
        self.assertEqual(payload, expected)
        search.assert_called_once_with('kino')


if __name__ == '__main__':
    unittest.main(verbosity=2)
