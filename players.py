"""Video player pages rendered inside the VIEWER iframe (CRT / phosphor style)."""
import html
import json
import re
import urllib.parse

YT_ID = r"([A-Za-z0-9_-]{11})"
YT_PATTERNS = [
    r"(?:youtube\.com|youtube-nocookie\.com)/watch\?(?:.*&)?v=" + YT_ID,
    r"youtu\.be/" + YT_ID,
    r"(?:youtube\.com|youtube-nocookie\.com)/(?:embed|shorts|live|v)/" + YT_ID,
]


def parse_youtube(url):
    """Return dict(id, list, start) or None. Understands watch / youtu.be / embed / shorts / live / playlist links."""
    parsed = urllib.parse.urlparse(url)
    qs = urllib.parse.parse_qs(parsed.query)
    vid = None
    for p in YT_PATTERNS:
        m = re.search(p, url)
        if m:
            vid = m.group(1)
            break
    plist = (qs.get("list", [""])[0] or "").strip()
    if plist and not re.match(r"^[A-Za-z0-9_-]{10,64}$", plist):
        plist = ""
    if not vid and not plist:
        return None
    start = 0
    raw = (qs.get("t", [""])[0] or qs.get("start", [""])[0] or "").strip()
    m = re.match(r"^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s?)?$", raw)
    if raw and m and any(m.groups()):
        h, mi, s = (int(x) if x else 0 for x in m.groups())
        start = h * 3600 + mi * 60 + s
    return {"id": vid, "list": plist, "start": start}


def parse_vimeo(url):
    m = re.search(r"vimeo\.com/(?:video/)?(\d{6,12})", url)
    return m.group(1) if m else None


def is_direct_video_url(url):
    clean = url.split("?")[0].split("#")[0].lower()
    return clean.endswith((".mp4", ".webm", ".ogg", ".ogv", ".mov", ".m4v", ".m3u8"))


# --------------------------------------------------------------------------------------
#  shared look
# --------------------------------------------------------------------------------------
BASE_CSS = """
:root{--sos-bg:#020503;--sos-panel:#071209;--sos-line:#245c30;--sos-fg:#4af666;--sos-dim:#2b943d;--sos-soft:#8aff9c;--sos-red:#ff7777}
*{box-sizing:border-box}
html,body{margin:0;padding:0;width:100%;height:100%;background:var(--sos-bg);color:var(--sos-fg);
  font-family:'Courier New',monospace;display:flex;flex-direction:column;overflow:hidden}
.bar{background:var(--sos-panel);border-bottom:1px solid var(--sos-line);padding:5px 10px;font-size:12px;
  display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;flex:none}
.bar .title{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:46%}
.grp{display:flex;gap:5px;align-items:center;flex-wrap:wrap}
.btn,select{background:var(--sos-panel);border:1px solid var(--sos-line);color:var(--sos-fg);font:inherit;font-size:11px;
  padding:3px 8px;cursor:pointer;border-radius:0}
.btn:hover,.btn.active,select:hover{background:var(--sos-fg);color:var(--sos-bg);font-weight:bold}
.btn:focus-visible,select:focus-visible{outline:2px solid var(--sos-soft);outline-offset:1px}
.stage{flex:1;position:relative;background:var(--sos-bg);min-height:0}
.stage>iframe,.stage>video{position:absolute;inset:0;width:100%;height:100%;border:0;background:#000;outline:none}
.overlay{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;
  gap:10px;text-align:center;padding:20px;background:rgba(2,5,3,.88);z-index:5;transition:opacity .25s}
.overlay.hidden{opacity:0;pointer-events:none}
.overlay.err{color:var(--sos-red)}
.spin{width:34px;height:34px;border:3px solid var(--sos-line);border-top-color:var(--sos-fg);border-radius:50%;
  animation:sp .9s linear infinite}
@keyframes sp{to{transform:rotate(360deg)}}
.hint{font-size:11px;color:var(--sos-dim);max-width:420px;line-height:1.5}
.audio-help{padding:5px 10px;background:var(--sos-panel);border-bottom:1px solid var(--sos-line);color:var(--sos-dim);font-size:11px;line-height:1.45}
.scan{pointer-events:none;position:absolute;inset:0;z-index:6;
  background:linear-gradient(rgba(0,0,0,0) 50%,rgba(0,20,5,.12) 50%);background-size:100% 3px}
body[data-theme="amber"]{--sos-bg:#0a0702;--sos-panel:#120d04;--sos-line:#6b4a12;--sos-fg:#ffb000;--sos-dim:#b37b00;--sos-soft:#ffd36b}
body[data-theme="ice"]{--sos-bg:#02070c;--sos-panel:#06121b;--sos-line:#1f5a7a;--sos-fg:#6fd8ff;--sos-dim:#3d9fc7;--sos-soft:#b6edff}
body.horny-mode{--sos-bg:#120409;--sos-panel:#1c0710;--sos-line:#8c2a55;--sos-fg:#ff3399;--sos-dim:#b3246b;--sos-soft:#ff99cc}
@media (prefers-reduced-motion:reduce){.spin{animation:none}}
"""

_THEME_JS = r"""
(function(){
function apply(d){if(!d)return;var t=['green','amber','ice'].indexOf(d.theme)>=0?d.theme:'green';document.body.setAttribute('data-theme',t);document.body.classList.toggle('horny-mode',!!d.horny_mode)}
window.addEventListener('message',function(e){if(e.origin===location.origin&&e.data&&e.data.type==='sos-viewer-theme')apply(e.data)});
try{parent.postMessage({type:'sos-viewer-ready'},location.origin)}catch(e){}
})();
"""


def _page(title, body, css="", script=""):
    return (
        '<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="referrer" content="origin">'
        "<title>" + html.escape(title) + "</title><style>" + BASE_CSS + css + "</style></head><body>"
        + body + "<script>" + _THEME_JS + script + "</script></body></html>"
    )


# --------------------------------------------------------------------------------------
#  direct video file
# --------------------------------------------------------------------------------------
_DIRECT_JS = """
(function(){
var v=document.getElementById('v'),ov=document.getElementById('ov'),msg=document.getElementById('msg');
var K='sovietos_vol';
try{var s=JSON.parse(localStorage.getItem(K)||'null');if(s){v.volume=s.v;v.muted=s.m}}catch(e){}
function save(){try{localStorage.setItem(K,JSON.stringify({v:v.volume,m:v.muted}))}catch(e){}}
v.addEventListener('volumechange',save);
function ready(){ov.classList.add('hidden')}
v.addEventListener('loadeddata',ready);v.addEventListener('playing',ready);
v.addEventListener('waiting',function(){ov.classList.remove('hidden','err');msg.textContent='БУФЕРИЗАЦИЯ…'});
v.addEventListener('error',function(){
  ov.classList.remove('hidden');ov.classList.add('err');
  var c=v.error&&v.error.code;
  msg.textContent=c===4?'ФОРМАТ НЕ ПОДДЕРЖИВАЕТСЯ ИЛИ ФАЙЛ НЕДОСТУПЕН':'ОШИБКА ВОСПРОИЗВЕДЕНИЯ (КОД '+c+')';
});
var p=v.play();if(p&&p.catch)p.catch(function(){ov.classList.add('hidden')});
document.getElementById('speed').onchange=function(e){v.playbackRate=parseFloat(e.target.value)};
document.getElementById('loop').onclick=function(e){v.loop=!v.loop;e.target.classList.toggle('active',v.loop)};
document.getElementById('pip').onclick=function(){
  if(document.pictureInPictureElement){document.exitPictureInPicture()}
  else if(v.requestPictureInPicture){v.requestPictureInPicture().catch(function(){})}
};
document.getElementById('fs').onclick=function(){
  if(document.fullscreenElement){document.exitFullscreen()}else{document.documentElement.requestFullscreen&&document.documentElement.requestFullscreen()}
};
document.addEventListener('keydown',function(e){
  if(e.target.tagName==='SELECT')return;
  var k=e.key;
  if(k===' '||k==='k'){e.preventDefault();v.paused?v.play():v.pause()}
  else if(k==='ArrowRight'){v.currentTime+=5}
  else if(k==='ArrowLeft'){v.currentTime-=5}
  else if(k==='ArrowUp'){e.preventDefault();v.volume=Math.min(1,v.volume+.1)}
  else if(k==='ArrowDown'){e.preventDefault();v.volume=Math.max(0,v.volume-.1)}
  else if(k==='m'){v.muted=!v.muted}
  else if(k==='f'){document.getElementById('fs').click()}
});
})();
"""


def render_direct_video_player(video_url):
    safe = html.escape(video_url, quote=True)
    name = html.escape(urllib.parse.unquote(video_url.split("?")[0].rsplit("/", 1)[-1]) or "видео")
    body = (
        '<div class="bar"><span class="title">★ ВИДЕОПОТОК // ' + name + "</span>"
        '<div class="grp"><span>СКОРОСТЬ:</span>'
        '<select id="speed" aria-label="Скорость"><option value="0.5">0.5×</option><option value="0.75">0.75×</option>'
        '<option value="1" selected>1×</option><option value="1.25">1.25×</option><option value="1.5">1.5×</option>'
        '<option value="2">2×</option></select>'
        '<button class="btn" id="loop">ЦИКЛ</button><button class="btn" id="pip">PiP</button>'
        '<button class="btn" id="fs">ЭКРАН</button></div></div>'
        '<div class="stage"><video id="v" src="' + safe + '" controls autoplay playsinline preload="auto"></video>'
        '<div class="overlay" id="ov"><div class="spin"></div><div id="msg">ЗАГРУЗКА СИГНАЛА…</div></div>'
        '<div class="scan"></div></div>'
    )
    return _page("Video", body, script=_DIRECT_JS)


# --------------------------------------------------------------------------------------
#  YouTube / Vimeo (embedded)
# --------------------------------------------------------------------------------------
_EMBED_JS = """
(function(){
var frame=document.getElementById('fr'),ov=document.getElementById('ov'),msg=document.getElementById('msg'),
    hint=document.getElementById('hint'),btns=[].slice.call(document.querySelectorAll('.ch'));
var idx=0,timer=null;
function load(i){
  idx=i;btns.forEach(function(b,j){b.classList.toggle('active',j===i)});
  ov.classList.remove('hidden','err');msg.textContent='ЗАГРУЗКА КАНАЛА '+(i+1)+'…';hint.textContent='';
  frame.src=btns[i].dataset.src;
  clearTimeout(timer);
  timer=setTimeout(function(){
    hint.textContent='Если проигрыватель недоступен, выберите другой источник. В официальном YouTube возможна реклама.';
  },9000);
}
frame.addEventListener('load',function(){setTimeout(function(){ov.classList.add('hidden')},400)});
btns.forEach(function(b,i){b.onclick=function(){load(i)}});
document.getElementById('next').onclick=function(){load((idx+1)%btns.length)};
document.getElementById('reload').onclick=function(){load(idx)};
document.getElementById('fs').onclick=function(){
  var s=document.getElementById('stage');
  if(document.fullscreenElement){document.exitFullscreen()}else if(s.requestFullscreen){s.requestFullscreen()}
};
load(0);
})();
"""


def _embed_page(title, label, sources, external_url, no_ads_url=None, note=None):
    """sources: list of (button_label, embed_url)."""
    btns = "".join(
        '<button class="btn ch" data-src="' + html.escape(u, quote=True) + '">' + html.escape(l) + "</button>"
        for l, u in sources
    )
    body = (
        '<div class="bar"><span class="title">★ ВНУТРЕННИЙ ТЕЛЕКАНАЛ // ' + html.escape(label) + "</span>"
        '<div class="grp"><span>КАНАЛ:</span>' + btns +
        '<button class="btn" id="next" title="Следующий канал">↻ ДРУГОЙ</button>'
        '<button class="btn" id="reload" title="Перезагрузить">⟳</button>'
        '<button class="btn" id="fs">ЭКРАН</button>'
        '<a class="btn" style="text-decoration:none" href="' + html.escape(external_url, quote=True) +
        '" target="_blank" rel="noopener noreferrer">↗ YOUTUBE</a>' +
        (('<a class="btn" style="text-decoration:none" href="' + html.escape(no_ads_url, quote=True) +
          '" target="_blank" rel="noopener noreferrer">↗ NO-ADS LINK</a>') if no_ads_url else '') +
        '</div></div>'
        + ('<div class="audio-help">' + html.escape(note) + '</div>' if note else '') +
        '<div class="stage" id="stage"><iframe id="fr" title="Video" referrerpolicy="origin" '
        'allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share; fullscreen" '
        'allowfullscreen></iframe>'
        '<div class="overlay" id="ov"><div class="spin"></div><div id="msg">ЗАГРУЗКА…</div>'
        '<div class="hint" id="hint">Если звук переведён: ⚙ → Audio track / Дорожка аудио → Original / Оригинал. Автовыбор дорожки через embed API не поддерживается.</div></div><div class="scan"></div></div>'
    )
    return _page(title, body, script=_EMBED_JS)


def render_youtube_player(info):
    """Play YouTube links through public Invidious frontends first (no YouTube ad player).

    Public instances are community-operated and can become unavailable or challenge
    requests. Keep the official player as a clearly-labelled fallback.
    """
    vid, plist, start = info["id"], info["list"], info["start"]
    if vid:
        youtube_path = vid
        ext = "https://www.youtube.com/watch?v=" + vid
    else:
        youtube_path = "videoseries"
        ext = "https://www.youtube.com/playlist?list=" + plist

    extra = ""
    if start:
        extra = "&start=" + str(start)
    if plist:
        extra += "&list=" + urllib.parse.quote(plist)

    sources = []
    try:
        # Prefer community frontends: they usually play the original upload without
        # YouTube's auto-dub preference and do not insert YouTube's ad player.
        from youtube_browser import get_instance_bases
        for base in get_instance_bases()[:5]:
            if not isinstance(base, str) or not base.startswith('https://'):
                continue
            if vid:
                embed_url = base.rstrip('/') + '/embed/' + vid + '?autoplay=1&local=1&hl=en-US'
            else:
                embed_url = base.rstrip('/') + '/embed/videoseries?list=' + urllib.parse.quote(plist) + '&hl=en-US'
            sources.append(("ALT PLAYER / " + urllib.parse.urlparse(base).hostname, embed_url))
    except Exception:
        pass
    # The official embed is a fallback. cc_load_policy=0 prevents captions being
    # switched on automatically; YouTube account-level audio dubbing cannot be
    # controlled by an embed URL parameter.
    sources += [
        ("YOUTUBE (ADS POSSIBLE)", "https://www.youtube-nocookie.com/embed/" + youtube_path + "?autoplay=1&playsinline=1&rel=0&cc_load_policy=0&hl=en&iv_load_policy=3" + extra),
        ("YOUTUBE DIRECT", "https://www.youtube.com/embed/" + youtube_path + "?autoplay=1&playsinline=1&rel=0&cc_load_policy=0&hl=en&iv_load_policy=3" + extra),
    ]
    no_ads = ''
    if sources:
        first_host = (urllib.parse.urlparse(sources[0][1]).hostname or '').lower()
        if first_host and 'youtube' not in first_host:
            no_ads = sources[0][1].split('?')[0]
    return _embed_page("YouTube", vid or ("PLAYLIST " + plist), sources, ext, no_ads, 'ORIGINAL AUDIO: If a translated voice is playing, open player settings → Audio track → Original (when available). FakeOS cannot force audio-track selection through the embed API.')


def render_vimeo_player(vimeo_id):
    return _embed_page(
        "Vimeo", "VIMEO " + vimeo_id,
        [("VIMEO", "https://player.vimeo.com/video/" + vimeo_id + "?autoplay=1&dnt=1")],
        "https://vimeo.com/" + vimeo_id,
    )


# --------------------------------------------------------------------------------------
#  small status pages
# --------------------------------------------------------------------------------------
def render_notice(title, text, link=None):
    extra = ""
    if link:
        extra = ('<p><a class="btn" style="text-decoration:none;display:inline-block;padding:10px 18px" href="' +
                 html.escape(link, quote=True) + '" target="_blank" rel="noopener noreferrer">ОТКРЫТЬ В НОВОЙ ВКЛАДКЕ ↗</a></p>')
    body = ('<div style="padding:24px;line-height:1.6;overflow:auto"><h3>★ ' + html.escape(title) + "</h3><p>" +
            html.escape(text) + "</p>" + extra + "</div>")
    return _page(title, body)


# --------------------------------------------------------------------------------------
#  browser start page (opened by `browse`): type a site name, a domain or plain words
# --------------------------------------------------------------------------------------
HOME_TILES = (
    ("Wikipedia", "en.wikipedia.org", "https://en.wikipedia.org/"),
    ("DuckDuckGo", "duckduckgo.com", "https://html.duckduckgo.com/html/"),
    ("YouTube: каналы", "список каналов", "https://www.youtube.com/?sos_channels=1"),
    ("Reddit", "old.reddit.com", "https://old.reddit.com/"),
    ("GitHub", "github.com", "https://github.com/"),
    ("Hacker News", "news.ycombinator.com", "https://news.ycombinator.com/"),
    ("Internet Archive", "archive.org", "https://archive.org/"),
    ("BBC", "bbc.com", "https://www.bbc.com/"),
    ("neal.fun", "neal.fun", "https://neal.fun/"),
)

_HOME_CSS = """
.home{flex:1;overflow:auto;padding:22px;max-width:900px;width:100%;margin:0 auto}
.home h2{margin:6px 0 6px;font-size:20px;color:var(--sos-soft)}
.home .lead{color:var(--sos-dim);font-size:12px;line-height:1.6;margin:0 0 14px}
.sf{display:flex;gap:6px;flex-wrap:wrap}
.sf input{flex:1;min-width:180px;background:var(--sos-bg);border:1px solid var(--sos-line);color:var(--sos-soft);padding:11px 12px;
  font:inherit;font-size:14px;outline:none}
.sf input:focus{border-color:var(--sos-fg)}
.sf select{padding:0 8px}
.sf .btn{padding:0 16px;font-size:12px}
.tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:8px;margin-top:20px}
.tile{display:flex;flex-direction:column;gap:3px;padding:12px;border:1px solid var(--sos-line);background:var(--sos-bg);
  color:var(--sos-fg);text-decoration:none}
.tile:hover,.tile:focus-visible{background:var(--sos-panel);border-color:var(--sos-fg);outline:none}
.tile small{color:var(--sos-dim);font-size:11px}
.ex{margin-top:16px;color:var(--sos-dim);font-size:11px;line-height:1.7}
"""

_HOME_JS = r"""
(function(){
var ENGINES={ddg:"https://html.duckduckgo.com/html/?q=",bing:"https://www.bing.com/search?q=",wiki:"https://en.wikipedia.org/w/index.php?search="};
var ALIAS={youtube:"https://www.youtube.com/?sos_channels=1",yt:"https://www.youtube.com/?sos_channels=1",
 wikipedia:"https://en.wikipedia.org/",wiki:"https://en.wikipedia.org/",reddit:"https://old.reddit.com/",
 github:"https://github.com/",hn:"https://news.ycombinator.com/",hackernews:"https://news.ycombinator.com/",
 neal:"https://neal.fun/",archive:"https://archive.org/",bbc:"https://www.bbc.com/",
 duckduckgo:"https://duckduckgo.com/",ddg:"https://duckduckgo.com/",google:"https://www.google.com/"};
function resolve(raw,engine){
  raw=raw.trim();if(!raw)return"";
  if(/^https?:\/\/\S+$/i.test(raw))return raw;
  if(/^[A-Za-z0-9_-]{11}$/.test(raw)&&(/[0-9_-]/.test(raw)||/[A-Z]/.test(raw.slice(1))))return"https://www.youtube.com/watch?v="+raw;
  if(ALIAS[raw.toLowerCase()])return ALIAS[raw.toLowerCase()];
  var m=raw.match(/^(?:wiki|wikipedia)\s+(.+)$/i);
  if(m)return ENGINES.wiki+encodeURIComponent(m[1].trim());
  if(/^(localhost|(?:[a-z0-9-]+\.)+[a-z]{2,})(?::\d+)?(?:[/?#]\S*)?$/i.test(raw))return"https://"+raw;
  return(ENGINES[engine]||ENGINES.ddg)+encodeURIComponent(raw);
}
function go(url){
  try{parent.postMessage({type:"sos-viewer-navigation",url:url},location.origin)}catch(e){}
  location.href="/__sos/api/proxy?sid="+encodeURIComponent(SID)+"&entry=1&url="+encodeURIComponent(url);
}
document.getElementById("sf").addEventListener("submit",function(e){
  e.preventDefault();var u=resolve(document.getElementById("q").value,document.getElementById("eng").value);if(u)go(u);
});
[].forEach.call(document.querySelectorAll(".tile"),function(a){
  a.addEventListener("click",function(e){e.preventDefault();go(a.dataset.url)});
});
document.getElementById("q").focus();
})();
"""


def render_browser_home(sid, language="rus"):
    safe_sid = re.sub(r"[^A-Za-z0-9_-]", "", sid or "")
    tiles = "".join(
        '<a class="tile" data-url="' + html.escape(url, quote=True) + '" href="/__sos/api/proxy?sid=' + safe_sid +
        "&entry=1&url=" + urllib.parse.quote(url, safe="") + '"><span>' + html.escape(name) + "</span><small>" +
        html.escape(sub) + "</small></a>"
        for name, sub, url in HOME_TILES
    )
    if language == "eng":
        body = (
            '<div class="bar"><span class="title">★ SOVIET-OS // BROWSER</span><div class="grp"><span>GATEWAY READY</span></div></div>'
            '<div class="home"><h2>Where shall we go, comrade?</h2>'
            '<p class="lead">Enter an address, site name or search words. You do not need to type https://.</p>'
            '<form class="sf" id="sf"><input id="q" type="text" autocomplete="off" spellcheck="false" '
            'placeholder="for example: wikipedia, example.com, borscht recipe" aria-label="Address or search">'
            '<select id="eng" aria-label="Search engine"><option value="ddg">DuckDuckGo</option>'
            '<option value="bing">Bing</option><option value="wiki">Wikipedia</option></select>'
            '<button class="btn" type="submit">GO</button></form>'
            '<div class="tiles">' + tiles + "</div>"
            '<div class="ex">Examples: <b>wikipedia</b> · <b>wiki Sputnik</b> · <b>github.com</b> · <b>weather in Moscow</b></div></div>'
        )
    else:
        body = (
            '<div class="bar"><span class="title">★ СОВЕТ-OS // БРАУЗЕР</span><div class="grp"><span>ШЛЮЗ ГОТОВ</span></div></div>'
            '<div class="home"><h2>Куда отправимся, товарищ?</h2>'
            '<p class="lead">Введите адрес, название сайта или просто слова для поиска. Полный URL с https:// не нужен.</p>'
            '<form class="sf" id="sf"><input id="q" type="text" autocomplete="off" spellcheck="false" '
            'placeholder="например: wikipedia, example.com, рецепт борща" aria-label="Адрес или поиск">'
            '<select id="eng" aria-label="Поисковая система"><option value="ddg">DuckDuckGo</option>'
            '<option value="bing">Bing</option><option value="wiki">Wikipedia</option></select>'
            '<button class="btn" type="submit">ПЕРЕЙТИ</button></form>'
            '<div class="tiles">' + tiles + "</div>"
            '<div class="ex">Примеры: <b>wikipedia</b> · <b>wiki Спутник</b> · <b>github.com</b> · <b>погода в Москве</b></div></div>'
        )
    script = "var SID=" + json.dumps(safe_sid) + ";" + _HOME_JS
    return _page("Browser", body, css=_HOME_CSS, script=script)
