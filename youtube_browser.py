import json
import re
import time
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

UA = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
)
_CACHE = {}
_CACHE_TTL = 90

# Channel names shown straight away by the `yt` command. Edit freely: {"title": name, "id": "UC..."}.
# "Star creators" shown when you type `yt`. An entry needs a "title" plus either a channel "id"
# (UC...) or a "query" (opens a channel search for it, so no ID has to be guessed).
FEATURED_CHANNELS = [
    {"title": "Abylit", "query": "Abylit"},
]


# Public instances listed by the Invidious project documentation. Their uptime and
# YouTube backend access can vary, so every request has a short timeout and fallback.
INVIDIOUS_INSTANCES = (
    # Playback-only or legacy fallbacks. API availability is checked separately.
    'https://yt.chocolatemoo53.com',
    'https://invidious.nerdvpn.de',
    'https://inv.nadeko.net',
    'https://invidious.tiekoetter.com',
)
_INSTANCE_CACHE = (0.0, (), ())  # expires, API bases, playback bases
_INSTANCE_TTL = 900
YOUTUBE_API_KEY = os.environ.get('YOUTUBE_API_KEY', '').strip()


def _request_json(url, timeout=7):
    req = urllib.request.Request(url, headers={
        'User-Agent': UA,
        'Accept': 'application/json,text/plain,*/*',
        'Accept-Language': 'en-US,en;q=0.9',
    })
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw = response.read(8_000_000).decode('utf-8', 'replace')
    data = json.loads(raw)
    if isinstance(data, dict) and data.get('error'):
        raise RuntimeError(str(data['error']))
    return data


def _compact_count(value):
    try:
        number = int(value)
        return format(number, ',')
    except (TypeError, ValueError):
        return str(value or '')


def _invidious_thumbnail(items, fallback=''):
    if isinstance(items, list):
        usable = [x for x in items if isinstance(x, dict) and isinstance(x.get('url'), str)]
        if usable:
            return usable[-1]['url']
    return fallback


def _instance_lists():
    """Refresh official instance metadata and separate API-capable from playback hosts."""
    global _INSTANCE_CACHE
    now = time.monotonic()
    if _INSTANCE_CACHE[0] > now and _INSTANCE_CACHE[1]:
        return _INSTANCE_CACHE[1], _INSTANCE_CACHE[2]

    api_bases, playback_bases = [], []
    try:
        data = _request_json('https://api.invidious.io/instances.json?sort_by=health', timeout=5)
        if isinstance(data, list):
            for row in data:
                details = {}
                raw_url = ''
                if isinstance(row, (list, tuple)) and len(row) >= 2:
                    raw_url, details = row[0], row[1]
                elif isinstance(row, dict):
                    details = row
                    raw_url = row.get('uri') or row.get('url') or ''
                if not isinstance(details, dict):
                    continue
                # The directory's first array value is often a bare hostname. Use
                # details.uri, which is the canonical HTTPS origin.
                url = details.get('uri') or raw_url
                if not isinstance(url, str):
                    continue
                if '://' not in url:
                    url = 'https://' + url
                parsed = urllib.parse.urlparse(url)
                host = (parsed.hostname or '').lower()
                if parsed.scheme != 'https' or not host:
                    continue
                if not re.fullmatch(r'[a-z0-9.-]+', host) or '..' in host:
                    continue
                base = 'https://' + host
                if base not in playback_bases:
                    playback_bases.append(base)
                if details.get('api') is True and base not in api_bases:
                    api_bases.append(base)
    except Exception:
        pass

    # Only use a known API endpoint for data. Do not send API traffic to instances
    # that explicitly report api=false; that caused the previous lookup to stall.
    if not api_bases:
        api_bases = ['https://yt.chocolatemoo53.com']
    if not playback_bases:
        playback_bases = list(INVIDIOUS_INSTANCES)
    else:
        playback_bases.extend(base for base in INVIDIOUS_INSTANCES if base not in playback_bases)
    # Prefer the API-enabled instance for the default playback link as well.
    playback_bases = api_bases + [base for base in playback_bases if base not in api_bases]
    _INSTANCE_CACHE = (now + _INSTANCE_TTL, tuple(api_bases), tuple(playback_bases))
    return _INSTANCE_CACHE[1], _INSTANCE_CACHE[2]


def _instance_bases():
    """Data API endpoints reported as enabled by the official Invidious directory."""
    return _instance_lists()[0]


def get_instance_bases():
    """Public playback frontends, with official active instances listed first."""
    return _instance_lists()[1]

def _invidious_channel_item(item):
    if not isinstance(item, dict):
        return None
    if item.get('type') not in (None, '', 'channel'):
        return None
    channel_id = item.get('authorId') or item.get('channelId') or ''
    if not re.fullmatch(r'UC[A-Za-z0-9_-]{20,30}', str(channel_id)):
        return None
    subscribers = item.get('subCount') or item.get('subscribers') or ''
    try:
        subscribers_text = _compact_count(subscribers) + ' subscribers' if subscribers else ''
    except Exception:
        subscribers_text = str(subscribers)
    author_url = str(item.get('authorUrl') or '')
    return {
        'id': str(channel_id),
        'title': str(item.get('author') or item.get('title') or 'YouTube channel'),
        'handle': author_url,
        'subscribers': subscribers_text,
        'description': str(item.get('description') or '')[:500],
        'thumbnail': _invidious_thumbnail(item.get('authorThumbnails')),
    }


def _search_one_instance(instance, query):
    url = instance + '/api/v1/search?' + urllib.parse.urlencode({
        'q': query, 'type': 'channel', 'sort': 'relevance', 'page': 1
    })
    data = _request_json(url, timeout=5.5)
    if isinstance(data, dict):
        data = data.get('channels') or data.get('results') or data.get('items') or []
    if not isinstance(data, list):
        raise RuntimeError('Unexpected channel search response')
    out, seen = [], set()
    for item in data:
        channel = _invidious_channel_item(item)
        if channel and channel['id'] not in seen:
            seen.add(channel['id'])
            out.append(channel)
            if len(out) >= 30:
                break
    return out


def _invidious_channels(query):
    bases = _instance_bases()
    # First usable response wins. Running instances concurrently avoids a long wait
    # when one or more community servers are currently rate-limited or offline.
    errors = []
    with ThreadPoolExecutor(max_workers=min(6, max(1, len(bases)))) as pool:
        futures = {pool.submit(_search_one_instance, base, query): base for base in bases}
        for future in as_completed(futures):
            try:
                channels = future.result()
                if channels:
                    for pending in futures:
                        if pending is not future:
                            pending.cancel()
                    return channels
            except Exception as exc:
                errors.append('{}: {}'.format(futures[future], str(exc)[:160]))
    return None


def _youtube_api_json(endpoint, params):
    if not YOUTUBE_API_KEY:
        return None
    query = dict(params)
    query['key'] = YOUTUBE_API_KEY
    url = 'https://www.googleapis.com/youtube/v3/' + endpoint + '?' + urllib.parse.urlencode(query)
    data = _request_json(url, timeout=10)
    if not isinstance(data, dict):
        raise RuntimeError('Unexpected YouTube Data API response')
    return data


def _youtube_api_channels(query):
    if not YOUTUBE_API_KEY:
        return None
    data = _youtube_api_json('search', {
        'part': 'snippet', 'type': 'channel', 'maxResults': 25, 'q': query,
    })
    channels = []
    for item in data.get('items', []):
        if not isinstance(item, dict):
            continue
        snippet = item.get('snippet') or {}
        channel_id = ((item.get('id') or {}).get('channelId') or '')
        if not re.fullmatch(r'UC[A-Za-z0-9_-]{20,30}', channel_id):
            continue
        thumbs = snippet.get('thumbnails') or {}
        thumbnail = ''
        for quality in ('high', 'medium', 'default'):
            thumb = thumbs.get(quality) or {}
            if thumb.get('url'):
                thumbnail = thumb['url']
                break
        channels.append({
            'id': channel_id,
            'title': str(snippet.get('title') or 'YouTube channel'),
            'handle': '', 'subscribers': '',
            'description': str(snippet.get('description') or '')[:500],
            'thumbnail': thumbnail,
        })
    return channels


def _published_date(value, fallback=''):
    if isinstance(value, (int, float)) or (isinstance(value, str) and value.isdigit()):
        try:
            timestamp = int(value)
            if timestamp > 10_000_000_000:
                timestamp //= 1000
            return datetime.fromtimestamp(timestamp, timezone.utc).strftime('%Y-%m-%d')
        except (ValueError, OSError, OverflowError):
            pass
    if isinstance(value, str) and value:
        return value[:10] if re.match(r'^\d{4}-\d{2}-\d{2}', value) else value
    return fallback or 'Date unavailable'


def _youtube_api_channel_videos(channel_id):
    if not YOUTUBE_API_KEY:
        return None
    channel_data = _youtube_api_json('channels', {
        'part': 'snippet,contentDetails', 'id': channel_id,
    })
    channel_items = channel_data.get('items') or []
    if not channel_items:
        return {'channel': 'YouTube channel', 'videos': []}
    channel = channel_items[0]
    snippet = channel.get('snippet') or {}
    uploads = ((channel.get('contentDetails') or {}).get('relatedPlaylists') or {}).get('uploads')
    if not uploads:
        return {'channel': str(snippet.get('title') or 'YouTube channel'), 'videos': []}
    playlist_data = _youtube_api_json('playlistItems', {
        'part': 'snippet,contentDetails', 'playlistId': uploads, 'maxResults': 50,
    })
    playlist_items = playlist_data.get('items') or []
    ids = []
    raw_by_id = {}
    for item in playlist_items:
        video_id = ((item.get('contentDetails') or {}).get('videoId') or
                    ((item.get('snippet') or {}).get('resourceId') or {}).get('videoId') or '')
        if re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id) and video_id not in raw_by_id:
            ids.append(video_id)
            raw_by_id[video_id] = item.get('snippet') or {}
    if not ids:
        return {'channel': str(snippet.get('title') or 'YouTube channel'), 'videos': []}
    stats_data = _youtube_api_json('videos', {
        'part': 'snippet,statistics', 'id': ','.join(ids[:50]),
    })
    stats_by_id = {item.get('id'): item for item in (stats_data.get('items') or []) if isinstance(item, dict)}
    videos = []
    for video_id in ids:
        api_video = stats_by_id.get(video_id, {})
        video_snippet = api_video.get('snippet') or raw_by_id[video_id]
        statistics = api_video.get('statistics') or {}
        views = statistics.get('viewCount')
        thumbs = video_snippet.get('thumbnails') or {}
        thumb_url = ''
        for quality in ('maxres', 'standard', 'high', 'medium', 'default'):
            thumb = thumbs.get(quality) or {}
            if thumb.get('url'):
                thumb_url = thumb['url']
                break
        videos.append({
            'id': video_id,
            'title': str(video_snippet.get('title') or 'Untitled video'),
            'views': _compact_count(views) + ' views' if views is not None else 'Views unavailable',
            'date': _published_date(video_snippet.get('publishedAt')),
            'thumbnail': thumb_url or 'https://i.ytimg.com/vi/{}/hqdefault.jpg'.format(video_id),
            'url': 'https://www.youtube.com/watch?v=' + video_id,
        })
    return {'channel': str(snippet.get('title') or 'YouTube channel'), 'videos': videos}


def _invidious_video_item(item):
    if not isinstance(item, dict):
        return None
    video_id = str(item.get('videoId') or '')
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id):
        return None
    published = item.get('published')
    date_text = _published_date(published, str(item.get('publishedText') or ''))
    views = item.get('viewCount')
    views_text = (_compact_count(views) + ' views') if views is not None else (str(item.get('viewCountText') or 'Views unavailable'))
    thumbnail = _invidious_thumbnail(
        item.get('videoThumbnails'),
        'https://i.ytimg.com/vi/{}/hqdefault.jpg'.format(video_id),
    )
    return {
        'id': video_id,
        'title': str(item.get('title') or 'Untitled video'),
        'views': views_text,
        'date': date_text,
        'thumbnail': thumbnail,
        'url': 'https://www.youtube.com/watch?v=' + video_id,
    }


def _videos_one_instance(instance, channel_id):
    videos, seen, channel_name = [], set(), 'YouTube channel'
    continuation = ''
    for page_num in range(1, 4):
        params = {'sort_by': 'newest'}
        if continuation:
            params['continuation'] = continuation
        else:
            params['page'] = page_num
        url = instance + '/api/v1/channels/' + urllib.parse.quote(channel_id, safe='') + '/videos?' + urllib.parse.urlencode(params)
        data = _request_json(url, timeout=6)
        if isinstance(data, dict):
            entries = data.get('videos') or data.get('results') or []
            continuation = str(data.get('continuation') or '')
        elif isinstance(data, list):
            entries = data
            continuation = ''
        else:
            raise RuntimeError('Unexpected channel video response')
        if not isinstance(entries, list) or not entries:
            break
        for item in entries:
            video = _invidious_video_item(item)
            if not video or video['id'] in seen:
                continue
            seen.add(video['id'])
            if channel_name == 'YouTube channel' and isinstance(item, dict):
                channel_name = str(item.get('author') or channel_name)
            videos.append(video)
            if len(videos) >= 60:
                break
        if len(videos) >= 60 or (not continuation and len(entries) < 30):
            break
        if not continuation and isinstance(data, dict):
            break
    if not videos:
        raise RuntimeError('No video entries returned')
    return {'channel': channel_name, 'videos': videos}


def _invidious_channel_videos(channel_id):
    bases = _instance_bases()
    with ThreadPoolExecutor(max_workers=min(6, max(1, len(bases)))) as pool:
        futures = {pool.submit(_videos_one_instance, base, channel_id): base for base in bases}
        for future in as_completed(futures):
            try:
                result = future.result()
                if result and result.get('videos'):
                    for pending in futures:
                        if pending is not future:
                            pending.cancel()
                    return result
            except Exception:
                continue
    return None

def _cached(key):
    item = _CACHE.get(key)
    if item and item[0] > time.monotonic():
        return item[1]
    return None


def _put_cache(key, value, ttl=_CACHE_TTL):
    if len(_CACHE) > 250:
        now = time.monotonic()
        for old_key, item in list(_CACHE.items()):
            if item[0] <= now:
                _CACHE.pop(old_key, None)
    _CACHE[key] = (time.monotonic() + ttl, value)
    return value


def _request_text(url, timeout=8):
    req = urllib.request.Request(
        url,
        headers={
            'User-Agent': UA,
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Cookie': 'CONSENT=YES+cb.20210328-17-p0.en+FX+{}'.format(''),
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read(14_000_000).decode('utf-8', 'replace')


def _extract_json_assignment(source, name='ytInitialData'):
    """Extract YouTube's embedded JSON while respecting quoted strings."""
    patterns = (
        rf'(?:var|let|const)\s+{re.escape(name)}\s*=\s*',
        rf'{re.escape(name)}\s*=\s*',
        rf'window\s*\[\s*[\'\"]{re.escape(name)}[\'\"]\s*\]\s*=\s*',
        rf'[\'\"]{re.escape(name)}[\'\"]\s*:\s*',
    )
    match = None
    for pattern in patterns:
        match = re.search(pattern, source)
        if match:
            break
    if not match:
        if 'consent.youtube.com' in source[:3000] or 'Before you continue to YouTube' in source:
            raise RuntimeError('YouTube returned a consent page. Try again or open YouTube directly once.')
        if 'unusual traffic' in source.lower() or 'captcha' in source.lower():
            raise RuntimeError('YouTube temporarily blocked automated requests. Try again later.')
        raise RuntimeError('YouTube did not return page data. It may be temporarily unavailable.')

    start = source.find('{', match.end())
    if start < 0:
        raise RuntimeError('YouTube page data was empty or malformed.')
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(source)):
        char = source[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == '\\':
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == '{':
            depth += 1
        elif char == '}':
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(source[start:index + 1])
                except json.JSONDecodeError as exc:
                    raise RuntimeError('YouTube returned malformed page data.') from exc
    raise RuntimeError('YouTube page data was incomplete.')


def _data(url, timeout=8):
    return _extract_json_assignment(_request_text(url, timeout=timeout))


def _walk_dicts(obj):
    if isinstance(obj, dict):
        yield obj
        for value in obj.values():
            yield from _walk_dicts(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from _walk_dicts(value)


def _walk(obj, key):
    for node in _walk_dicts(obj):
        value = node.get(key)
        if isinstance(value, dict):
            yield value


def _txt(value):
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        simple = value.get('simpleText')
        if isinstance(simple, str):
            return simple
        content = value.get('content')
        if isinstance(content, str):
            return content
        runs = value.get('runs')
        if isinstance(runs, list):
            return ''.join(str(part.get('text', '')) for part in runs if isinstance(part, dict))
    return ''


def _thumbnail_url(container):
    if not isinstance(container, dict):
        return ''
    candidates = []
    thumbs = container.get('thumbnails')
    if isinstance(thumbs, list):
        candidates.extend(thumbs)
    for node in _walk_dicts(container):
        sources = node.get('sources')
        if isinstance(sources, list):
            candidates.extend(sources)
        url = node.get('url')
        if isinstance(url, str):
            candidates.append({'url': url})
    for thumb in reversed(candidates):
        url = thumb.get('url', '') if isinstance(thumb, dict) else ''
        if isinstance(url, str) and url.startswith(('https://', 'http://')):
            return url
    return ''


def _channel_handle(channel):
    for browse in _walk(channel, 'browseEndpoint'):
        canonical = browse.get('canonicalBaseUrl', '')
        if isinstance(canonical, str) and canonical.startswith('/@'):
            return canonical
    for metadata in _walk(channel, 'webCommandMetadata'):
        path = metadata.get('url', '')
        if isinstance(path, str) and path.startswith('/@'):
            return path
    for command in _walk(channel, 'navigationEndpoint'):
        browse = command.get('browseEndpoint', {})
        canonical = browse.get('canonicalBaseUrl', '') if isinstance(browse, dict) else ''
        if isinstance(canonical, str) and canonical.startswith('/@'):
            return canonical
    return ''


def _content_text(node):
    if not isinstance(node, dict):
        return ''
    for key in ('content', 'simpleText', 'text'):
        value = node.get(key)
        if isinstance(value, str):
            return value
    return _txt(node)


def _extract_lockup_channels(data):
    out = []
    for node in _walk_dicts(data):
        if node.get('contentType') != 'LOCKUP_CONTENT_TYPE_CHANNEL':
            continue
        channel_id = node.get('contentId', '')
        if not isinstance(channel_id, str) or not re.fullmatch(r'UC[A-Za-z0-9_-]{20,30}', channel_id):
            continue
        metadata = node.get('metadata', {})
        lockup = metadata.get('lockupMetadataViewModel', {}) if isinstance(metadata, dict) else {}
        title = _content_text(lockup.get('title', {})) if isinstance(lockup, dict) else ''
        subtitle = _content_text(lockup.get('metadata', {})) if isinstance(lockup, dict) else ''
        image = node.get('contentImage', {})
        out.append({
            'id': channel_id,
            'title': title or 'YouTube channel',
            'handle': '',
            'subscribers': subtitle,
            'description': '',
            'thumbnail': _thumbnail_url(image),
        })
    return out


def _extract_channels(data):
    out, seen = [], set()
    for renderer_key in ('channelRenderer', 'gridChannelRenderer'):
        for channel in _walk(data, renderer_key):
            channel_id = channel.get('channelId')
            if not isinstance(channel_id, str) or not re.fullmatch(r'UC[A-Za-z0-9_-]{20,30}', channel_id):
                continue
            if channel_id in seen:
                continue
            seen.add(channel_id)
            out.append({
                'id': channel_id,
                'title': _txt(channel.get('title')) or 'YouTube channel',
                'handle': _channel_handle(channel),
                'subscribers': _txt(channel.get('subscriberCountText')),
                'description': _txt(channel.get('descriptionSnippet')),
                'thumbnail': _thumbnail_url(channel.get('thumbnail', {})),
            })
            if len(out) >= 30:
                return out
    for channel in _extract_lockup_channels(data):
        if channel['id'] not in seen:
            seen.add(channel['id'])
            out.append(channel)
            if len(out) >= 30:
                break
    return out



def _ydl_thumbnail(entry):
    """Choose a useful thumbnail from a yt-dlp info entry."""
    direct = entry.get('thumbnail')
    if isinstance(direct, str) and direct.startswith(('https://', 'http://')):
        return direct
    thumbs = entry.get('thumbnails')
    if isinstance(thumbs, list):
        for thumb in reversed(thumbs):
            if isinstance(thumb, dict):
                url = thumb.get('url')
                if isinstance(url, str) and url.startswith(('https://', 'http://')):
                    return url
    return ''

def _yt_dlp_extract(url, playlist_end=30):
    """Run yt-dlp for metadata only. Never downloads video/audio media."""
    try:
        from yt_dlp import YoutubeDL
    except ImportError:
        print('[YT] yt-dlp is not installed; run: pip install -r requirements.txt', flush=True)
        return None

    class _Logger:
        def debug(self, message):
            # Keep normal progress/debug chatter out of Render logs.
            return None

        def warning(self, message):
            print('[YT] ' + str(message)[:300], flush=True)

        def error(self, message):
            print('[YT] ' + str(message)[:300], flush=True)

    options = {
        'quiet': True,
        'no_warnings': False,
        'logger': _Logger(),
        'skip_download': True,
        'ignoreerrors': True,
        'extract_flat': True,
        'playlistend': playlist_end,
        'socket_timeout': 10,
        'retries': 1,
        'extractor_retries': 1,
        'fragment_retries': 1,
        'noplaylist': False,
        'cachedir': False,
        # Channel pages normally expose relative upload times. Ask yt-dlp to
        # convert those to timestamps so the video list can show dates.
        'extractor_args': {'youtube': {'approximate_date': ['true'], 'skip': ['translated_subs']}},
    }
    try:
        with YoutubeDL(options) as ydl:
            return ydl.extract_info(url, download=False)
    except Exception as exc:
        print('[YT] yt-dlp metadata lookup failed: {}: {}'.format(
            type(exc).__name__, str(exc)[:240]), flush=True)
        return None

def _yt_dlp_channels(query):
    """Use YouTube's channel-filtered search results via yt-dlp's maintained extractor."""
    search_url = 'https://www.youtube.com/results?' + urllib.parse.urlencode({
        'search_query': query,
    }) + '&sp=EgIQAg%253D%253D'
    info = _yt_dlp_extract(search_url, playlist_end=30)
    if not isinstance(info, dict):
        return None

    entries = info.get('entries') or []
    channels, seen = [], set()
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        channel_id = str(entry.get('channel_id') or entry.get('id') or '')
        channel_url = str(entry.get('channel_url') or entry.get('url') or '')
        if not re.fullmatch(r'UC[A-Za-z0-9_-]{20,30}', channel_id):
            match = re.search(r'/channel/(UC[A-Za-z0-9_-]{20,30})', channel_url)
            channel_id = match.group(1) if match else ''
        if not channel_id or channel_id in seen:
            continue
        seen.add(channel_id)

        title = (entry.get('channel') or entry.get('uploader') or
                 entry.get('title') or 'YouTube channel')
        handle = (entry.get('uploader_id') or entry.get('uploader_url') or
                  entry.get('channel_url') or '')
        followers = entry.get('channel_follower_count')
        subscribers = (_compact_count(followers) + ' subscribers'
                       if isinstance(followers, (int, float)) else '')
        channels.append({
            'id': channel_id,
            'title': str(title),
            'handle': str(handle),
            'subscribers': subscribers,
            'description': str(entry.get('description') or '')[:500],
            'thumbnail': _ydl_thumbnail(entry),
        })
        if len(channels) >= 30:
            break
    return channels or None


def _yt_dlp_channels_from_video_search(query):
    """Fallback: group ordinary search results by channel when channel filters fail."""
    info = _yt_dlp_extract('ytsearch40:' + query, playlist_end=40)
    if not isinstance(info, dict):
        return None

    channels, seen = [], set()
    for entry in info.get('entries') or []:
        if not isinstance(entry, dict):
            continue
        channel_id = str(entry.get('channel_id') or '')
        channel_url = str(entry.get('channel_url') or entry.get('uploader_url') or '')
        if not re.fullmatch(r'UC[A-Za-z0-9_-]{20,30}', channel_id):
            match = re.search(r'/channel/(UC[A-Za-z0-9_-]{20,30})', channel_url)
            channel_id = match.group(1) if match else ''
        if not channel_id or channel_id in seen:
            continue
        title = str(entry.get('channel') or entry.get('uploader') or '').strip()
        if not title:
            continue
        seen.add(channel_id)
        handle = str(entry.get('uploader_id') or entry.get('uploader_url') or channel_url)
        subscribers = entry.get('channel_follower_count')
        channels.append({
            'id': channel_id,
            'title': title,
            'handle': handle,
            'subscribers': (_compact_count(subscribers) + ' subscribers'
                            if isinstance(subscribers, (int, float)) else ''),
            'description': '',
            # A video thumbnail is a deliberate fallback only when the search
            # extractor did not expose a channel avatar.
            'thumbnail': _ydl_thumbnail(entry),
        })
        if len(channels) >= 30:
            break
    return channels or None


def _yt_dlp_channel_videos(channel_id):
    """Extract public uploads and their dates/view counts from a channel's Videos tab."""
    url = 'https://www.youtube.com/channel/{}/videos'.format(channel_id)
    info = _yt_dlp_extract(url, playlist_end=60)
    if not isinstance(info, dict):
        return None

    videos, seen = [], set()
    for entry in (info.get('entries') or []):
        if not isinstance(entry, dict):
            continue
        video_id = str(entry.get('id') or '')
        if not re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id) or video_id in seen:
            continue
        seen.add(video_id)

        upload_date = entry.get('upload_date') or entry.get('release_date') or ''
        if isinstance(upload_date, str) and re.fullmatch(r'\d{8}', upload_date):
            upload_date = '{}-{}-{}'.format(upload_date[:4], upload_date[4:6], upload_date[6:8])
        elif entry.get('release_timestamp') or entry.get('timestamp'):
            upload_date = entry.get('release_timestamp') or entry.get('timestamp')
        date_text = _published_date(upload_date)

        views = entry.get('view_count')
        views_text = (_compact_count(views) + ' views'
                      if isinstance(views, (int, float)) else 'Views unavailable')
        thumb = _ydl_thumbnail(entry) or 'https://i.ytimg.com/vi/{}/hqdefault.jpg'.format(video_id)
        video_url = (entry.get('webpage_url') or entry.get('original_url') or
                     'https://www.youtube.com/watch?v=' + video_id)
        videos.append({
            'id': video_id,
            'title': str(entry.get('title') or 'Untitled video'),
            'views': views_text,
            'date': date_text,
            'thumbnail': thumb,
            'url': str(video_url),
        })
        if len(videos) >= 60:
            break

    if not videos:
        return None
    return {
        'channel': str(info.get('channel') or info.get('uploader') or info.get('title') or 'YouTube channel'),
        'videos': videos,
    }


def _video_from_ytdlp(entry):
    if not isinstance(entry, dict):
        return None
    video_id = str(entry.get('id') or '')
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id):
        return None
    upload_date = str(entry.get('upload_date') or '')
    date_text = (upload_date[:4] + '-' + upload_date[4:6] + '-' + upload_date[6:8]
                 if re.fullmatch(r'\d{8}', upload_date) else
                 _published_date(entry.get('release_timestamp') or entry.get('timestamp'),
                                 str(entry.get('release_date') or '')))
    view_count = entry.get('view_count')
    views_text = (_compact_count(view_count) + ' views'
                  if isinstance(view_count, (int, float)) else 'Views unavailable')
    url = entry.get('webpage_url') or entry.get('original_url') or ('https://www.youtube.com/watch?v=' + video_id)
    if not isinstance(url, str) or not url.startswith(('https://www.youtube.com/', 'https://youtu.be/')):
        url = 'https://www.youtube.com/watch?v=' + video_id
    return {
        'id': video_id,
        'title': str(entry.get('title') or 'Untitled video'),
        'channel': str(entry.get('channel') or entry.get('uploader') or 'Unknown channel'),
        'views': views_text,
        'date': date_text,
        'thumbnail': _ydl_thumbnail(entry) or 'https://i.ytimg.com/vi/{}/hqdefault.jpg'.format(video_id),
        'url': url,
    }


def _yt_dlp_music_search(query, limit=30):
    info = _yt_dlp_extract('ytsearch{}:{}'.format(max(1, min(40, int(limit))), query), playlist_end=limit)
    if not isinstance(info, dict):
        return None
    videos, seen = [], set()
    for entry in info.get('entries') or []:
        video = _video_from_ytdlp(entry)
        if not video or video['id'] in seen:
            continue
        seen.add(video['id'])
        videos.append(video)
        if len(videos) >= limit:
            break
    return videos or None


def _invidious_search_videos_one(instance, query, limit=30):
    url = instance + '/api/v1/search?' + urllib.parse.urlencode({
        'q': query, 'type': 'video', 'sort': 'relevance', 'page': 1
    })
    data = _request_json(url, timeout=6)
    if isinstance(data, dict):
        data = data.get('videos') or data.get('results') or data.get('items') or []
    if not isinstance(data, list):
        raise RuntimeError('Unexpected music search response')
    videos, seen = [], set()
    for item in data:
        video = _invidious_video_item(item)
        if not video or video['id'] in seen:
            continue
        video['channel'] = str(item.get('author') or 'Unknown channel')
        seen.add(video['id'])
        videos.append(video)
        if len(videos) >= limit:
            break
    return videos


def _invidious_search_videos(query, limit=30):
    bases = _instance_bases()
    if not bases:
        return None
    with ThreadPoolExecutor(max_workers=min(6, len(bases))) as pool:
        futures = {pool.submit(_invidious_search_videos_one, base, query, limit): base for base in bases}
        for future in as_completed(futures):
            try:
                videos = future.result()
                if videos:
                    for pending in futures:
                        if pending is not future:
                            pending.cancel()
                    return videos
            except Exception as exc:
                print('[YT] music search failed on {}: {}'.format(futures[future], str(exc)[:160]), flush=True)
    return None


def search_music(query, limit=30):
    """Search public music/video metadata only; does not download media."""
    query = str(query or '').strip()[:120]
    if not query:
        raise ValueError('Enter a song, artist or playlist search.')
    cache_key = ('music-search', query.lower(), int(limit))
    cached = _cached(cache_key)
    if cached is not None:
        return cached

    videos = None
    try:
        videos = _yt_dlp_music_search(query, limit=limit)
    except Exception as exc:
        print('[YT] yt-dlp music search failed: {}'.format(str(exc)[:200]), flush=True)
    if not videos:
        try:
            videos = _invidious_search_videos(query, limit=limit)
        except Exception as exc:
            print('[YT] Invidious music search failed: {}'.format(str(exc)[:200]), flush=True)
    if not videos:
        raise RuntimeError('No music results are available right now. Retry later or configure YOUTUBE_API_KEY.')
    return _put_cache(cache_key, {'query': query, 'videos': videos[:limit]}, 120)

def search_channels(query):
    query = (query or '').strip()
    if not query:
        return {'channels': []}
    cache_key = ('search', query.casefold())
    cached = _cached(cache_key)
    if cached is not None:
        return cached

    # If an owner supplied their own YouTube Data API key, use Google's supported
    # channel search first. Public Invidious frontends remain the zero-configuration path.
    if YOUTUBE_API_KEY:
        try:
            channels = _youtube_api_channels(query)
            if channels:
                return _put_cache(cache_key, {'channels': channels}, 120)
        except Exception as exc:
            print('[YT] YouTube Data API channel search failed: {}: {}'.format(
                type(exc).__name__, str(exc)[:200]), flush=True)

    # Prefer the maintained YouTube extractor. Unlike public community instances,
    # this uses YouTube's channel-filtered search/tab extractors directly.
    channels = _yt_dlp_channels(query)
    if channels:
        return _put_cache(cache_key, {'channels': channels}, 120)

    # YouTube sometimes ignores its channel-only search filter and returns video
    # cards. Group those results by channel ID instead of incorrectly showing
    # "no channels found".
    channels = _yt_dlp_channels_from_video_search(query)
    if channels:
        return _put_cache(cache_key, {'channels': channels}, 120)

    channels = _invidious_channels(query)
    if channels:
        return _put_cache(cache_key, {'channels': channels}, 120)

    encoded = urllib.parse.quote_plus(query)
    urls = (
        'https://www.youtube.com/results?sp=EgIQAg%3D%3D&search_query=' + encoded,
        'https://www.youtube.com/results?search_query=' + encoded,
        'https://m.youtube.com/results?sp=EgIQAg%3D%3D&search_query=' + encoded,
    )
    last_error = None
    for url in urls:
        try:
            channels = _extract_channels(_data(url))
            if channels:
                return _put_cache(cache_key, {'channels': channels}, 120)
        except Exception as exc:
            last_error = exc
    if last_error:
        raise RuntimeError('YouTube channel search failed. Check the server logs for [YT] details, then retry. ({})'.format(str(last_error)[:180]))
    try:
        import yt_dlp  # noqa: F401
        dependency_note = 'yt-dlp is installed, but all public search sources returned no channels.'
    except ImportError:
        dependency_note = 'yt-dlp is missing on the server. Run pip install -r requirements.txt and redeploy.'
    raise RuntimeError('YouTube search sources are unavailable. ' + dependency_note)

def _rss_videos(channel_id):
    url = 'https://www.youtube.com/feeds/videos.xml?channel_id=' + urllib.parse.quote(channel_id)
    raw = _request_text(url, timeout=8)
    root = ET.fromstring(raw)
    ns = {'atom': 'http://www.w3.org/2005/Atom', 'yt': 'http://www.youtube.com/xml/schemas/2015'}
    videos = []
    channel_name = ''
    title_node = root.find('atom:title', ns)
    if title_node is not None:
        channel_name = title_node.text or ''
    for entry in root.findall('atom:entry', ns):
        video_id = entry.findtext('yt:videoId', default='', namespaces=ns)
        if not video_id:
            continue
        title = entry.findtext('atom:title', default='Untitled video', namespaces=ns)
        published = entry.findtext('atom:published', default='', namespaces=ns)
        date = published[:10] if published else 'Date unavailable'
        link = entry.find('atom:link', ns)
        video_url = link.attrib.get('href', '') if link is not None else ''
        thumb = 'https://i.ytimg.com/vi/{}/hqdefault.jpg'.format(video_id)
        videos.append({
            'id': video_id, 'title': title, 'views': 'Views unavailable',
            'date': date, 'thumbnail': thumb,
            'url': video_url or ('https://www.youtube.com/watch?v=' + video_id),
        })
        if len(videos) >= 60:
            break
    return channel_name, videos


def _extract_lockup_videos(data):
    videos = []
    for node in _walk_dicts(data):
        if node.get('contentType') != 'LOCKUP_CONTENT_TYPE_VIDEO':
            continue
        video_id = node.get('contentId', '')
        if not isinstance(video_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id):
            continue
        metadata = node.get('metadata', {})
        lockup = metadata.get('lockupMetadataViewModel', {}) if isinstance(metadata, dict) else {}
        title = _content_text(lockup.get('title', {})) if isinstance(lockup, dict) else ''
        text_bits = []
        if isinstance(lockup, dict):
            for row in _walk_dicts(lockup.get('metadata', {})):
                part_list = row.get('metadataParts')
                if isinstance(part_list, list):
                    for part in part_list:
                        if isinstance(part, dict):
                            text_bits.append(_content_text(part.get('text', {})) or _txt(part.get('text', {})))
        joined = ' · '.join(bit for bit in text_bits if bit)
        views = next((bit for bit in text_bits if re.search(r'\bviews?\b|просмотр', bit, re.I)), 'Views unavailable')
        date = next((bit for bit in text_bits if re.search(r'\bago\b|\bstreamed\b|\bpremiered\b|\bdays?\b|\bweeks?\b|\bmonths?\b|\byears?\b|\bчас|\bдн|\bнедел|\bмесяц|\bгод', bit, re.I)), 'Date unavailable')
        videos.append({
            'id': video_id,
            'title': title or 'Untitled video',
            'views': views,
            'date': date,
            'thumbnail': _thumbnail_url(node.get('contentImage', {})) or
                         'https://i.ytimg.com/vi/{}/hqdefault.jpg'.format(video_id),
            'url': 'https://www.youtube.com/watch?v=' + video_id,
        })
    return videos


def _merge_video_metadata(primary, extra):
    """Fill missing video dates/views from a secondary source without replacing good data."""
    if not isinstance(primary, dict) or not isinstance(extra, dict):
        return primary
    extra_videos = {
        item.get('id'): item for item in (extra.get('videos') or [])
        if isinstance(item, dict) and item.get('id')
    }
    for video in primary.get('videos') or []:
        supplement = extra_videos.get(video.get('id'))
        if not supplement:
            continue
        for key, unavailable in (('date', 'Date unavailable'), ('views', 'Views unavailable')):
            if video.get(key) in (None, '', unavailable) and supplement.get(key) not in (None, '', unavailable):
                video[key] = supplement[key]
        if (not video.get('thumbnail') or 'hqdefault.jpg' in video.get('thumbnail', '')) and supplement.get('thumbnail'):
            video['thumbnail'] = supplement['thumbnail']
    return primary


def channel_videos(channel_id):
    if not re.fullmatch(r'UC[A-Za-z0-9_-]{20,30}', channel_id or ''):
        raise ValueError('Invalid channel ID')
    cache_key = ('channel', channel_id)
    cached = _cached(cache_key)
    if cached is not None:
        return cached

    # Use Google's supported API when the operator configured a key. Otherwise try
    # the public Invidious APIs, then YouTube HTML / RSS as compatibility fallbacks.
    if YOUTUBE_API_KEY:
        try:
            result = _youtube_api_channel_videos(channel_id)
            if result is not None:
                return _put_cache(cache_key, result, 90)
        except Exception as exc:
            print('[YT] YouTube Data API channel videos failed: {}: {}'.format(
                type(exc).__name__, str(exc)[:200]), flush=True)
    result = _yt_dlp_channel_videos(channel_id)
    if result and result.get('videos'):
        # Flat channel results can occasionally omit one metadata field. Fill gaps
        # from other public sources instead of returning an incomplete list early.
        needs_views = any(v.get('views') in (None, '', 'Views unavailable') for v in result['videos'])
        needs_dates = any(v.get('date') in (None, '', 'Date unavailable') for v in result['videos'])
        if needs_views or needs_dates:
            alternate = _invidious_channel_videos(channel_id)
            if alternate:
                _merge_video_metadata(result, alternate)
        if any(v.get('date') in (None, '', 'Date unavailable') for v in result['videos']):
            try:
                rss_name, rss_videos = _rss_videos(channel_id)
                if rss_name and result.get('channel') in ('', 'YouTube channel'):
                    result['channel'] = rss_name
                _merge_video_metadata(result, {'videos': rss_videos})
            except Exception as exc:
                print('[YT] RSS date fallback failed: {}: {}'.format(
                    type(exc).__name__, str(exc)[:180]), flush=True)
        return _put_cache(cache_key, result, 90)

    result = _invidious_channel_videos(channel_id)
    if result and result.get('videos'):
        return _put_cache(cache_key, result, 90)

    videos, seen, name = [], set(), 'YouTube channel'
    page_error = None
    try:
        data = _data('https://www.youtube.com/channel/' + channel_id + '/videos', timeout=8)
        for metadata in _walk(data, 'channelMetadataRenderer'):
            if isinstance(metadata.get('title'), str):
                name = metadata['title']
        for video in _walk(data, 'videoRenderer'):
            video_id = video.get('videoId')
            if not isinstance(video_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id) or video_id in seen:
                continue
            seen.add(video_id)
            videos.append({
                'id': video_id,
                'title': _txt(video.get('title')) or 'Untitled video',
                'views': (_txt(video.get('viewCountText')) or _txt(video.get('shortViewCountText'))
                          or 'Views unavailable'),
                'date': _txt(video.get('publishedTimeText')) or 'Date unavailable',
                'thumbnail': _thumbnail_url(video.get('thumbnail', {})) or
                             'https://i.ytimg.com/vi/{}/hqdefault.jpg'.format(video_id),
                'url': 'https://www.youtube.com/watch?v=' + video_id,
            })
            if len(videos) >= 60:
                break
        if not videos:
            for item in _extract_lockup_videos(data):
                if item['id'] not in seen:
                    seen.add(item['id'])
                    videos.append(item)
                    if len(videos) >= 60:
                        break
    except Exception as exc:
        page_error = exc

    if not videos or any(v['views'] == 'Views unavailable' for v in videos):
        try:
            rss_name, rss_videos = _rss_videos(channel_id)
            if rss_name and name == 'YouTube channel':
                name = rss_name
            if not videos:
                videos = rss_videos
            else:
                rss_by_id = {v['id']: v for v in rss_videos}
                for video in videos:
                    supplement = rss_by_id.get(video['id'])
                    if supplement and video['date'] == 'Date unavailable':
                        video['date'] = supplement['date']
        except Exception:
            if not videos and page_error:
                raise RuntimeError('Could not load this channel right now. Try another channel or retry later. ({})'.format(page_error))

    if not videos and page_error:
        raise RuntimeError('Could not load this channel right now. Try again later. ({})'.format(page_error))
    return _put_cache(cache_key, {'channel': name, 'videos': videos}, 90)

def page(sid, initial_channel=None, initial_query=None, language="rus", initial_tab="channels", initial_group=""):
    sid_json = json.dumps(sid)
    safe_channel = initial_channel if re.fullmatch(r'UC[A-Za-z0-9_-]{20,30}', initial_channel or '') else ""
    initial_channel_json = json.dumps(safe_channel)
    initial_query_json = json.dumps((initial_query or '').strip()[:100]).replace('<', '\\u003c')
    initial_tab_json = json.dumps('playlists' if initial_tab == 'playlists' else 'channels')
    safe_groups = {'kino', 'molchat-doma', 'white-night'}
    initial_group_json = json.dumps(initial_group if initial_group in safe_groups else '')
    featured_json = json.dumps(FEATURED_CHANNELS, ensure_ascii=False).replace('<', '\\u003c')
    document = r'''<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>СОВЕТ-OS // YOUTUBE DIRECTORY</title>
<style>
:root{color-scheme:dark;--bg:#040a05;--panel:#071209;--panel2:#0b1f0f;--line:#245c30;--green:#4af666;--dim:#2b943d;--soft:#a5ffad;--muted:#89a88e;--red:#ff7777;--toolbar:#050d07;--input:#020703;--row:#061008;--hover:#0d2112;--rule:#123a1a;--footer:#040b05;--avatar:#102916}
*{box-sizing:border-box}html,body{margin:0;min-height:100%;background:var(--bg);color:var(--green);font:13px "Courier New",monospace;text-shadow:0 0 4px rgba(74,246,102,.12)}
body{padding:14px}button,input{font:inherit}.shell{max-width:1180px;margin:0 auto;border:1px solid var(--line);background:var(--panel);min-height:calc(100vh - 28px);display:flex;flex-direction:column;box-shadow:0 0 25px rgba(0,0,0,.4)}
.top{display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap;padding:11px 14px;background:var(--panel2);border-bottom:1px solid var(--line)}.brand{font-weight:bold;letter-spacing:1px;font-size:15px}.brand .star{color:var(--soft)}.status{font-size:11px;color:var(--muted);border:1px solid var(--line);padding:5px 8px;white-space:nowrap}
.toolbar{padding:14px;border-bottom:1px solid var(--line);background:var(--toolbar)}.eyebrow{font-size:10px;letter-spacing:1.5px;color:var(--dim);margin-bottom:7px}h1{font-size:18px;margin:0 0 5px;color:var(--soft)}.subtitle{color:var(--muted);font-size:12px;line-height:1.5}
.search{display:flex;gap:7px;margin-top:13px}.search input{min-width:0;flex:1;background:var(--input);border:1px solid var(--line);color:var(--soft);padding:10px 12px;outline:none}.search input:focus{border-color:var(--green);box-shadow:0 0 0 1px rgba(74,246,102,.16)}
.btn{background:var(--row);border:1px solid var(--line);color:var(--green);padding:9px 13px;cursor:pointer;white-space:nowrap}.btn:hover,.btn:focus{background:var(--green);color:#030804;outline:none}.btn.secondary{background:var(--row);color:var(--muted)}
.content{padding:12px 14px 18px;flex:1;min-height:0}.content-head{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:10px;min-height:27px}.message{color:var(--muted);line-height:1.5}.message.error{color:var(--red)}.count{color:var(--dim);font-size:11px}
.list{display:flex;flex-direction:column;border-top:1px solid var(--line)}.channel{display:flex;gap:13px;align-items:center;padding:11px 10px;border:1px solid var(--line);border-top:0;background:var(--row);cursor:pointer;min-width:0;transition:background .12s,border-color .12s}.channel:hover,.channel:focus{background:var(--hover);border-color:var(--green);outline:none}
.avatar{height:58px;width:58px;flex:0 0 58px;border:1px solid var(--line);border-radius:50%;object-fit:cover;background:var(--avatar)}.details{min-width:0;flex:1}.name{font-weight:bold;color:var(--soft);font-size:14px;margin-bottom:5px;overflow-wrap:anywhere}.meta{font-size:11px;color:var(--dim);display:flex;gap:12px;flex-wrap:wrap;margin-bottom:4px}.description{color:var(--muted);font-size:11px;line-height:1.45;overflow-wrap:anywhere}.arrow{color:var(--dim);font-size:18px;padding:0 5px}
.video{display:flex;gap:13px;align-items:flex-start;padding:11px 10px;border:1px solid var(--line);border-top:0;background:var(--row);cursor:pointer;min-width:0}.video:hover,.video:focus{background:var(--hover);border-color:var(--green);outline:none}.thumb{width:172px;aspect-ratio:16/9;object-fit:cover;flex:0 0 172px;border:1px solid var(--line);background:var(--avatar)}.video-info{min-width:0;flex:1}.video-title{font-weight:bold;color:var(--soft);font-size:13px;line-height:1.45;margin:1px 0 9px;overflow-wrap:anywhere}.video-meta{color:var(--muted);display:flex;gap:14px;flex-wrap:wrap;font-size:11px}.video-meta span{white-space:nowrap}.video-open{font-size:10px;color:var(--dim);margin-top:8px;letter-spacing:.7px}
.empty{border:1px dashed var(--line);padding:22px;text-align:center;color:var(--muted);line-height:1.6}.footer{border-top:1px solid var(--line);padding:8px 14px;color:var(--dim);font-size:10px;display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;background:var(--footer)}
@media(max-width:600px){body{padding:0}.shell{min-height:100vh;border-left:0;border-right:0}.top{padding:10px}.toolbar,.content{padding:11px}.search{flex-direction:column}.search .btn{width:100%}.channel{gap:9px;padding:9px}.avatar{width:48px;height:48px;flex-basis:48px}.thumb{width:116px;flex-basis:116px}.video{gap:9px;padding:9px}.video-title{font-size:12px}.video-meta{gap:7px;line-height:1.5}.arrow{display:none}}
/* list-of-names style */
.list{border-top:1px solid var(--line)}
.channel{gap:0;padding:0;align-items:stretch;border:0;border-bottom:1px solid var(--rule);background:transparent}
.channel:hover,.channel:focus{background:var(--hover);outline:none}
.channel .details{display:flex;align-items:baseline;gap:14px;padding:10px 12px}
.c-num{color:var(--dim);font-size:11px;min-width:22px}
.channel .name{margin:0;font-size:15px;font-weight:normal;color:var(--soft)}
.channel .meta{margin:0 0 0 auto;font-size:11px;color:var(--dim)}
.channel:hover .name,.channel:focus .name{color:var(--green);text-shadow:0 0 6px rgba(74,246,102,.5)}
.channel .arrow{padding:0 12px;align-self:center;opacity:0}.channel:hover .arrow,.channel:focus .arrow{opacity:1}
.video,.video-head{display:grid;grid-template-columns:34px minmax(0,1fr) 108px 112px;gap:12px;align-items:baseline;padding:9px 12px;border:0;border-bottom:1px solid var(--rule);background:transparent}
.video{cursor:pointer}.video:hover,.video:focus{background:var(--hover);outline:none}
.video-head{color:var(--dim);font-size:10px;letter-spacing:1.4px;border-bottom:1px solid var(--line);cursor:default}
.v-num{color:var(--dim);font-size:11px}
.video-title{margin:0;font-weight:normal;font-size:13px;line-height:1.4;color:var(--soft);overflow-wrap:anywhere}
.video:hover .video-title,.video:focus .video-title{color:var(--green);text-shadow:0 0 6px rgba(74,246,102,.5)}
.v-date,.v-views{font-size:12px;color:var(--muted);white-space:nowrap}.v-views{text-align:right}.channel-label{display:block;color:var(--dim);font-size:10px;margin-top:3px}
.video-head .v-title,.video-head .v-date,.video-head .v-views{font-size:10px;color:var(--dim)}
@media(max-width:600px){.video,.video-head{grid-template-columns:26px minmax(0,1fr) auto;row-gap:2px}.video-title{grid-column:2/4}.v-date{grid-column:2}.v-views{grid-column:3}.video-head .v-title{grid-column:2/4}.video-head .v-date,.video-head .v-views{display:none}}
 .tabs{display:flex;gap:7px;flex-wrap:wrap;margin:10px 0}.tabs .btn.active{background:var(--green);color:var(--bg);border-color:var(--green)}.playlist-tools.hidden,.hidden{display:none!important}
/* Music collection selector — SovietOS poster-card style */
.music-deck-head{display:flex;align-items:center;justify-content:space-between;gap:10px;margin:13px 0 8px;padding:0 1px;color:var(--dim);font-size:10px;letter-spacing:1.6px;text-transform:uppercase}.music-deck-head:after{content:"ARCHIVE / 03";padding:4px 7px;border:1px solid var(--line);font-size:9px;letter-spacing:1px;color:var(--muted)}
.group-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:10px 0 14px}
.group-card{position:relative;display:grid;grid-template-columns:76px minmax(0,1fr);align-items:stretch;gap:11px;min-width:0;min-height:112px;padding:9px;text-align:left;overflow:hidden;cursor:pointer;color:var(--soft);background:linear-gradient(145deg,var(--panel2),var(--row) 72%);border:1px solid var(--line);box-shadow:inset 0 1px 0 rgba(255,255,255,.035);transition:transform .14s ease,border-color .14s ease,box-shadow .14s ease,background .14s ease}
.group-card:before{content:"";position:absolute;inset:auto -25px -36px auto;width:112px;height:112px;border:1px solid var(--line);border-radius:50%;opacity:.25;pointer-events:none}.group-card:hover,.group-card:focus{transform:translateY(-2px);border-color:var(--green);box-shadow:0 7px 20px rgba(0,0,0,.24),inset 0 0 0 1px color-mix(in srgb,var(--green) 20%,transparent);outline:none}.group-card.active{border-color:var(--green);box-shadow:0 0 0 1px var(--green),0 0 18px color-mix(in srgb,var(--green) 18%,transparent);background:linear-gradient(145deg,var(--hover),var(--row) 78%)}
.group-art{position:relative;display:flex;flex-direction:column;justify-content:space-between;align-items:flex-start;min-width:0;padding:8px 7px;border:1px solid color-mix(in srgb,var(--green) 45%,var(--line));background:linear-gradient(155deg,color-mix(in srgb,var(--green) 23%,var(--panel2)),var(--bg));overflow:hidden}.group-art:after{content:"";position:absolute;width:55px;height:55px;right:-20px;bottom:-24px;border:1px solid currentColor;border-radius:50%;opacity:.35}.group-art-mark{font-size:31px;line-height:1;font-weight:bold;color:var(--soft);text-shadow:0 0 12px color-mix(in srgb,var(--green) 45%,transparent)}.group-art-code{font-size:8px;letter-spacing:1px;color:var(--muted);white-space:nowrap}.group-kino .group-art{background:linear-gradient(155deg,#54231f,#1d0d0e 75%);border-color:#9a4a3e}.group-kino .group-art-mark{color:#ffd2b5}.group-molchat-doma .group-art{background:linear-gradient(155deg,#244153,#0b1720 76%);border-color:#4b788f}.group-molchat-doma .group-art-mark{color:#c3e6ee}.group-white-night .group-art{background:linear-gradient(155deg,#51422c,#17130d 76%);border-color:#90764a}.group-white-night .group-art-mark{color:#ffe7a9}
.group-copy{display:flex;flex-direction:column;align-items:flex-start;justify-content:center;min-width:0;gap:5px}.group-copy b{font-size:12px;line-height:1.35;letter-spacing:.6px;color:var(--soft);overflow-wrap:anywhere}.group-copy small{color:var(--muted);font-size:10px;line-height:1.4}.group-open{margin-top:auto;padding-top:5px;color:var(--dim);font-size:9px;letter-spacing:1px}.group-card:hover .group-open,.group-card.active .group-open{color:var(--green)}
.group-custom .group-art{background:linear-gradient(155deg,var(--panel2),var(--bg));border-style:dashed}.group-custom .group-art-mark{font-size:28px}.group-custom .group-copy b{font-size:12px}
.music-actions{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.15fr);gap:9px;margin:10px 0 2px}.create-list,.music-search{display:flex;gap:7px;min-width:0;margin:0;padding:8px;background:var(--row);border:1px solid var(--line)}.create-list input,.music-search input{min-width:0;flex:1;width:100%;background:var(--input);border:1px solid var(--line);color:var(--soft);padding:9px 10px;font:inherit;outline:none}.create-list input:focus,.music-search input:focus{border-color:var(--green);box-shadow:0 0 0 1px color-mix(in srgb,var(--green) 24%,transparent)}.create-list .btn,.music-search .btn{padding:8px 10px;font-size:10px}.track-add{background:transparent;border:1px solid var(--line);color:var(--green);padding:4px 7px;font:inherit;font-size:10px;cursor:pointer;white-space:nowrap}.track-add:hover{background:var(--green);color:var(--bg)}.video{grid-template-columns:34px minmax(0,1fr) 108px 112px 86px;align-items:center}.video-head{grid-template-columns:34px minmax(0,1fr) 108px 112px 86px}.playlist-empty{padding:18px;border:1px dashed var(--line);color:var(--muted);line-height:1.6;background:linear-gradient(145deg,var(--row),transparent)}.track-remove{border-color:var(--red);color:var(--red)}
@media(max-width:760px){.group-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.music-actions{grid-template-columns:1fr}}
@media(max-width:760px){
.video,.video-head{grid-template-columns:28px minmax(0,1fr) 92px 92px 78px;gap:8px;padding:9px 8px}
.v-date,.v-views{font-size:10px}
.track-add{font-size:9px;padding:4px 5px}
}
@media(max-width:560px){
.group-grid{grid-template-columns:1fr}
.music-actions{grid-template-columns:1fr}
.create-list,.music-search{flex-wrap:wrap}
.create-list .btn,.music-search .btn{width:100%}
.video,.video-head{grid-template-columns:24px minmax(0,1fr);gap:5px 8px;padding:10px 8px;align-items:start}
.video-head{grid-template-columns:24px minmax(0,1fr)}
.video-title{grid-column:2;grid-row:1;min-width:0}
.v-date{grid-column:2;grid-row:2;white-space:normal}
.v-views{grid-column:2;grid-row:3;text-align:left;white-space:normal}
.video-head .v-title{grid-column:2;grid-row:1}
.video-head .v-date,.video-head .v-views{display:none}
.track-add{grid-column:2;grid-row:4;justify-self:start;margin-top:3px}
.v-num{grid-column:1;grid-row:1/5}
}
body[data-theme="amber"]{--bg:#0a0702;--panel:#120d04;--panel2:#1d1305;--line:#6b4a12;--green:#ffb000;--dim:#b37b00;--soft:#ffd36b;--muted:#c09a55;--toolbar:#100b03;--input:#070501;--row:#140e04;--hover:#251904;--rule:#49300b;--footer:#0a0702;--avatar:#251904}
body[data-theme="ice"]{--bg:#02070c;--panel:#06121b;--panel2:#0b1e2b;--line:#1f5a7a;--green:#6fd8ff;--dim:#3d9fc7;--soft:#b6edff;--muted:#8bbdce;--toolbar:#04101a;--input:#02070c;--row:#06121b;--hover:#0c2432;--rule:#17465d;--footer:#02070c;--avatar:#0c2432}
body.horny-mode{--bg:#120409;--panel:#1c0710;--panel2:#240b16;--line:#8c2a55;--green:#ff3399;--dim:#b3246b;--soft:#ff99cc;--muted:#d77eaa;--toolbar:#18050d;--input:#100309;--row:#1c0710;--hover:#310c1d;--rule:#65203f;--footer:#120409;--avatar:#310c1d;--red:#ff6699}
body{background:var(--bg);color:var(--green)}.shell{background:var(--panel);border-color:var(--line)}.top{background:var(--panel2);border-color:var(--line)}.toolbar{background:var(--toolbar)}.search input{background:var(--input);color:var(--soft);border-color:var(--line)}.channel,.video{background:var(--row);border-color:var(--rule)}.channel:hover,.channel:focus,.video:hover,.video:focus{background:var(--hover);border-color:var(--green)}.footer{background:var(--footer);border-color:var(--line);color:var(--dim)}.btn{background:var(--row);border-color:var(--line);color:var(--green)}.btn.secondary{background:var(--row);color:var(--muted)}.avatar,.thumb{background:var(--avatar);border-color:var(--line)}
</style>
</head>
<body>
<div class="shell">
<header class="top"><div class="brand"><span class="star">★</span> СОВЕТ-OS <span style="color:var(--dim)">// YOUTUBE DIRECTORY</span></div><div class="status">NETD / CHANNEL INDEX / YOUTUBE EMBED</div></header>
<section class="toolbar"><div class="eyebrow">ВНЕШНИЙ ИНФОРМАЦИОННЫЙ ШЛЮЗ · YT-01</div><div class="tabs"><button class="btn active" id="tab-channels" type="button">КАНАЛЫ</button><button class="btn" id="tab-playlists" type="button">ПЛЕЙЛИСТЫ / МУЗЫКА</button></div><h1 id="page-title">Каналы YouTube</h1><div class="subtitle" id="page-subtitle">Выберите канал — откроется список его видео. Нет нужного канала? Найдите его по названию.</div>
<form class="search" id="search-form"><input id="query" type="search" placeholder="Название канала или автора…" autocomplete="off" aria-label="Поиск YouTube каналов"><button class="btn" type="submit">⌕ ПОИСК КАНАЛОВ</button></form>
<div class="playlist-tools hidden" id="playlist-tools"><div class="music-deck-head"><span>КАТАЛОГ МУЗЫКИ / MUSIC COLLECTIONS</span></div><div class="group-grid" id="playlist-groups"></div><div class="music-actions"><form class="create-list" id="create-list-form"><input id="new-list-name" maxlength="32" placeholder="Название своей группы…" autocomplete="off"><button class="btn" type="submit">＋ СОЗДАТЬ ГРУППУ</button></form><div class="music-search"><input id="music-query" type="search" placeholder="Искать песню или исполнителя…" autocomplete="off"><button class="btn" id="music-search-btn" type="button">⌕ ИСКАТЬ ТРЕКИ</button></div></div></div></section>
<main class="content"><div class="content-head"><div id="status" class="message">Загрузка списка каналов…</div><div id="count" class="count"></div></div><div id="results" class="list"></div></main>
<footer class="footer"><span>СОВЕТ-OS // БЭСМ-1986 WORKSTATION</span><span>CHANNEL DATA VIA PUBLIC SOURCES · PLAYBACK VIA YOUTUBE</span></footer>
</div>
<script>
const SID=__SID__;const INITIAL_CHANNEL=__INITIAL_CHANNEL__;const INITIAL_QUERY=__INITIAL_QUERY__;const INITIAL_TAB=__INITIAL_TAB__;const INITIAL_GROUP=__INITIAL_GROUP__;const FEATURED=__FEATURED__;const API='/__sos/api/';const $=id=>document.getElementById(id);let lastQuery='',activeTab='channels',activePlaylist='',targetPlaylist='';
const CURATED=[
 {id:'kino',name:'КИНО',query:'Кино группа лучшие песни official',note:'Советский рок · Виктор Цой'},
 {id:'molchat-doma',name:'MOLCHAT DOMA',query:'Molchat Doma best songs official',note:'Post-punk · coldwave'},
 {id:'white-night',name:'WHITE NIGHT — БЕЛАЯ НОЧЬ',query:'Белая ночь русская песня',note:'Русская песня · поиск оригинальной записи и похожих треков'}
];
const LISTS_KEY='sovietos_music_groups_v1';
function esc(v){return String(v||'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function setStatus(message,error=false){$('status').textContent=message;$('status').className=error?'message error':'message'}
function setViewerRoute(channelId){const query='https://www.youtube.com/?sos_channels=1'+(channelId?'&channel='+encodeURIComponent(channelId):'');const hash=channelId?'#channel='+encodeURIComponent(channelId):'#search';try{history.pushState({channel:channelId||''},'',location.pathname+location.search.split('&channel=')[0]+hash)}catch(e){}try{parent.postMessage({type:'sos-viewer-navigation',url:query},location.origin)}catch(e){}}
async function request(path){const controller=new AbortController();const timer=setTimeout(()=>controller.abort(),75000);try{const r=await fetch(path,{signal:controller.signal,cache:'no-store',credentials:'same-origin'});const d=await r.json().catch(()=>({error:'Invalid response from server'}));if(!r.ok)throw new Error(d.error||'Request failed ('+r.status+')');return d}catch(err){if(err&&err.name==='AbortError')throw new Error('YouTube is taking too long to respond. Retry in a moment.');throw err}finally{clearTimeout(timer)}}
function setTab(tab){activeTab=tab;$('tab-channels').classList.toggle('active',tab==='channels');$('tab-playlists').classList.toggle('active',tab==='playlists');$('search-form').classList.toggle('hidden',tab!=='channels');$('playlist-tools').classList.toggle('hidden',tab!=='playlists');$('page-title').textContent=tab==='channels'?'Каналы YouTube':'Музыкальные группы и плейлисты';$('page-subtitle').textContent=tab==='channels'?'Выберите канал и просматривайте его загрузки.':'Готовые музыкальные группы и ваши собственные сборники.';if(tab==='playlists'){renderGroups();showPlaylistHome() }else showFeatured(false)}
function getLists(){try{const value=JSON.parse(localStorage.getItem(LISTS_KEY)||'[]');return Array.isArray(value)?value:[]}catch(e){return []}}
function saveLists(lists){try{localStorage.setItem(LISTS_KEY,JSON.stringify(lists))}catch(e){setStatus('Не удалось сохранить плейлисты: хранилище браузера недоступно.',true)}}
function renderGroups(){const lists=getLists();const marks={'kino':['К','USSR ROCK','group-kino'],'molchat-doma':['МД','POST-PUNK','group-molchat-doma'],'white-night':['БН','RUSSIAN POP','group-white-night']};const html=CURATED.map(g=>{const mark=marks[g.id]||['♫','MUSIC',''];return `<button class="group-card ${mark[2]} ${activePlaylist===g.id?'active':''}" data-group="${esc(g.id)}" aria-label="Open ${esc(g.name)} collection"><span class="group-art" aria-hidden="true"><span class="group-art-mark">${mark[0]}</span><span class="group-art-code">${mark[1]}</span></span><span class="group-copy"><b>${esc(g.name)}</b><small>${esc(g.note)}</small><span class="group-open">ОТКРЫТЬ ПОДБОРКУ　↗</span></span></button>`}).join('')+lists.map(g=>`<button class="group-card group-custom ${activePlaylist===g.id?'active':''}" data-group="${esc(g.id)}"><span class="group-art" aria-hidden="true"><span class="group-art-mark">♫</span><span class="group-art-code">PERSONAL</span></span><span class="group-copy"><b>▣ ${esc(g.name)}</b><small>${(g.tracks||[]).length} сохранённых треков</small><span class="group-open">ОТКРЫТЬ ГРУППУ　↗</span></span></button>`).join('');$('playlist-groups').innerHTML=html||'<div class="playlist-empty">Создайте свою группу треков.</div>'} 
function showPlaylistHome(){activePlaylist='';renderGroups();$('page-title').textContent='Музыкальные группы и плейлисты';$('count').textContent=CURATED.length+' COLLECTIONS · '+getLists().length+' PERSONAL';setStatus('Выберите подборку. Внутри можно сохранять понравившиеся треки в свои группы.');$('results').className='list';$('results').innerHTML='<div class="playlist-empty">Выберите одну из подборок выше: <b>КИНО</b>, <b>MOLCHAT DOMA</b> или <b>WHITE NIGHT / БЕЛАЯ НОЧЬ</b>. Можно также создать собственную группу, а затем добавлять в неё треки из поиска.</div>'}
$('tab-channels').addEventListener('click',()=>setTab('channels'));$('tab-playlists').addEventListener('click',()=>setTab('playlists'));
$('create-list-form').addEventListener('submit',e=>{e.preventDefault();const name=$('new-list-name').value.trim();if(!name)return;const lists=getLists();const id='custom-'+Date.now().toString(36);lists.push({id,name,tracks:[]});saveLists(lists);$('new-list-name').value='';activePlaylist=id;targetPlaylist=id;renderGroups();renderSavedList(id);setStatus('Группа «'+name+'» создана.');});
$('playlist-groups').addEventListener('click',e=>{const btn=e.target.closest('[data-group]');if(btn)openGroup(btn.dataset.group)});
async function openGroup(id){activePlaylist=id;renderGroups();const curated=CURATED.find(g=>g.id===id);if(curated){$('page-title').textContent=curated.name;$('count').textContent='MUSIC SEARCH';$('results').className='list';$('results').innerHTML='';setStatus('Ищем треки для '+curated.name+'…');try{const data=await request(API+'youtube-music?q='+encodeURIComponent(curated.query)+'&sid='+encodeURIComponent(SID));renderMusicResults(data.videos||[],true);setStatus((data.videos||[]).length+' треков найдено. Нажмите на трек для воспроизведения или ＋ СОХРАНИТЬ.')}catch(err){setStatus(err.message,true);$('results').innerHTML='<div class="playlist-empty">'+esc(err.message)+'<br><button class="btn" id="retry-music" type="button">ПОВТОРИТЬ</button></div>';$('retry-music')?.addEventListener('click',()=>openGroup(id))}return}renderSavedList(id)}
function renderSavedList(id){targetPlaylist=id;const list=getLists().find(x=>x.id===id);if(!list){showPlaylistHome();return}$('page-title').textContent='▣ '+list.name;$('count').textContent=(list.tracks||[]).length+' TRACKS';setStatus('Ваша сохранённая группа. Вы можете удалить трек кнопкой УБРАТЬ.');$('results').className='list';$('results').innerHTML=(list.tracks||[]).map((v,i)=>videoRow(v,i,false,true)).join('')||'<div class="playlist-empty">Пока пусто. Откройте подборку или найдите песню, затем нажмите ＋ СОХРАНИТЬ.</div>'}
function videoRow(v,i,allowSave=true,allowRemove=false){const add=allowSave?`<button class="track-add" type="button" data-action="save" data-id="${esc(v.id)}" data-title="${esc(v.title)}" data-url="${esc(v.url)}" data-date="${esc(v.date)}" data-views="${esc(v.views)}" data-channel="${esc(v.channel)}">＋ СОХРАНИТЬ</button>`:allowRemove?`<button class="track-add track-remove" type="button" data-action="remove" data-id="${esc(v.id)}">УБРАТЬ</button>`:'';return `<div class="video" role="link" tabindex="0" data-url="${esc(v.url)}"><span class="v-num">${String(i+1).padStart(2,'0')}</span><span class="video-title">${esc(v.title)}<small class="channel-label">${esc(v.channel||'')}</small></span><span class="v-date">${esc(v.date||'Date unavailable')}</span><span class="v-views">${esc(v.views||'Views unavailable')}</span>${add}</div>`}
function renderMusicResults(videos,allowSave){$('count').textContent=videos.length+' TRACKS';$('results').className='list';$('results').innerHTML=(videos.length?'<div class="video-head"><span></span><span class="v-title">НАЗВАНИЕ / ИСПОЛНИТЕЛЬ</span><span class="v-date">ДАТА</span><span class="v-views">ПРОСМОТРЫ</span><span></span></div>':'')+videos.map((v,i)=>videoRow(v,i,allowSave,false)).join('')||'<div class="playlist-empty">Ничего не найдено. Попробуйте другое название.</div>'}
$('music-search-btn').addEventListener('click',searchMusic);$('music-query').addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();searchMusic()}});
async function searchMusic(){const q=$('music-query').value.trim();if(!q)return;activePlaylist=targetPlaylist||'';renderGroups();$('page-title').textContent='ПОИСК ТРЕКОВ: '+q;$('results').innerHTML='';setStatus('Ищем видео и музыку…');try{const d=await request(API+'youtube-music?q='+encodeURIComponent(q)+'&sid='+encodeURIComponent(SID));renderMusicResults(d.videos||[],true);setStatus((d.videos||[]).length+' результатов. Сохраните понравившиеся треки в свою группу.')}catch(err){setStatus(err.message,true);$('results').innerHTML='<div class="playlist-empty">'+esc(err.message)+'</div>'}}
function saveTrack(button){const lists=getLists();let list=lists.find(x=>x.id===targetPlaylist);if(!list){list=lists.find(x=>x.id==='custom-saved');if(!list){list={id:'custom-saved',name:'Избранное',tracks:[]};lists.unshift(list);targetPlaylist='custom-saved'}}const id=button.dataset.id;if((list.tracks||[]).some(t=>t.id===id)){setStatus('Этот трек уже есть в «'+list.name+'».');return}list.tracks=list.tracks||[];list.tracks.push({id,title:button.dataset.title,url:button.dataset.url,date:button.dataset.date,views:button.dataset.views,channel:button.dataset.channel});saveLists(lists);renderGroups();setStatus('Добавлено в «'+list.name+'».');}
$('results').addEventListener('click',e=>{const button=e.target.closest('[data-action]');if(button){e.stopPropagation();if(button.dataset.action==='save')saveTrack(button);else if(button.dataset.action==='remove'){const lists=getLists();const list=lists.find(x=>x.id===activePlaylist);if(list){list.tracks=(list.tracks||[]).filter(t=>t.id!==button.dataset.id);saveLists(lists);renderSavedList(activePlaylist);renderGroups()}}return}const el=e.target.closest('.channel,.video');if(el)activate(el)});
$('results').addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){const el=e.target.closest('.channel,.video');if(el&&!e.target.closest('button')){e.preventDefault();activate(el)}}});
$('search-form').addEventListener('submit',async e=>{e.preventDefault();setTabIfNeeded();const q=$('query').value.trim();if(!q){lastQuery='';showFeatured();return}lastQuery=q;setViewerRoute('');$('page-title').textContent='Поиск каналов YouTube';$('results').className='list';$('results').innerHTML='';$('count').textContent='';setStatus('ПОИСК КАНАЛОВ…');try{const d=await request(API+'youtube-search?q='+encodeURIComponent(q)+'&sid='+encodeURIComponent(SID));const channels=d.channels||[];$('count').textContent=channels.length+' CHANNELS';setStatus(channels.length?'Найдены каналы. Выберите канал для просмотра видео.':'Каналы не найдены. Попробуйте другое название.');$('results').innerHTML=channels.map((c,i)=>`<div class="channel" role="button" tabindex="0" aria-label="Open ${esc(c.title)}" data-id="${esc(c.id)}"><div class="details"><span class="c-num">${String(i+1).padStart(2,'0')}</span><div class="name">${esc(c.title)}</div><div class="meta">${esc(c.handle||'')}</div></div><span class="arrow">›</span></div>`).join('')||'<div class="empty">Каналы не найдены.<br>Проверьте запрос и попробуйте ещё раз.</div>';}catch(err){setStatus(err.message,true);$('results').innerHTML='<div class="empty">Не удалось получить результаты.<br>'+esc(err.message)+'<br><button class="btn secondary" type="button" id="retry-search">ПОВТОРИТЬ</button></div>';const retry=$('retry-search');if(retry)retry.addEventListener('click',()=>$('search-form').requestSubmit())}});
function setTabIfNeeded(){if(activeTab!=='channels')setTab('channels')}
function showFeatured(remember=true){if(remember)setViewerRoute('');$('page-title').textContent='Каналы YouTube';$('count').textContent=FEATURED.length+' CHANNELS';setStatus('Выберите канал, чтобы увидеть список его видео.');$('results').className='list';$('results').innerHTML=FEATURED.map((c,i)=>`<div class="channel" role="button" tabindex="0" aria-label="Open ${esc(c.title)}" data-id="${esc(c.id||'')}" data-q="${esc(c.query||'')}"><div class="details"><span class="c-num">${String(i+1).padStart(2,'0')}</span><div class="name">${esc(c.title)}</div></div><span class="arrow">›</span></div>`).join('')}
async function openChannel(id,options={}){if(options.remember!==false)setViewerRoute(id);setStatus('ЗАГРУЗКА СПИСКА ВИДЕО…');$('results').innerHTML='';$('count').textContent='';try{const d=await request(API+'youtube-channel?id='+encodeURIComponent(id)+'&sid='+encodeURIComponent(SID));const videos=d.videos||[];$('page-title').textContent=d.channel||'YouTube channel';$('count').textContent=videos.length+' VIDEOS';$('status').innerHTML='<button class="btn secondary" id="back-search" type="button">← К СПИСКУ КАНАЛОВ</button>';$('back-search').addEventListener('click',()=>{setViewerRoute('');if(lastQuery){$('query').value=lastQuery;$('search-form').requestSubmit()}else showFeatured(false)});$('results').className='list';$('results').innerHTML=(videos.length?'<div class="video-head"><span></span><span class="v-title">НАЗВАНИЕ</span><span class="v-date">ДАТА</span><span class="v-views">ПРОСМОТРЫ</span><span></span></div>':'')+videos.map((v,i)=>videoRow(v,i,false,false)).join('')||'<div class="empty">Для этого канала видео не найдены.</div>';}catch(err){setStatus(err.message,true);$('results').innerHTML='<div class="empty">Не удалось загрузить видео канала.<br>'+esc(err.message)+'<br><button class="btn secondary" type="button" id="retry-channel">ПОВТОРИТЬ</button></div>';const retry=$('retry-channel');if(retry)retry.addEventListener('click',()=>openChannel(id,{remember:false}))}}
function activate(el){if(el.classList.contains('channel')){if(el.dataset.q&&!el.dataset.id){$('query').value=el.dataset.q;$('search-form').requestSubmit()}else openChannel(el.dataset.id)}else if(el.classList.contains('video'))location.href='/__sos/api/proxy?sid='+encodeURIComponent(SID)+'&entry=1&url='+encodeURIComponent(el.dataset.url)}
window.addEventListener('message',e=>{if(e.origin!==location.origin||!e.data||e.data.type!=='sos-viewer-theme')return;applyTheme(e.data.theme,e.data.horny_mode)});
try{parent.postMessage({type:'sos-viewer-ready'},location.origin)}catch(e){}
function applyTheme(theme,horny){document.body.dataset.theme=['green','amber','ice'].includes(theme)?theme:'green';document.body.classList.toggle('horny-mode',!!horny)}
if(INITIAL_TAB==='playlists'){setTab('playlists');if(INITIAL_GROUP){openGroup(INITIAL_GROUP)}else if(INITIAL_QUERY){$('music-query').value=INITIAL_QUERY;searchMusic()}else{showPlaylistHome()}}else if(INITIAL_CHANNEL){setTab('channels');openChannel(INITIAL_CHANNEL,{remember:false})}else if(INITIAL_QUERY){setTab('channels');$('query').value=INITIAL_QUERY;$('search-form').requestSubmit()}else{setTab('channels');showFeatured(false)}
</script>
</body>
</html>'''
    page_html = (document.replace('__SID__', sid_json).replace('__INITIAL_CHANNEL__', initial_channel_json)
                 .replace('__INITIAL_QUERY__', initial_query_json).replace('__INITIAL_TAB__', initial_tab_json)
                 .replace('__INITIAL_GROUP__', initial_group_json).replace('__FEATURED__', featured_json))
    if language == "eng":
        page_html = page_html.replace('<html lang="ru">', '<html lang="en">')
        translations = (
            ("ВНЕШНИЙ ИНФОРМАЦИОННЫЙ ШЛЮЗ", "EXTERNAL INFORMATION GATEWAY"),
            ("КАНАЛЫ", "CHANNELS"),
            ("ПЛЕЙЛИСТЫ / МУЗЫКА", "PLAYLISTS / MUSIC"),
            ("Каналы YouTube", "YouTube channels"),
            ("Музыкальные группы и плейлисты", "Music groups and playlists"),
            ("Выберите канал — откроется список его видео. Нет нужного канала? Найдите его по названию.",
             "Choose a channel to see its videos. Can't find it? Search by name."),
            ("Выберите канал и просматривайте его загрузки.", "Choose a channel and browse its uploads."),
            ("Готовые музыкальные группы и ваши собственные сборники.", "Curated music groups and your own collections."),
            ("Название канала или автора…", "Channel or creator name…"),
            ("Поиск YouTube каналов", "Search YouTube channels"),
            ("⌕ ПОИСК КАНАЛОВ", "⌕ SEARCH CHANNELS"),
            ("Найти канал", "Find a channel"),
            ("Искать канал…", "Search for a channel…"),
            ("Название своей группы…", "Name your playlist…"),
            ("＋ СОЗДАТЬ ГРУППУ", "＋ CREATE PLAYLIST"),
            ("ОТКРЫТЬ ПОДБОРКУ", "OPEN COLLECTION"),
            ("ОТКРЫТЬ ГРУППУ", "OPEN PLAYLIST"),
            ("КАТАЛОГ МУЗЫКИ / MUSIC COLLECTIONS", "MUSIC COLLECTIONS / ARCHIVE"),
            ("Искать песню или исполнителя…", "Search for a song or artist…"),
            ("⌕ ИСКАТЬ ТРЕКИ", "⌕ SEARCH TRACKS"),
            ("Загрузка списка каналов…", "Loading channel list…"),
            ("Выберите подборку. Внутри можно сохранять понравившиеся треки в свои группы.",
             "Choose a collection. Save tracks you like to your own playlists."),
            ("Выберите подборку.", "Choose a collection."),
            ("Внутри можно сохранять понравившиеся треки в свои группы.", "Save tracks you like to your own playlists."),
            ("Выберите одну из подборок выше: <b>КИНО</b>, <b>MOLCHAT DOMA</b> или <b>WHITE NIGHT / БЕЛАЯ НОЧЬ</b>. Можно также создать собственную группу, а затем добавлять в неё треки из поиска.",
             "Choose a collection above: <b>KINO</b>, <b>MOLCHAT DOMA</b> or <b>WHITE NIGHT</b>. You can also create your own playlist and add tracks from search."),
            ("Советский рок · Виктор Цой", "Soviet rock · Viktor Tsoi"),
            ("Русская песня · поиск оригинальной записи и похожих треков", "Russian song · find the original recording and related tracks"),
            ("сохранённых треков", "saved tracks"),
            ("ОТКРЫТЬ ПОДБОРКУ", "OPEN COLLECTION"),
            ("ОТКРЫТЬ ГРУППУ", "OPEN PLAYLIST"),
            ("Создайте свою группу треков.", "Create your own playlist."),
            ("Группа «", "Playlist “"),
            ("» создана.", "” created."),
            ("Ищем треки для ", "Searching tracks for "),
            (" треков найдено. Нажмите на трек для воспроизведения или ＋ СОХРАНИТЬ.", " tracks found. Select a track to play it or ＋ SAVE."),
            ("Ваша сохранённая группа. Вы можете удалить трек кнопкой УБРАТЬ.", "Your saved playlist. Use REMOVE to delete a track."),
            ("Пока пусто. Откройте подборку или найдите песню, затем нажмите ＋ СОХРАНИТЬ.", "Nothing here yet. Open a collection or search for a song, then select ＋ SAVE."),
            ("НАЗВАНИЕ / ИСПОЛНИТЕЛЬ", "TITLE / ARTIST"),
            ("ПРОСМОТРЫ", "VIEWS"),
            ("ДАТА", "DATE"),
            ("НАЗВАНИЕ", "TITLE"),
            ("＋ СОХРАНИТЬ", "＋ SAVE"),
            ("УБРАТЬ", "REMOVE"),
            ("ПОВТОРИТЬ", "RETRY"),
            ("ПОИСК ТРЕКОВ: ", "TRACK SEARCH: "),
            ("Ищем видео и музыку…", "Searching videos and music…"),
            (" результатов. Сохраните понравившиеся треки в свою группу.", " results. Save tracks you like to your playlist."),
            ("Этот трек уже есть в «", "This track is already in “"),
            ("Добавлено в «", "Added to “"),
            ("Не удалось сохранить плейлисты: хранилище браузера недоступно.", "Could not save playlists: browser storage is unavailable."),
            ("Ничего не найдено. Попробуйте другое название.", "No results found. Try a different search."),
            ("Избранное", "Favorites"),
            ("Каналы не найдены.", "No channels found."),
            ("Поиск каналов YouTube", "Search YouTube channels"),
            ("ПОИСК КАНАЛОВ…", "SEARCHING CHANNELS…"),
            ("Найдены каналы. Выберите канал для просмотра видео.", "Channels found. Select a channel to view its videos."),
            ("Каналы не найдены. Попробуйте другое название.", "No channels found. Try another name."),
            ("Попробуйте другое название.", "Try another search."),
            ("Проверьте запрос и попробуйте ещё раз.", "Check the query and try again."),
            ("Не удалось получить результаты.", "Could not load results."),
            ("Выберите канал, чтобы увидеть список его видео.", "Select a channel to see its videos."),
            ("ЗАГРУЗКА СПИСКА ВИДЕО…", "LOADING VIDEO LIST…"),
            ("← К СПИСКУ КАНАЛОВ", "← BACK TO CHANNELS"),
            ("Для этого канала видео не найдены.", "No videos were found for this channel."),
            ("Не удалось загрузить видео канала.", "Could not load channel videos."),
            ("Каналы не найдены. Попробуйте другое название.", "No channels found. Try another name."),
            ("Попробуйте другое название.", "Try another search."),
            ("Ищем", "Searching"),
            ("Откройте подборку", "Open a collection"),
            ("Белая ночь русская песня", "Белая ночь русская песня"),
            ("WHITE NIGHT — БЕЛАЯ НОЧЬ", "WHITE NIGHT"),
            ("СОВЕТ-OS // БЭСМ-1986 WORKSTATION", "SOVIET-OS // BESM-1986 WORKSTATION"),
            ("ВИДЕО С YOUTUBE", "YOUTUBE VIDEO"),
            ("ПОИСК КАНАЛОВ YOUTUBE", "YOUTUBE CHANNEL SEARCH"),
            ("Выберите канал, чтобы увидеть список его видео.", "Select a channel to see its videos."),
            ("Для этого канала видео не найдены.", "No videos were found for this channel."),
            ("Не удалось загрузить видео канала.", "Could not load channel videos."),
            ("Не удалось получить результаты.", "Could not load results."),
            ("Проверьте запрос и попробуйте ещё раз.", "Check the query and try again."),
            ("Не удалось сохранить плейлисты: хранилище браузера недоступно.", "Could not save playlists: browser storage is unavailable."),
            ("Создайте свою группу треков.", "Create your own playlist."),
            ("Пока пусто. Откройте подборку или найдите песню, затем нажмите ＋ СОХРАНИТЬ.", "Nothing here yet. Open a collection or search for a song, then select ＋ SAVE."),
            ("Ваша сохранённая группа. Вы можете удалить трек кнопкой УБРАТЬ.", "Your saved playlist. Use REMOVE to delete a track."),
            ("Этот трек уже есть в «", "This track is already in “"),
            ("Добавлено в «", "Added to “"),
            ("» создана.", "” created."),
            ("ПОИСК КАНАЛОВ…", "SEARCHING CHANNELS…"),
            ("ЗАГРУЗКА КАНАЛА ", "LOADING CHANNEL "),
            ("ЗАГРУЗКА…", "LOADING…"),
            ("КАНАЛЫ НЕ НАЙДЕНЫ", "NO CHANNELS FOUND"),
        )
        for source, target in translations:
            page_html = page_html.replace(source, target)
    return page_html
