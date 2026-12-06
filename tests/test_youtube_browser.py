import unittest
import sys
import types
from unittest.mock import patch

import youtube_browser as yb


CHANNEL_ID = 'UC' + 'a' * 22
VIDEO_ID = 'abcdefghijk'


class YouTubeMetadataTests(unittest.TestCase):
    def setUp(self):
        yb._CACHE.clear()

    def test_channel_search_parser_accepts_ytdlp_channel_entries(self):
        info = {
            'entries': [{
                '_type': 'url',
                'id': CHANNEL_ID,
                'channel_id': CHANNEL_ID,
                'channel': 'Example Channel',
                'uploader_id': '@example',
                'channel_url': 'https://www.youtube.com/channel/' + CHANNEL_ID,
                'thumbnails': [{'url': 'https://example.test/avatar.jpg'}],
                'channel_follower_count': 12345,
            }]
        }
        with patch.object(yb, '_yt_dlp_extract', return_value=info) as extract:
            channels = yb._yt_dlp_channels('example')
        self.assertEqual(len(channels), 1)
        self.assertEqual(channels[0]['id'], CHANNEL_ID)
        self.assertEqual(channels[0]['title'], 'Example Channel')
        self.assertEqual(channels[0]['handle'], '@example')
        self.assertIn('12,345', channels[0]['subscribers'])
        self.assertIn('sp=EgIQAg%253D%253D', extract.call_args.args[0])

    def test_video_search_fallback_groups_by_channel(self):
        info = {'entries': [
            {'id': VIDEO_ID, 'channel_id': CHANNEL_ID, 'channel': 'Example Channel',
             'uploader_id': '@example', 'thumbnail': 'https://example.test/video.jpg'},
            {'id': 'zyxwvutsrqp', 'channel_id': CHANNEL_ID, 'channel': 'Example Channel'},
            {'id': 'mnopqrstuvw', 'channel_id': 'UC' + 'b' * 22, 'channel': 'Second Channel'},
        ]}
        with patch.object(yb, '_yt_dlp_extract', return_value=info):
            channels = yb._yt_dlp_channels_from_video_search('example')
        self.assertEqual([x['id'] for x in channels], [CHANNEL_ID, 'UC' + 'b' * 22])
        self.assertEqual(channels[0]['title'], 'Example Channel')
        self.assertEqual(channels[0]['thumbnail'], 'https://example.test/video.jpg')

    def test_channel_video_parser_includes_date_and_views(self):
        info = {
            'channel': 'Example Channel',
            'entries': [{
                'id': VIDEO_ID,
                'title': 'A test video',
                'view_count': 987654,
                'timestamp': 1764547200,
                'thumbnail': 'https://example.test/thumb.jpg',
                'webpage_url': 'https://www.youtube.com/watch?v=' + VIDEO_ID,
            }]
        }
        with patch.object(yb, '_yt_dlp_extract', return_value=info):
            result = yb._yt_dlp_channel_videos(CHANNEL_ID)
        self.assertIsNotNone(result)
        video = result['videos'][0]
        self.assertEqual(video['title'], 'A test video')
        self.assertEqual(video['views'], '987,654 views')
        self.assertEqual(video['date'], '2025-12-01')

    def test_secondary_source_fills_missing_video_metadata(self):
        primary = {'channel': 'Example', 'videos': [{
            'id': VIDEO_ID, 'date': 'Date unavailable', 'views': 'Views unavailable',
            'thumbnail': 'https://i.ytimg.com/vi/' + VIDEO_ID + '/hqdefault.jpg',
        }]}
        extra = {'videos': [{
            'id': VIDEO_ID, 'date': '2025-12-01', 'views': '9,876 views',
            'thumbnail': 'https://example.test/real-thumb.jpg',
        }]}
        merged = yb._merge_video_metadata(primary, extra)
        self.assertEqual(merged['videos'][0]['date'], '2025-12-01')
        self.assertEqual(merged['videos'][0]['views'], '9,876 views')
        self.assertEqual(merged['videos'][0]['thumbnail'], 'https://example.test/real-thumb.jpg')

    def test_channel_video_id_validation(self):
        with self.assertRaises(ValueError):
            yb.channel_videos('not-a-channel-id')

    def test_search_uses_grouped_video_fallback(self):
        expected = [{'id': CHANNEL_ID, 'title': 'Example Channel'}]
        with patch.object(yb, '_youtube_api_channels', return_value=None), \
             patch.object(yb, '_yt_dlp_channels', return_value=None), \
             patch.object(yb, '_yt_dlp_channels_from_video_search', return_value=expected), \
             patch.object(yb, '_invidious_channels', side_effect=AssertionError('should not need Invidious')):
            result = yb.search_channels('Example')
        self.assertEqual(result['channels'], expected)

    def test_ytdlp_extract_is_metadata_only_and_requests_approx_dates(self):
        captured = {}

        class FakeYoutubeDL:
            def __init__(self, options):
                captured.update(options)
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def extract_info(self, url, download=False):
                captured['url'] = url
                captured['download'] = download
                return {'entries': []}

        fake_module = types.ModuleType('yt_dlp')
        fake_module.YoutubeDL = FakeYoutubeDL
        with patch.dict(sys.modules, {'yt_dlp': fake_module}):
            result = yb._yt_dlp_extract('https://www.youtube.com/channel/' + CHANNEL_ID + '/videos')
        self.assertEqual(result, {'entries': []})
        self.assertTrue(captured['skip_download'])
        self.assertTrue(captured['extract_flat'])
        self.assertFalse(captured['download'])
        self.assertIn('approximate_date', captured['extractor_args']['youtube'])
        self.assertEqual(captured['socket_timeout'], 10)

    def test_page_contains_youtube_api_routes(self):
        html = yb.page('test-session-1234')
        self.assertIn("const API='/__sos/api/'", html)
        self.assertIn("API+'youtube-search?", html)
        self.assertIn("API+'youtube-channel?", html)
        self.assertIn('ПРОСМОТРЫ', html)
        self.assertNotIn('class="thumb" src', html)
        self.assertIn('NO-ADS PLAYER', html)


if __name__ == '__main__':
    unittest.main(verbosity=2)
