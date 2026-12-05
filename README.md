# СОВЕТ-OS (SovietOS) v21

Retro Soviet terminal workstation with an animated pixel-art assistant, Эр-чан.
Default access code: `1986`. Python standard library only — no dependencies.

## Run locally

`python3 main.py` → http://localhost:8080

## Deploy: GitHub → Render.com

1. Create a GitHub repo and push this folder (keep `main.py` and `render.yaml` at the repo root).
2. On Render: **New → Blueprint**, pick the repo (or **New → Web Service**: runtime Python,
   build `pip install -r requirements.txt`, start `python3 main.py`, health check path `/healthz`).
3. Open the `*.onrender.com` URL. Render provides `PORT` automatically — the server reads it.

Set `FAKEOS_LOCK_PASSWORD` to replace the default startup/lock password.

## Viewer / browser

- Start each session offline. Enter `connect` in the terminal before using internet features.
- `browse` opens the browser home page. Enter a URL or plain words in the Viewer address bar;
  plain words are searched with DuckDuckGo. `open <address or words>` does the same from the terminal.
- Viewer includes back, forward, reload and open-in-new-tab controls. The built-in proxy supports
  normal links, relative assets, many fetch/XHR requests, redirects and a session-scoped upstream
  cookie jar. `disconnect` blocks further proxied browsing and clears the active Viewer page.
- Some sites may still fail because of bot checks, WebSockets, complex authentication, or site-specific
  browser protections. Private/local network addresses are blocked by the proxy.

## YouTube

- Type `yt` to open the channel directory in VIEWER. Search for channels, select one, and browse
  its video list with upload dates and view counts. Select a video to play it inside VIEWER.
- YouTube watch / youtu.be / shorts / playlists and Vimeo/direct video links are also supported.
- YouTube playback tries public Invidious frontends first and includes a direct `NO-ADS LINK`; the official YouTube player is an explicitly-labelled fallback where ads may appear. Public frontends can be temporarily unavailable.

## Commands

Type `help` in the terminal. Commands include:

`sysinfo ps uptime whoami date about history lock clear` · `ls pwd cd cat echo` ·
`browse` `open <address or words>` `yt` `neal` `bookmarks` `connect` `disconnect` ·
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
