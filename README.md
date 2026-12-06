# СОВЕТ-OS (SovietOS) v23

Retro Soviet terminal workstation with an animated pixel-art assistant, Эр-чан.
Default access code: `1986`. Most of the app uses the Python standard library. The YouTube directory uses `yt-dlp` for channel and video metadata; install it with `pip install -r requirements.txt`.

## Run locally (Windows)

Double-click `START_WINDOWS.bat`. It installs `requirements.txt` (including yt-dlp) and starts the app.

Manual setup: `python -m pip install -r requirements.txt`, then `python main.py` → http://localhost:8080.

## Deploy: GitHub → Render.com

1. Create a GitHub repo and push this folder (keep `main.py` and `render.yaml` at the repo root).
2. On Render: **New → Blueprint**, pick the repo (or **New → Web Service**: runtime Python,
   build `pip install -r requirements.txt`, start `python3 main.py`, health check path `/healthz`).
3. Open the `*.onrender.com` URL. Render provides `PORT` automatically — the server reads it.

Set `FAKEOS_LOCK_PASSWORD` to replace the default startup/lock password.

## Viewer / browser

- Start each session offline. Enter `connect` in the terminal before using internet features.
- `browse` opens the built-in start page: a search box plus quick tiles. You never need a full URL:
  site names (`wikipedia`, `github`, `reddit`, `hn`), bare domains (`example.com`), `wiki <topic>`
  and plain words (searched with DuckDuckGo; the start page also offers Bing and Wikipedia) all work.
  `browse <anything>` / `open <anything>` in the terminal and the Viewer address bar use the same rules
  (`resolve_browser_input()` in `FakeOs.py`, mirrored in `static/app.js`).
- Viewer includes back, forward, reload and open-in-new-tab controls. The built-in proxy supports
  normal links, relative assets, many fetch/XHR requests, redirects and a session-scoped upstream
  cookie jar. `disconnect` blocks further proxied browsing and clears the active Viewer page.
- Some sites may still fail because of bot checks, WebSockets, complex authentication, or site-specific
  browser protections. Private/local network addresses are blocked by the proxy.

## YouTube

- Type `yt` to see a list of channel names in VIEWER (edit `FEATURED_CHANNELS` in `youtube_browser.py`
  to change them). Click a channel to get its video list with upload dates and view counts, then click a
  video to play it inside VIEWER. `yt <name>` opens a listed channel directly or searches for any other
  channel by name; the search box on the page does the same.
- YouTube watch / youtu.be / shorts / playlists and Vimeo/direct video links are also supported.
- Channel lookup uses the maintained `yt-dlp` channel-filter extractor first, then groups ordinary video-search hits by channel ID if YouTube ignores the channel filter. It then tries the configured YouTube Data API / Invidious / YouTube page fallbacks. Video lookup uses `yt-dlp`, the configured Data API, Invidious, YouTube page data and RSS as fallbacks. YouTube can still rate-limit automated requests.
- YouTube playback opens a public Invidious player first and includes a direct `NO-ADS LINK`; the official YouTube player is an explicitly-labelled fallback where ads may appear. Public frontends can still be temporarily unavailable.
- Optional: set `YOUTUBE_API_KEY` on Render to use the official YouTube Data API as an additional metadata source. Keep it private; do not put it in `static/` files. If lookup fails, open Render → Logs and search for `[YT]`; the server now reports missing `yt-dlp` and extractor/network errors there.

## Commands

Type `help` in the terminal. Commands include:

`sysinfo ps uptime whoami date about history lock clear` · `ls pwd cd cat echo` ·
`browse [anything]` `open <anything>` `yt [name]` `neal` `bookmarks` `connect` `disconnect` ·
`crt [on|off]` `viewerfx [on|off]` `theme green|amber|ice` `horny` ·
`calc` `roll 2d6` `fortune`.

## Er-chan

Off by default — type `anime on`. Commands: `anime on|off`, `salute`, `say <text>`,
`setname <name>`, `horny` (pink neon, she blushes). Sprites are in `static/` and can be
regenerated with `python3 tools/make_sprites.py`.


## Google sign-in (optional)

Google sign-in uses Google's OAuth page in the normal browser window; it is deliberately not proxied or embedded. This prevents Google passwords and authentication cookies from passing through the FakeOS Viewer and avoids embedded reCAPTCHA invalid-domain errors. The connected profile is stored in the running FakeOS server process for that session. A reCAPTCHA site key is not an OAuth Client ID.

Create an OAuth 2.0 Web application in Google Cloud Console and configure these server environment variables:

- `GOOGLE_CLIENT_ID`
- `GOOGLE_CLIENT_SECRET` (server-side only; never put this in HTML or JavaScript)
- `GOOGLE_REDIRECT_URI` = `https://YOUR-DOMAIN/__sos/oauth/google/callback`

Add the exact redirect URI to the OAuth client in Google Cloud. For local testing, use the matching `http://localhost:8080/__sos/oauth/google/callback` URI and register the local origin as an authorized JavaScript origin if the console requests one. The app requests only `openid email profile`. This signs the Google identity into FakeOS; it does not embed Gmail/Drive or share browser cookies with the proxy.


## Verify / test

From the project folder run `python -m unittest discover -s tests -v`. The included tests check YouTube channel parsing, channel fallback grouping, date/view metadata, the generated Viewer page, and the HTTP routes/session restrictions. These are offline tests; live YouTube results still depend on YouTube and public-source availability.
