import json
import re
import time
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


# Public instances listed by the Invidious project documentation. Their uptime and
# YouTube backend access can vary, so every request has a short timeout and fallback.
INVIDIOUS_INSTANCES = (
    'https://invidious.nerdvpn.de',
    'https://invidious.tiekoetter.com',
    'https://yt.chocolatemoo53.com',
    'https://inv.nadeko.net',
)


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


def _invidious_channels(query):
    errors = []
    for instance in INVIDIOUS_INSTANCES:
        try:
            url = instance + '/api/v1/search?' + urllib.parse.urlencode({
                'q': query, 'type': 'channel', 'sort': 'relevance'
            })
            data = _request_json(url)
            if not isinstance(data, list):
                raise RuntimeError('Unexpected channel search response')
            out, seen = [], set()
            for item in data:
                if not isinstance(item, dict):
                    continue
                channel_id = item.get('authorId') or item.get('channelId') or ''
                if not re.fullmatch(r'UC[A-Za-z0-9_-]{20,30}', str(channel_id)) or channel_id in seen:
                    continue
                seen.add(channel_id)
                author_url = str(item.get('authorUrl') or '')
                handle = author_url if author_url.startswith('/') else ''
                subscribers = item.get('subCount') or item.get('subscribers') or ''
                subscribers_text = (_compact_count(subscribers) + ' subscribers') if subscribers else ''
                out.append({
                    'id': channel_id,
                    'title': str(item.get('author') or item.get('title') or 'YouTube channel'),
                    'handle': handle,
                    'subscribers': subscribers_text,
                    'description': str(item.get('description') or '')[:500],
                    'thumbnail': _invidious_thumbnail(item.get('authorThumbnails')),
                })
                if len(out) >= 30:
                    break
            if out:
                return out
        except Exception as exc:
            errors.append(str(exc))
    return None


def _invidious_channel_videos(channel_id):
    for instance in INVIDIOUS_INSTANCES:
        try:
            videos, seen, channel_name = [], set(), 'YouTube channel'
            continuation = ''
            legacy_page = 1
            for _ in range(3):
                params = {'sort_by': 'newest'}
                if continuation:
                    params['continuation'] = continuation
                else:
                    params['page'] = legacy_page
                url = instance + '/api/v1/channels/' + urllib.parse.quote(channel_id, safe='') + '/videos?' + urllib.parse.urlencode(params)
                data = _request_json(url)
                # Current Invidious versions return {videos, continuation}; older
                # versions return a plain array and use the page= query parameter.
                if isinstance(data, dict):
                    entries = data.get('videos', [])
                    continuation = str(data.get('continuation') or '')
                    legacy_page += 1
                elif isinstance(data, list):
                    entries = data
                    continuation = ''
                    legacy_page += 1
                else:
                    raise RuntimeError('Unexpected channel video response')
                if not isinstance(entries, list) or not entries:
                    break
                if channel_name == 'YouTube channel' and isinstance(entries[0], dict):
                    channel_name = str(entries[0].get('author') or channel_name)
                for item in entries:
                    if not isinstance(item, dict):
                        continue
                    video_id = str(item.get('videoId') or '')
                    if not re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id) or video_id in seen:
                        continue
                    seen.add(video_id)
                    published = item.get('published')
                    date_text = str(item.get('publishedText') or '')
                    try:
                        published_num = int(published)
                        date_text = datetime.fromtimestamp(published_num, timezone.utc).strftime('%Y-%m-%d')
                    except (TypeError, ValueError, OSError, OverflowError):
                        date_text = date_text or 'Date unavailable'
                    views = item.get('viewCount')
                    views_text = _compact_count(views) + ' views' if views is not None else 'Views unavailable'
                    thumbnail = _invidious_thumbnail(
                        item.get('videoThumbnails'),
                        'https://i.ytimg.com/vi/{}/hqdefault.jpg'.format(video_id),
                    )
                    videos.append({
                        'id': video_id,
                        'title': str(item.get('title') or 'Untitled video'),
                        'views': views_text,
                        'date': date_text,
                        'thumbnail': thumbnail,
                        'url': 'https://www.youtube.com/watch?v=' + video_id,
                    })
                    if len(videos) >= 60:
                        break
                if len(videos) >= 60 or not continuation:
                    # If the legacy endpoint returned a full 30-item page, ask for page 2.
                    if isinstance(data, list) and len(entries) >= 30:
                        continue
                    break
            if videos:
                return {'channel': channel_name, 'videos': videos}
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


def _request_text(url, timeout=16):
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


def _data(url):
    return _extract_json_assignment(_request_text(url))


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


def search_channels(query):
    query = (query or '').strip()
    if not query:
        return {'channels': []}
    cache_key = ('search', query.casefold())
    cached = _cached(cache_key)
    if cached is not None:
        return cached

    # Prefer the public Invidious JSON API; it returns channel-only results and avoids
    # depending on YouTube's frequently changing search-result HTML.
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
        raise RuntimeError('Channel search is temporarily unavailable. Try again in a moment. ({})'.format(last_error))
    return _put_cache(cache_key, {'channels': []}, 35)

def _rss_videos(channel_id):
    url = 'https://www.youtube.com/feeds/videos.xml?channel_id=' + urllib.parse.quote(channel_id)
    raw = _request_text(url, timeout=12)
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


def channel_videos(channel_id):
    if not re.fullmatch(r'UC[A-Za-z0-9_-]{20,30}', channel_id or ''):
        raise ValueError('Invalid channel ID')
    cache_key = ('channel', channel_id)
    cached = _cached(cache_key)
    if cached is not None:
        return cached

    # Invidious exposes upload dates and view counts directly. Use one of its listed
    # instances first, then fall back to YouTube's public HTML and channel RSS feed.
    result = _invidious_channel_videos(channel_id)
    if result and result.get('videos'):
        return _put_cache(cache_key, result, 90)

    videos, seen, name = [], set(), 'YouTube channel'
    page_error = None
    try:
        data = _data('https://www.youtube.com/channel/' + channel_id + '/videos')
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

def page(sid, initial_channel=None):
    sid_json = json.dumps(sid)
    safe_channel = initial_channel if re.fullmatch(r'UC[A-Za-z0-9_-]{20,30}', initial_channel or '') else ""
    initial_channel_json = json.dumps(safe_channel)
    document = r'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>СОВЕТ-OS // YOUTUBE DIRECTORY</title>
<style>
:root{color-scheme:dark;--bg:#040a05;--panel:#071209;--panel2:#0b1f0f;--line:#245c30;--green:#4af666;--dim:#2b943d;--soft:#a5ffad;--muted:#89a88e;--red:#ff7777}
*{box-sizing:border-box}html,body{margin:0;min-height:100%;background:var(--bg);color:var(--green);font:13px "Courier New",monospace;text-shadow:0 0 4px rgba(74,246,102,.12)}
body{padding:14px}button,input{font:inherit}.shell{max-width:1180px;margin:0 auto;border:1px solid var(--line);background:var(--panel);min-height:calc(100vh - 28px);display:flex;flex-direction:column;box-shadow:0 0 25px rgba(0,0,0,.4)}
.top{display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap;padding:11px 14px;background:var(--panel2);border-bottom:1px solid var(--line)}.brand{font-weight:bold;letter-spacing:1px;font-size:15px}.brand .star{color:var(--soft)}.status{font-size:11px;color:var(--muted);border:1px solid var(--line);padding:5px 8px;white-space:nowrap}
.toolbar{padding:14px;border-bottom:1px solid var(--line);background:#050d07}.eyebrow{font-size:10px;letter-spacing:1.5px;color:var(--dim);margin-bottom:7px}h1{font-size:18px;margin:0 0 5px;color:var(--soft)}.subtitle{color:var(--muted);font-size:12px;line-height:1.5}
.search{display:flex;gap:7px;margin-top:13px}.search input{min-width:0;flex:1;background:#020703;border:1px solid var(--line);color:var(--soft);padding:10px 12px;outline:none}.search input:focus{border-color:var(--green);box-shadow:0 0 0 1px rgba(74,246,102,.16)}
.btn{background:#0b2410;border:1px solid var(--line);color:var(--green);padding:9px 13px;cursor:pointer;white-space:nowrap}.btn:hover,.btn:focus{background:var(--green);color:#030804;outline:none}.btn.secondary{background:#061008;color:var(--muted)}
.content{padding:12px 14px 18px;flex:1;min-height:0}.content-head{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap;margin-bottom:10px;min-height:27px}.message{color:var(--muted);line-height:1.5}.message.error{color:var(--red)}.count{color:var(--dim);font-size:11px}
.list{display:flex;flex-direction:column;border-top:1px solid var(--line)}.channel{display:flex;gap:13px;align-items:center;padding:11px 10px;border:1px solid var(--line);border-top:0;background:#061008;cursor:pointer;min-width:0;transition:background .12s,border-color .12s}.channel:hover,.channel:focus{background:#0d2112;border-color:var(--green);outline:none}
.avatar{height:58px;width:58px;flex:0 0 58px;border:1px solid var(--line);border-radius:50%;object-fit:cover;background:#102916}.details{min-width:0;flex:1}.name{font-weight:bold;color:var(--soft);font-size:14px;margin-bottom:5px;overflow-wrap:anywhere}.meta{font-size:11px;color:var(--dim);display:flex;gap:12px;flex-wrap:wrap;margin-bottom:4px}.description{color:var(--muted);font-size:11px;line-height:1.45;overflow-wrap:anywhere}.arrow{color:var(--dim);font-size:18px;padding:0 5px}
.video{display:flex;gap:13px;align-items:flex-start;padding:11px 10px;border:1px solid var(--line);border-top:0;background:#061008;cursor:pointer;min-width:0}.video:hover,.video:focus{background:#0d2112;border-color:var(--green);outline:none}.thumb{width:172px;aspect-ratio:16/9;object-fit:cover;flex:0 0 172px;border:1px solid var(--line);background:#102916}.video-info{min-width:0;flex:1}.video-title{font-weight:bold;color:var(--soft);font-size:13px;line-height:1.45;margin:1px 0 9px;overflow-wrap:anywhere}.video-meta{color:var(--muted);display:flex;gap:14px;flex-wrap:wrap;font-size:11px}.video-meta span{white-space:nowrap}.video-open{font-size:10px;color:var(--dim);margin-top:8px;letter-spacing:.7px}
.empty{border:1px dashed var(--line);padding:22px;text-align:center;color:var(--muted);line-height:1.6}.footer{border-top:1px solid var(--line);padding:8px 14px;color:#527a59;font-size:10px;display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;background:#040b05}
@media(max-width:600px){body{padding:0}.shell{min-height:100vh;border-left:0;border-right:0}.top{padding:10px}.toolbar,.content{padding:11px}.search{flex-direction:column}.search .btn{width:100%}.channel{gap:9px;padding:9px}.avatar{width:48px;height:48px;flex-basis:48px}.thumb{width:116px;flex-basis:116px}.video{gap:9px;padding:9px}.video-title{font-size:12px}.video-meta{gap:7px;line-height:1.5}.arrow{display:none}}
</style>
</head>
<body>
<div class="shell">
<header class="top"><div class="brand"><span class="star">★</span> СОВЕТ-OS <span style="color:var(--dim)">// YOUTUBE DIRECTORY</span></div><div class="status">NETD / CHANNEL INDEX / NO-ADS PLAYER</div></header>
<section class="toolbar"><div class="eyebrow">ВНЕШНИЙ ИНФОРМАЦИОННЫЙ ШЛЮЗ · YT-01</div><h1 id="page-title">Поиск каналов YouTube</h1><div class="subtitle">Найдите канал, выберите его и просмотрите список опубликованных видео с датами и просмотрами.</div>
<form class="search" id="search-form"><input id="query" type="search" placeholder="Название канала или автора…" autocomplete="off" aria-label="Поиск YouTube каналов"><button class="btn" type="submit">⌕ ПОИСК КАНАЛОВ</button></form></section>
<main class="content"><div class="content-head"><div id="status" class="message">ГОТОВ К ПОИСКУ. Введите название канала.</div><div id="count" class="count"></div></div><div id="results" class="list"></div></main>
<footer class="footer"><span>СОВЕТ-OS // БЭСМ-1986 WORKSTATION</span><span>CHANNEL DATA VIA PUBLIC FRONTENDS · VIDEO LINKS VIA INVIDIOUS</span></footer>
</div>
<script>
const SID=__SID__;const INITIAL_CHANNEL=__INITIAL_CHANNEL__;const API='/__sos/api/';const $=id=>document.getElementById(id);let lastQuery='';
function esc(v){return String(v||'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))}
function setStatus(message,error=false){$('status').textContent=message;$('status').className=error?'message error':'message'}
function setViewerRoute(channelId){
 const query='https://www.youtube.com/?sos_channels=1'+(channelId?'&channel='+encodeURIComponent(channelId):'');
 const hash=channelId?'#channel='+encodeURIComponent(channelId):'#search';
 try{history.pushState({channel:channelId||''},'',location.pathname+location.search.split('&channel=')[0]+hash)}catch(e){}
 try{parent.postMessage({type:'sos-viewer-navigation',url:query},location.origin)}catch(e){}
}
async function request(path){const r=await fetch(path);const d=await r.json().catch(()=>({error:'Invalid response from server'}));if(!r.ok)throw new Error(d.error||'Request failed');return d}
$('search-form').addEventListener('submit',async e=>{e.preventDefault();const q=$('query').value.trim();if(!q)return;lastQuery=q;setViewerRoute('');$('page-title').textContent='Поиск каналов YouTube';$('results').className='list';$('results').innerHTML='';$('count').textContent='';setStatus('ПОИСК КАНАЛОВ…');try{const d=await request(API+'youtube-search?q='+encodeURIComponent(q)+'&sid='+encodeURIComponent(SID));const channels=d.channels||[];$('count').textContent=channels.length+' CHANNELS';setStatus(channels.length?'Найдены каналы. Выберите канал для просмотра видео.':'Каналы не найдены. Попробуйте другое название.');$('results').innerHTML=channels.map(c=>`<div class="channel" role="button" tabindex="0" aria-label="Open ${esc(c.title)}" data-id="${esc(c.id)}"><img class="avatar" src="${esc(c.thumbnail)}" alt="" referrerpolicy="no-referrer" onerror="this.style.visibility='hidden'"><div class="details"><div class="name">${esc(c.title)}</div><div class="meta"><span>${esc(c.handle||'YOUTUBE CHANNEL')}</span><span>${esc(c.subscribers||'')}</span></div><div class="description">${esc(c.description).slice(0,180)}</div></div><span class="arrow">›</span></div>`).join('')||'<div class="empty">Каналы не найдены.<br>Проверьте запрос и попробуйте ещё раз.</div>';}catch(err){setStatus(err.message,true);$('results').innerHTML='<div class="empty">Не удалось получить результаты. Проверьте соединение и попробуйте снова.</div>'}});
async function openChannel(id, options={}){if(options.remember!==false)setViewerRoute(id);setStatus('ЗАГРУЗКА СПИСКА ВИДЕО…');$('results').innerHTML='';$('count').textContent='';try{const d=await request(API+'youtube-channel?id='+encodeURIComponent(id)+'&sid='+encodeURIComponent(SID));const videos=d.videos||[];$('page-title').textContent=d.channel||'YouTube channel';$('count').textContent=videos.length+' VIDEOS';$('status').innerHTML='<button class="btn secondary" id="back-search" type="button">← НАЗАД К ПОИСКУ</button>';$('back-search').addEventListener('click',()=>{setViewerRoute('');$('query').value=lastQuery;$('search-form').requestSubmit()});$('results').className='list';$('results').innerHTML=videos.map(v=>`<div class="video" role="link" tabindex="0" data-url="${esc(v.url)}"><img class="thumb" src="${esc(v.thumbnail)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.style.visibility='hidden'"><div class="video-info"><div class="video-title">${esc(v.title)}</div><div class="video-meta"><span>◷ ${esc(v.date)}</span><span>◉ ${esc(v.views)}</span></div><div class="video-open">▶ OPEN IN VIEWER</div></div></div>`).join('')||'<div class="empty">Для этого канала видео не найдены.</div>';}catch(err){setStatus(err.message,true);$('results').innerHTML='<div class="empty">Не удалось загрузить видео канала.</div>'}}
function activate(el){if(el.classList.contains('channel'))openChannel(el.dataset.id);else if(el.classList.contains('video'))location.href='/__sos/api/proxy?sid='+encodeURIComponent(SID)+'&entry=1&url='+encodeURIComponent(el.dataset.url)}
$('results').addEventListener('click',e=>{const el=e.target.closest('.channel,.video');if(el)activate(el)});$('results').addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){const el=e.target.closest('.channel,.video');if(el){e.preventDefault();activate(el)}}});
if(INITIAL_CHANNEL)openChannel(INITIAL_CHANNEL,{remember:false});
</script>
</body>
</html>'''
    return document.replace('__SID__', sid_json).replace('__INITIAL_CHANNEL__', initial_channel_json)
