# СОВЕТ-OS (SovietOS) v20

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
