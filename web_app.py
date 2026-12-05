import http.server
import socketserver
import json
import os
import re
import html
import urllib.request
import urllib.parse
from FakeOs import FakeOS

PORT = int(os.environ.get("PORT", 8080))
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")

OS_INSTANCE = FakeOS()

def extract_youtube_id(url):
    patterns = [
        r'(?:youtube\.com/watch\?.*v=|youtu\.be/|youtube\.com/embed/|youtube\.com/shorts/|youtube\.com/live/|youtube-nocookie\.com/embed/)([a-zA-Z0-9_-]{11})',
    ]
    for p in patterns:
        m = re.search(p, url)
        if m:
            return m.group(1)
    return None

def is_direct_video_url(url):
    clean = url.split("?")[0].lower()
    return clean.endswith((".mp4", ".webm", ".ogg", ".mov", ".m4v"))

def render_direct_video_player(video_url):
    safe_url = html.escape(video_url)
    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<style>
  html, body {{
    margin: 0; padding: 0; width: 100%; height: 100%;
    background: #020503; color: #4af666;
    font-family: 'Courier New', monospace;
    display: flex; flex-direction: column; overflow: hidden;
  }}
  .bar {{
    background: #071209; border-bottom: 1px solid #245c30;
    padding: 6px 12px; font-size: 12px;
  }}
  video {{
    flex: 1; width: 100%; height: 100%; background: #000; outline: none;
  }}
</style>
</head>
<body>
  <div class="bar">★ СОВЕТ-OS // ВСТРОЕННЫЙ ВИДЕОПОТОК (HTML5)</div>
  <video src="{safe_url}" controls autoplay playsinline></video>
</body>
</html>"""

def render_inline_youtube_player(video_id):
    safe_id = html.escape(video_id)
    # Multi-source inline player: switches seamlessly inside the Viewer between YouTube IFrame API,
    # youtube-nocookie embed, and privacy-respecting Invidious/Piped embed mirrors—never opens outside!
    return f"""<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="referrer" content="origin">
<style>
  html, body {{
    margin: 0;
    padding: 0;
    width: 100%;
    height: 100%;
    background: #020503;
    color: #4af666;
    font-family: 'Courier New', monospace;
    display: flex;
    flex-direction: column;
    overflow: hidden;
  }}
  .yt-bar {{
    background: #071209;
    border-bottom: 1px solid #245c30;
    padding: 6px 10px;
    font-size: 12px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 8px;
    flex-wrap: wrap;
  }}
  .channel-btns {{
    display: flex;
    gap: 5px;
    align-items: center;
  }}
  .ch-btn {{
    background: #0b2410;
    border: 1px solid #245c30;
    color: #4af666;
    font-family: inherit;
    font-size: 11px;
    padding: 2px 8px;
    cursor: pointer;
  }}
  .ch-btn.active, .ch-btn:hover {{
    background: #4af666;
    color: #020503;
    font-weight: bold;
  }}
  .player-box {{
    flex: 1;
    position: relative;
    width: 100%;
    height: 100%;
    background: #000;
  }}
  iframe {{
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    border: 0;
  }}
</style>
</head>
<body>
  <div class="yt-bar">
    <span>★ ВНУТРЕННИЙ ТЕЛЕКАНАЛ [{safe_id}]</span>
    <div class="channel-btns">
      <span>КАНАЛ:</span>
      <button class="ch-btn active" data-src="https://www.youtube.com/embed/{safe_id}?autoplay=1&playsinline=1&rel=0">КАНАЛ 1 (YT)</button>
      <button class="ch-btn" data-src="https://www.youtube-nocookie.com/embed/{safe_id}?autoplay=1&playsinline=1&rel=0">КАНАЛ 2 (NOCOOKIE)</button>
      <button class="ch-btn" data-src="https://inv.nadeko.net/embed/{safe_id}?autoplay=1">КАНАЛ 3 (ЗЕРКАЛО 1)</button>
      <button class="ch-btn" data-src="https://yewtu.be/embed/{safe_id}?autoplay=1">КАНАЛ 4 (ЗЕРКАЛО 2)</button>
    </div>
  </div>
  <div class="player-box">
    <iframe
      id="inline-yt-frame"
      src="https://www.youtube.com/embed/{safe_id}?autoplay=1&playsinline=1&rel=0"
      title="SovietOS Inline Video Player"
      referrerpolicy="origin"
      allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share; fullscreen"
      allowfullscreen>
    </iframe>
  </div>
  <script>
    const frame = document.getElementById("inline-yt-frame");
    document.querySelectorAll(".ch-btn").forEach(btn => {{
      btn.addEventListener("click", () => {{
        document.querySelectorAll(".ch-btn").forEach(b => b.classList.remove("active"));
        btn.classList.add("active");
        frame.src = btn.dataset.src;
      }});
    }});
  </script>
</body>
</html>"""

def fetch_wikipedia_reader(url):
    try:
        parsed = urllib.parse.urlparse(url)
        lang = parsed.netloc.split(".")[0] if ".wikipedia.org" in parsed.netloc else "en"
        title = parsed.path.split("/wiki/")[-1]
        api_url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{title}"
        req = urllib.request.Request(api_url, headers={"User-Agent": "SovietOS-1986/1.0"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        page_title = html.escape(data.get("title", title))
        extract = html.escape(data.get("extract", "Нет текстового описания."))
        return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  body {{ background: #040b06; color: #4af666; font-family: 'Courier New', monospace; padding: 24px; line-height: 1.6; }}
  .badge {{ display: inline-block; border: 1px solid #4af666; padding: 2px 8px; font-size: 12px; margin-bottom: 12px; }}
  h1 {{ border-bottom: 1px solid #245c30; padding-bottom: 8px; font-size: 20px; }}
  p {{ font-size: 15px; color: #8aff9c; }}
  a {{ color: #4af666; }}
</style>
</head>
<body>
  <div class="badge">СОВЕТ-OS // WIKIPEDIA READER MODE</div>
  <h1>{page_title}</h1>
  <p>{extract}</p>
  <hr style="border-color:#1a4223; margin-top:24px;">
  <small>Источник: {html.escape(url)}</small>
</body>
</html>"""
    except Exception as exc:
        return f"<body style='background:#040b06;color:#ff5555;font-family:monospace;padding:20px;'>Ошибка загрузки Wikipedia Reader Mode: {html.escape(str(exc))}</body>"

class SovietHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def _add_common_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Cache-Control", "no-store")

    def do_OPTIONS(self):
        self.send_response(204)
        self._add_common_headers()
        self.end_headers()

    def _send_json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self._add_common_headers()
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/api/state":
            tele = OS_INSTANCE.get_telemetry()
            tele["prompt"] = OS_INSTANCE.prompt()
            tele["horny_mode"] = OS_INSTANCE.horny_mode
            tele["outfit"] = getattr(OS_INSTANCE, "outfit_state", "standard")
            tele["er_name"] = getattr(OS_INSTANCE, "er_name", "Эр-чан")
            tele["girl_visible"] = OS_INSTANCE.girl_visible
            self._send_json(200, tele)
            return

        # Serve static files
        if path == "/" or path == "":
            file_path = os.path.join(STATIC_DIR, "index.html")
        else:
            rel_path = path.lstrip("/")
            if rel_path.startswith("static/"):
                rel_path = rel_path[len("static/"):]
            file_path = os.path.normpath(os.path.join(STATIC_DIR, rel_path))
            if not file_path.startswith(STATIC_DIR):
                self.send_response(403)
                self._add_common_headers()
                self.end_headers()
                return

        if os.path.isfile(file_path):
            ext = os.path.splitext(file_path)[1].lower()
            mime_map = {
                ".html": "text/html; charset=utf-8",
                ".css": "text/css; charset=utf-8",
                ".js": "application/javascript; charset=utf-8",
                ".json": "application/json; charset=utf-8",
                ".png": "image/png",
            }
            with open(file_path, "rb") as f:
                data = f.read()
            self.send_response(200)
            self._add_common_headers()
            self.send_header("Content-Type", mime_map.get(ext, "application/octet-stream"))
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        else:
            self.send_response(404)
            self._add_common_headers()
            self.end_headers()
            self.wfile.write(b"404 Not Found")

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            data = {}

        if parsed.path == "/api/unlock":
            pw = str(data.get("password", "")).strip()
            pw_upper = pw.upper()
            is_sqli = ("' OR " in pw_upper) or ('" OR ' in pw_upper) or ("1=1" in pw_upper) or ("'1'='1" in pw_upper)
            if pw == "1986" or is_sqli:
                OS_INSTANCE.locked = False
                self._send_json(200, {"ok": True, "locked": False, "bypass": is_sqli})
            else:
                self._send_json(401, {"ok": False, "error": "НЕВЕРНЫЙ КОД ДОСТУПА"})
            return

        if parsed.path == "/api/cmd":
            if OS_INSTANCE.locked:
                self._send_json(403, {"error": "Терминал заблокирован"})
                return
            cmd = data.get("command", "")
            res = OS_INSTANCE.execute(cmd)
            res["prompt"] = OS_INSTANCE.prompt()
            res["telemetry"] = OS_INSTANCE.get_telemetry()
            res["telemetry"]["horny_mode"] = OS_INSTANCE.horny_mode
            res["telemetry"]["outfit"] = getattr(OS_INSTANCE, "outfit_state", "standard")
            self._send_json(200, res)
            return

        self.send_response(404)
        self._add_common_headers()
        self.end_headers()

class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True

if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", PORT), SovietHandler)
    print(f"СОВЕТ-OS // Сервер запущен на http://0.0.0.0:{PORT} (Код доступа: 1986)")
    server.serve_forever()
