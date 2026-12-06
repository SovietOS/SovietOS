import base64
import hashlib
import hmac
import html
import http.server
import http.cookies
import email.utils
import time
import ipaddress
import json
import os
import re
import secrets
import socket
import socketserver
import threading
import urllib.error
import urllib.parse
import urllib.request

import calc_page
import players
import youtube_browser
from FakeOs import FakeOS

PORT = int(os.environ.get("PORT", 8080))          # Render sets PORT automatically
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
ALLOW_PRIVATE = os.environ.get("ALLOW_PRIVATE_PROXY") == "1"   # testing only
INTERNAL = "/__sos"                               # all SovietOS URLs live under this prefix
SITE_COOKIE = "sos_site"
SECRET = os.urandom(24)
MAX_HTML = 6_000_000
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0.0.0 Safari/537.36")

# ----------------------------------------------------------------------------------------
#  Sessions: one FakeOS per visitor (X-Session header or ?sid=). No cookies needed for this.
# ----------------------------------------------------------------------------------------
SESSIONS = {}
SESSIONS_LOCK = threading.Lock()
MAX_SESSIONS = 200
GOOGLE_OAUTH_STATES = {}
GOOGLE_ACCOUNTS = {}
GOOGLE_LOCK = threading.Lock()
SID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def normalize_sid(sid):
    """Return a safe, stable session key for URLs, cookies and server state."""
    sid = str(sid or "")
    return sid if SID_RE.fullmatch(sid) else "default"


def get_os(sid):
    sid = normalize_sid(sid)
    with SESSIONS_LOCK:
        inst = SESSIONS.get(sid)
        if inst is not None:
            inst.check_idle()
        if inst is None:
            if len(SESSIONS) >= MAX_SESSIONS:
                SESSIONS.pop(next(iter(SESSIONS)))
            inst = SESSIONS[sid] = FakeOS()
        return inst


# ----------------------------------------------------------------------------------------
#  Outbound safety
# ----------------------------------------------------------------------------------------
def is_public_host(host):
    """Block loopback/private/link-local targets so the proxy can't be pointed at the server's own network."""
    if ALLOW_PRIVATE:
        return True
    try:
        infos = socket.getaddrinfo(host, None)
    except Exception:
        return False
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                or ip.is_multicast or ip.is_unspecified):
            return False
    return True


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not is_public_host(urllib.parse.urlparse(newurl).hostname or ""):
            raise urllib.error.URLError("redirect to non-public host blocked")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None          # surface 3xx to the caller as an HTTPError so we can rewrite Location


SAFE_OPENER = urllib.request.build_opener(_SafeRedirect)
RAW_OPENER = urllib.request.build_opener(_NoRedirect)

# Small per-session upstream cookie jar. Cookies stay server-side and are scoped by
# their declared domain/path instead of being exposed as cookies for the FakeOS host.
UPSTREAM_COOKIES = {}
UPSTREAM_COOKIES_LOCK = threading.Lock()


def _store_upstream_cookies(headers, url, sid):
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    try:
        set_cookies = headers.get_all("Set-Cookie") or []
    except Exception:
        set_cookies = []
    now = time.time()
    with UPSTREAM_COOKIES_LOCK:
        for raw_cookie in set_cookies:
            parsed = http.cookies.SimpleCookie()
            try:
                parsed.load(raw_cookie)
            except Exception:
                continue
            for name, morsel in parsed.items():
                domain = (morsel["domain"] or host).lstrip(".").lower()
                if not host or not (host == domain or host.endswith("." + domain)):
                    continue
                path = morsel["path"] or "/"
                key = (sid or "default", domain, path, name)
                max_age = morsel["max-age"]
                if max_age:
                    try:
                        expires_at = now + int(max_age)
                    except ValueError:
                        expires_at = None
                else:
                    expires_at = None
                    if morsel["expires"]:
                        try:
                            expires_at = email.utils.parsedate_to_datetime(morsel["expires"]).timestamp()
                        except Exception:
                            pass
                if max_age == "0" or (expires_at is not None and expires_at <= now):
                    UPSTREAM_COOKIES.pop(key, None)
                else:
                    UPSTREAM_COOKIES[key] = {
                        "value": morsel.value,
                        "secure": bool(morsel["secure"]),
                        "expires_at": expires_at,
                    }


def _upstream_cookie_header(url, sid):
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path or "/"
    secure = parsed.scheme == "https"
    now = time.time()
    matches = []
    with UPSTREAM_COOKIES_LOCK:
        for key, item in list(UPSTREAM_COOKIES.items()):
            cookie_sid, domain, cookie_path, name = key
            expires_at = item.get("expires_at")
            if expires_at is not None and expires_at <= now:
                UPSTREAM_COOKIES.pop(key, None)
                continue
            domain_match = host == domain or host.endswith("." + domain)
            path_match = path == cookie_path or path.startswith(cookie_path.rstrip("/") + "/") or cookie_path == "/"
            if cookie_sid == (sid or "default") and domain_match and path_match and (secure or not item.get("secure")):
                matches.append((len(cookie_path), name, item["value"]))
    matches.sort(reverse=True)
    return "; ".join(name + "=" + value for _, name, value in matches)


def valid_http_url(url):
    p = urllib.parse.urlparse(url)
    return p.scheme in ("http", "https") and bool(p.hostname)


# ----------------------------------------------------------------------------------------
#  Signed "current site" cookie -> lets the iframe's sub-requests find their origin
# ----------------------------------------------------------------------------------------
def _sig(data):
    return hmac.new(SECRET, data.encode(), hashlib.sha256).hexdigest()[:32]


def make_site_cookie(origin, sid):
    # Bind the proxied origin to the visitor session so disconnect/lock applies
    # to every iframe navigation and sub-request, not just the first page load.
    payload = json.dumps({"origin": origin, "sid": sid or "default"}, separators=(",", ":"))
    token = base64.urlsafe_b64encode(payload.encode()).decode().rstrip("=")
    return token + "." + _sig(token)


def read_site_cookie(cookie_header):
    if not cookie_header:
        return None
    for part in cookie_header.split(";"):
        k, _, v = part.strip().partition("=")
        if k == SITE_COOKIE and "." in v:
            token, _, sig = v.partition(".")
            if hmac.compare_digest(sig, _sig(token)):
                try:
                    decoded = base64.urlsafe_b64decode(token + "=" * (-len(token) % 4)).decode()
                    try:
                        payload = json.loads(decoded)
                        origin, sid = payload.get("origin"), payload.get("sid", "default")
                    except Exception:  # compatibility with older single-origin cookie
                        origin, sid = decoded, "default"
                    if isinstance(origin, str) and valid_http_url(origin + "/") and isinstance(sid, str):
                        return origin, sid
                except Exception:
                    return None
    return None


# ----------------------------------------------------------------------------------------
#  Shim injected into proxied HTML so single-page apps (neal.fun, etc.) believe they are at home
# ----------------------------------------------------------------------------------------
SHIM = r"""<script>(function(){
var O=%(origin)s,P=%(path)s,I=%(internal)s,S=%(sid)s;
window.__SOVIETOS_URL=O+P;
try{history.replaceState(history.state,"",P)}catch(e){}
function announce(){
 try{
  var localUrl=new URL(location.href);
  var remote=new URL(window.__SOVIETOS_URL||O+P);
  if(localUrl.origin===location.origin && localUrl.pathname!==I+"/api/proxy"){
   remote.pathname=localUrl.pathname;remote.search=localUrl.search;remote.hash=localUrl.hash;
   window.__SOVIETOS_URL=remote.href;
  }
  parent.postMessage({type:"sos-viewer-navigation",url:window.__SOVIETOS_URL},location.origin);
 }catch(e){}
}
var push=history.pushState,replace=history.replaceState;
 history.pushState=function(){var r=push.apply(this,arguments);announce();return r};
 history.replaceState=function(){var r=replace.apply(this,arguments);announce();return r};
 addEventListener("popstate",announce);addEventListener("hashchange",announce);
function local(u){var a=new URL(u,O+P);return a.origin===O?a.pathname+a.search+a.hash:null}
function googleAuth(u){try{var a=new URL(u,O+P),h=a.hostname.toLowerCase(),p=a.pathname.toLowerCase();return h==="accounts.google.com"||h==="accounts.youtube.com"||h==="myaccount.google.com"||((h==="youtube.com"||h.endsWith(".youtube.com"))&&(p.indexOf("/signin")==0||p.indexOf("/account")==0))||((h==="google.com"||h==="www.google.com")&&(p.indexOf("/signin")==0||p.indexOf("/recaptcha")==0))}catch(e){return false}}
function proxy(u,entry){return I+"/api/proxy?sid="+encodeURIComponent(S)+"&entry="+(entry?"1":"0")+"&url="+encodeURIComponent(u)}
function fix(u){try{var a=new URL(String(u),O+P),l=local(a.href);return l||proxy(a.href,false)}catch(e){return u}}
var f=window.fetch;
if(f)window.fetch=function(i,o){try{if(typeof i==="string"||i instanceof URL){i=fix(String(i))}
 else if(i&&i.url){var n=fix(i.url);if(n!==i.url)i=new Request(n,i)}}catch(e){}return f.call(this,i,o)};
var xo=XMLHttpRequest.prototype.open;
XMLHttpRequest.prototype.open=function(m,u){try{arguments[1]=fix(String(u))}catch(e){}return xo.apply(this,arguments)};
document.addEventListener("click",function(e){
 if(e.defaultPrevented||e.button||e.ctrlKey||e.metaKey||e.shiftKey)return;
 var a=e.target.closest&&e.target.closest("a[href]");if(!a)return;
 var h=a.getAttribute("href");if(!h||/^(#|javascript:|mailto:|tel:|data:|blob:)/i.test(h))return;
 var u;try{u=new URL(h,O+P)}catch(x){return}
 if(u.protocol!=="http:"&&u.protocol!=="https:")return;
 e.preventDefault();
 if(googleAuth(u.href)){window.open(u.href,"_blank","noopener,noreferrer");return;}
 var l=local(u.href);location.href=l||proxy(u.href,true);
},true);
document.addEventListener("submit",function(e){
 var form=e.target;if(!form||!form.action)return;
 var u;try{u=new URL(form.action,O+P)}catch(x){return}
 if(u.origin===O)return;
 if(googleAuth(u.href)){form.target="_blank";return;}
 e.preventDefault();
 if((form.method||"get").toLowerCase()==="get"){
  var fd=new FormData(form);fd.forEach(function(v,k){if(typeof v==="string")u.searchParams.append(k,v)});
  location.href=proxy(u.href,true);
 }else{
  form.action=proxy(u.href,true);form.submit();
 }
},true);
})();</script>"""


def inject_shim(raw, origin, path_qs, sid):
    shim = SHIM % {
        "origin": json.dumps(origin),
        "path": json.dumps(path_qs).replace("</", "<\\/"),
        "internal": json.dumps(INTERNAL),
        "sid": json.dumps(re.sub(r"[^A-Za-z0-9_-]", "", sid or "default")),
    }
    base = '<base href="%s">' % html.escape(path_qs, quote=True)
    raw = re.sub(rb"(?is)<meta[^>]+http-equiv\s*=\s*[\"']?content-security-policy[^>]*>", b"", raw)
    block = (base + shim).encode("utf-8")
    m = re.search(rb"(?is)<head[^>]*>", raw)
    if m:
        return raw[:m.end()] + block + raw[m.end():]
    m = re.search(rb"(?is)<html[^>]*>", raw)
    if m:
        return raw[:m.end()] + block + raw[m.end():]
    m = re.match(rb"(?is)\s*<!doctype[^>]*>", raw)
    if m:
        return raw[:m.end()] + block + raw[m.end():]
    return block + raw


# ----------------------------------------------------------------------------------------
#  Wikipedia reader + adult gate (kept from earlier versions)
# ----------------------------------------------------------------------------------------
def fetch_wikipedia_reader(url):
    try:
        parsed = urllib.parse.urlparse(url)
        lang = parsed.netloc.split(".")[0] if parsed.netloc.endswith(".wikipedia.org") else "en"
        if not re.match(r"^[a-z-]{2,12}$", lang):
            lang = "en"
        title = parsed.path.split("/wiki/")[-1]
        api_url = "https://%s.wikipedia.org/api/rest_v1/page/summary/%s" % (lang, title)
        req = urllib.request.Request(api_url, headers={"User-Agent": "SovietOS-1986/1.0"})
        with SAFE_OPENER.open(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        page_title = html.escape(data.get("title", title))
        extract = html.escape(data.get("extract", "Нет текстового описания."))
        return (
            "<!DOCTYPE html><html><head><meta charset=\"utf-8\"><style>"
            "body{background:var(--sos-bg);color:var(--sos-fg);font-family:'Courier New',monospace;padding:24px;line-height:1.6}"
            ".badge{display:inline-block;border:1px solid var(--sos-fg);padding:2px 8px;font-size:12px;margin-bottom:12px}"
            "h1{border-bottom:1px solid var(--sos-line);padding-bottom:8px;font-size:20px}p{font-size:15px;color:var(--sos-soft)}a{color:var(--sos-fg)}"
            "</style></head><body><div class=\"badge\">СОВЕТ-OS // WIKIPEDIA READER MODE</div><h1>" + page_title +
            "</h1><p>" + extract + "</p><hr style=\"border-color:var(--sos-line);margin-top:24px\"><small>Источник: " +
            html.escape(url) + "</small><script>" + players._THEME_JS + "</script></body></html>"
        )
    except Exception as exc:
        return players.render_notice("ОШИБКА WIKIPEDIA READER", str(exc), url)


ADULT_HOSTS = ("xhamster.com", "pornhub.com", "xvideos.com", "xnxx.com", "redtube.com", "youporn.com")


def is_adult(url):
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    return any(host == h or host.endswith("." + h) for h in ADULT_HOSTS)


def adult_page(url, unlocked):
    if not unlocked:
        return ("<!DOCTYPE html><html><head><meta charset=\"utf-8\"></head><body style=\"background:#120409;color:#ff3399;"
                "font-family:'Courier New',monospace;padding:24px;text-align:center;\"><h3>⚠️ КГБ-1986 // ДОСТУП ЗАБЛОКИРОВАН ⚠️</h3>"
                "<p>Ресурс <b>" + html.escape(url) + "</b> классифицирован как материал 18+.</p>"
                "<p>Доступ разрешён <u>исключительно</u> при активном режиме <b>'HORNY MODE'</b>.</p>"
                "<p><i>Введите команду <code>horny</code> в терминале.</i></p></body></html>")
    return ("<!DOCTYPE html><html><head><meta charset=\"utf-8\"></head><body style=\"background:#120409;color:#ff3399;"
            "font-family:'Courier New',monospace;padding:24px;text-align:center;\"><h3>★ СОВЕТ-OS // ШЛЮЗ ЗАЩИЩЁННОГО КОНТЕНТА ★</h3>"
            "<p>Ресурс <b>" + html.escape(url) + "</b> открывается в новой вкладке:</p>"
            "<a href=\"" + html.escape(url, quote=True) + "\" target=\"_blank\" rel=\"noopener noreferrer\" style=\"display:inline-block;"
            "border:1px solid #ff3399;color:#ff3399;padding:10px 20px;text-decoration:none;margin-top:12px;background:#240514\">"
            "ОТКРЫТЬ ↗</a></body></html>")


# ----------------------------------------------------------------------------------------
#  HTTP handler
# ----------------------------------------------------------------------------------------
HOP = {"connection", "keep-alive", "transfer-encoding", "te", "trailer", "upgrade", "proxy-authenticate",
       "proxy-authorization", "content-encoding", "content-length", "set-cookie", "content-security-policy",
       "content-security-policy-report-only", "x-frame-options", "cross-origin-opener-policy",
       "cross-origin-embedder-policy", "cross-origin-resource-policy", "strict-transport-security",
       "access-control-allow-origin", "access-control-allow-credentials", "report-to", "nel", "permissions-policy",
       "location", "cache-control", "vary", "alt-svc", "server", "date"}

MIME = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
        ".js": "application/javascript; charset=utf-8", ".json": "application/json; charset=utf-8",
        ".png": "image/png", ".svg": "image/svg+xml", ".ico": "image/x-icon"}


def google_oauth_configured():
    return bool(os.environ.get("GOOGLE_CLIENT_ID") and os.environ.get("GOOGLE_CLIENT_SECRET"))


def _google_profile(sid):
    with GOOGLE_LOCK:
        profile = GOOGLE_ACCOUNTS.get(sid)
        if not profile:
            return None
        return {key: profile.get(key) for key in ("name", "email", "picture")}



class SovietHandler(http.server.BaseHTTPRequestHandler):
    server_version = "SovietOS/2.0"

    def log_message(self, format, *args):
        pass

    # ---- small helpers ------------------------------------------------------------------
    def _common(self, cache="no-store"):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Session, Range")
        self.send_header("Cache-Control", cache)

    def _send(self, code, body=b"", ctype="text/html; charset=utf-8", extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self._common()
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, code, payload):
        self._send(code, json.dumps(payload, ensure_ascii=False), "application/json; charset=utf-8")

    def _read_body(self):
        try:
            n = int(self.headers.get("Content-Length", 0))
        except ValueError:
            n = 0
        return self.rfile.read(min(n, 10_000_000)) if n > 0 else b""

    def do_OPTIONS(self):
        self.send_response(204)
        self._common()
        self.end_headers()


    # ---- routing --------------------------------------------------------------------------
    def do_GET(self):
        self._route("GET")

    def do_POST(self):
        self._route("POST")

    def _route(self, method):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)
        body = self._read_body() if method == "POST" else b""

        if path == "/healthz":
            return self._send(200, "ok", "text/plain")

        # SovietOS' own endpoints
        if path == INTERNAL or path.startswith(INTERNAL + "/"):
            inner = path[len(INTERNAL):] or "/"
            if method == "GET":
                return self._internal_get(inner, qs)
            return self._internal_post(inner, body, qs)

        # The operator console itself
        site_origin = read_site_cookie(self.headers.get("Cookie"))
        dest = (self.headers.get("Sec-Fetch-Dest") or "").lower()
        in_frame = dest in ("iframe", "frame")
        if path in ("/", "/index.html") and method == "GET" and not (in_frame and site_origin):
            return self._serve_static("index.html")

        # Anything else belongs to the site currently open in the VIEWER
        if site_origin:
            origin, site_sid = site_origin
            session = get_os(site_sid)
            if session.locked:
                return self._send(403, players.render_notice("ТЕРМИНАЛ ЗАБЛОКИРОВАН", "Введите код доступа."))
            if not session.connected:
                return self._send(403, players.render_notice("НЕТ СВЯЗИ", "Выполните команду connect в терминале."))
            target = origin + path + (("?" + parsed.query) if parsed.query else "")
            return self._proxy(target, method, body, entry=False, sid=site_sid)
        return self._send(404, "404 Not Found", "text/plain")

    # ---- internal GET ---------------------------------------------------------------------
    def _internal_get(self, inner, qs):
        sid = normalize_sid(self.headers.get("X-Session") or qs.get("sid", [""])[0])
        os_inst = get_os(sid)

        if inner == "/api/google/login":
            return self._google_login(sid, os_inst)
        if inner == "/oauth/google/callback":
            return self._google_callback(qs)
        if inner == "/api/state":
            tele = os_inst.get_telemetry()
            tele.update(prompt=os_inst.prompt(), horny_mode=os_inst.horny_mode,
                        outfit=getattr(os_inst, "outfit_state", "standard"),
                        er_name=getattr(os_inst, "er_name", "Floppa"),
                        girl_visible=getattr(os_inst, "girl_visible", True),
                        google_account=_google_profile(sid),
                        google_oauth_configured=google_oauth_configured())
            return self._json(200, tele)

        if inner == "/api/proxy":
            target = qs.get("url", [""])[0].strip()
            if qs.get("entry", ["1"])[0] == "0":
                if os_inst.locked:
                    return self._send(403, "Locked", "text/plain")
                if not os_inst.connected:
                    return self._send(403, "Disconnected", "text/plain")
                if not valid_http_url(target):
                    return self._send(400, "bad request", "text/plain")
                return self._proxy(target, "GET", b"", entry=False, sid=sid)
            return self._viewer_entry(target, sid, os_inst)
        if inner in ("/api/youtube-search", "/api/youtube-channel", "/api/youtube-music"):
            if os_inst.locked or not os_inst.connected:
                return self._json(403, {"error": "Unlock FakeOS and run connect first."})
            try:
                if inner.endswith("youtube-search"):
                    return self._json(200, youtube_browser.search_channels(qs.get("q", [""])[0]))
                if inner.endswith("youtube-channel"):
                    return self._json(200, youtube_browser.channel_videos(qs.get("id", [""])[0]))
                return self._json(200, youtube_browser.search_music(qs.get("q", [""])[0]))
            except Exception as exc:
                print("[YT] HTTP route {} failed: {}".format(inner, str(exc)[:240]), flush=True)
                return self._json(502, {"error": "YouTube error: " + str(exc)})

        if inner.startswith("/static/"):
            return self._serve_static(inner[len("/static/"):])
        return self._send(404, "404 Not Found", "text/plain")

    @staticmethod
    def _is_google_auth_url(url):
        parsed = urllib.parse.urlparse(url)
        host = (parsed.hostname or "").lower().rstrip(".")
        path = (parsed.path or "/").lower()
        if host in ("accounts.google.com", "accounts.youtube.com", "myaccount.google.com"):
            return True
        if (host == "youtube.com" or host.endswith(".youtube.com")) and (path.startswith("/signin") or path.startswith("/account")):
            return True
        if host in ("google.com", "www.google.com") and (path.startswith("/signin") or path.startswith("/recaptcha")):
            return True
        return False

    def _viewer_entry(self, url, sid, os_inst):
        if os_inst.locked:
            return self._send(403, players.render_notice("ТЕРМИНАЛ ЗАБЛОКИРОВАН", "Введите код доступа."))
        if (urllib.parse.urlparse(url if url.startswith(("http://", "https://")) else "https://" + url).hostname or "").lower() == "calc.sovietos":
            q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
            funcs = [f.strip() for f in q.get("f", [""])[0].split(";") if f.strip()]
            return self._send(200, calc_page.render_calculator(q.get("mode", ["calc"])[0], funcs, q.get("e", [""])[0]))
        if not os_inst.connected:
            return self._send(403, players.render_notice("НЕТ СВЯЗИ", "Выполните команду connect в терминале."))
        if not url:
            return self._send(400, "bad request", "text/plain")
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        if not valid_http_url(url):
            return self._send(400, players.render_notice("ОШИБКА", "Некорректный адрес."))

        parsed_url = urllib.parse.urlparse(url)
        if self._is_google_auth_url(url):
            return self._send(200, players.render_notice(
                "GOOGLE SIGN-IN OPENS OUTSIDE VIEWER",
                "Google account and CAPTCHA pages cannot be safely proxied or embedded. Open the genuine Google page in a separate browser tab; this avoids the invalid-domain reCAPTCHA error.",
                url))
        if (parsed_url.hostname or "").lower() == "home.sovietos":      # built-in browser start page
            if not os_inst.connected:
                return self._send(403, players.render_notice("НЕТ СВЯЗИ", "Введите connect в терминале."))
            return self._send(200, players.render_browser_home(sid, os_inst.language))
        youtube_host = (parsed_url.hostname or "").lower()
        if (youtube_host == "youtube.com" or youtube_host.endswith(".youtube.com")) and urllib.parse.parse_qs(parsed_url.query).get("sos_channels") == ["1"]:
            if not os_inst.connected:
                return self._send(403, players.render_notice("НЕТ СВЯЗИ", "Введите connect в терминале."))
            yt_qs = urllib.parse.parse_qs(parsed_url.query)
            return self._send(200, youtube_browser.page(
                sid, yt_qs.get("channel", [""])[0], yt_qs.get("q", [""])[0], os_inst.language))

        # videos & special readers
        if players.is_direct_video_url(url) and not url.lower().split("?")[0].endswith(".m3u8"):
            return self._send(200, players.render_direct_video_player(url))
        yt = players.parse_youtube(url)
        if yt:
            return self._send(200, players.render_youtube_player(yt))
        host = (urllib.parse.urlparse(url).hostname or "").lower()
        vimeo = players.parse_vimeo(url) if host.endswith("vimeo.com") else None
        if vimeo:
            return self._send(200, players.render_vimeo_player(vimeo))
        if host.endswith(".wikipedia.org") and "/wiki/" in url:
            return self._send(200, fetch_wikipedia_reader(url))
        if is_adult(url):
            return self._send(200, adult_page(url, os_inst.horny_mode))

        # everything else: real reverse proxy (works for sites that refuse to be framed, e.g. neal.fun)
        return self._proxy(url, "GET", b"", entry=True, sid=sid)

    # ---- internal POST --------------------------------------------------------------------
    def _internal_post(self, inner, raw, qs=None):
        qs = qs or {}
        sid = normalize_sid(self.headers.get("X-Session") or qs.get("sid", [""])[0])
        os_inst = get_os(sid)
        try:
            data = json.loads(raw.decode("utf-8")) if raw else {}
        except Exception:
            data = {}

        if inner == "/api/proxy":
            if os_inst.locked:
                return self._send(403, players.render_notice("ТЕРМИНАЛ ЗАБЛОКИРОВАН", "Введите код доступа."))
            if not os_inst.connected:
                return self._send(403, players.render_notice("НЕТ СВЯЗИ", "Выполните команду connect в терминале."))
            target = qs.get("url", [""])[0].strip()
            if not target:
                return self._send(400, "bad request", "text/plain")
            return self._proxy(target, "POST", raw, entry=qs.get("entry", ["0"])[0] == "1", sid=sid)

        if inner == "/api/google/logout":
            with GOOGLE_LOCK:
                GOOGLE_ACCOUNTS.pop(sid, None)
            return self._json(200, {"ok": True})

        if inner == "/api/activity":
            if os_inst.locked:
                return self._json(403, {"ok": False, "locked": True})
            os_inst.touch_activity()
            return self._json(200, {"ok": True})

        if inner == "/api/unlock":
            pw = str(data.get("password", "")).strip()
            expected = os.environ.get("FAKEOS_LOCK_PASSWORD", "1986")
            if hmac.compare_digest(pw, expected):
                os_inst.locked = False
                os_inst.touch_activity()
                return self._json(200, {"ok": True, "locked": False})
            return self._json(401, {"ok": False, "error": "НЕВЕРНЫЙ КОД ДОСТУПА"})

        if inner == "/api/cmd":
            if os_inst.locked:
                return self._json(403, {"error": "Терминал заблокирован"})
            os_inst.touch_activity()
            res = os_inst.execute(data.get("command", ""))
            res["prompt"] = os_inst.prompt()
            res["telemetry"] = os_inst.get_telemetry()
            res["telemetry"]["horny_mode"] = os_inst.horny_mode
            res["telemetry"]["outfit"] = getattr(os_inst, "outfit_state", "standard")
            res["telemetry"]["er_name"] = os_inst.er_name
            return self._json(200, res)
        return self._send(404, "404 Not Found", "text/plain")

    # ---- Google OAuth ---------------------------------------------------------------------
    def _google_redirect_uri(self):
        configured = os.environ.get("GOOGLE_REDIRECT_URI", "").strip()
        if configured:
            return configured
        proto = (self.headers.get("X-Forwarded-Proto") or "").split(",", 1)[0].strip()
        if proto not in ("http", "https"):
            proto = "https" if self.headers.get("Host", "").startswith("localhost") is False else "http"
        host = self.headers.get("X-Forwarded-Host") or self.headers.get("Host") or "localhost"
        host = host.split(",", 1)[0].strip()
        return proto + "://" + host + INTERNAL + "/oauth/google/callback"

    def _google_login(self, sid, os_inst):
        if os_inst.locked:
            return self._send(403, players.render_notice("РАБОЧАЯ СТАНЦИЯ ЗАБЛОКИРОВАНА", "Сначала разблокируйте СОВЕТ-OS."))
        if not os_inst.connected:
            return self._send(403, players.render_notice("НЕТ СВЯЗИ", "Введите connect в терминале перед входом через Google."))
        client_id = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
        if not client_id or not os.environ.get("GOOGLE_CLIENT_SECRET", "").strip():
            message = ("Для входа нужен OAuth 2.0 Client ID типа Web application и его Client Secret. "
                       "Задайте GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET и точный GOOGLE_REDIRECT_URI. "
                       "Не используйте ключ reCAPTCHA вместо OAuth Client ID. Callback: " + self._google_redirect_uri())
            return self._send(503, players.render_notice("GOOGLE OAUTH НЕ НАСТРОЕН", message))

        state = secrets.token_urlsafe(32)
        with GOOGLE_LOCK:
            now = time.time()
            for old_state, item in list(GOOGLE_OAUTH_STATES.items()):
                if item["expires"] < now:
                    GOOGLE_OAUTH_STATES.pop(old_state, None)
            GOOGLE_OAUTH_STATES[state] = {"sid": sid, "expires": now + 600}

        params = {
            "client_id": client_id,
            "redirect_uri": self._google_redirect_uri(),
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "prompt": "select_account",
        }
        location = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(params)
        return self._send(302, b"", "text/plain; charset=utf-8", {"Location": location})

    def _google_callback(self, qs):
        state = qs.get("state", [""])[0]
        code = qs.get("code", [""])[0]
        error = qs.get("error", [""])[0]
        with GOOGLE_LOCK:
            pending = GOOGLE_OAUTH_STATES.pop(state, None) if state else None
        if not pending or pending.get("expires", 0) < time.time():
            return self._send(303, b"", "text/plain", {"Location": "/?google_error=invalid_state"})
        sid = pending["sid"]
        if error or not code:
            return self._send(303, b"", "text/plain", {"Location": "/?google_error=cancelled"})

        client_id = os.environ.get("GOOGLE_CLIENT_ID", "").strip()
        client_secret = os.environ.get("GOOGLE_CLIENT_SECRET", "").strip()
        if not client_id or not client_secret:
            return self._send(303, b"", "text/plain", {"Location": "/?google_error=not_configured"})
        token_data = urllib.parse.urlencode({
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": self._google_redirect_uri(),
            "grant_type": "authorization_code",
        }).encode("utf-8")
        try:
            token_req = urllib.request.Request(
                "https://oauth2.googleapis.com/token", data=token_data, method="POST",
                headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": UA},
            )
            with urllib.request.urlopen(token_req, timeout=15) as response:
                token_result = json.loads(response.read(256_000).decode("utf-8"))
            access_token = token_result.get("access_token")
            if not access_token:
                raise RuntimeError("Google did not return an access token")
            user_req = urllib.request.Request(
                "https://openidconnect.googleapis.com/v1/userinfo",
                headers={"Authorization": "Bearer " + access_token, "User-Agent": UA},
            )
            with urllib.request.urlopen(user_req, timeout=15) as response:
                user = json.loads(response.read(256_000).decode("utf-8"))
            if not user.get("sub") or not user.get("email") or user.get("email_verified") is not True:
                raise RuntimeError("Google account details were incomplete or unverified")
            profile = {
                "sub": str(user["sub"]),
                "name": str(user.get("name") or user.get("email"))[:160],
                "email": str(user["email"])[:254],
                "picture": str(user.get("picture") or "")[:1000],
            }
            with GOOGLE_LOCK:
                GOOGLE_ACCOUNTS[sid] = profile
            result_page = ("<!doctype html><meta charset='utf-8'><title>Google connected</title>"
                           "<body style='background:#040a05;color:#4af666;font:16px monospace;padding:32px'>"
                           "GOOGLE ACCOUNT CONNECTED. Return to your FakeOS window."
                           "<script>setTimeout(()=>window.close(),700)</script></body>")
            return self._send(200, result_page, "text/html; charset=utf-8")
        except Exception:
            # Never include token-exchange details, access tokens, or secrets in the browser URL.
            error_page = ("<!doctype html><meta charset='utf-8'><title>Google sign-in failed</title>"
                          "<body style='background:#040a05;color:#ff7777;font:16px monospace;padding:32px'>"
                          "GOOGLE SIGN-IN FAILED. Return to FakeOS and check the OAuth settings.")
            return self._send(502, error_page, "text/html; charset=utf-8")

    # ---- static files ---------------------------------------------------------------------
    def _serve_static(self, rel):
        fp = os.path.normpath(os.path.join(STATIC_DIR, rel))
        if not fp.startswith(STATIC_DIR + os.sep) or not os.path.isfile(fp):
            return self._send(404, "404 Not Found", "text/plain")
        with open(fp, "rb") as f:
            data = f.read()
        self._send(200, data, MIME.get(os.path.splitext(fp)[1].lower(), "application/octet-stream"))

    # ---- reverse proxy ----------------------------------------------------------------------
    def _proxy(self, url, method, body, entry, sid):
        p = urllib.parse.urlparse(url)
        if not valid_http_url(url) or not is_public_host(p.hostname):
            return self._send(502, players.render_notice(
                "ШЛЮЗ // ОШИБКА", "Адрес недоступен (локальные и частные сети заблокированы).", url))
        origin = "%s://%s" % (p.scheme, p.netloc)
        hdrs = {
            "User-Agent": UA,
            "Accept": self.headers.get("Accept", "*/*"),
            "Accept-Language": self.headers.get("Accept-Language", "ru,en;q=0.8"),
            "Accept-Encoding": "identity",
            "Referer": origin + "/",
        }
        upstream_cookie = _upstream_cookie_header(url, sid)
        if upstream_cookie:
            hdrs["Cookie"] = upstream_cookie
        if self.headers.get("Range"):
            hdrs["Range"] = self.headers["Range"]
        if method == "POST":
            hdrs["Content-Type"] = self.headers.get("Content-Type", "application/x-www-form-urlencoded")
            hdrs["Origin"] = origin
        try:
            req = urllib.request.Request(url, data=body if method == "POST" else None, method=method, headers=hdrs)
            try:
                resp = RAW_OPENER.open(req, timeout=20)
            except urllib.error.HTTPError as e:
                resp = e                       # 3xx/4xx/5xx: still has headers + body
        except Exception as exc:
            return self._send(502, players.render_notice(
                "ШЛЮЗ // ОШИБКА СОЕДИНЕНИЯ", "Не удалось загрузить: %s — %s" % (url, exc), url))

        code = getattr(resp, "status", None) or getattr(resp, "code", 200)
        rh = resp.headers
        _store_upstream_cookies(rh, url, sid)

        # redirects
        if code in (301, 302, 303, 307, 308) and rh.get("Location"):
            loc = urllib.parse.urljoin(url, rh["Location"])
            lp = urllib.parse.urlparse(loc)
            request_url = urllib.parse.urlparse(self.path)
            request_qs = urllib.parse.parse_qs(request_url.query)
            is_fetch_proxy = (request_url.path == INTERNAL + "/api/proxy" and request_qs.get("entry") == ["0"])
            same_origin = lp.scheme in ("http", "https") and "%s://%s" % (lp.scheme, lp.netloc) == origin
            fetch_dest = (self.headers.get("Sec-Fetch-Dest") or "").lower()
            is_document = fetch_dest in ("iframe", "frame", "document")
            if same_origin and not entry and not is_fetch_proxy:
                new = lp.path + (("?" + lp.query) if lp.query else "")
            elif entry or is_fetch_proxy or is_document:
                # Keep every cross-origin redirect inside the proxy. Use entry=1 for
                # top-level/frame navigation and entry=0 for fetch/XHR/subresources.
                entry_flag = "0" if is_fetch_proxy or (not entry and not is_document) else "1"
                new = INTERNAL + "/api/proxy?sid=%s&entry=%s&url=%s" % (sid, entry_flag, urllib.parse.quote(loc, safe=""))
            else:
                new = INTERNAL + "/api/proxy?sid=%s&entry=0&url=%s" % (sid, urllib.parse.quote(loc, safe=""))
            return self._send(302 if code in (301, 302, 303) else code, b"", "text/plain", {"Location": new})

        ctype = rh.get("Content-Type", "application/octet-stream")
        is_html = "text/html" in ctype.lower()
        if is_html and (rh.get("cf-mitigated") or (code in (403, 429, 503) and "cloudflare" in rh.get("Server", "").lower())):
            return self._send(200, players.render_notice(
                "САЙТ ТРЕБУЕТ ПРОВЕРКУ БРАУЗЕРА",
                "Этот сайт защищён от ботов (Cloudflare) и не пускает серверный шлюз. "
                "Откройте его напрямую в новой вкладке.", entry and url or origin))
        extra = {}
        if entry:
            extra["Set-Cookie"] = "%s=%s; Path=/; SameSite=Lax; HttpOnly" % (SITE_COOKIE, make_site_cookie(origin, sid))

        if is_html:
            raw = resp.read(MAX_HTML)
            path_qs = p.path or "/"
            if p.query:
                path_qs += "?" + p.query
            raw = inject_shim(raw, origin, path_qs, sid)
            return self._send(code, raw, ctype, extra)

        # non-HTML: stream through (supports Range for video/audio seeking)
        self.send_response(code)
        self._common("private, max-age=300")
        self.send_header("Vary", "Cookie")
        for k, v in rh.items():
            if k.lower() not in HOP:
                self.send_header(k, v)
        if rh.get("Content-Length"):
            self.send_header("Content-Length", rh["Content-Length"])
        for k, v in extra.items():
            self.send_header(k, v)
        self.end_headers()
        try:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            try:
                resp.close()
            except Exception:
                pass


class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    try:
        import yt_dlp
        version = getattr(getattr(yt_dlp, 'version', None), '__version__', 'installed')
        print('[YT] yt-dlp ready: ' + str(version), flush=True)
    except ImportError:
        print('[YT] ERROR: yt-dlp missing. Run: python -m pip install -r requirements.txt', flush=True)
    print('[YT] YouTube Data API key: ' + ('configured' if os.environ.get('YOUTUBE_API_KEY') else 'not configured (public sources will be used)'), flush=True)
    server = ThreadingHTTPServer(("0.0.0.0", PORT), SovietHandler)
    print("СОВЕТ-OS // Сервер запущен на 0.0.0.0:%d (пароль не выводится в журнал)" % PORT, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
