# СОВЕТ-OS (SovietOS) v20

Retro Soviet terminal workstation with an animated pixel-art assistant, Эр-чан.
Access code: `1986`. Python standard library only — no dependencies.

## Deploy: GitHub → Render.com
1. Create a GitHub repo and push this folder (keep `main.py` and `render.yaml` at the repo root).
2. On render.com: **New → Blueprint**, pick the repo (or **New → Web Service**: runtime Python,
   build `pip install -r requirements.txt`, start `python3 main.py`, health check path `/healthz`).
3. Open the `*.onrender.com` URL. The free plan sleeps when idle; the first load after sleeping takes ~30 s.
   Render provides `PORT` automatically — the server reads it.

Run locally: `python3 main.py` → http://localhost:8080

## Viewer
- `open <url>` or the URL bar. Any site opens through the built-in reverse proxy, including sites that
  refuse to be framed (e.g. neal.fun). Logins/cookies of the proxied site are not kept.
- YouTube (watch / youtu.be / shorts / playlists, `t=` start time), Vimeo, direct video files
  (speed, loop, PiP, fullscreen, keyboard: space/←/→/↑/↓/m/f), Wikipedia reader mode.
- Proxy only works after unlocking the terminal; private/local network addresses are blocked.

## Commands (type `help` in the terminal)
`sysinfo ps uptime whoami date about history lock clear` · `ls pwd cd cat echo` ·
`open <url>` `yt [query]` `neal` `bookmarks` `connect` `disconnect` ·
`crt [on|off]` (scanlines on the whole screen) `viewerfx [on|off]` (scanlines over the viewer only) `theme green|amber|ice` `horny` ·
`calc` `roll 2d6` `fortune`. Top-bar buttons **[ ЭЛТ ]** and viewer **[ FX ]** do the same as `crt` / `viewerfx`.

## Bookmarks
**▶ YouTube** and **neal.fun** (and the `yt` / `neal` commands) open inside the viewer through the built-in proxy.
Video links clicked on YouTube open in the built-in player. If a site's bot check blocks the proxy, the viewer shows an "open in new tab" button (`[ ↗ ]`).

## Er-chan (off by default — type `anime on`)
Commands: `anime on|off`, `salute`, `say <text>`, `setname <name>`, `horny` (pink neon, she blushes).
Sprites are 40×48 px in `static/` (`er_body.png`, `er_body_blush.png`, `er_arm.png`);
regenerate with `python3 tools/make_sprites.py` (run from the repo root).
