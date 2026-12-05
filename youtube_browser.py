import html
import json
import re
import urllib.parse
import urllib.request

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36'


def _extract_json_assignment(source, name="ytInitialData"):
    """Extract a balanced JSON object assigned to a JavaScript variable.

    A non-greedy regular expression breaks when a title/description contains
    braces. This scanner respects quoted strings and escapes instead.
    """
    patterns = (
        rf"(?:var|let|const)\s+{re.escape(name)}\s*=\s*",
        rf"{re.escape(name)}\s*=\s*",
        rf"window\s*\[\s*['\"]{re.escape(name)}['\"]\s*\]\s*=\s*",
    )
    match = None
    for pattern in patterns:
        match = re.search(pattern, source)
        if match:
            break
    if not match:
        raise RuntimeError("YouTube did not return searchable page data (possibly a consent or bot-check page).")

    start = source.find("{", match.end())
    if start < 0:
        raise RuntimeError("YouTube page data was empty or malformed.")
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(source)):
        char = source[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(source[start:index + 1])
                except json.JSONDecodeError as exc:
                    raise RuntimeError("YouTube returned malformed channel data.") from exc
    raise RuntimeError("YouTube page data was incomplete.")


def _data(url):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept-Language": "en-US,en;q=0.9",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=18) as response:
        raw = response.read(12_000_000).decode("utf-8", "replace")
    return _extract_json_assignment(raw)


def _walk(obj, key):
    if isinstance(obj, dict):
        if isinstance(obj.get(key), dict):
            yield obj[key]
        for value in obj.values():
            yield from _walk(value, key)
    elif isinstance(obj, list):
        for value in obj:
            yield from _walk(value, key)


def _txt(value):
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        if isinstance(value.get('simpleText'), str):
            return value['simpleText']
        if isinstance(value.get('runs'), list):
            return ''.join(str(part.get('text', '')) for part in value['runs'] if isinstance(part, dict))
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
    return ''


def _thumbnail_url(container):
    thumbs = container.get('thumbnails', []) if isinstance(container, dict) else []
    for thumb in reversed(thumbs):
        url = thumb.get('url', '') if isinstance(thumb, dict) else ''
        if isinstance(url, str) and url:
            return url
    return ''


def search_channels(query):
    query = (query or '').strip()
    if not query:
        return {'channels': []}
    url = 'https://www.youtube.com/results?sp=EgIQAg%3D%3D&search_query=' + urllib.parse.quote(query)
    data = _data(url)
    out, seen = [], set()
    # YouTube uses channelRenderer for search results and gridChannelRenderer in
    # some page layouts/experiments. Accept both without returning duplicates.
    for renderer_key in ('channelRenderer', 'gridChannelRenderer'):
        for channel in _walk(data, renderer_key):
            channel_id = channel.get('channelId')
            if not channel_id or channel_id in seen:
                continue
            seen.add(channel_id)
            thumb_container = channel.get('thumbnail', {})
            title = _txt(channel.get('title')) or 'YouTube channel'
            out.append({
                'id': channel_id,
                'title': title,
                'handle': _channel_handle(channel),
                'subscribers': _txt(channel.get('subscriberCountText')),
                'description': _txt(channel.get('descriptionSnippet')),
                'thumbnail': _thumbnail_url(thumb_container),
            })
            if len(out) >= 30:
                return {'channels': out}
    return {'channels': out}


def channel_videos(channel_id):
    if not re.fullmatch(r'UC[A-Za-z0-9_-]{20,30}', channel_id or ''):
        raise ValueError('Invalid channel ID')
    data = _data('https://www.youtube.com/channel/' + channel_id + '/videos')
    videos, seen = [], set()
    name = 'YouTube channel'
    for metadata in _walk(data, 'channelMetadataRenderer'):
        name = metadata.get('title', name)
    for video in _walk(data, 'videoRenderer'):
        video_id = video.get('videoId')
        if not video_id or video_id in seen:
            continue
        seen.add(video_id)
        videos.append({
            'id': video_id,
            'title': _txt(video.get('title')) or 'Untitled video',
            'views': (_txt(video.get('viewCountText')) or _txt(video.get('shortViewCountText'))
                      or 'Views unavailable'),
            'date': _txt(video.get('publishedTimeText')) or 'Date unavailable',
            'thumbnail': _thumbnail_url(video.get('thumbnail', {})),
            'url': 'https://www.youtube.com/watch?v=' + video_id,
        })
        if len(videos) >= 60:
            break
    return {'channel': name, 'videos': videos}


def page(sid, initial_channel=None):
    sid_json = json.dumps(sid)
    initial_channel_json = json.dumps(initial_channel or "")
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
<header class="top"><div class="brand"><span class="star">★</span> СОВЕТ-OS <span style="color:var(--dim)">// YOUTUBE DIRECTORY</span></div><div class="status">NETD / PUBLIC CHANNEL INDEX / VIEWER</div></header>
<section class="toolbar"><div class="eyebrow">ВНЕШНИЙ ИНФОРМАЦИОННЫЙ ШЛЮЗ · YT-01</div><h1 id="page-title">Поиск каналов YouTube</h1><div class="subtitle">Найдите канал, выберите его и просмотрите список опубликованных видео с датами и просмотрами.</div>
<form class="search" id="search-form"><input id="query" type="search" placeholder="Название канала или автора…" autocomplete="off" aria-label="Поиск YouTube каналов"><button class="btn" type="submit">⌕ ПОИСК КАНАЛОВ</button></form></section>
<main class="content"><div class="content-head"><div id="status" class="message">ГОТОВ К ПОИСКУ. Введите название канала.</div><div id="count" class="count"></div></div><div id="results" class="list"></div></main>
<footer class="footer"><span>СОВЕТ-OS // БЭСМ-1986 WORKSTATION</span><span>DATA PROVIDED BY PUBLIC YOUTUBE PAGES</span></footer>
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
